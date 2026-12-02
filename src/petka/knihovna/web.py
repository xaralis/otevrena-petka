"""Knihovna: the page /radnice/knihovna (the library's year so far against the same months a year
before, visitors and loans by year and by month, what people borrow, events, every month in a
table) and its data: /radnice/knihovna/data/statistiky.csv|json and /api/v1/knihovna/statistiky.
Everything from the files in data/knihovna (petka.knihovna.data), no database.
"""

import datetime as dt
import math

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response

from ..web.render import tpl
from . import data, source

pages = APIRouter(prefix="/radnice/knihovna", include_in_schema=False)
api = APIRouter(prefix="/api/v1/knihovna", tags=["knihovna"])

OWNER = "Knihovna MO Pardubice V"
WEB = "https://www.pardubice.eu/knihovna-mo5"     # the library's page on the town's web
ADDRESS = "Josefa Ressla 2278, Pardubice"
CACHE = {"Cache-Control": "public, max-age=3600"}

# what people borrow, in the order of the table
KINDS = [("vypujcky_beletrie_dospeli", "Beletrie pro dospělé"), ("vypujcky_naucna_dospeli", "Naučná literatura pro dospělé"),
         ("vypujcky_beletrie_deti", "Beletrie pro děti"), ("vypujcky_naucna_deti", "Naučná literatura pro děti"),
         ("vypujcky_periodika", "Časopisy"), ("vypujcky_jine", "Jiné (deskové hry apod.)")]


def nice_step(top: int) -> int:
    for s in (1, 2, 5, 10, 20, 25, 50, 100, 200, 250, 500, 1000, 2000, 2500, 5000):
        if top / s <= 4:
            return s
    return 10000


def fmt(n: int | None) -> str:
    return "–" if n is None else f"{n:,}".replace(",", " ")


def change(now: int | None, before: int | None) -> int | None:
    """Percent change, rounded; None without both numbers."""
    if not now or not before:
        return None
    return round(100 * (now - before) / before)


def period(upto: int) -> str:
    return "za celý rok" if upto == 12 else ("v lednu" if upto == 1 else f"od ledna do {data.MONTH_GEN[upto - 1]}")


def chart(cols: list[dict], label: str) -> dict:
    """Columns in the shape of _portal.html column_chart: n, h (share of the top), now, tip,
    abbr, year_m."""
    top_n = max([c["n"] or 0 for c in cols] + [1])
    step = nice_step(top_n)
    top = step * max(1, math.ceil(top_n / step))
    for c in cols:
        n = c["n"] or 0
        c.update(h=n / top, dh=n / top, done=n, n=fmt(c["n"]) if c["n"] is not None else "")
    return {"cols": cols, "ticks": [{"v": fmt(v), "f": v / top} for v in range(0, top + 1, step)], "label": label}


def by_year(rs: list[dict], field: str, noun: str) -> dict:
    y_last, m_last = data.last_month(rs)
    cols = []
    for y in data.years(rs):
        n = data.total(rs, field, y)
        part = y == y_last and m_last < 12
        cols.append({"n": n, "now": part, "abbr": str(y), "year_m": None,
                     "tip": f"{y}{' (' + period(m_last) + ')' if part else ''}: {fmt(n)} {noun}"})
    return chart(cols, f"{noun.capitalize()} podle let: " + ", ".join(f"{c['abbr']} {c['tip'].split(': ')[1]}" for c in cols))


def by_month(rs: list[dict], field: str, noun: str, n: int = 21) -> dict:
    shown = rs[-n:]
    cols, prev = [], None
    for r in shown:
        cols.append({"n": r[field], "now": False, "abbr": data.MONTH_ABBR[r["mesic"] - 1],
                     "year_m": r["rok"] if r["rok"] != prev else None,
                     "tip": f"{data.MONTH[r['mesic'] - 1]} {r['rok']}: {fmt(r[field])} {noun}"})
        prev = r["rok"]
    a, b = shown[0], shown[-1]
    return chart(cols, f"{noun.capitalize()} po měsících od {data.MONTH_GEN[a['mesic'] - 1]} {a['rok']} "
                       f"do {data.MONTH_GEN[b['mesic'] - 1]} {b['rok']}")


def tiles(rs: list[dict]) -> dict:
    """This year so far against the same months a year before."""
    y, m = data.last_month(rs)

    def t(field, label):
        now, before = data.total(rs, field, y, m), data.total(rs, field, y - 1, m)
        return {"n": fmt(now), "label": label, "before": fmt(before), "change": change(now, before)}

    def events(suffix=""):
        k = [data.total(rs, f + suffix, yy, m) for yy in (y, y - 1) for f in ("kulturni_akce", "vzdelavaci_akce")]
        now = None if k[0] is None and k[1] is None else (k[0] or 0) + (k[1] or 0)
        before = None if k[2] is None and k[3] is None else (k[2] or 0) + (k[3] or 0)
        return now, before

    ev, ev_b = events()
    ppl, ppl_b = events("_ucastnici")
    return {"year": y, "month": m, "period": period(m), "prev": y - 1,
            "items": [t("navstevnici", "návštěvníků"), t("vypujcky", "výpůjček"),
                      t("ctenari", "registrací čtenářů"),
                      {"n": fmt(ev), "label": f"akcí, přišlo {fmt(ppl)} lidí", "before": fmt(ppl_b),
                       "change": change(ppl, ppl_b), "change_of": "lidí na akcích"}]}


def kinds(rs: list[dict]) -> dict:
    ys = data.years(rs)
    out = []
    for f, label in KINDS:
        vals = [data.total(rs, f, y) for y in ys]
        if any(v is not None for v in vals):
            out.append({"label": label, "vals": [fmt(v) for v in vals]})
    tot = [data.total(rs, "vypujcky", y) for y in ys]
    share = [round(100 * ((data.total(rs, "vypujcky_beletrie_deti", y) or 0) + (data.total(rs, "vypujcky_naucna_deti", y) or 0)) / t)
             if t else None for y, t in zip(ys, tot)]
    return {"years": ys, "rows": out, "total": [fmt(v) for v in tot], "kids": share}


def events_table(rs: list[dict]) -> list[dict]:
    out = []
    for y in data.years(rs):
        r = {k: data.total(rs, k, y) for k in ("kulturni_akce", "kulturni_akce_ucastnici", "vzdelavaci_akce", "vzdelavaci_akce_ucastnici")}
        if any(v is not None for v in r.values()):
            out.append({"year": y} | {k: fmt(v) for k, v in r.items()})
    return out


def year_tables(rs: list[dict]) -> list[dict]:
    """Every month of every year, newest year first; a column only when the year has it."""
    cols = [("vypujcni_dny", "Otevřeno dní"), ("navstevnici", "Návštěvníci"), ("vypujcky", "Výpůjčky"),
            ("vypujcky_s_prolongacemi", "S prodlouženími"), ("ctenari", "Registrace"), ("ctenari_novi", "Z toho noví"),
            ("kulturni_akce", "Kulturní akce"), ("kulturni_akce_ucastnici", "Na nich lidí"),
            ("vzdelavaci_akce", "Vzdělávací akce"), ("vzdelavaci_akce_ucastnici", "Na nich lidí")]
    out = []
    for y in reversed(data.years(rs)):
        mine = [r for r in rs if r["rok"] == y]
        have = [(k, label) for k, label in cols if any(r[k] is not None for r in mine)]
        out.append({"year": y, "cols": [label for _, label in have],
                    "rows": [{"month": data.MONTH[r["mesic"] - 1], "vals": [fmt(r[k]) for k, _ in have]} for r in mine],
                    "total": [fmt(data.total(rs, k, y)) for k, _ in have],
                    "missing": [data.MONTH[m - 1] for m in range(1, 13) if m not in {r["mesic"] for r in mine}
                                and (y, m) < data.last_month(rs)]})
    return out


@pages.get("", response_class=HTMLResponse)
def overview(request: Request):
    rs = data.rows()
    if not rs:
        raise HTTPException(404)
    y, m = data.last_month(rs)
    return tpl.TemplateResponse(request, "knihovna/prehled.html", {
        "t": tiles(rs), "visitors": by_year(rs, "navstevnici", "návštěvníků"), "loans": by_year(rs, "vypujcky", "výpůjček"),
        "months": by_month(rs, "navstevnici", "návštěvníků"), "kinds": kinds(rs), "events": events_table(rs),
        "tables": year_tables(rs), "first": data.years(rs)[0], "through": f"{data.MONTH[m - 1]} {y}",
        "meta": data.meta(), "received": dt.date.fromisoformat(data.meta()["received"]) if data.meta().get("received") else None, "owner": OWNER, "web": WEB, "address": ADDRESS,
        "catalog": {yy: fmt(data.catalog_visits(rs, yy)) for yy in data.years(rs) if data.catalog_visits(rs, yy)}})


def _doc() -> dict:
    mt = data.meta()
    return {"source": OWNER, "received": mt.get("received"), "through": mt.get("through"), "license": "CC BY 4.0",
            "fields": {k: data.DESCRIPTIONS[k] for k in ["rok", "mesic"] + source.FIELDS},
            "items": data.rows()}


@pages.get("/data/statistiky.csv", include_in_schema=False)
def csv_file():
    return Response(source.to_csv(data.rows()), media_type="text/csv; charset=utf-8",
                    headers=CACHE | {"Content-Disposition": 'inline; filename="knihovna-statistiky.csv"'})


@pages.get("/data/statistiky.json", include_in_schema=False)
def json_file():
    return JSONResponse(_doc(), headers=CACHE)


@api.get("/statistiky")
def statistics():
    """Měsíční statistika Knihovny MO Pardubice V od roku 2022: otevřené dny, návštěvníci,
    výpůjčky (celkem a podle druhu), registrace čtenářů, kulturní a vzdělávací akce. Jeden řádek
    = jeden měsíc (`rok`, `mesic`); `null` znamená, že knihovna to číslo v tom měsíci nevedla.
    Popis polí je v `fields`. Čísla posílá knihovna, přepisujeme je beze změny."""
    return JSONResponse(_doc(), headers=CACHE)
