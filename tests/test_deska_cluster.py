"""Úřední deska in the cluster (9. 12. 2026): the volume is the source of truth, a run reports to
petka.beh, waiting cards are let out or dropped on the preview page."""

import types

from petka import beh
from petka.uredni_deska import cards, cli, digest


def card(nid, **kw):
    return {"notice_id": nid, "members": [], "status": "published", "cluster": "ostatni", "headline": "H",
            "source": {"title": "T", "url": "u", "board": "mo5", "mo5": True}, **kw}


def test_seed_fills_only_an_empty_volume(tmp_path):
    image, volume = cards.CardStore(tmp_path / "image"), cards.CardStore(tmp_path / "volume")
    image.write(card("mo5-1", headline="z gitu"))
    volume.seed(image.root)
    assert volume.read("mo5-1", published=True)["headline"] == "z gitu"     # fresh install
    volume.write(card("mo5-1", headline="v clusteru", members=["mmp-2"]))
    image.write(card("mo5-9"))
    volume.seed(image.root)
    assert volume.read("mo5-1", published=True)["headline"] == "v clusteru"  # never overwritten
    assert volume.read("mo5-9", published=True) is None


def test_auto_tells_the_run_what_came_out_and_what_waits(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setattr(digest, "auto", lambda ids=None: [
        {"id": "mo5-1", "headline": "Uzavírka Teplého", "state": "vydano"},
        {"id": "mo5-2", "headline": "Kácení", "state": "ceka", "why": ["úplnost 3"]},
        {"id": "mo5-3", "state": "chyba", "error": "timeout"}])
    seen = {}
    beh.run("deska-karty", execute=lambda argv: cli.auto(types.SimpleNamespace(ids=[])),
            record=lambda b, ok, code: seen.update(b=b, ok=ok), notify=lambda u, b, ok: seen.update(sent=True))
    b = seen["b"]
    assert beh.souhrn(b, seen["ok"]).startswith("vydáno 1, čeká 1, chyba 1")
    assert b.polozky[0]["url"].endswith("/radnice/uredni-deska/navrhy/mo5-2")
    assert b.chyby == ["mo5-3: timeout"] and seen["sent"]


def test_nothing_new_still_notifies_for_this_task(monkeypatch):
    monkeypatch.setattr(digest, "auto", lambda ids=None: [])
    seen = {}
    beh.run("deska-karty", execute=lambda argv: cli.auto(types.SimpleNamespace(ids=[])),
            record=lambda b, ok, code: seen.update(b=b), notify=lambda u, b, ok: seen.update(sent=True))
    assert beh.souhrn(seen["b"], True).startswith("Nic nového.") and seen["sent"]


def test_writer_is_sonnet_through_the_api(monkeypatch):
    monkeypatch.setenv("LLM_BACKEND", "api")
    monkeypatch.delenv("LLM_DESKA_MODEL", raising=False)
    assert digest.writer_llm().model == "claude-sonnet-5-5"


def test_preview_buttons_publish_and_go_on(monkeypatch):
    from contextlib import contextmanager

    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from petka import db
    from petka.uredni_deska import queries, web
    done = []
    monkeypatch.setattr(queries, "drafts", lambda: [{"id": "mo5-1"}, {"id": "mo5-2"}])
    monkeypatch.setattr(web.digests, "publish", lambda ids, reviewed_by: done.append(("vydat", ids, reviewed_by)) or ids)
    monkeypatch.setattr(web.digests, "reject", lambda ids, note=None: done.append(("zahodit", ids)) or ids)
    monkeypatch.setattr(web.digests, "load", lambda conn: done.append("load"))

    class Conn:
        @contextmanager
        def transaction(self):
            yield

    class Pool:
        @contextmanager
        def connection(self):
            yield Conn()
    monkeypatch.setattr(db, "pool", lambda: Pool())
    app = FastAPI()
    app.include_router(web.pages)
    c = TestClient(app, base_url="https://petka.test")
    url = "/radnice/uredni-deska/navrhy/mo5-1/vydat"
    assert c.post(url).status_code == 404                                  # no reviewer: no page
    auth = {"x-auth-user": "filip"}
    assert c.post(url, headers=auth | {"origin": "https://evil.test"}).status_code == 403
    r = c.post(url, headers=auth | {"origin": "https://petka.test"}, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"].endswith("/navrhy/mo5-2")
    assert done == [("vydat", ["mo5-1"], "clovek"), "load"]
