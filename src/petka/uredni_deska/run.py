"""How the last automatic run of the cards went (`deska-auto`), for whoever reports it to a person.

The run writes `<DATA>/beh.json` wherever it runs. A run outside the cluster (the homelab VM)
pushes the same file into the app pod with `usneseni deska-beh` on stdin; the app serves it at
/api/v1/uredni-deska/beh, so a check from anywhere can tell what came out, what waits for a
person, what failed – and whether a run happened at all (`at`).
"""

import datetime as dt
import json
from pathlib import Path

from .cards import DATA

FILE = "beh.json"
PREVIEW = "https://otevrenapetka.cz/radnice/uredni-deska/navrhy/{id}"


def summary(report: list[dict], *, error: str | None = None, now: dt.datetime | None = None) -> dict:
    """The run's report (rows of digest.auto) in the shape a notification needs."""
    by = lambda s: [r for r in report if r.get("state") == s]
    return {
        "at": (now or dt.datetime.now(dt.UTC)).isoformat(timespec="seconds"),
        "ok": error is None and not by("chyba"),
        "error": error,
        "vydano": [{"id": r["id"], "headline": r.get("headline")} for r in by("vydano")],
        "pripojeno": [{"id": r["id"], "members": r.get("members", [])} for r in by("pripojeno")],
        "ceka": [{"id": r["id"], "headline": r.get("headline"), "why": r.get("why", []),
                  "url": PREVIEW.format(id=r["id"])} for r in by("ceka")],
        "chyba": [{"id": r["id"], "error": str(r.get("error", ""))[:500]} for r in by("chyba")],
    }


def write(status: dict, root: Path = DATA) -> Path:
    if not isinstance(status, dict) or "at" not in status or "ok" not in status:
        raise ValueError("beh: expected an object with `at` and `ok`")
    root.mkdir(parents=True, exist_ok=True)
    f = root / FILE
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(status, ensure_ascii=False, indent=1) + "\n")
    tmp.replace(f)
    return f


def read(root: Path = DATA) -> dict | None:
    f = root / FILE
    return json.loads(f.read_text()) if f.exists() else None
