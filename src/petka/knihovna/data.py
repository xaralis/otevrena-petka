"""What the Knihovna section knows, from files in git (no database): the library's monthly
statistics (data/knihovna/statistiky.csv, made by `petka knihovna-import` from the library's xls)
and where they came from (zdroj.json).

The page's numbers are sums of months. A year's sum of a field is None when the library did not
keep that number in any of the year's months; `months` says how many months a sum covers.
"""

import json
from functools import lru_cache
from pathlib import Path

from . import source

ROOT = Path(__file__).resolve().parents[3] / "data" / "knihovna"
MONTH = source.MONTHS
MONTH_GEN = ["ledna", "února", "března", "dubna", "května", "června", "července", "srpna", "září", "října",
             "listopadu", "prosince"]
MONTH_ABBR = ["led", "úno", "bře", "dub", "kvě", "čvn", "čvc", "srp", "zář", "říj", "lis", "pro"]

# what each field means, for the data catalog, the API and datapackage-like descriptions
DESCRIPTIONS = {
    "rok": "Rok.",
    "mesic": "Měsíc, 1–12.",
    "vypujcni_dny": "Dny, kdy měla knihovna otevřeno pro veřejnost.",
    "navstevnici": "Návštěvníci knihovny (fyzické návštěvy).",
    "vypujcky": "Výpůjčky bez prodloužení (prolongací); do roku 2025 knihovna vedla jen toto číslo.",
    "vypujcky_s_prolongacemi": "Výpůjčky včetně prodloužení, od roku 2026.",
    "vypujcky_beletrie_dospeli": "Výpůjčky beletrie pro dospělé.",
    "vypujcky_naucna_dospeli": "Výpůjčky naučné literatury pro dospělé.",
    "vypujcky_beletrie_deti": "Výpůjčky beletrie pro děti.",
    "vypujcky_naucna_deti": "Výpůjčky naučné literatury pro děti.",
    "vypujcky_periodika": "Výpůjčky časopisů, od dubna 2025.",
    "vypujcky_jine": "Výpůjčky jiných dokumentů (deskové hry apod.), od roku 2026.",
    "ctenari": "Čtenáři, kteří se v měsíci zaregistrovali nebo registraci obnovili.",
    "ctenari_novi": "Z nich noví čtenáři, od roku 2026.",
    "ctenari_do_15": "Registrovaní čtenáři do 15 let.",
    "kulturni_akce": "Kulturní akce (počet).",
    "kulturni_akce_ucastnici": "Lidé na kulturních akcích.",
    "vzdelavaci_akce": "Vzdělávací akce (počet).",
    "vzdelavaci_akce_ucastnici": "Lidé na vzdělávacích akcích.",
    "katalog_od_zacatku_roku": "Návštěvy on-line katalogu od začátku roku (součet, ne za měsíc), od března 2025.",
}


@lru_cache
def rows() -> list[dict]:
    f = ROOT / "statistiky.csv"
    return source.from_csv(f.read_text()) if f.exists() else []


@lru_cache
def meta() -> dict:
    f = ROOT / "zdroj.json"
    return json.loads(f.read_text()) if f.exists() else {}


def years(rs: list[dict]) -> list[int]:
    return sorted({r["rok"] for r in rs})


def total(rs: list[dict], field: str, year: int, upto: int = 12) -> int | None:
    """The year's sum of a field over months 1..upto; None when no month has the number."""
    vs = [r[field] for r in rs if r["rok"] == year and r["mesic"] <= upto and r[field] is not None]
    return sum(vs) if vs else None


def last_month(rs: list[dict]) -> tuple[int, int]:
    return rs[-1]["rok"], rs[-1]["mesic"]


def catalog_visits(rs: list[dict], year: int) -> int | None:
    """The catalog's visits in a year: the highest of its running totals (in 2026 the November
    total is lower than October's, so the last month alone would undercount)."""
    vs = [r["katalog_od_zacatku_roku"] for r in rs if r["rok"] == year and r["katalog_od_zacatku_roku"] is not None]
    return max(vs) if vs else None
