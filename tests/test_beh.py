"""petka.beh: every scheduled task runs the same way – recorded, reported, watched."""

import datetime as dt
import json

import httpx
import pytest

from petka import beh, jobs
from petka.beh import hlidac, notify, ulohy

UTC = dt.UTC


def _run(name, execute, **kw):
    seen = {}
    code = beh.run(name, execute=execute,
                   record=lambda b, ok, code: seen.update(beh=b, ok=ok, code=code),
                   notify=lambda u, b, ok: seen.setdefault("notified", []).append(ok), **kw)
    return code, seen


def test_a_clean_run_is_recorded_and_a_quiet_task_does_not_notify():
    code, seen = _run("doprava", lambda argv: 0)
    assert code == 0 and seen["ok"] and "notified" not in seen
    assert beh.souhrn(seen["beh"], True) == "proběhlo bez chyb"


def test_a_crash_is_recorded_and_notified():
    def boom(argv):
        raise RuntimeError("Network is unreachable")
    code, seen = _run("rozpocet", boom)
    assert code == 1 and not seen["ok"] and seen["notified"] == [False]
    assert "Network is unreachable" in seen["beh"].chyby[0]


def test_failed_units_of_the_shared_runner_reach_the_run():
    """rozpocet fails one unit-year a day: that has to show, not just exit 1 into a Failed pod."""
    def job(argv):
        def units(conn, client):
            yield jobs.Unit(("mo5", 2026), "mo5 2026", lambda conn, client: 1 / 0)
        class Conn:
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def commit(self): pass
            def rollback(self): pass
        report = jobs.run("rozpocet-update", "rozpocet", units, alert=lambda m: None,
                          connect=Conn, migrate=lambda: None, http=lambda **kw: Conn())
        return 1 if report["failures"] else 0
    _, seen = _run("rozpocet", job)
    assert not seen["ok"] and seen["beh"].chyby == ["mo5 2026: division by zero"]
    assert len(seen["beh"].chyby) == 1                     # not doubled by "exit code 1"


def test_work_left_for_a_person_is_attention_not_an_error():
    def update(argv):
        beh.current().pozornost("jednání zmo-2026-11-18-1 je potřeba zpracovat ručně")
        return 1
    _, seen = _run("update", update)
    assert seen["ok"] and seen["notified"] == [True]       # update: rule "pozornost"


def test_current_outside_a_run_does_nothing():
    beh.current().chyba("by hand")                         # no error, nowhere recorded


def test_rules():
    u = ulohy.BY_NAME
    assert u["doprava"].hlasit_ted(ok=True, pozornost=True) is False
    assert u["doprava"].hlasit_ted(ok=False, pozornost=False) is True
    assert u["cisteni"].hlasit_ted(ok=True, pozornost=True) is True


def test_ntfy_message_and_post(monkeypatch):
    b = beh.Beh("update")
    b.pozornost("karta čeká", url="https://otevrenapetka.cz/x")
    m = notify.message(ulohy.BY_NAME["update"], b, True)
    assert m["click"] == "https://otevrenapetka.cz/x" and "karta čeká" in m["body"]
    sent = []
    client = httpx.Client(transport=httpx.MockTransport(
        lambda r: sent.append((str(r.url), json.loads(r.content), r.headers.get("authorization"))) or httpx.Response(200)))
    monkeypatch.delenv("NTFY_URL", raising=False)
    assert notify.post("t", "b", client=client) is False   # not configured: nothing sent
    monkeypatch.setenv("NTFY_URL", "https://ntfy.example.org/petka")
    monkeypatch.setenv("NTFY_TOKEN", "tk")
    assert notify.send(ulohy.BY_NAME["update"], b, False, client=client)
    url, body, auth = sent[0]
    assert url == "https://ntfy.example.org" and body["topic"] == "petka" and body["priority"] == 4
    assert body["title"] == "✗ Usnesení a hlasování" and auth == "Bearer tk"


class FakeConn:
    """Just enough of the table `beh` for the watchdog."""
    def __init__(self, last, prev=None):
        self.last, self.prev, self.rows = last, prev, []

    def execute(self, sql, params=()):
        self.sql = sql
        if sql.startswith("SELECT uloha, max"):
            self.result = [{"uloha": k, "konec": v} for k, v in self.last.items()]
        elif sql.startswith("SELECT min"):
            self.result = [{"od": NOW - dt.timedelta(days=60)}]
        elif sql.startswith("SELECT polozky"):
            self.result = [{"polozky": self.prev}] if self.prev is not None else []
        elif sql.startswith("INSERT"):
            self.rows.append(params)
        return self

    def fetchall(self): return self.result
    def fetchone(self): return self.result[0] if self.result else None
    def commit(self): pass


NOW = dt.datetime(2026, 12, 9, 7, 0, tzinfo=UTC)


def all_fresh():
    return {u.name: NOW - dt.timedelta(minutes=5) for u in ulohy.ULOHY}


def test_hlidac_reports_a_missing_task_once_and_when_it_is_back():
    sent, beats = [], []
    last = all_fresh() | {"rozpocet": NOW - dt.timedelta(days=3)}
    r = hlidac.check(FakeConn(last), NOW, notify=lambda *a, **k: sent.append(a[0]),
                     heartbeat=lambda up, msg: beats.append(up))
    assert r["missing"] == ["rozpocet"] and sent == ["✗ Rozpočet: neproběhlo"] and beats == [False]
    # 15 minutes later, still missing: no second notification
    r = hlidac.check(FakeConn(last, prev=[{"uloha": "rozpocet"}]), NOW, notify=lambda *a, **k: sent.append(a[0]),
                     heartbeat=lambda up, msg: beats.append(up))
    assert r["new"] == [] and len(sent) == 1
    r = hlidac.check(FakeConn(all_fresh(), prev=[{"uloha": "rozpocet"}]), NOW,
                     notify=lambda *a, **k: sent.append(a[0]), heartbeat=lambda up, msg: beats.append(up))
    assert r["back"] == ["rozpocet"] and sent[-1] == "Rozpočet: zase běží" and beats[-1] is True


def test_a_task_that_never_ran_gets_its_gap_from_the_first_recorded_run():
    """Right after the first deploy nothing has run yet: no flood of „neproběhlo“."""
    assert hlidac.missing({}, NOW, since=NOW - dt.timedelta(minutes=15)) == []
    assert hlidac.missing({}, NOW, since=NOW - dt.timedelta(days=40)) == [u.name for u in ulohy.ULOHY]


@pytest.mark.parametrize("u", ulohy.ULOHY, ids=lambda u: u.name)
def test_every_task_command_exists(u):
    from petka.cli import parser
    parser().parse_args(u.prikaz)
