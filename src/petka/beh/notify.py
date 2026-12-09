"""Notifications about runs, through ntfy (https://ntfy.sh, self-hostable): a plain HTTP POST to a
topic, so any installation points NTFY_URL at its own server and topic (NTFY_TOKEN if the topic
needs one). Not set → nothing is sent; errors still reach GlitchTip and the table `beh`."""

import logging
import os

import httpx

log = logging.getLogger(__name__)


def message(uloha, b, ok: bool) -> dict:
    """Title, body, priority and link of the notification about one run."""
    from . import souhrn
    lines = [souhrn(b, ok)]
    lines += [f"• {p['text']}" + (f" – {p['url']}" if p.get("url") else "") for p in b.polozky[:10]]
    if len(b.polozky) > 10:
        lines.append(f"… a dalších {len(b.polozky) - 10}")
    if not ok:
        lines += [f"✗ {c}" for c in b.chyby[:5]]
    click = next((p["url"] for p in b.polozky if p.get("url")), None)
    return {
        "title": f"{'✗ ' if not ok else ''}{uloha.popis}",
        "body": "\n".join(lines)[:3500],
        "priority": "high" if not ok else ("default" if b.polozky else "low"),
        "tags": "warning" if not ok else ("bell" if b.polozky else "white_check_mark"),
        "click": click,
    }


PRIORITY = {"low": 2, "default": 3, "high": 4}


def post(title: str, body: str, *, priority: str = "default", tags: str = "", click: str | None = None,
         client=None) -> bool:
    """Publish as JSON (UTF-8 titles survive, unlike in headers): NTFY_URL is the topic's URL,
    e.g. https://ntfy.example.org/petka."""
    url = os.environ.get("NTFY_URL")
    if not url:
        log.info("NTFY_URL not set, not notifying: %s – %s", title, body.splitlines()[0] if body else "")
        return False
    base, topic = url.rstrip("/").rsplit("/", 1)
    payload = {"topic": topic, "title": title, "message": body, "priority": PRIORITY.get(priority, 3),
               "tags": [t for t in tags.split(",") if t]}
    if click:
        payload["click"] = click
    headers = {"Authorization": f"Bearer {os.environ['NTFY_TOKEN']}"} if os.environ.get("NTFY_TOKEN") else {}
    r = (client or httpx).post(base, json=payload, headers=headers, timeout=15)
    r.raise_for_status()
    return True


def send(uloha, b, ok: bool, client=None) -> bool:
    m = message(uloha, b, ok)
    return post(m["title"], m["body"], priority=m["priority"], tags=m["tags"], click=m["click"], client=client)
