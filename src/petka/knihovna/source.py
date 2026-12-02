"""The library's own spreadsheet (Knihovna MO Pardubice V, sheet „Přehled“): one block per year,
a header row whose first cell is the year, then leden…prosinec and „celkem“. The columns are not
the same every year (2026 split the loans into with and without renewals and added new readers),
so a column is recognised by its header, not by its position. „x“ means the library did not keep
that number; an empty month is one that has not ended yet (both None). The „celkem“ row is left
out, totals are summed from the months.

`parse` returns one row per month that has at least one number, oldest first, with FIELDS as keys.
"""

import csv
import io
import re
from pathlib import Path

MONTHS = ["leden", "únor", "březen", "duben", "květen", "červen", "červenec", "srpen", "září", "říjen",
          "listopad", "prosinec"]

# (field, header patterns): the first field whose pattern is in the header wins, so the specific
# ones go first („kulturní akce - návštěvníci“ before „kulturní akce“)
COLUMNS = [
    ("vypujcni_dny", ["výpůjční dny"]),
    ("kulturni_akce_ucastnici", ["kulturní akce - návštěvníci", "kulturní akce (počet lidí"]),
    ("vzdelavaci_akce_ucastnici", ["vzdělávací akce - návštěvníci", "vzdělávací akce (počet lidí"]),
    ("kulturni_akce", ["kulturní akce"]),
    ("vzdelavaci_akce", ["vzdělávací akce"]),
    ("katalog_od_zacatku_roku", ["on-line katalogu"]),
    (None, ["vstupy do katalogu mimo knihovnu", "vstupy do čtenář"]),     # never filled in
    ("navstevnici", ["návštěvníci"]),
    ("vypujcky_s_prolongacemi", ["výpůjčky vč. prolongací"]),
    ("vypujcky_naucna_dospeli", ["naučná dospělí"]),
    ("vypujcky_beletrie_dospeli", ["beletrie dospělí", "dospělí beletrie"]),
    ("vypujcky_naucna_deti", ["naučná děti"]),
    ("vypujcky_beletrie_deti", ["beletrie děti"]),
    ("vypujcky_periodika", ["periodika"]),
    ("vypujcky_jine", ["výpůjčky jiné"]),
    ("vypujcky", ["výpůjčky bez prolongace", "výpůjčky (sl.10)"]),
    ("ctenari_do_15", ["do 15 let"]),
    ("ctenari_novi", ["noví registrovaní"]),
    ("ctenari", ["všichni registrovaní", "registovaní čtenáři", "registrovaní čtenáři"]),
]

FIELDS = ["vypujcni_dny", "navstevnici", "vypujcky", "vypujcky_s_prolongacemi",
          "vypujcky_beletrie_dospeli", "vypujcky_naucna_dospeli", "vypujcky_beletrie_deti", "vypujcky_naucna_deti",
          "vypujcky_periodika", "vypujcky_jine", "ctenari", "ctenari_novi", "ctenari_do_15",
          "kulturni_akce", "kulturni_akce_ucastnici", "vzdelavaci_akce", "vzdelavaci_akce_ucastnici",
          "katalog_od_zacatku_roku"]


def field(header: str) -> str | None:
    """The field of a column header; ValueError for a header we don't know (a new column the
    library added: map it here before importing)."""
    h = re.sub(r"\s+", " ", header.strip().lower())
    for name, pats in COLUMNS:
        if any(p in h for p in pats):
            return name
    raise ValueError(f"knihovna: neznámý sloupec {header!r}")


def _num(v) -> int | None:
    if isinstance(v, (int, float)):
        return int(v)
    v = str(v).strip().replace("\xa0", "").replace(" ", "")
    if not v or v.lower() == "x":
        return None
    return int(float(v.replace(",", ".")))


def _year(v) -> int | None:
    try:
        y = int(float(v))
    except (TypeError, ValueError):
        return None
    return y if 2000 <= y <= 2100 and float(v) == y else None


def parse(cells: list) -> list[dict]:
    """The sheet as rows of cell values → one dict per month with a number, oldest first."""
    out, cols, year = [], None, None
    for row in cells:
        if not row:
            continue
        y = _year(row[0])
        if y is not None:
            year = y
            cols = [(i, field(str(h))) for i, h in enumerate(row[1:], 1) if str(h).strip()]
            continue
        if year is None or cols is None:
            continue
        name = str(row[0]).strip().lower()
        if name not in MONTHS:
            continue
        r = {"rok": year, "mesic": MONTHS.index(name) + 1} | {f: None for f in FIELDS}
        for i, f in cols:
            if f and i < len(row):
                r[f] = _num(row[i])
        if any(r[f] is not None for f in FIELDS):
            out.append(r)
    return sorted(out, key=lambda r: (r["rok"], r["mesic"]))


def read_xls(path: Path) -> list[dict]:
    import xlrd
    sh = xlrd.open_workbook(str(path)).sheet_by_name("Přehled")
    return parse([sh.row_values(i) for i in range(sh.nrows)])


def to_csv(rows: list[dict]) -> str:
    buf = io.StringIO()
    w = csv.DictWriter(buf, ["rok", "mesic"] + FIELDS, lineterminator="\n")
    w.writeheader()
    for r in rows:
        w.writerow({k: "" if v is None else v for k, v in r.items()})
    return buf.getvalue()


def from_csv(text: str) -> list[dict]:
    return [{k: (int(v) if v != "" else None) for k, v in r.items()} for r in csv.DictReader(io.StringIO(text))]
