"""Rozpočet: parsing the GORDIC Excel exports. The workbooks are built here in the layout of
the real exports (checked on MO V 2018, 2022 and 2026 on 11. 11. 2026): texts in column D,
invoice descriptions in G, amounts in J, skupiny bold."""

import datetime as dt
import io

import openpyxl
import pytest
from openpyxl.styles import Font

from petka.rozpocet import jobs, source

HEAD = [{"B": "Statutární město Pardubice | Rozpočet na rok 2026"}, {"I": "Stav ke dni 11.11.2026"}]


def xlsx(rows: list[dict], bold: frozenset[int] | set[int] = frozenset()) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    for i, row in enumerate(HEAD + rows, 1):
        for col, v in row.items():
            c = ws[f"{col}{i}"]
            c.value = v
            if i - len(HEAD) - 1 in bold:
                c.font = Font(bold=True)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


FAKTURY = [
    {"D": "SKUPINA / PARAGRAF / POLOŽKA", "G": "DOKLAD", "J": "PROFINANCOVÁNO"},
    {"D": "2 - Průmyslová a ostatní odvětví hospodářství", "J": 110.5},          # 1
    {"D": "2212 - Silnice"},
    {"D": "5171 - Opravy a udržování"},
    {"G": "oprava komunikací  po zimě", "J": 100.0},
    {"G": "obnova VDZ", "J": 10.5},
    {"D": "6 - Všeobecná veřejná správa a služby", "J": 63.0},                   # 6
    {"D": "6171 - Činnost místní správy"},
    {"D": "5169 - Nákup ostatních služeb"},
    {"G": "BOZP", "J": 3.0},
    {"J": 28.65},                                                                # no description
    {"D": "6121 - Stavby"},                                                      # položka, not paragraf
    {"G": "PD k akci", "J": 31.35},
]
ITEMS = {(5171, "Opravy a udržování"), (5169, "Nákup ostatních služeb"), (6121, "Stavby")}


def test_faktury_flattened_with_classification():
    rows = source.parse_faktury(xlsx(FAKTURY, bold={1, 6}), ITEMS)
    assert [(r["group"], r["paragraph"], r["item"], r["amount"]) for r in rows] == [
        (2, 2212, 5171, 100.0), (2, 2212, 5171, 10.5),
        (6, 6171, 5169, 3.0), (6, 6171, 5169, 28.65), (6, 6171, 6121, 31.35)]
    assert rows[0]["description"] == "oprava komunikací po zimě"     # whitespace collapsed
    assert rows[3]["description"] == ""
    assert rows[4]["paragraph_name"] == "Činnost místní správy" and rows[4]["item_name"] == "Stavby"


def test_faktury_totals_must_match():
    bad = [dict(r) for r in FAKTURY]
    bad[1]["J"] = 111.0
    with pytest.raises(ValueError, match="skupina 2"):
        source.parse_faktury(xlsx(bad, bold={1, 6}), ITEMS)


def test_faktury_unknown_item_after_paragraf_is_an_error():
    # 5171 missing from the položky of 0018 would make it a second paragraf in a row
    with pytest.raises(ValueError, match="not a položka"):
        source.parse_faktury(xlsx(FAKTURY, bold={1, 6}), ITEMS - {(5171, "Opravy a udržování")})


def test_odvetvi_and_rekapitulace():
    od = xlsx([{"F": "ODVĚTVÍ", "N": "ROZPOČET\nSCHVÁLENÝ"},
               {"F": "Doprava", "N": 24170.0, "Q": 28538.0, "R": 10785.69, "Y": 37.79},
               {"F": "Kultura", "N": 2814.92, "Q": 3161.66, "R": 2059.73, "Y": 65.15},
               {"F": "CELKEM", "N": 26984.92, "Q": 31699.66, "R": 12845.42, "Y": "40.52"}])
    assert source.parse_odvetvi(od)[1] == {"sector": "Kultura", "approved": 2814.92,
                                           "revised": 3161.66, "actual": 2059.73}
    assert source.as_of(source.rows(od)) == dt.date(2026, 11, 11)
    rek = xlsx([{"G": "Příjmy", "H": 74243.1, "I": 76828.56, "J": 62570.35, "K": 81.44},
                {"G": "Výdaje", "H": 100169.71, "I": 115757.55, "J": 55187.2, "K": 47.67},
                {"G": "Financování", "H": 25926.62, "I": 38929.0, "J": -11.65, "K": -0.03}])
    assert [r["kind"] for r in source.parse_rekapitulace(rek)] == ["prijmy", "vydaje", "financovani"]


def test_report_url_uses_the_district_code():
    assert "Ico=05274046&Rok=2026" in source.report_url("faktury", "mo5", 2026)
    assert source.report_url("odvetvi", "mmp", 2025).endswith("&Odpa=(1=1)")


def test_content_hash_ignores_order_of_keys():
    assert jobs.content_hash({"a": 1, "b": [1]}) == jobs.content_hash({"b": [1], "a": 1})


# years_to_refresh: what any reasonable rule must do
TODAY = dt.date(2026, 11, 11)


def test_refresh_first_run_takes_everything():
    assert jobs.years_to_refresh(TODAY, {}) == list(range(2018, 2027))


def test_refresh_always_takes_current_year():
    # every past year downloaded after its books closed (yesterday), the current one too
    known = {y: dt.date(2026, 11, 10) for y in range(2018, 2027)}
    assert jobs.years_to_refresh(TODAY, known) == [2026]


def test_refresh_keeps_past_year_until_after_june():
    known = {y: dt.date(2026, 11, 10) for y in range(2018, 2027)} | {2025: dt.date(2026, 6, 30)}
    assert jobs.years_to_refresh(TODAY, known) == [2025, 2026]


def test_refresh_takes_last_year_while_books_are_open():
    known = {y: dt.date(y + 1, 3, 14) for y in range(2018, 2025)} | {2025: dt.date(2026, 1, 20),
                                                                     2026: dt.date(2026, 1, 20)}
    assert 2025 in jobs.years_to_refresh(dt.date(2026, 1, 21), known)


ODBORY = [
    {"E": "ODBOR \\ ODPA \\ POL", "N": "ROZPOČET\nSCHVÁLENÝ"},
    {"N": 11.0, "Q": 11.0, "S": 5.0},                                     # 1 odbor, no name
    {"E": "Činnosti knihovnické", "N": 10.0, "Q": 10.0, "S": 5.0},
    {"E": "Knihy a obdobné listinné informační prostředky", "N": 4.0, "Q": 4.0, "S": 2.0},
    {"E": "Nájemné", "N": 6.0, "Q": 6.0, "S": 3.0},
    {"E": "Divadelní činnost", "N": 1.0, "Q": 1.0, "S": 0.0},              # next paragraf
    {"E": "Nájemné", "N": 1.0, "Q": 1.0, "S": 0.0},
    {"E": "sociální fond", "N": 2.0, "Q": 2.0, "S": 1.0},                  # 7 odbor
    {"E": "Činnost místní správy", "N": 2.0, "Q": 2.0, "S": 1.0},
    {"E": "Ostatní neinvestiční transfery fyzickým osobám", "N": 2.0, "Q": 2.0, "S": 1.0},
]


def test_odbory_tree_from_sums():
    rows = source.parse_odbory(xlsx(ODBORY, bold={1, 7}))
    assert [(r["department"], r["paragraph_name"], r["item_name"], r["actual"]) for r in rows] == [
        (None, "Činnosti knihovnické", "Knihy a obdobné listinné informační prostředky", 2.0),
        (None, "Činnosti knihovnické", "Nájemné", 3.0),
        (None, "Divadelní činnost", "Nájemné", 0.0),
        ("sociální fond", "Činnost místní správy", "Ostatní neinvestiční transfery fyzickým osobám", 1.0)]


def test_odbory_items_must_add_up():
    bad = [dict(r) for r in ODBORY]
    bad[4]["S"] = 2.0                                  # knihovna's položky no longer reach 5.0
    with pytest.raises(ValueError):
        source.parse_odbory(xlsx(bad, bold={1, 7}))


def test_code_for_names_as_gordic_writes_them():
    assert source.code_for("Mateřské školy", "paragraf", 2026) == 3111          # exact beats 3112
    assert source.code_for("Sběr a svoz ost. odpadů jiných než nebez. a komun.", "paragraf", 2026) == 3723
    assert source.code_for("Programové vybavení", "polozka", 2026) == 6111
    assert source.code_for("úroky", "paragraf", 2026) is None


# --- pages: grouping into oblasti, the preview's token ------------------------------------

from petka.rozpocet import names, queries


def test_group_oblasti_small_ones_go_to_ostatni():
    cur = {"6171": (26602, 17677, "Činnost místní správy"), "2219": (20915, 7331, "x"),
           "3745": (18763, 9684, "y"), "5512": (15, 15, "z"), "odvod": (8026, 7093, "Úroky z vklad. účtu")}
    prev = {"6171": (24408, 22228, ""), "2219": (30906, 0, ""), "3745": (16111, 0, ""), "6114": (725, 706, "")}
    groups, axis = queries.group(cur, prev, "plan")
    assert [g["name"] for g in groups] == ["Chod úřadu a zastupitelstvo", "Silnice a chodníky", "Zeleň a odpady",
                                           "Odvod a převody městu", "Ostatní"]
    assert groups[-1]["rows"][0]["label"] == "Dobrovolní hasiči"
    assert groups[0]["plan_label"] == "26,6"
    # the change view lists what had a plan last year only, sorted by the change
    groups, axis = queries.group(cur, prev, "zmena")
    assert groups[0]["name"] == "Odvod a převody městu" and groups[0]["d_label"] == "+8,0"
    road = next(g for g in groups if g["name"] == "Silnice a chodníky")
    assert road["tone"] == "down" and road["d_label"] == "−10,0"
    assert any(r["code"] == "6114" for g in groups for r in g["rows"])
    assert axis["ticks"][0]["label"] == "0" and axis["top"] >= 30906


def test_names_and_formatting():
    assert names.key("6330") == names.key("odvod") == "odvod" and names.key("3745") == "37"
    assert queries.mil(115757.55) == "115,8" and queries.tis(12927.8) == "12 928"
    assert queries.describe('akce " Chodníky ul. U Krematoria"') == "Akce Chodníky ul. U Krematoria"


def test_preview_needs_the_token(monkeypatch):
    from fastapi import HTTPException
    from petka.rozpocet import web
    monkeypatch.setenv("ROZPOCET_NAHLED_TOKEN", "a" * 24)
    assert web._check("a" * 24) == "/finance/rozpocet/nahled/" + "a" * 24
    for bad in ("", "b" * 24, "a" * 23):
        with pytest.raises(HTTPException):
            web._check(bad)
    monkeypatch.setenv("ROZPOCET_NAHLED_TOKEN", "")
    with pytest.raises(HTTPException):          # no token configured: the preview doesn't exist
        web._check("")


def test_group_share_of_whole_budget():
    groups, _ = queries.group({"6171": (300, 100, ""), "2219": (700, 0, "")}, {}, "plan")
    assert [(g["name"], g["share"], g["pct"]) for g in groups] == [("Silnice a chodníky", 70, 0),
                                                                  ("Chod úřadu a zastupitelstvo", 30, 33)]


def test_columns_fill_missing_years_and_round_the_axis():
    series, ticks = queries.columns([{"year": 2019, "r": 100.0, "a": 40.0}, {"year": 2021, "r": 920.0, "a": 900.0}],
                                    [2019, 2020, 2021], 120, queries.tis)
    assert [(s["year"], s["r"], s["a"]) for s in series] == [(2019, 100.0, 40.0), (2020, 0.0, 0.0), (2021, 920.0, 900.0)]
    assert [t["label"] for t in ticks] == ["0", "500", "1\xa0000"]          # step 500, top 1 000
    assert series[2]["r_h"] == 110 and series[1]["r_h"] == 0 and ticks[-1]["pos"] == 120
    _, ticks = queries.columns([{"year": 2024, "r": 14800.0, "a": 10400.0}], [2024], 220)
    assert [t["label"] for t in ticks] == ["0", "5,0", "10,0", "15,0"]    # the oblast chart, mil. Kč


# --- kapitoly obvodu ---------------------------------------------------------------------------

def _uk(name, r, lines=()):
    return {"name": name, "r": r, "a": 0.0, "lines": [{"name": n, "par": "3631", "pol": 5169, "org": 1, "r": v, "a": 0.0}
                                                      for n, v in lines]}


def test_kapitoly_fold_parts_into_their_total():
    from petka.rozpocet import kapitoly
    uks = [_uk("osvětlení a výzdoba", 740.0), _uk("běžné výdaje", 495.0, [("služby", 495.0)]),
           _uk("kapitálové výdaje", 245.0, [("kapitálové výdaje", 245.0)]), _uk("veřejná služba", 20.0, [("x", 20.0)])]
    out = kapitoly._nest(uks)
    assert [u["name"] for u in out] == ["osvětlení a výzdoba", "veřejná služba"]
    assert [x["name"] for x in out[0]["lines"]] == ["běžné výdaje: služby", "kapitálové výdaje"]
    data = {"kapitoly": [{"orj": "15", "r": 760.0, "ukazatele": out}]}
    assert kapitoly.check(data) == []
    data["kapitoly"][0]["r"] = 800.0
    assert kapitoly.check(data) == ["kapitola 15: ukazatele 760.0 ≠ 800.0"]


def test_kapitoly_without_a_total_stay_apart():
    from petka.rozpocet import kapitoly
    uks = [_uk("dopravní hřiště", 1000.0), _uk("chodníkové hry", 460.0, [("služby", 460.0)])]
    assert len(kapitoly._nest(uks)) == 2


def test_kapitoly_are_a_choice_kept_in_links(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient
    from petka.rozpocet import kapitoly, queries
    from petka.web.app import app
    kapitoly.save({"year": 2025, "period": "leden-prosinec 2025", "kapitoly": [
        {"orj": "15", "name": "Životní prostředí", "r": 760.0, "a": 500.0,
         "ukazatele": kapitoly._nest([_uk("osvětlení a výzdoba (test)", 740.0), _uk("běžné výdaje", 495.0, [("služby", 495.0)]),
                                      _uk("kapitálové výdaje", 245.0, [("stavby", 245.0)]), _uk("veřejná služba", 20.0, [("x", 20.0)])])}]},
        tmp_path)
    monkeypatch.setattr(kapitoly, "DIR", tmp_path)
    monkeypatch.setattr(queries, "years", lambda unit=None: [{"year": y, "as_of": dt.date(y, 12, 31)} for y in (2024, 2025, 2026)])
    monkeypatch.setenv("ROZPOCET_NAHLED_TOKEN", "a" * 24)
    base = "/finance/rozpocet/nahled/" + "a" * 24
    monkeypatch.setattr(queries, "year_lines", lambda year, unit=None: [{"par": "3631", "pol": 5169, "r": 600.0, "a": 100.0}])
    c = TestClient(app)
    html = c.get(base + "/oblasti?rok=2025&clen=kapitoly").text
    assert 'id="g-15"' in html and "Životní prostředí" in html and "čerpání rozpočtu" in html
    assert "/kapitoly/15?ukazatel=" in html and "rok=2025&amp;clen=kapitoly" in html   # rows open their ukazatel
    assert "?rok=2024&amp;clen=kapitoly" in html                          # so does the year switch
    assert base + "/faktury?rok=2025&amp;clen=kapitoly" in html       # and the tabs, with the year
    assert "Kapitoly rozpočtu" in html and 'id="jak-cist"' in html       # heading says where, help below the data
    assert "·" not in html
    assert "pohled=vyvoj&amp;clen=kapitoly" in html                   # same views as oblasti
    for view in ("zmena", "vyvoj"):
        page = c.get(base + f"/oblasti?rok=2025&pohled={view}&clen=kapitoly")
        assert page.status_code == 200 and "Životní prostředí" in page.text
    estimated = c.get(base + "/oblasti?rok=2026&clen=kapitoly").text   # no rozpis for 2026: estimated from 2025
    assert "Odhad." in estimated and "rozpis roku 2025" in estimated and "Životní prostředí" in estimated
    assert "/oblasti/3631?rok=2026&amp;clen=kapitoly" in estimated      # with its rows too
    seen = {}
    def invoices(year, q="", oddil="", sort="castka", limit=20, offset=0, pairs=None, **kw):
        seen.setdefault("pairs", pairs)
        return [], 0, 0.0
    monkeypatch.setattr(queries, "invoices", invoices)
    monkeypatch.setattr(queries, "totals", lambda unit=None: {})
    monkeypatch.setattr(queries, "invoice_top", lambda year, unit=None, n=5: [])
    inv = c.get(base + "/faktury?rok=2025&kapitola=15&clen=kapitoly").text
    page = c.get(base + "/kapitoly/15?ukazatel=" + "osvětlení a výzdoba (test)" + "&rok=2025&clen=kapitoly")
    assert page.status_code == 200 and "Osvětlení a výzdoba (test)" in page.text and "Životní prostředí" in page.text
    assert c.get(base + "/kapitoly/15?ukazatel=nic").status_code == 404
    assert seen["pairs"] == [("3631", 5169)] and "ze všech kapitol" in inv   # invoices of the kapitola
    r = c.get(base + "/kapitoly?rok=2025", follow_redirects=False)
    assert r.status_code == 307 and r.headers["location"].endswith("/oblasti?clen=kapitoly&rok=2025")


def test_kapitoly_estimate_from_the_rozpis_of_another_year():
    from petka.rozpocet import kapitoly
    line = lambda par, pol, r: {"name": "x", "par": par, "pol": pol, "org": 1, "r": r, "a": 0.0}
    basis = {"kapitoly": [
        {"orj": "15", "name": "Životní prostředí", "ukazatele": [{"name": "zeleň", "r": 0, "a": 0, "lines": [line("3745", 5169, 900.0)]}]},
        {"orj": "27", "name": "Doprava", "ukazatele": [{"name": "chodníky", "r": 0, "a": 0, "lines": [
            line("3745", 5169, 100.0), line("2219", 6121, 500.0)]}]},
        {"orj": "kp", "name": "Konsolidační převody", "ukazatele": []}]}
    out = {k["orj"]: k for k in kapitoly.estimate([
        {"par": "3745", "pol": 5169, "r": 1000.0, "a": 500.0},     # split 9 : 1 as in the rozpis
        {"par": "2219", "pol": 5171, "r": 40.0, "a": 0.0},         # unknown pair: by paragraf
        {"par": "odvod", "pol": None, "r": 8000.0, "a": 8000.0},   # waste fee to the city
        {"par": "3111", "pol": 5331, "r": 30.0, "a": 30.0}], basis)}
    assert round(out["15"]["r"]) == 900 and round(out["27"]["r"]) == 140 and out["kp"]["r"] == 8000.0
    assert out["?"]["name"] == "Nezařazeno" and out["?"]["r"] == 30.0


def test_kapitoly_lines_without_subtotals():
    from petka.rozpocet import kapitoly
    rows = []
    ln = lambda name, r, a, d: rows.append(0) or {"name": name, "par": "3419", "pol": 6121, "org": None, "r": r, "a": a, "_d": d, "_r": len(rows)}
    lines = [ln("veřejné hřiště (pumptrack)", 450.0, 90.0, -1),       # the ukazatel's own row has a § too
             ln("PHM", 80.0, 40.0, 1), ln("PHM auto", 30.0, 10.0, 2), ln("PHM technika", 50.0, 30.0, 2),
             ln("část z dotace", 100.0, 0.0, 1), ln("materiál", 5.0, 0.0, 1), ln("služby", 5.0, 0.0, 1)]
    lines[0]["r"], lines[0]["a"] = 190.0, 40.0
    out = kapitoly._leaves(lines)
    assert [x["name"] for x in out] == ["PHM auto", "PHM technika", "část z dotace", "materiál", "služby"]
    assert all("_d" not in x for x in out)                    # same depth never folds ("materiál" 5 = "služby" 5)


def test_ukazatel_names_match_across_sources():
    from petka.rozpocet.kapitoly import same
    assert same("SDÚ -platy zaměstnanců", "SDÚ – platy zaměstnanců")
    assert same("platy zaměstnanců a náhrady v nemoci", "platy zaměstnanců a náhrady mezd v době nemoci")
    assert same("péče o zeleň, pvrky a hřiště", "Péče o zeleň, pvrky a hřiště")
    assert not same("participativní rozpočet 2024", "participativní rozpočet 2025")
    assert not same("odpady", "provoz ÚMO V")


def test_ukazatel_key_strips_pdf_suffix_date_and_uses_aliases():
    from petka.rozpocet import kapitoly
    assert kapitoly.norm("Velká cena Pardubic v běžných výdajích v kapitole 33") == "velká cena pardubic"
    assert kapitoly.norm("dotace SK Dražkovice – Dětský den 25. 5. 2024") == "dotace sk dražkovice dětský den"
    assert kapitoly.key("33", "příspěvky a dary") == kapitoly.key("33", "příspěvky")
    assert kapitoly.key("14", "výpočetní technika (provoz)") == "výpočetní technika"
    assert kapitoly.key("15", "příspěvky a dary") == "příspěvky a dary"


def test_trends_share_of_spending_without_transfers():
    from petka.rozpocet import queries as q
    by_year = {2024: {"14|a": (40.0, 30.0), "15|b": (60.0, 70.0), "kp|c": (100.0, 100.0)},
               2025: {"14|a": (50.0, 50.0), "15|b": (50.0, 50.0), "kp|c": (10.0, 10.0)}}
    groups = [{"key": k, "name": k, "official": ""} for k in ("14", "15", "kp")]
    k = lambda c: c.split("|")[0]
    t = q.trends(groups, by_year, 2025, key=k, share=True, transfers=("kp",))
    assert [g["key"] for g in t] == ["14", "15"]
    assert [round(p["as"], 2) for p in t[0]["points"]] == [0.3, 0.5]
    assert t[0]["points"][0]["a_h"] == 100 and t[0]["top"] == "30,0"   # 2025 is running: off the scale
    assert t[0]["points"][1]["a_h"] == 100 and t[0]["points"][0]["r_h"] == 0
    by_year[2024]["98|rez"] = by_year[2025]["98|rez"] = (5.0, 0.5)
    groups.append({"key": "98", "name": "Rezervy", "official": ""})
    assert "98" not in [g["key"] for g in q.trends(groups, by_year, 2025, key=k, share=True, transfers=("kp",))]
    groups.pop()
    plain = q.trends(groups, {y: {c: v for c, v in d.items() if not c.startswith("98")} for y, d in by_year.items()}, 2025, key=k)
    assert len(plain) == 3 and plain[0]["top"] == "0,1"
