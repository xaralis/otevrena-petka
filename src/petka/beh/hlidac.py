"""`usneseni hlidac`: did every task run? A task whose last finished run is older than its `mezera`
(or that never ran) did not run: the CronJob did not start, the image did not pull, the pod hangs.

Says so once, when a task goes missing (and once when it is back), not every 15 minutes: the
missing set of the last check is kept in `beh` as the watchdog's own row. Every check ends with a
heartbeat to Uptime Kuma (KUMA_PUSH_URL), so a dead cluster or a dead watchdog shows there.
"""

import datetime as dt
import json
import logging
import os

from . import sentry_message, ulohy
from .notify import post

log = logging.getLogger(__name__)

NAME = "hlidac"


def missing(last: dict[str, dt.datetime | None], now: dt.datetime, since: dt.datetime | None = None) -> list[str]:
    """Tasks whose last finished run is older than their gap, in registry order. A task that never
    ran counts from `since` (the first recorded run of anything): right after the first deploy, or
    after a new task is added, it gets its gap before it is called missing."""
    since = since or now
    return [u.name for u in ulohy.ULOHY
            if (now - last[u.name] if last.get(u.name) else now - since) > u.mezera]


def check(conn, now: dt.datetime | None = None, notify=post, heartbeat=None) -> dict:
    now = now or dt.datetime.now(dt.UTC)
    rows = conn.execute("SELECT uloha, max(konec) AS konec FROM beh WHERE uloha <> %s GROUP BY uloha",
                        (NAME,)).fetchall()
    last = {r["uloha"]: r["konec"] for r in rows}
    first = conn.execute("SELECT min(zacatek) AS od FROM beh").fetchone()
    prev = conn.execute("SELECT polozky FROM beh WHERE uloha = %s ORDER BY zacatek DESC LIMIT 1",
                        (NAME,)).fetchone()
    before = {p["uloha"] for p in (prev["polozky"] if prev else [])}
    gone = missing(last, now, (first or {}).get("od"))
    new, back = [n for n in gone if n not in before], [n for n in before if n not in gone]
    for n in new:
        u = ulohy.BY_NAME[n]
        when = last.get(n)
        text = f"{u.popis} ({n}) neproběhlo" + (f", naposledy {when:%-d. %-m. %H:%M} UTC" if when else ", zatím nikdy")
        sentry_message(f"{n}: neproběhlo", "error", uloha=n)
        notify(f"✗ {u.popis}: neproběhlo", text, priority="high", tags="warning")
    for n in back:
        notify(f"{ulohy.BY_NAME[n].popis}: zase běží", "Úloha po výpadku zase proběhla.", priority="low",
               tags="white_check_mark")
    conn.execute("""INSERT INTO beh (uloha, zacatek, konec, ok, kod, souhrn, polozky, chyby)
                    VALUES (%s, %s, now(), %s, 0, %s, %s, '[]')""",
                 (NAME, now, not gone, f"neproběhlo: {', '.join(gone)}" if gone else "vše běží",
                  json.dumps([{"uloha": n, "text": f"{n} neproběhlo"} for n in gone], ensure_ascii=False)))
    conn.execute("DELETE FROM beh WHERE uloha = %s AND zacatek < %s", (NAME, now - dt.timedelta(days=7)))
    conn.commit()
    (heartbeat or kuma)(not gone, f"neproběhlo: {', '.join(gone)}" if gone else "OK")
    return {"missing": gone, "new": new, "back": back}


def kuma(up: bool, msg: str) -> None:
    url = os.environ.get("KUMA_PUSH_URL")
    if not url:
        return
    import httpx
    try:
        httpx.get(url, params={"status": "up" if up else "down", "msg": msg[:200]}, timeout=10)
    except httpx.HTTPError:
        log.warning("Kuma heartbeat failed", exc_info=True)


def main(a=None) -> int:
    from .. import db
    from . import sentry_init
    sentry_init(NAME)
    db.migrate()
    with db.connect() as conn:
        report = check(conn)
    print(json.dumps(report, ensure_ascii=False))
    return 0
