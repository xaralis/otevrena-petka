"""Places without a position are reported by the daily cisteni run (petka.beh), not by a Claude task."""

import datetime as dt

from petka import beh
from petka.cisteni import cli


def row(key, located, date):
    return {"key": key, "located": located, "date": date, "text": f"text {key}"}


def test_unlocated_places_with_a_date_ahead_need_a_person():
    rows = [row("a", True, dt.date(2026, 12, 10)), row("b", False, dt.date(2026, 12, 11)),
            row("b", False, dt.date(2027, 1, 5)), row("c", False, dt.date(2026, 12, 20))]
    seen = {}
    beh.run("cisteni", execute=lambda argv: cli.unlocated(rows) and 0,
            record=lambda b, ok, code: seen.update(b=b, ok=ok), notify=lambda u, b, ok: seen.update(sent=True))
    texts = [p["text"] for p in seen["b"].polozky]
    assert texts == ["bez polohy: text b (nejbližší termín 11. 12., klíč b)",
                     "bez polohy: text c (nejbližší termín 20. 12., klíč c)"]
    assert seen["ok"] and seen["sent"]                    # cisteni: rule "pozornost"


def test_all_located_stays_quiet():
    seen = {}
    beh.run("cisteni", execute=lambda argv: cli.unlocated([row("a", True, dt.date(2026, 12, 10))]) and 0,
            record=lambda b, ok, code: seen.update(b=b), notify=lambda u, b, ok: seen.update(sent=True))
    assert not seen["b"].polozky and "sent" not in seen
