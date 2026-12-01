"""Rozpočet podle kapitol obvodu: the district's own breakdown next to the state one.

MO V budgets its expenditure in kapitoly (ORJ: 14 vnitřní správa, 15 životní prostředí,
27 doprava, 33, 34, 98 rezervy, konsolidační převody), and within each in závazné ukazatele,
the lines the zastupitelstvo approves and only a rozpočtové opatření may change. The city's
rozklikávací rozpočet (GORDIC) cannot show either (ekonomický odbor ÚMO V, 18. 11. 2026), so
they come from the monthly "Čerpání rozpočtu" the odbor prepares for the council: an .xls with
one sheet per kapitola group, each row a ukazatel or a line of its rozpis with §, Pol, ZJ, Uz,
ORJ, Org, aktuální rozpočet (tis. Kč) and čerpání (Kč).

The sheet has no column that says which row is a ukazatel; the layout does:
  bold, starting with a number   kapitola ("15 životní prostředí"), or "konsolidační převody"
  plain, not indented             závazný ukazatel
  italic or indented              rozpis of the ukazatel above (subtotals and lines)
A line is a row with a paragraf. `parse` keeps only what the site shows (no internal notes
from the first columns) and writes data/rozpocet/kapitoly/<rok>.json, which the pages read.
"""

import json
import re
from pathlib import Path

DIR = Path(__file__).resolve().parents[3] / "data" / "rozpocet" / "kapitoly"
SKIP = re.compile(r"^(str\.?\s*\d+|výdaje|výdaje celkem.*)$", re.I)
KAPITOLA = re.compile(r"^(\d{1,3})\s+(.+)$")


def _clean(s) -> str:
    s = re.sub(r"\s+", " ", str(s)).strip()
    return re.sub(r"^[-–]\s*", "", s).strip()


def _num(v) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def _par(v) -> str | None:
    m = re.search(r"\b(\d{4})\b", str(v).replace(".0", ""))
    return m.group(1) if m else None


def _int(v) -> int | None:
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return None


class _Sheet:
    """One sheet of an .xls (xlrd) or .xlsx (openpyxl) with what parse() reads: values and the
    formatting of a cell (bold, italic, indent). Rows and columns from 0."""

    def __init__(self, name, nrows, value, fmt):
        self.name, self.nrows, self._value, self._fmt = name, nrows, value, fmt

    def cell_value(self, r, c):
        v = self._value(r, c)
        return "" if v is None else v

    def values(self, r, n=40):
        return [self.cell_value(r, c) for c in range(n)]

    def fmt(self, r, c) -> tuple[bool, bool, int]:
        return self._fmt(r, c)


def norm(name: str) -> str:
    """A ukazatel's name for matching across years and sources: the xls and the PDF rozbory write
    the same ukazatel with other dashes, spaces and capitals ("SDÚ -platy" / "SDÚ – platy")."""
    s = re.sub(r"[‐-―−-]", " ", (name or "").lower())
    s = re.sub(r"[.,:;()\"„“]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    s = re.sub(r" v běžných výdajích v kapitole \d+$", "", s)   # the rozbory 2021 and 2023 add it
    return re.sub(r" \d{1,2} \d{1,2} \d{4}$", "", s)               # "Dětský den 25. 5. 2024"


def _aliases() -> dict:
    """aliasy.json, {orj: {older name: name in the latest rozpis}}: ukazatele renamed between
    years that no rule catches ("příspěvky a dary" / "příspěvky")."""
    f = DIR / "aliasy.json"
    if not f.exists():
        return {}
    raw = json.loads(f.read_text(encoding="utf-8"))
    return {orj: {norm(a): norm(b) for a, b in m.items()} for orj, m in raw.items() if isinstance(m, dict)}


def key(orj: str, name: str) -> str:
    """The ukazatel's identity across years: its normalised name, through aliasy.json."""
    x = norm(name)
    return _aliases().get(str(orj), {}).get(x, x)


def same(a: str, b: str) -> bool:
    """Whether two names are the same ukazatel: equal once normalised, or differing in a word
    or two ("náhrady v nemoci" / "náhrady mezd v době nemoci")."""
    import difflib
    x, y = norm(a), norm(b)
    if x == y:
        return True
    if re.findall(r"\d+", x) != re.findall(r"\d+", y):   # "participativní rozpočet 2024" is not 2025
        return False
    return difflib.SequenceMatcher(None, x, y).ratio() >= 0.85


def _sheets(path: Path) -> list[_Sheet]:
    if Path(path).suffix.lower() == ".xlsx":
        import openpyxl
        book = openpyxl.load_workbook(str(path), data_only=True)
        out = []
        for ws in book.worksheets:
            rows = list(ws.iter_rows())
            def value(r, c, rows=rows):
                return rows[r][c].value if r < len(rows) and c < len(rows[r]) else None
            def fmt(r, c, rows=rows):
                cell = rows[r][c]
                return bool(cell.font.b), bool(cell.font.i), int(cell.alignment.indent or 0)
            out.append(_Sheet(ws.title, len(rows), value, fmt))
        return out
    import xlrd
    book = xlrd.open_workbook(str(path), formatting_info=True)
    out = []
    for sh in book.sheets():
        def value(r, c, sh=sh):
            return sh.cell_value(r, c) if r < sh.nrows and c < sh.ncols else None
        def fmt(r, c, sh=sh):
            xf = book.xf_list[sh.cell_xf_index(r, c)]
            font = book.font_list[xf.font_index]
            return font.weight >= 700, bool(font.italic), int(xf.alignment.indent_level)
        out.append(_Sheet(sh.name, sh.nrows, value, fmt))
    return out


def _columns(sheet) -> dict | None:
    head = [re.sub(r"\s+", " ", str(v)).strip() for v in sheet.values(0)]
    col = {h: i for i, h in enumerate(head) if h in ("Výdaje", "§", "Pol", "Org")}
    budget = [i for i, h in enumerate(head) if h.startswith(("Aktuální rozpočet", "Upravený rozpočet"))]
    spent = [i for i, h in enumerate(head) if h.startswith("Čerpání rozpočtu")]
    if len(col) < 4 or not budget or not spent:
        return None
    # "Aktuální rozpočet 2025", or in older files "Aktuální rozpočet na r. 2020 v tis. Kč"
    m = re.search(r"(\d{4})\s*$", head[budget[-1]]) or re.search(r"na\s*r\.\s*(\d{4})", head[budget[-1]])
    period = re.sub(r"\s+", " ", head[spent[-1]]).split("období")[-1].strip()
    period = re.sub(r"\s*[-–]\s*", "-", period)          # "leden - prosinec" -> "leden-prosinec"
    if m and not re.search(r"\d{4}", period):            # older files: no year in the period
        period = f"{period} {m.group(1)}"
    return {**col, "r": budget[-1], "a": spent[-1], "year": int(m.group(1)) if m else None, "period": period}


def _leaves(lines: list[dict], total: float | None = None) -> list[dict]:
    """Lines of a ukazatel without the subtotals: older files give § also to the ukazatel's own row
    and to subtotals ("PHM" 80 over "PHM auto" 30 and "PHM technika" 50). A line is a subtotal when
    the lines right after it (with no row between that has no §), all deeper in the layout (indent,
    italic, a leading dash), add up to it exactly, in rozpočet and čerpání both; repeated, so that
    subtotals of subtotals go too. Where the layout doesn't show the depth and the lines still add up
    to more than the ukazatel (total), the depth is not required, one subtotal at a time."""
    lines = list(lines)
    rows = {x["_r"] for x in lines}

    def subtotal(deeper: bool):
        for i, x in enumerate(lines):
            if not x["r"]:
                continue
            r = a = 0.0
            j = i + 1
            while (j < len(lines) and r < x["r"] - 0.0005 and (lines[j]["_d"] > x["_d"] or not deeper)
                   and set(range(lines[j - 1]["_r"] + 1, lines[j]["_r"])) <= rows):
                r += lines[j]["r"]
                a += lines[j]["a"]
                j += 1
            if j > i + (1 if deeper else 2) and abs(r - x["r"]) < 0.0005 and abs(a - x["a"]) < 0.005:
                return i
        return None

    while (i := subtotal(True)) is not None:
        del lines[i]
    while total is not None and sum(x["r"] for x in lines) > total + 0.5 and (i := subtotal(False)) is not None:
        del lines[i]
    return [{k: v for k, v in x.items() if k not in ("_d", "_r")} for x in lines]


def parse(path: str | Path) -> dict:
    """The expenditure sheets of one "Čerpání rozpočtu" file (.xls or .xlsx) as kapitoly →
    ukazatele → lines. Amounts in tis. Kč (čerpání converted from Kč)."""
    sheets = _sheets(Path(path))
    kapitoly, year, period = [], None, ""
    for sheet in sheets:
        if not sheet.name.lower().startswith("výdaje"):
            continue
        c = _columns(sheet)
        if not c:
            continue
        year, period = year or c["year"], period or c["period"]
        kap = uk = None
        for r in range(1, sheet.nrows):
            raw = str(sheet.cell_value(r, c["Výdaje"])).strip()
            name = _clean(raw)
            if not name or SKIP.match(name):
                continue
            bold, italic, indent = sheet.fmt(r, c["Výdaje"])
            dash = raw[:1] in "-–"       # older files mark a deeper row only by a leading dash
            par = _par(sheet.cell_value(r, c["§"]))
            amt = {"r": round(_num(sheet.cell_value(r, c["r"])), 3),
                   "a": round(_num(sheet.cell_value(r, c["a"])) / 1000, 3)}
            if bold:
                m = KAPITOLA.match(name)
                if m:
                    kap = {"orj": m.group(1), "name": m.group(2)[:1].upper() + m.group(2)[1:], **amt, "ukazatele": []}
                elif name.lower().startswith("konsolidační převody"):
                    kap = {"orj": "kp", "name": "Konsolidační převody", **amt, "ukazatele": []}
                else:
                    continue
                kapitoly.append(kap)
                uk = None
                continue
            if kap is None:
                continue
            line = ({"name": name, "par": par, "pol": _int(sheet.cell_value(r, c["Pol"])),
                     "org": _int(sheet.cell_value(r, c["Org"])), **amt,
                     "_r": r, "_d": -1 if not italic and not indent and not dash else indent * 4 + italic * 2 + dash} if par else None)
            if not italic and not indent:
                uk = {"name": name, **amt, "lines": [line] if line else []}
                kap["ukazatele"].append(uk)
            elif uk is not None and line:
                uk["lines"].append(line)
    for k in kapitoly:
        for u in k["ukazatele"]:
            u["lines"] = _leaves(u["lines"], u["r"])
        k["ukazatele"] = _nest(k["ukazatele"], k["r"])
    kapitoly = [k for k in kapitoly if k["r"] or k["a"] or k["ukazatele"]]
    fond = next((_fund(sh) for sh in sheets if sh.name.lower().startswith("sociální fond")), None)
    return {"year": year, "period": period, "kapitoly": kapitoly, **({"fond": fond} if fond else {})}


def _fund(sheet) -> dict | None:
    """The sociální fond (ORJ 16) expenditure: a separate fund the rozpis keeps apart (the
    kapitoly only hold the transfer into it, § 6330), while the city's data has its spending
    on § 6171/6112 and not the transfer. Kept so that estimate() can place those lines."""
    head = None
    for r in range(sheet.nrows):
        row = [re.sub(r"\s+", " ", str(v)).strip() for v in sheet.values(r)]
        if "Výdaje" in row and "Pol" in row:
            head = r
            col = {h: i for i, h in enumerate(row) if h in ("Výdaje", "§", "Pol", "Org")}
            budget = [i for i, h in enumerate(row) if h.startswith("Aktuální")][-1]
            spent = [i for i, h in enumerate(row) if h.startswith("Čerpání")][-1]
            break
    if head is None or len(col) < 4:
        return None
    fund = {"orj": "16", "name": "Sociální fond", "r": 0.0, "a": 0.0, "ukazatele": []}
    for r in range(head + 1, sheet.nrows):
        raw = str(sheet.cell_value(r, col["Výdaje"]))
        name = _clean(raw)
        if name.upper().startswith("VÝDAJE CELKEM"):
            fund["r"], fund["a"] = round(_num(sheet.cell_value(r, budget)), 3), round(_num(sheet.cell_value(r, spent)) / 1000, 3)
            break
        par = _par(sheet.cell_value(r, col["§"]))
        if not name or not par:
            continue
        fund["ukazatele"].append({"name": name, "r": round(_num(sheet.cell_value(r, budget)), 3),
                                  "a": round(_num(sheet.cell_value(r, spent)) / 1000, 3),
                                  "lines": [{"name": name, "par": par, "pol": _int(str(sheet.cell_value(r, col["Pol"])).split(",")[0]),
                                             "org": _int(sheet.cell_value(r, col["Org"])),
                                             "r": round(_num(sheet.cell_value(r, budget)), 3),
                                             "a": round(_num(sheet.cell_value(r, spent)) / 1000, 3)}]})
    return fund


def _nest(ukazatele: list[dict], total: float | None = None) -> list[dict]:
    """Some ukazatele are split into parts that look like ukazatele too (plain, not indented),
    e.g. "osvětlení a výzdoba" 740 = "běžné výdaje" 495 + "kapitálové výdaje" 245. A row without
    lines whose amount the rows right after it add up to exactly is their total: fold them in.
    In older files the total row has a § too; then the parts must be two or more, add up in
    čerpání as well and share its paragraf, so that a ukazatel that just happens to equal the next
    ones stays (dotace 15 = 10 + 5). If the ukazatele still add up to more than the kapitola
    (total), parts over several paragrafy fold too ("pojištění" = sociální + zdravotní + ostatní)."""
    def fold(items, same_par):
        out, i = [], 0
        while i < len(items):
            u = items[i]
            j, s = i + 1, 0.0
            own = len(u["lines"]) == 1 and u["lines"][0]["name"] == u["name"]
            if (not u["lines"] or own) and u["r"]:
                while j < len(items) and s < u["r"] - 0.001:
                    s += items[j]["r"]
                    j += 1
            parts = items[i + 1:j]
            if own:
                par = u["lines"][0]["par"]
                own = (len(parts) > 1 and all(p["lines"] for p in parts)
                       and (not same_par or all(x["par"] == par for p in parts for x in p["lines"]))
                       and abs(sum(p["a"] for p in parts) - u["a"]) < 0.005)
            if j > i + 1 and abs(s - u["r"]) < 0.001 and (own or not u["lines"]):
                u = {**u, "lines": [] if own else list(u["lines"])}
                for part in parts:
                    u["lines"] += [{**x, "name": f"{part['name']}: {x['name']}" if x["name"] != part["name"] else x["name"]}
                                   for x in part["lines"]]
                out.append(u)
                i = j
            else:
                out.append(u)
                i += 1
        return out

    out = fold(ukazatele, True)
    if total is not None and sum(u["r"] for u in out) > total + 0.5:
        out = fold(out, False)
    return out


def check(data: dict, tolerance: float = 0.5) -> list[str]:
    """Where the parts don't add up to the whole (tis. Kč): a sign the layout was misread."""
    out = []
    for k in data["kapitoly"]:
        s = sum(u["r"] for u in k["ukazatele"])
        if abs(s - k["r"]) > tolerance:
            out.append(f"kapitola {k['orj']}: ukazatele {s:.1f} ≠ {k['r']:.1f}")
        for u in k["ukazatele"]:
            s = sum(x["r"] for x in u["lines"])
            if u["lines"] and abs(s - u["r"]) > tolerance:
                out.append(f"kapitola {k['orj']} / {u['name']}: řádky {s:.1f} ≠ {u['r']:.1f}")
    return out


def save(data: dict, directory: Path | None = None) -> Path:
    directory = directory or DIR
    directory.mkdir(parents=True, exist_ok=True)
    p = directory / f"{data['year']}.json"
    p.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n")
    return p


def years(directory: Path | None = None) -> list[int]:
    directory = directory or DIR
    return sorted(int(p.stem) for p in directory.glob("*.json") if p.stem.isdigit())


def load(year: int, directory: Path | None = None) -> dict | None:
    directory = directory or DIR
    p = directory / f"{year}.json"
    return json.loads(p.read_text()) if p.exists() else None


def estimate(lines: list[dict], basis: dict) -> list[dict]:
    """Kapitoly of a year we have no rozpis for, from the city's data by paragraf × položka.

    Each pair goes to the kapitoly the basis year's rozpis puts it in, split by their budgets
    there; a pair the rozpis doesn't know goes by its paragraf alone, the waste-fee transfer
    and § 6330 to konsolidační převody, the rest to "Nezařazeno". The city's data holds the
    sociální fond's spending (not the transfer into it), so the fund is its own kapitola here. In 2025 only 7 of 200 pairs
    sat in more than one kapitola (about 2 % of the budget), so the split is a close guess for
    nearby years, not the zastupitelstvo's figures. lines: [{par, pol, r, a}] in tis. Kč.
    Each kapitola also gets "parts" (its share of each paragraf, by položka) and "ukazatele" with
    the basis year's names, split the same way: a guess, as ukazatele change from year to year."""
    groups = basis["kapitoly"] + ([basis["fond"]] if basis.get("fond") else [])
    names = {k["orj"]: k["name"] for k in groups}
    by_pair: dict = {}
    by_par: dict = {}
    for k in groups:
        for u in k["ukazatele"]:
            for x in u["lines"]:
                w = abs(x["r"]) or abs(x["a"]) or 0.001
                for d, key in ((by_pair, (x["par"], x["pol"])), (by_par, x["par"])):
                    d.setdefault(key, {}).setdefault((k["orj"], u["name"]), 0.0)
                    d[key][(k["orj"], u["name"])] += w
    out: dict = {}
    for x in lines:
        par = str(x["par"])
        if par == "odvod":     # the waste-fee transfer: in the rozpis § 6330, položka 5347
            split = by_pair.get(("6330", 5347)) or {("kp" if "kp" in names else "?", "odvod městu z poplatku za odpad"): 1.0}
        else:
            split = (by_pair.get((par, x["pol"])) or by_par.get(par)
                     or {("kp", "převody vlastním fondům") if par == "6330" and "kp" in names else ("?", ""): 1.0})
        total = sum(split.values())
        for (orj, uname), w in split.items():
            k = out.setdefault(orj, {"orj": orj, "name": names.get(orj, "Nezařazeno"), "r": 0.0, "a": 0.0, "ukazatele": []})
            r, a = x["r"] * w / total, x["a"] * w / total
            k["r"] += r
            k["a"] += a
            part = k.setdefault("parts", {}).setdefault(par, {"r": 0.0, "a": 0.0, "items": {}})
            part["r"] += r
            part["a"] += a
            item = part["items"].setdefault(x["pol"], {"r": 0.0, "a": 0.0})
            item["r"] += r
            item["a"] += a
            # the ukazatel of the basis year (for "?" the paragraf): lines as in a rozpis
            u = k.setdefault("_u", {}).setdefault(uname or par, {})
            line = u.setdefault((par, x["pol"]), {"name": "", "par": par, "pol": x["pol"], "r": 0.0, "a": 0.0})
            line["r"] += r
            line["a"] += a
    for k in out.values():
        k["ukazatele"] = [{"name": n, "r": sum(x["r"] for x in ls.values()), "a": sum(x["a"] for x in ls.values()),
                           "lines": list(ls.values())} for n, ls in k.pop("_u", {}).items()]
    order = [k["orj"] for k in groups] + ["?"]
    return [out[o] for o in order if o in out and (abs(out[o]["r"]) >= 0.5 or abs(out[o]["a"]) >= 0.5)]
