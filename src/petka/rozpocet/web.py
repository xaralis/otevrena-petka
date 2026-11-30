"""Rozpočet section, preview: pages under /finance/rozpocet/nahled/<token> for review before launch.

The public /finance/rozpocet stays the planned-section page. The preview is reachable only with the
token from ROZPOCET_NAHLED_TOKEN (a secret in the cluster); a wrong or missing token is a 404,
and every page says noindex. No link on the site leads here.
"""

import datetime as dt
import hmac
import os

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from ..web.render import tpl
from . import kapitoly, names, queries as q, source

pages = APIRouter(prefix="/finance/rozpocet/nahled/{token}", include_in_schema=False)

NO_INDEX = {"X-Robots-Tag": "noindex, nofollow", "Cache-Control": "no-store", "Referrer-Policy": "no-referrer"}
PER_PAGE = 20

# Money the city sends the district (rozpočet města Pardubic 2026, s. 126, "Finanční toky do
# rozpočtů městských obvodů"), tis. Kč. Only this year is known; other years show no block.
FROM_CITY = {2026: {"dane": 25276.5, "zp": 23503.5, "doprava": 12432.8, "zpet": 8026.0,
                    "zdroj": "rozpočet města Pardubic na rok 2026, s. 126"}}

# Periods marked in the charts: (from, to, label). Covid: the first state of emergency
# (12. 3. 2020) to shops and restaurants reopening at the end of May 2021.
MARKS = [(dt.date(2020, 3, 12), dt.date(2021, 5, 31), "covid 3/2020–5/2021")]


def _marks(years: list[int]) -> list[dict]:
    """Bands behind year columns: a and b are positions in columns (index + fraction of the
    year), fa and fb the fractions, which the template needs to step over the gaps."""
    out = []
    for start, end, label in MARKS:
        if start.year not in years or end.year not in years:
            continue
        frac = lambda d: (d - dt.date(d.year, 1, 1)).days / (dt.date(d.year + 1, 1, 1) - dt.date(d.year, 1, 1)).days
        fa, fb = frac(start), frac(end)
        a, b = years.index(start.year) + fa, years.index(end.year) + fb
        out.append({"a": round(a, 3), "b": round(b, 3), "fa": round(fa, 3), "fb": round(fb, 3),
                    "n": len(years), "label": label})
    return out


# Changes of the 2026 budget (usnesení RMO/ZMO in the Usnesení section)
CHANGES = {2026: [
    ("17. 12. 2025", "Zastupitelstvo schválilo rozpočet", "159/2025 Z", "159-2025-z"),
    ("28. 1. 2026", "Rada: dar na Masopust", "267/2026 R", "267-2026-r"),
    ("11. 3. 2026", "Zastupitelstvo: 1. změna rozpočtu", "172/2026 Z", "172-2026-z"),
    ("1. 4. 2026", "Rada: dotace na parlamentní volby", "281/2026 R", "281-2026-r"),
    ("3. 6. 2026", "Zastupitelstvo: 2. změna rozpočtu", "179/2026 Z", "179-2026-z"),
    ("24. 6. 2026", "Zastupitelstvo: 3. změna rozpočtu", "182/2026 Z", "182-2026-z"),
    ("2. 9. 2026", "Zastupitelstvo: 4. změna rozpočtu", "190/2026 Z", "190-2026-z"),
]}


def _check(token: str) -> str:
    want = os.environ.get("ROZPOCET_NAHLED_TOKEN", "")
    if len(want) < 16 or not hmac.compare_digest(token, want):
        raise HTTPException(404)
    return f"/finance/rozpocet/nahled/{token}"


def _year(rok: str, ys: list[int]) -> int:
    return int(rok) if rok.isdigit() and int(rok) in ys else ys[-1]


def _clen(request: Request) -> str:
    """The breakdown of expenditure the visitor chose: "" = oblasti (state classification),
    "kapitoly" = the district's own kapitoly. Every link in the section keeps it (cq)."""
    return "kapitoly" if request.query_params.get("clen") == "kapitoly" else ""


def _chapters(year: int | None) -> dict | None:
    """The year split by kapitola and paragraf, as group() reads it: {"cur": {"<orj>|<par>": (r, a,
    official)}, "names": {orj: name}, "pairs": {orj: {(par, pol)}}, ...}. From the ekonomický odbor's
    file for the year, else estimated from the nearest year that has one; None without any file."""
    data = kapitoly.load(year) if year else None
    out = {"year": year, "estimate": False, "basis": None, "period": data and data.get("period")}
    rozpis = data
    if data:   # the sociální fond has its own sheet; shown as a kapitola, as in estimated years
        ks = data["kapitoly"] + ([data["fond"]] if data.get("fond") else [])
    else:
        have = kapitoly.years()
        if not have or not year:
            return None
        basis = min(have, key=lambda y: (abs(y - year), -y))
        rozpis = kapitoly.load(basis)
        ks = kapitoly.estimate(q.year_lines(year), rozpis)
        out.update(estimate=True, basis=basis)
    # the ukazatele each paragraf of a kapitola comes from in the rozpis (of the basis year when estimated):
    # a paragraf can say little there (court costs booked under § 3745 veřejná zeleň in Vnitřní správa)
    why: dict = {}
    for k in rozpis["kapitoly"] + ([rozpis["fond"]] if rozpis.get("fond") else []):
        for u in k["ukazatele"]:
            for x in u["lines"]:
                w = why.setdefault(f"{k['orj']}|{x['par'] or ''}", {})
                w[u["name"]] = w.get(u["name"], 0.0) + abs(x["r"])
    cur: dict = {}
    pairs: dict = {}
    for k in ks:
        if data:
            parts = {}
            for u in k["ukazatele"]:
                for x in u["lines"]:
                    v = parts.setdefault(x["par"] or "", {"r": 0.0, "a": 0.0, "items": {}})
                    v["r"] += x["r"]
                    v["a"] += x["a"]
                    v["items"].setdefault(x["pol"], 0)
            rest = (k["r"] - sum(v["r"] for v in parts.values()), k["a"] - sum(v["a"] for v in parts.values()))
            if abs(rest[0]) >= 50 or abs(rest[1]) >= 50:   # more than rounding in the file: keep the kapitola's total
                v = parts.setdefault("", {"r": 0.0, "a": 0.0, "items": {}})
                v["r"] += rest[0]
                v["a"] += rest[1]
        else:
            parts = k.get("parts", {})
        for par, v in parts.items():
            off = ("bez paragrafu, v GINIS chybně jako Úroky z vklad. účtu" if par == "odvod"
                   else source.official("paragraf", par) or "") if par else ""
            code = f"{k['orj']}|{par}"
            us = sorted(why.get(code, {}), key=lambda n: -why[code][n])
            label = ""
            if len(us) == 1 and k["orj"] not in ("kp", "16"):    # one ukazatel: its name says more than the paragraf
                label = us[0][:1].upper() + us[0][1:]
            elif 1 < len(us) <= 3:
                off = (off + ", " if off else "") + "v rozpisu: " + ", ".join(us)
            cur[code] = (v["r"], v["a"], off, label)
            pairs.setdefault(k["orj"], set()).update((par, pol) for pol in v["items"])
    out.update(cur=cur, pairs=pairs, names={k["orj"]: k["name"] for k in ks},
               total=sum(x[0] for x in cur.values()))
    return out


def _kap_key(code: str) -> str:
    return code.split("|")[0]


def _kap_heading(names_: dict):
    def heading(orj: str) -> tuple[str, str]:
        if orj == "kp":
            return names_.get(orj, "Konsolidační převody"), "převody mezi obvodem, městem a sociálním fondem"
        if orj == "?":
            return "Nezařazeno", "účely, které rozpis kapitol nezná"
        return names_.get(orj, f"Kapitola {orj}"), f"kapitola {orj}"
    return heading


def _groups(clen: str, year: int, view: str, ys: list[int]) -> dict:
    """Groups of the year for either breakdown, with the trend over the years for view "vyvoj".
    Both views go through queries.group; only the grouping differs (oddíl / kapitola)."""
    if not clen:
        cur, prev = q.by_paragraph(year), (q.by_paragraph(year - 1) if (year - 1) in ys else {})
        groups, axis = q.group(cur, prev, view)
        trends = q.trends(groups, {y: q.by_paragraph(y) for y in ys}, year) if view == "vyvoj" else []
        return {"groups": groups, "axis": axis, "trends": trends, "chapters": None,
                "total": sum(g["plan"] for g in groups)}
    ch = _chapters(year)
    if not ch:
        return {"groups": [], "axis": None, "trends": [], "chapters": None, "total": 0}
    pv = _chapters(year - 1) if (year - 1) in ys else None
    heading = _kap_heading(ch["names"])
    groups, axis = q.group(ch["cur"], pv["cur"] if pv else {}, view, key=_kap_key, heading=heading, merge=False)
    trends = []
    if view == "vyvoj":
        trends = q.trends(groups, {y: (_chapters(y) or {}).get("cur", {}) for y in ys}, year, key=_kap_key)
    return {"groups": groups, "axis": axis, "trends": trends, "chapters": ch, "total": ch["total"]}


def _ctx(request: Request, base: str, tab: str, **kw) -> dict:
    ys = [y["year"] for y in q.years()]
    clen = _clen(request)
    as_of = {y["year"]: y["as_of"] for y in q.years()}
    year = kw.get("year")
    running = bool(year and year == ys[-1] and as_of[year] and as_of[year].year == year)
    return {"base": base, "tab": tab, "years": ys, "as_of": as_of, "today": dt.date.today(),
            "mil": q.mil, "tis": q.tis, "marks": _marks([s["year"] for s in kw.get("series") or []]), "running": running,
            "zatim": " zatím" if running else "", "clen": clen, "cq": "&clen=kapitoly" if clen else "",
            "kap_years": kapitoly.years(), "label": names.PARAGRAF, **kw}


def _render(request: Request, name: str, ctx: dict):
    return tpl.TemplateResponse(request, f"rozpocet/{name}", ctx, headers=NO_INDEX)


@pages.get("", response_class=HTMLResponse)
def overview(request: Request, token: str, rok: str = ""):
    base = _check(token)
    ys = [y["year"] for y in q.years()]
    if not ys:
        raise HTTPException(503, "Rozpočet zatím není stažený.")
    year = _year(rok, ys)
    tot = q.totals()
    series = [{"year": y, "r": tot[y]["vydaje"]["revised"], "a": tot[y]["vydaje"]["actual"]} for y in ys if y in tot]
    top = max(s["r"] for s in series) if series else 1
    step = 40000 if top > 100000 else 20000
    top = -(-top // step) * step
    for s in series:
        s.update(r_h=round(s["r"] / top * 280), a_h=round(s["a"] / top * 280), label=q.mil(s["a"]))
    ticks = [{"pos": round(v / top * 280), "label": int(v / 1000)} for v in range(0, int(top) + 1, step)]
    g = _groups(_clen(request), year, "plan", ys)
    t = tot.get(year, {})
    last_closed = max((y for y in ys if y < year), default=None)
    closed_pct = (q.pct(tot[last_closed]["vydaje"]["actual"], tot[last_closed]["vydaje"]["revised"])
                  if last_closed in tot else None)
    return _render(request, "prehled.html", _ctx(
        request, base, "prehled", year=year, t=t, series=series, ticks=ticks, groups=g["groups"],
        chapters=g["chapters"], gtotal=g["total"],
        from_city=FROM_CITY.get(year), last_closed=last_closed, closed_pct=closed_pct,
        first=series[0] if series else None, peak=max(series, key=lambda s: s["a"]) if series else None))


@pages.get("/oblasti", response_class=HTMLResponse)
def areas(request: Request, token: str, rok: str = "", pohled: str = ""):
    base = _check(token)
    ys = [y["year"] for y in q.years()]
    year = _year(rok, ys)
    view = pohled if pohled in ("zmena", "vyvoj") else "plan"
    if view == "zmena" and (year - 1) not in ys:
        view = "plan"
    g = _groups(_clen(request), year, view, ys)
    return _render(request, "oblasti.html", _ctx(request, base, "oblasti", year=year, view=view, **g))


def _item(par: str, item: int, ys: list[int]) -> dict | None:
    """A položka of a paragraf over all years, for the row that opens under it."""
    rows = q.item_series(par, item)
    if not rows:
        return None
    # millions once the položka reaches them (labels stay short), else thousands like its table
    unit, fmt = ("mil. Kč", q.mil) if max(max(x["r"], x["a"]) for x in rows) >= 2000 else ("tis. Kč", q.tis)
    series, ticks = q.columns(rows, ys, 120, fmt)
    return {"item": item, "series": series, "ticks": ticks, "unit": unit, "fmt": fmt}


@pages.get("/kapitoly")
def chapters(token: str, rok: str = ""):
    """Old address of the kapitoly view; it is now a choice on Přehled and Oblasti."""
    _check(token)
    return RedirectResponse(f"/finance/rozpocet/nahled/{token}/oblasti?clen=kapitoly" + (f"&rok={rok}" if rok.isdigit() else ""))


@pages.get("/oblasti/{par}", response_class=HTMLResponse)
def area(request: Request, token: str, par: str, rok: str = "", polozka: str = ""):
    base = _check(token)
    if not par.isdigit():
        raise HTTPException(404)
    ys = [y["year"] for y in q.years()]
    year = _year(rok, ys)
    rows = q.paragraph_series(par)
    if not rows:
        raise HTTPException(404)
    series, ticks = q.columns(rows, [y for y in ys if y >= rows[0]["year"]], 220)
    items = q.paragraph_items(par, year)
    shown, rest = items[:7], items[7:]
    inv, n, s = q.invoices(year, par=par, limit=12)
    cur = q.by_paragraph(year)
    official = cur.get(par, (0, 0, ""))[2] or q.by_paragraph(series[-1]["year"]).get(par, (0, 0, ""))[2]
    total = sum(x[0] for x in cur.values())
    k = names.key(par)
    in_kap = []        # kapitoly the paragraf falls under this year, biggest first
    if _clen(request) and (ch := _chapters(year)):
        heading = _kap_heading(ch["names"])
        in_kap = sorted(({"orj": c.split("|")[0], "name": heading(c.split("|")[0])[0], "r": x[0]}
                         for c, x in ch["cur"].items() if c.split("|")[1] == par and (x[0] or x[1])),
                        key=lambda x: -x["r"])
    return _render(request, "oblast.html", _ctx(
        request, base, "oblasti", year=year, par=par, label=names.PARAGRAF.get(par, official or par),
        official=official, oddil=names.oddil(k), oddil_code=k, series=series, ticks=ticks,
        items=shown, rest_n=len(rest), rest_sum=sum(i["r"] for i in rest), invoices=inv, inv_n=n, inv_sum=s,
        now=cur.get(par, (0, 0, "")), share=q.pct(cur.get(par, (0,))[0], total), describe=q.describe,
        kinds=names.ITEM_KIND, about=names.ABOUT.get(par), in_kap=in_kap,
        # without JS a položka's link opens its years here (?polozka=); with JS rozbal.js fetches item_part
        open_item=_item(par, int(polozka), ys) if polozka.isdigit() else None))


@pages.get("/oblasti/{par}/polozka/{item}", response_class=HTMLResponse)
def item_part(request: Request, token: str, par: str, item: str):
    """A položka of the paragraf year by year as a part of the page, for rozbal.js."""
    base = _check(token)
    if not (par.isdigit() and item.isdigit()):
        raise HTTPException(404)
    ys = [y["year"] for y in q.years()]
    d = _item(par, int(item), ys)
    if not d:
        raise HTTPException(404)
    return _render(request, "_polozka.html", _ctx(request, base, "oblasti", year=ys[-1], d=d))


@pages.get("/faktury", response_class=HTMLResponse)
def invoice_list(request: Request, token: str, rok: str = "", oblast: str = "", kapitola: str = "",
                 razeni: str = "", hledat: str = "", strana: str = "1"):
    base = _check(token)
    ys = [y["year"] for y in q.years()]
    year = _year(rok, ys)
    page = max(1, int(strana)) if strana.isdigit() else 1
    if _clen(request):
        # kapitoly: the invoices whose paragraf and položka the kapitola has (a pair in two
        # kapitoly shows under both)
        ch = _chapters(year)
        heading = _kap_heading(ch["names"]) if ch else None
        choices = [(k, heading(k)[0]) for k in ch["names"] if ch["pairs"].get(k)] if ch else []
        oblast = kapitola if kapitola in dict(choices) else ""
        pairs = sorted(ch["pairs"][oblast], key=lambda x: (x[0], x[1] or 0)) if oblast else None
    else:
        oblast = oblast if oblast.isdigit() and len(oblast) == 2 else ""
        present = sorted({str(p)[:2] for p in q.by_paragraph(year) if p.isdigit()})
        choices, pairs = [(k, names.oddil(k)[0]) for k in present], None
    rows, n, s = q.invoices(year, hledat, "" if pairs is not None else oblast, sort=razeni, limit=PER_PAGE,
                            offset=(page - 1) * PER_PAGE, pairs=pairs)
    _, all_n, all_s = q.invoices(year, limit=0)
    spent = q.totals().get(year, {}).get("vydaje", {}).get("actual") or 0
    return _render(request, "faktury.html", _ctx(
        request, base, "faktury", year=year, rows=rows, n=n, s=s, all_n=all_n, all_s=all_s,
        share=q.pct(all_s, spent), top=q.invoice_top(year), oblasti=choices,
        oblast=oblast, razeni="oblast" if razeni == "oblast" else "castka", hledat=hledat.strip(), page=page,
        pages=max(1, -(-n // PER_PAGE)), describe=q.describe, kinds=names.ITEM_KIND, label=names.PARAGRAF))


@pages.get("/jak-vznika", response_class=HTMLResponse)
def process(request: Request, token: str):
    base = _check(token)
    ys = [y["year"] for y in q.years()]
    tot = q.totals()
    year = 2026 if 2026 in tot else ys[-1]
    v = tot.get(year, {}).get("vydaje", {})
    return _render(request, "jak.html", _ctx(request, base, "jak", year=year, v=v, changes=CHANGES.get(year, [])))
