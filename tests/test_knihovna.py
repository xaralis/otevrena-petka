"""Knihovna: the library's spreadsheet read by its headers (the columns change between years),
the totals, the page and the data files (files only, no database)."""

import csv
import io

import pytest
from fastapi.testclient import TestClient

from petka.knihovna import data, source, web
from petka.web.app import app

SHEET = [
    ["", "", ""],
    [2026.0, "výpůjční dny", "návštěvníci ", "výpůjčky vč. Prolongací", "výpůjčky bez prolongace", "noví registrovaní čtenáři",
     "kulturní akce", "kulturní akce - návštěvníci"],
    ["leden", 16.0, 679.0, 2059.0, 1585.0, 17.0, 2.0, 81.0],
    ["únor", 16.0, 803.0, 1947.0, 1488.0, 79.0, 3.0, 105.0],
    ["březen", "", "", "", "", "", "", ""],
    ["celkem", 32.0, 1482.0, 4006.0, 3073.0, 96.0, 5.0, 186.0],
    [2025.0, "výpůjční dny", "návštěvníci (sl.5)", "výpůjčky (sl.10)", "registovaní čtenáři (sl.1)",
     "kulturní akce (počet akcí, sl.48)", "kulturní akce (počet lidí, sl.49)", " vstupy do katalogu mimo knihovnu (sl.29)"],
    ["leden", 16.0, 451.0, 1523.0, 42.0, "x", "x", "x"],
    ["únor", "x", "x", "x", "x", "x", "x", "x"],
]


def test_parse_by_headers():
    rows = source.parse(SHEET)
    assert [(r["rok"], r["mesic"]) for r in rows] == [(2025, 1), (2026, 1), (2026, 2)]   # empty and all-x months left out
    old, new = rows[0], rows[1]
    assert old["vypujcky"] == 1523 and old["vypujcky_s_prolongacemi"] is None and old["ctenari"] == 42
    assert old["kulturni_akce"] is None and old["kulturni_akce_ucastnici"] is None
    assert new["vypujcky"] == 1585 and new["vypujcky_s_prolongacemi"] == 2059 and new["ctenari_novi"] == 17
    assert new["kulturni_akce"] == 2 and new["kulturni_akce_ucastnici"] == 81 and new["navstevnici"] == 679


def test_unknown_column_stops_the_import():
    with pytest.raises(ValueError):
        source.parse([[2027.0, "výpůjční dny", "něco nového"]])


def test_csv_round_trip_and_totals():
    rows = source.parse(SHEET)
    back = source.from_csv(source.to_csv(rows))
    assert back == rows
    assert data.total(rows, "navstevnici", 2026) == 1482 and data.total(rows, "navstevnici", 2026, upto=1) == 679
    assert data.total(rows, "kulturni_akce", 2025) is None


def test_every_field_is_described():
    assert set(data.DESCRIPTIONS) == {"rok", "mesic", *source.FIELDS}


def test_committed_data():
    rows = data.rows()
    assert rows and rows[0]["rok"] == 2022 and data.meta()["received"]
    assert data.total(rows, "navstevnici", 2025) == 6762      # the library's own „celkem“
    assert data.total(rows, "vypujcky", 2025) == 17258


def test_change():
    assert web.change(150, 100) == 50 and web.change(None, 100) is None and web.change(5, 0) is None


def test_page_and_files():
    c = TestClient(app)
    r = c.get("/radnice/knihovna")
    assert r.status_code == 200 and "Návštěvníci podle let" in r.text and "Knihovna MO Pardubice V" in r.text
    r = c.get("/radnice/knihovna/data/statistiky.csv")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    rows = list(csv.DictReader(io.StringIO(r.text)))
    assert len(rows) == len(data.rows()) and rows[0]["rok"] == "2022"
    j = c.get("/api/v1/knihovna/statistiky").json()
    assert j["items"] == data.rows() and "navstevnici" in j["fields"]
    assert c.get("/radnice/knihovna/data/statistiky.json").json() == j


def test_catalog_tab():
    from pathlib import Path
    html = (Path(__file__).resolve().parents[1] / "src/petka/web/templates/data.html").read_text()
    assert 'id="knihovna"' in html and "kn_cat" in html      # /data itself needs the database


def test_month_table_columns_line_up():
    import re
    html = TestClient(app).get("/radnice/knihovna").text
    row = re.search(r"<tr><td>leden</td>(.*?)</tr>", html.split("Všechny měsíce", 1)[1]).group(1)
    first = data.rows()[[(r["rok"], r["mesic"]) for r in data.rows()].index((data.last_month(data.rows())[0], 1))]
    cells = re.findall(r'num-cell">([^<]*)<', row)
    assert cells[0] == str(first["vypujcni_dny"]) and cells[1] == web.fmt(first["navstevnici"])
