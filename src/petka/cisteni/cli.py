"""Commands of the čištění section (`petka cisteni-…`)."""

import json

from ..section import Command


def _args(p) -> None:
    p.add_argument("--force", action="store_true", help="store even when the sheet didn't change")
    p.add_argument("--znovu", action="store_true", help="geocode every place again (after an algorithm change)")


def update(a) -> int:
    from . import jobs
    report = jobs.update(force=a.force, regeocode=a.znovu)
    print(json.dumps(report, ensure_ascii=False, indent=1, default=str))
    try:
        unlocated()
    except Exception as e:      # the check must not fail the update itself
        from ..beh import current
        current().chyba(f"kontrola míst bez polohy: {e}")
    return 1 if report["failures"] else 0


OBVOD = "mo5"


def unlocated(items=None, today=None) -> list[dict]:
    """Places of MO V with a cleaning ahead that the map can't show (no geometry): each is an item
    that needs a person (petka.beh) – draw it in data/cisteni/overrides.geojson before a resident
    looks for it in vain (30. 11. 2026: „Rokycanova od K Višňovce ke K Blahobytu“ was the west side of
    Benešovo náměstí). Until 9. 12. 2026 a Claude task in the cloud did this every morning."""
    import datetime as dt
    import os

    from ..beh import current
    from . import queries
    today = today or dt.date.today()
    rows = items if items is not None else queries.items(OBVOD, today)
    first: dict[str, dict] = {}
    for r in rows:
        if not r["located"] and r["key"] not in first:
            first[r["key"]] = r
    url = os.environ.get("PUBLIC_URL", "https://otevrenapetka.cz").rstrip("/")
    b = current()
    for key, r in first.items():
        b.pozornost(f"bez polohy: {r['text']} (nejbližší termín {r['date']:%-d. %-m.}, klíč {key})",
                    url=f"{url}/api/v1/cisteni?obvod={OBVOD}")
    b.souhrn(f"harmonogram stažen; míst bez polohy s budoucím termínem: {len(first)}")
    return list(first.values())


COMMANDS = [
    Command("cisteni-update",
            "download the harmonogram of blokové čištění (Služby města Pardubic), geocode new places "
            "and replace future dates (idempotent, daily)", update, _args),
]
