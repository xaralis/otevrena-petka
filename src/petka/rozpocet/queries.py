"""Reading the budget tables (pages). Amounts in the tables are thousands of Kč; pages show
millions. Grouping into oblasti (oddíly) is a pure function so it can be tested without a
database."""

import re

from .. import db, obvody
from ..uredni_deska.queries import tsquery
from . import names, source

UNIT = obvody.DEFAULT.id     # web pages still use the default obvod
SMALL = 0.01          # oblasti under 1 % of the year's plan go to "Ostatní"


# --- pure ----------------------------------------------------------------------------------

def mil(v: float) -> str:
    """115757.55 (tis. Kč) -> '115,8'"""
    return f"{v / 1000:,.1f}".replace(",", " ").replace(".", ",").replace(" ", " ")


def tis(v: float) -> str:
    """12927.8 -> '12 928'"""
    return f"{v:,.0f}".replace(",", " ")


def pct(a: float, r: float) -> int:
    """Čerpání in %, not capped: odvod městu can run over its budget (bars cap at 100 in the templates)."""
    return round(a / r * 100) if r and r > 0 else 0


def share(part: float, total: float) -> int:
    """Part of the whole budget in whole percent; under one shows as 0."""
    return round(part / total * 100) if total else 0


def signed(d: float) -> str:
    return "0,0" if abs(d) < 50 else ("+" if d > 0 else "−") + mil(abs(d))


def _change(now: float, before: float, top: float) -> dict:
    """A dumbbell on one axis 0..top: hollow dot = previous year, filled dot = this year."""
    d = now - before
    pos = lambda v: round(v / top * 100, 1) if top else 0
    tone = "same" if abs(d) < 50 else "up" if d > 0 else "down"
    return {"d": d, "d_label": signed(d), "tone": tone, "prev_pos": pos(before), "cur_pos": pos(now),
            "line_left": pos(min(now, before)), "line_w": pos(abs(d)), "before": before}


def columns(rows: list[dict], years: list[int], height: int, fmt=mil) -> tuple[list[dict], list[dict]]:
    """Plan and spent of each year in `years` as column heights in px (a year without lines is 0),
    and the axis ticks on a round step, 2–4 of them. rows: [{year, r, a}] in tis. Kč; fmt labels
    the ticks and the spent (mil for oblasti, tis for položky)."""
    by = {x["year"]: x for x in rows}
    series = [{"year": y, "r": by.get(y, {}).get("r", 0.0), "a": by.get(y, {}).get("a", 0.0)} for y in years]
    top = max([max(s["r"], s["a"]) for s in series] + [1])
    step = next(m * 10 ** e for e in range(9) for m in (1, 2, 5) if top / (m * 10 ** e) <= 4)
    top = -(-top // step) * step
    for s in series:
        s.update(r_h=round(s["r"] / top * height), a_h=round(s["a"] / top * height), label=fmt(s["a"]))
    ticks = [{"pos": round(v / top * height), "label": fmt(v) if v else "0"} for v in range(0, int(top) + 1, step)]
    return series, ticks


def _oddil(k: str) -> tuple[str, str]:
    return names.oddil(k)[0], (f"oddíl {k} {names.oddil(k)[1]}" if k != "odvod" else names.oddil(k)[1])


def group(cur: dict, prev: dict, view: str = "plan", key=names.key, heading=_oddil,
          merge: bool = True) -> tuple[list[dict], dict]:
    """Groups of one year. cur/prev: {code: (rozpočet, skutečnost, úřední název)} in tis. Kč, a code
    being a paragraf, or "<kapitola>|<paragraf>" for the kapitoly view. key(code) names the group
    (an oddíl, or a kapitola), heading(key) gives its (name, official). view "plan" sorts by plan,
    "zmena" by the change against prev and also lists codes that had a plan last year only.
    merge puts groups under 1 % into "Ostatní". Returns (groups, axis), axis for the dumbbells."""
    total = sum(x[0] for x in cur.values())
    codes = [p for p in {**prev, **cur} if (cur.get(p, (0, 0))[0] or cur.get(p, (0, 0))[1]
                                            or (view == "zmena" and prev.get(p, (0,))[0]))]
    if view == "zmena":   # the change view skips purposes under 50 tis. Kč in both years
        codes = [p for p in codes if max(cur.get(p, (0,))[0], prev.get(p, (0,))[0]) >= 50]
    by: dict[str, list[str]] = {}
    for p in codes:
        by.setdefault(key(p), []).append(p)
    plan = lambda d, ps: sum(d.get(p, (0,))[0] for p in ps)
    big = [(k, ps) for k, ps in by.items() if not merge or (total and plan(cur, ps) >= total * SMALL)]
    small = [(k, ps) for k, ps in by.items() if (k, ps) not in big]
    top = max([plan(cur, ps) for _, ps in big] + [plan(prev, ps) for _, ps in big] + [1])
    step = 10000 if top > 30000 else 5000 if top > 12000 else 2000
    top = -(-top // step) * step
    axis = {"top": top, "ticks": [{"pos": round(v / top * 100, 1), "label": mil(v) if v else "0"}
                                  for v in range(0, int(top) + 1, step)]}

    def row(p, with_oddil):
        x = cur.get(p) or prev.get(p) and (0, 0, *prev[p][2:]) or (0, 0, "")
        if len(x) > 4:    # a row with its own name and page (a kapitola's ukazatel or paragraf)
            return {"code": p, "link": x[4], "label": x[3], "official": x[2], "plan": x[0], "actual": x[1],
                    "plan_label": mil(x[0]), "actual_label": mil(x[1]), "pct": pct(x[1], x[0]),
                    **_change(x[0], prev.get(p, (0,))[0], top)}
        official = x[2] if len(x) > 2 and x[2] else prev.get(p, (0, 0, ""))[2]
        par = p.split("|")[-1]
        code = "" if par in ("odvod", "") else par
        off = f"{code} {official}".strip() if official else code
        if with_oddil:
            off += f", oddíl {names.key(par)}"
        return {"code": p, "par": par, "link": f"/oblasti/{par}?" if len(par) == 4 and par.isdigit() else "",
                "label": names.PARAGRAF.get(par, official or par or "bez paragrafu"),
                "official": off, "plan": x[0], "actual": x[1], "plan_label": mil(x[0]), "actual_label": mil(x[1]),
                "pct": pct(x[1], x[0]), **_change(x[0], prev.get(p, (0,))[0], top)}

    def mk(k, name, official, ps, with_oddil=False):
        rows = [row(p, with_oddil) for p in ps]
        rows.sort(key=lambda r: -r["plan"] if view == "plan" else -r["d"])
        r, a = plan(cur, ps), sum(cur.get(p, (0, 0))[1] for p in ps)
        return {"key": k, "name": name, "official": official, "plan": r, "actual": a, "plan_label": mil(r),
                "actual_label": mil(a), "pct": pct(a, r), "share": share(r, total), "rows": rows,
                **_change(r, plan(prev, ps), top)}

    groups = [mk(k, *heading(k), ps) for k, ps in big]
    groups.sort(key=lambda g: -g["plan"] if view == "plan" else -g["d"])
    if small:
        groups.append(mk("ostatni", "Ostatní", "oddíly pod 1 % rozpočtu: " + ", ".join(sorted(k for k, _ in small)),
                         [p for _, ps in small for p in ps], with_oddil=True))
    return groups, axis


def pc1(v: float) -> str:
    """0.1234 -> '12,3'"""
    return f"{v * 100:.1f}".replace(".", ",")


def trends(groups: list[dict], by_year: dict[int, dict], year: int, key=names.key, share: bool = False,
           transfers: tuple = ("odvod",)) -> list[dict]:
    """Each group of `groups` (the selected year's) over all years: plan and spent per year,
    on the group's own scale (small multiples). Ostatní sums whatever is not a named group.
    With `share`, the bars are the group's share of the year's skutečné výdaje, so a group growing
    faster than the rest shows. `transfers` (odvod městu,
    převody, sociální fond) are left out of the base and of the groups then: money moved, not spent."""
    named = {g["key"] for g in groups if g["key"] != "ostatni"}
    skip = set(transfers) if share else set()
    totals = {y: (sum(x[0] for p, x in d.items() if key(p) not in skip),
                  sum(x[1] for p, x in d.items() if key(p) not in skip)) for y, d in by_year.items()}
    out = []
    for g in groups:
        if g["key"] in skip:
            continue
        pick = (lambda p: key(p) not in named and key(p) not in skip) if g["key"] == "ostatni" else (lambda p, k=g["key"]: key(p) == k)
        pts = []
        for y in sorted(by_year):
            d = by_year[y]
            r, a = sum(x[0] for p, x in d.items() if pick(p)), sum(x[1] for p, x in d.items() if pick(p))
            tr, ta = totals[y]
            pts.append({"year": y, "r": r, "a": a, "rs": r / tr if tr else 0.0, "as": a / ta if ta else 0.0})
        if share:
            # only spent: the plan's base holds rezervy and unpaid investice, so its share would mean
            # something else. The running year (paid till summer, investice come late) stays off the scale.
            closed = [p for p in pts if p["year"] < max(by_year)] or pts
            top = max([p["as"] for p in closed] + [0.0])
            if top < 0.01:   # rezervy and the like: never 1 % of spending, own scale would blow them up
                continue
        else:
            top = max([max(p["r"], p["a"]) for p in pts] + [1])
        for p in pts:
            p.update(r_h=0 if share else round(p["r"] / top * 100),
                     a_h=min(100, round((p["as"] if share else p["a"]) / top * 100)), now=p["year"] == year,
                     title=(f"{p['year']}: {pc1(p['as'])} % skutečných výdajů" if share
                            else f"{p['year']}: rozpočet {mil(p['r'])}, skutečnost {mil(p['a'])} mil. Kč"))
        first = next((p for p in pts if p["a"]), pts[0])
        out.append({"key": g["key"], "name": g["name"], "official": g["official"], "points": pts,
                    "top": pc1(top) if share else mil(top), "first": first,
                    "last_closed": next((p for p in reversed(pts) if p["year"] < max(by_year)), pts[-1])})
    return out


# --- database ------------------------------------------------------------------------------

def _code(paragraph, name: str) -> str:
    if paragraph is not None:
        return str(paragraph)
    return "odvod" if name.lower().startswith("úroky z vklad") else "6310"


def years(unit: str = UNIT) -> list[dict]:
    with db.pool().connection() as conn:
        return conn.execute("SELECT year, as_of FROM budget_years WHERE unit = %s ORDER BY year", (unit,)).fetchall()


def by_paragraph(year: int, unit: str = UNIT) -> dict:
    with db.pool().connection() as conn:
        rows = conn.execute(
            """SELECT paragraph, paragraph_name, sum(revised) AS r, sum(actual) AS a FROM budget_lines
               WHERE unit = %s AND year = %s GROUP BY 1, 2""", (unit, year)).fetchall()
    out: dict = {}
    for x in rows:
        c = _code(x["paragraph"], x["paragraph_name"])
        name = "bez paragrafu, v GINIS nepřesně jako Úroky z vklad. účtu" if c == "odvod" else (source.official("paragraf", c) or x["paragraph_name"])
        r, a, n = out.get(c, (0, 0, name))
        out[c] = (r + float(x["r"]), a + float(x["a"]), n)
    return out


def totals(unit: str = UNIT) -> dict:
    """{year: {kind: {approved, revised, actual}}}"""
    with db.pool().connection() as conn:
        rows = conn.execute("SELECT * FROM budget_totals WHERE unit = %s", (unit,)).fetchall()
    out: dict = {}
    for x in rows:
        out.setdefault(x["year"], {})[x["kind"]] = {k: float(x[k]) for k in ("approved", "revised", "actual")}
    return out


def year_lines(year: int, unit: str = UNIT) -> list[dict]:
    """Every paragraf × položka of the year (paragraf as by_paragraph codes it, "odvod" included),
    for estimating kapitoly where we have no rozpis (kapitoly.estimate)."""
    with db.pool().connection() as conn:
        rows = conn.execute(
            """SELECT paragraph, paragraph_name, item, sum(revised)::float AS r, sum(actual)::float AS a
               FROM budget_lines WHERE unit = %s AND year = %s GROUP BY 1, 2, 3""", (unit, year)).fetchall()
    return [{"par": _code(x["paragraph"], x["paragraph_name"]), "pol": x["item"], "r": x["r"], "a": x["a"]} for x in rows]


def paragraph_series(par: str, unit: str = UNIT) -> list[dict]:
    with db.pool().connection() as conn:
        return conn.execute(
            """SELECT year, sum(revised)::float AS r, sum(actual)::float AS a FROM budget_lines
               WHERE unit = %s AND paragraph = %s GROUP BY year ORDER BY year""", (unit, int(par))).fetchall()


def item_series(par: str, item: int, unit: str = UNIT) -> list[dict]:
    """One položka of a paragraf year by year (only the years it has lines in)."""
    with db.pool().connection() as conn:
        return conn.execute(
            """SELECT year, sum(revised)::float AS r, sum(actual)::float AS a FROM budget_lines
               WHERE unit = %s AND paragraph = %s AND item = %s GROUP BY year ORDER BY year""",
            (unit, int(par), item)).fetchall()


def paragraph_items(par: str, year: int, unit: str = UNIT) -> list[dict]:
    """Položky of a paragraf with a plain label (names.POLOZKA, else the full official name)."""
    rows = _items(par, year, unit)
    for r in rows:
        r["label"] = names.POLOZKA.get(str(r["item"])) or source.official("polozka", r["item"]) or r["item_name"]
    return rows


def _items(par: str, year: int, unit: str = UNIT) -> list[dict]:
    with db.pool().connection() as conn:
        return conn.execute(
            """SELECT item, item_name, sum(revised)::float AS r, sum(actual)::float AS a FROM budget_lines
               WHERE unit = %s AND year = %s AND paragraph = %s GROUP BY 1, 2 ORDER BY 3 DESC""",
            (unit, year, int(par))).fetchall()


def invoices(year: int, q: str = "", oddil: str = "", par: str = "", sort: str = "castka",
             limit: int = 20, offset: int = 0, unit: str = UNIT, pairs: list | None = None) -> tuple[list[dict], int, float]:
    """pairs: only these (paragraf, položka), for a kapitola (an empty list finds nothing)."""
    w, p = ["unit = %s", "year = %s"], [unit, year]
    if pairs is not None:
        w.append("paragraph * 10000 + item = ANY(%s)")
        p.append([int(a) * 10000 + int(b) for a, b in pairs if str(a).isdigit() and b is not None] or [-1])
    if oddil:
        w.append("paragraph / 100 = %s"); p.append(int(oddil))
    if par:
        w.append("paragraph = %s"); p.append(int(par))
    tq = tsquery(q) if q.strip() else None
    if q.strip() and not tq:
        return [], 0, 0.0
    if tq:
        w.append("to_tsvector('simple', f_unaccent(lower(description))) @@ to_tsquery('simple', %s)"); p.append(tq)
    order = "amount DESC" if sort != "oblast" else "paragraph, amount DESC"
    where = " AND ".join(w)
    with db.pool().connection() as conn:
        rows = conn.execute(f"SELECT * FROM budget_invoices WHERE {where} ORDER BY {order} LIMIT %s OFFSET %s",
                            (*p, limit, offset)).fetchall()
        n, s = conn.execute(f"SELECT count(*), coalesce(sum(amount), 0)::float FROM budget_invoices WHERE {where}",
                            p).fetchone().values()
    return rows, n, s


def invoice_top(year: int, unit: str = UNIT, n: int = 5) -> list[dict]:
    with db.pool().connection() as conn:
        return conn.execute(
            """SELECT paragraph, max(paragraph_name) AS name, sum(amount)::float AS s FROM budget_invoices
               WHERE unit = %s AND year = %s GROUP BY 1 ORDER BY 3 DESC LIMIT %s""", (unit, year, n)).fetchall()


def describe(text: str) -> str:
    """The office's invoice text for display: collapsed spaces, stray quotes gone, capital first."""
    t = re.sub(r"\s+", " ", (text or "").replace('"', "")).strip(" -–")
    return (t[:1].upper() + t[1:]) if t else "(bez popisu)"
