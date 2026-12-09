"""beh.json: how the last automatic run went, so a check from outside can report it (or its absence)."""

import datetime as dt
import io
import json
import types

import pytest

from petka.uredni_deska import cli, run

REPORT = [
    {"id": "mo5-1", "headline": "Uzavírka Teplého", "state": "vydano", "usage": {}},
    {"id": "mo5-2", "headline": "Kácení", "state": "ceka", "why": ["úplnost 3"]},
    {"id": "mo5-3", "state": "chyba", "error": "timeout"},
    {"id": "mo5-4", "members": ["mmp-9"], "state": "pripojeno"},
]


def test_summary_sorts_the_report_for_a_notification():
    s = run.summary(REPORT, now=dt.datetime(2026, 12, 9, 6, 23, tzinfo=dt.UTC))
    assert s["at"] == "2026-12-09T06:23:00+00:00"
    assert s["ok"] is False                                  # a card failed
    assert s["vydano"] == [{"id": "mo5-1", "headline": "Uzavírka Teplého"}]
    assert s["ceka"][0]["url"].endswith("/navrhy/mo5-2") and s["ceka"][0]["why"] == ["úplnost 3"]
    assert s["chyba"] == [{"id": "mo5-3", "error": "timeout"}]
    assert s["pripojeno"] == [{"id": "mo5-4", "members": ["mmp-9"]}]
    assert run.summary([])["ok"] is True
    assert run.summary([], error="pull failed")["ok"] is False


def test_write_and_read_back(tmp_path):
    run.write(run.summary(REPORT[:1]), tmp_path)
    assert run.read(tmp_path)["vydano"][0]["id"] == "mo5-1"
    assert run.read(tmp_path / "nic") is None
    with pytest.raises(ValueError):
        run.write({"vydano": []}, tmp_path)                  # not a run status


def test_auto_records_the_run_even_when_it_fails(tmp_path, monkeypatch):
    from petka.uredni_deska import digest
    monkeypatch.setattr(run.write, "__defaults__", (tmp_path,))
    monkeypatch.setattr(digest, "auto", lambda ids=None: REPORT[:2])
    assert cli.auto(types.SimpleNamespace(ids=[])) == 0
    assert [c["id"] for c in run.read(tmp_path)["ceka"]] == ["mo5-2"]

    def boom(ids=None):
        raise RuntimeError("pardubice.eu down")
    monkeypatch.setattr(digest, "auto", boom)
    with pytest.raises(RuntimeError):
        cli.auto(types.SimpleNamespace(ids=[]))
    s = run.read(tmp_path)
    assert s["ok"] is False and "pardubice.eu down" in s["error"]


def test_beh_takes_a_status_from_stdin(tmp_path, monkeypatch):
    monkeypatch.setattr(run.write, "__defaults__", (tmp_path,))
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(run.summary([], error="git pull"))))
    assert cli.beh() == 0
    assert run.read(tmp_path)["error"] == "git pull"


def test_api_serves_the_last_run(tmp_path, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from petka.uredni_deska import web
    monkeypatch.setattr(run.read, "__defaults__", (tmp_path,))
    app = FastAPI()
    app.include_router(web.api)
    c = TestClient(app)
    assert c.get("/api/v1/uredni-deska/beh").status_code == 404
    run.write(run.summary(REPORT[:1]), tmp_path)
    assert c.get("/api/v1/uredni-deska/beh").json()["vydano"][0]["id"] == "mo5-1"
