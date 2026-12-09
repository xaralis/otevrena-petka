# Zdroje dat Otevřené Pětky

Odkud Pětka bere data, jak je stahuje, co opisuje ručně, jaké mají zdroje vady a co by pomohlo
od jejich vlastníků. Kdo mění zdroj nebo jeho čtení, zapíše změnu i sem, nic jiného to nehlídá.

Pětku čte i aplikace [Otevřené Pardubice](https://github.com/xaralis/otevrene-pardubice).
Ta si u sebe vede jen to, jak data používá a jestli stačí pro ostrou verzi
([`docs/DATA-SOURCES.md`](https://github.com/xaralis/otevrene-pardubice/blob/main/docs/DATA-SOURCES.md)),
o samotných zdrojích odkazuje sem.

Stav k 2. 12. 2026. Údaje přenesené z dokumentu aplikace mají u sebe datum, kdy byly ověřené.
Joby jsou popsané v [`deploy/`](../deploy/) a jejich rozvrhy v sekci [Joby](#joby). Příkaz je vždy
`petka <příkaz>` (totéž co `usneseni <příkaz>`).

## Souhrn

| Zdroj | Vlastník | Jak | Job | Ručně vedené | Hlavní vada |
|---|---|---|---|---|---|
| [Usnesení a hlasování](#usnesení-a-hlasování) | ÚMO Pardubice V, pardubice.eu | PDF zápisů, čtení přes Claude API | `update`, denně 6:15 | `config/usneseni/members.yaml` | jen PDF, jmenovité hlasování chybí |
| [Úřední deska](#úřední-deska) | město, pardubice.eu | oficiální export OFN (JSON-LD) | `deska-update` | polidštěné texty schvaluje člověk | jen magistrát a MO V |
| [Uzavírky](#uzavírky) | ŘSD, NDIC | DATEX II, HTTP PULL s předplatným | `doprava-update`, po 10 min | – | lokace TMC nejdou zveřejnit |
| [Blokové čištění](#blokové-čištění) | Služby města (SmP) | xlsx odkazovaný ze stránky | `cisteni-update`, denně | `data/cisteni/overrides.geojson` | úseky jen slovy, pod jinou ulicí |
| [Svoz odpadu](#svoz-odpadu) | SmP | xls z roku 2022 | `odpady-update` | – | tabulka 4 roky nezměněná |
| [Separační dvory](#separační-dvory) | SmP | dokument .doc | `odpady-update` | – | svátky a zavírky v něm nejsou |
| [Velkoobjemové kontejnery](#velkoobjemové-kontejnery) | SmP | harmonogram na webu | `odpady-update` | – | místa jen slovy |
| [Parkoviště a obsazenost](#parkoviště-a-obsazenost) | DPMP, ChytřejšíParking | nedokumentované API aplikace | `parkovani-update` denně, `parkovani-obsazenost` po minutě | – | bez dovolení, bez času měření |
| [Ceníky](#ceníky) | město, nařízení 3/2026 | opis | – | `data/parkovani/cenik.json` | mění se ručně |
| [SMS kódy](#sms-kódy) | DPMP | opis PDF z 1. 10. 2025 | – | `data/parkovani/sms-kody.json` | nepotvrzené od 2025 |
| [Automaty](#automaty) | DPMP | převzaté | – | `data/parkovani/automaty.json` | původ souřadnic nedoložen |
| [Zóny, lokality, úseky](#zóny-lokality-a-úseky) | město, přílohy nařízení | georeference nástrojem aplikace | – | `data/parkovani/{zony,prilehla-oblast,lokality,useky,oblasti}.json` | GIS vrstva neexistuje |
| [Podněty](#podněty) | město, Dej Tip | endpoint veřejné mapy | `podnety-update` | – | nedokumentované, osobní údaje v odpovědi |
| [Rozpočet](#rozpočet) | město, GORDIC | export Excel z ReportViewer | `rozpocet-update` | kapitoly z xls ekonomického odboru | bez kapitol a ukazatelů, CSV vypnuté |
| [Místa](#místa) | OpenStreetMap, All The Places, weby | Overpass, CC0 feed, JSON-LD | `mista-update`, `mista-doplnky` | `data/mista/hodiny.json` | úplnost neznámá |
| [Ulice a obvody](#ulice-a-obvody) | ČÚZK, RÚIAN | prohlížecí služba ArcGIS | `ulice-update` | – | – |
| [Mapové podklady](#mapové-podklady) | OSM, Protomaps, ČÚZK | výřez pmtiles | ručně | – | datum výřezu nikde |
| [Knihovna](#knihovna) | Knihovna MO Pardubice V | xls posílá knihovna e-mailem | – (import `knihovna-import`) | `data/knihovna/statistiky.csv` | sloupce se mezi roky mění, jen na vyžádání |
| [Ankety](#ankety) | Otevřená Pětka | vlastní | – | – | – |

## Joby

CronJoby jsou v [`deploy/cronjobs.yaml`](../deploy/cronjobs.yaml), stálé stahování obsazenosti
parkovišť v [`deploy/parkovani-obsazenost.yaml`](../deploy/parkovani-obsazenost.yaml). Cluster
(homelab) je bere ze stejného commitu, ze kterého je image, takže rozvrh se mění tady, v jednom PR
s kódem. Časy jsou v Europe/Prague. Test `tests/test_deploy.py` hlídá, že tabulka a `deploy/`
sedí: každý CronJob má řádek se stejným rozvrhem a naopak.

| CronJob | Rozvrh | Kdy | Příkaz | Zdroj |
|---|---|---|---|---|
| `update` | `15 6 * * *` | denně 6:15 | `update` | [Usnesení a hlasování](#usnesení-a-hlasování) |
| `deska` | `7 * * * *` | každou hodinu v :07 | `deska-update` | [Úřední deska](#úřední-deska) |
| `deska-karty` | `23 7,11,14,18 * * *` | denně 7:23, 11:23, 14:23 a 18:23 | `deska-auto` | [Úřední deska](#úřední-deska), karty pro lidi |
| `doprava` | `*/10 * * * *` | každých 10 minut | `doprava-update` | [Uzavírky](#uzavírky) |
| `cisteni` | `23 4 * * *` | denně 4:23 | `cisteni-update` | [Blokové čištění](#blokové-čištění) |
| `parkovani` | `4 4 * * *` | denně 4:04 | `parkovani-update` | [Parkoviště a obsazenost](#parkoviště-a-obsazenost) |
| `mista` | `40 4 * * *` | denně 4:40 | `mista-update` | [Místa](#místa) |
| `odpady` | `23 5 * * *` | denně 5:23 | `odpady-update` | [Separační dvory](#separační-dvory) |
| `mista-doplnky` | `30 5 * * 0` | v neděli 5:30 | `mista-doplnky` | [Místa](#místa) |
| `rozpocet` | `41 5 * * *` | denně 5:41 | `rozpocet-update` | [Rozpočet](#rozpočet) |
| `podnety` | `17 2,6,10,14,18,22 * * *` | šestkrát denně, po 4 hodinách od 2:17 | `podnety-update` | [Podněty](#podněty) |
| `ulice` | `47 3 2 * *` | 2. den v měsíci 3:47 | `ulice-update` | [Ulice a obvody](#ulice-a-obvody) |
| `muj-prehled-push` | `7 7-21 * * *` | každou hodinu v :07 od 7 do 21 | `muj-prehled-push` | upozornění Můj přehled, žádný zdroj |
| `hlidac` | `*/15 * * * *` | každých 15 minut | `hlidac` | kontrola, že všechny joby proběhly, žádný zdroj |

Každý CronJob kromě hlídače spouští `usneseni beh <název>` ([`src/petka/beh/`](../src/petka/beh/)):
běh se zapíše do tabulky `beh`, chyby jdou do GlitchTipu a notifikace do ntfy podle pravidla úlohy
(`ulohy.py`: po každém běhu, jen když něco čeká na člověka, nebo jen při chybě). Tabulka výše
ukazuje příkaz, který `beh` nakonec spustí. Hlídač každých 15 minut ověří, že každá úloha
doběhla v čase daném její `mezera`, jinak jednou nahlásí „neproběhlo“, a pošle heartbeat do Uptime Kuma.

Obsazenost parkovišť (`parkovani-obsazenost --smycka`) neběží podle rozvrhu, ale jako Deployment
s jednou replikou: volná místa každých 60 s, vzorek historie každých 5 minut. Zálohu databáze
(`db-backup`, denně 2:30) vede homelab spolu s Postgresem, s daty Pětky nesouvisí.

Ručně se job pustí z CronJobu, např. `kubectl -n otevrena-petka create job --from=cronjob/update update-rucne`.

## Usnesení a hlasování

- **Odkud:** PDF usnesení a zápisů ZMO a RMO Pardubice V na
  [pardubice.eu/zapisy-z-jednani-zmo5](https://pardubice.eu/zapisy-z-jednani-zmo5) a
  `/zapisy-z-jednani-rmo5`, po ročníkových stránkách s nepravidelnými adresami
  (`src/petka/usneseni/scrape.py`). Text z PDF, sken přepíše Claude.
- **Zpracování:** `update` stáhne nové PDF, Claude API z textu vyčte jednání, usnesení a
  hlasování (`parse.py`, `enrich.py`), pak načte, spočítá embeddingy (bge-m3 na vlastním
  serveru) a zapíše otevřená data ([`docs/otevrena-data.md`](otevrena-data.md)). Po dvou
  neúspěšných pokusech na tutéž verzi textu jednání odloží (`data/usneseni/attempts.json`),
  `petka process <id>` to obejde.
- **Členové:** kandidátky a výsledky voleb z [volby.cz](https://www.volby.cz)
  (`config/usneseni/members.yaml`), členy rady a nástupy náhradníků Pětka odvozuje z prezence.
- **Vady:** jen PDF. Jmenovité hlasování zápis neuvádí, kdo jak hlasoval, se odhaduje
  z prezence. Titulky se liší (ustavující ZMO 18. 11. 2026 vyšlo bez čísla jednání a scraper ho
  přeskakoval). V úředním PDF bývají překlepy (usnesení 4/2026 Z: „18. 11. 2022“).
- **Co chtít:** viz [Doporučení pro úřad](otevrena-data.md#doporučení-pro-úřad-úmo-pardubice-v).

## Úřední deska

- **Odkud:** oficiální export města podle OFN Úřední deska,
  `pardubice.eu/export/official-board-json` (magistrát, v NKOD) a `?district_id=5` (MO V)
  (`src/petka/uredni_deska/source.py`). Posílá `Cache-Control: no-store`, ETag ani
  Last-Modified nemá. Co z exportu zmizí, bylo sejmuto; historii drží Pětka.
- **Polidštění:** návrh karty píše Claude, hodnotí ho druhé volání a publikuje člověk
  (`deska-auto`, `deska-drafts`, `deska-publish`); dnes schvaluje starosta MO V.
- **Ověřeno 16. 11. 2026** (z dokumentu aplikace): 408 položek, visí 327 (magistrát 245, MO V
  82), 176 visí déle než 3 měsíce (odpovědi na žádosti z let 2012–2020, rozpočty, „do 2222“).
  Polidštěnou verzi má 50 oznámení MO V, magistrát žádné. 7 dokumentů visí na obou deskách se
  stejným č. j. Asi 13 oznámení magistrátu za měsíc se týká jiných obcí jeho správního obvodu.
- **Vady:** Pětka čte jen magistrát a MO V, ačkoli export má všechny obvody (`?district_id=1`
  až `8`, otevrena-petka#9). Export nemá místo ani obec oznámení; místo mají jen polidštěné
  karty. Oznámení pro jednoho člověka (doručení, výzvy provozovatelům vozidel) nesou jména
  a SPZ.
- **Co chtít od města:** potvrzení, že desku lze číst za všechny obvody, a kdo smí polidštěné
  texty schvalovat a odpovídá za ně. U oznámení strojově místo, kterého se týká.

## Uzavírky

- **Odkud:** NDIC (ŘSD), snímek „DATEX II – Běžné dopravní informace“ přes HTTP PULL
  s předplatným (`NDIC_URL`, `NDIC_USER`, `NDIC_PASSWORD`; `src/petka/uzavirky/source.py`).
  Uzavírky, práce, nehody v celé zemi; Pětka si nechá pardubické.
- **Vady:** místo je úsek Global Network v S-JTSK; lokace TMC (ALERT-C) Pětka nečte, licence
  tabulky lokací nedovoluje jejich obsah zveřejnit.

## Blokové čištění

- **Odkud:** harmonogram SmP, jeden xlsx za celé město odkazovaný ze stránky
  [smp-pce.cz/udrzba-komunikaci/cisteni-komunikaci](https://smp-pce.cz/udrzba-komunikaci/cisteni-komunikaci),
  jméno souboru nese časové razítko (`src/petka/cisteni/source.py`). 12. 11. 2026: 711 řádků
  roku 2026.
- **Zpracování:** `cisteni-update` opraví chyby tabulky (přetečený text do dalšího řádku,
  nadpisy, rok mimo řadu, různé zápisy času) a místa geokóduje z textu přes RÚIAN. Co z textu
  najít nejde, kreslí se ručně v `data/cisteni/overrides.geojson`; uloží se při běhu se
  změněnou tabulkou nebo s `--force`. Místa MO V bez polohy s budoucím termínem hlásí denní
  kontrola.
- **Vady:** úseky jsou popsané jen slovy („Rokycanova od ul. K Višňovce k ul. K Blahobytu“),
  bez mapy a bez kódů ulic či adres. Úsek bývá zapsaný pod jinou ulicí, než na které leží:
  tenhle je ve skutečnosti západní strana Benešova náměstí, a 30. 11. 2026 proto u Benešova
  náměstí chyběl termín. Pětka teď úsek ukáže i u ulice, na které leží (`of_street`), ale jen
  když má polohu.
- **Co chtít od SmP:** přesné vymezení každého úseku: kód ulice a krajní adresní místa
  z RÚIAN, nebo rovnou úsek jako čára (GeoJSON), a úsek vždy pod ulicí, na které leží. Stálý
  odkaz na soubor.

## Svoz odpadu

- **Odkud:** SmP, `harmonogram-svozu-tko-ulice-1665467792.xls`, `Last-Modified` 11. 10. 2022
  (`src/petka/odpady/svoz.py`). Stránka SmP ho stále odkazuje, Pětka ho bere jako platný.
  Export `/api/v1/odpady/svoz` (479 řádků) to uvádí v `file` a `date`.
- **Vady:** jen směsný odpad; bioodpad má SmP v
  [samostatném harmonogramu](https://smp-pce.cz/odpady/svoz-bioodpadu). Zda je svoz každý týden,
  tabulka neříká (neověřeno). Ulice dělené na popelnice a kontejnery nebo na úseky (Dašická,
  Bartoňova, Na Okrouhlíku) nejde přiřadit k adrese. Mimořádnosti k svátkům jsou jen
  v aktualitách SmP. Export neposílá ETag.
- **Co chtít od SmP:** potvrzení, že tabulka z roku 2022 platí, a četnost svozu. Tabulka po
  adresách nebo s rozlišením popelnice a kontejner, s bioodpadem. Stálý odkaz na soubor.

## Separační dvory

- **Odkud:** SmP, „Seznam separačních dvorů a otevírací doby“ (Word 97, `.doc`) ze stránky
  [smp-pce.cz/odpady/separacni-dvory](https://smp-pce.cz/odpady/separacni-dvory), jméno se
  s verzí mění (`src/petka/odpady/dvory.py`). Devět dvorů, export `/api/v1/odpady/dvory` nese
  den, kdy to Pětka u SmP ověřila (`checked`, naposledy 16. 11. 2026).
- **Vady:** svátky a mimořádné zavírky v dokumentu nejsou.

## Velkoobjemové kontejnery

- **Odkud:** harmonogram SmP na
  [smp-pce.cz/odpady/velkoobjemove-kontejnery](https://smp-pce.cz/odpady/velkoobjemove-kontejnery),
  export `/api/v1/odpady/kontejnery`.
- **Vady:** místo je jen slovy, bod Pětka odvozuje z popisu, u části přibližně (`approx`),
  u části vůbec (16. 11. 2026 8 z 34 bez bodu). Stejná výtka jako u čištění.

## Parkoviště a obsazenost

- **Odkud:** ChytřejšíParking, API aplikace správce
  `pardubice.chytrejsiparking.cz/admin/api/app/parking` (`occupancy`, `locations`;
  `src/petka/parkovani/source.py`). Veřejné a bez tokenu, ale nedokumentované a bez licence.
  `parkovani-update` jednou denně (parkoviště, lokality), `parkovani-obsazenost` každou minutu.
- **Ověřeno 17. 11. 2026:** 111 parkovišť, 100 placených. Export
  [`/api/v1/parkovani`](parkovani.md) a `/api/v1/parkovani/obsazenost`.
- **Vady:** zdroj neuvádí čas měření; Pětka posílá `fetched_at` (kdy naposledy uspěla)
  a u parkoviště `changed_at` (kdy viděla změnu čísel). `Sladkovského V.` vede `locations`
  v A-1, příloha nařízení i provozní doba ve feedu v A-2. `nábřeží Závodu míru` má ve feedu
  `C-1/17`, které párování s SMS kódy nepozná. Přístup může kdykoli skončit.
- **Co chtít od města a DPMP:** kdo systém vlastní, dovolení a dokumentované rozhraní
  obsazenosti včetně času měření.

## Ceníky

- **Odkud:** opis článku 2 [nařízení 3/2026](https://pardubice.eu/parkovani), účinnost 1. 6. 2026,
  po lokalitách, v `data/parkovani/cenik.json`. Parkoviště se k lokalitě přiřadí přes
  `locations` (`areaID` a `locationID`, samotné `locationID` se opakuje).
- **Kontrola 7. 11. 2026:** 100 ze 100 placených parkovišť má lokalitu a cenu, hodinová cena
  sedí na feed u všech. Sazbu za 30 minut a denní strop feed neuvádí, jsou jen z nařízení.
- **Vady:** při změně nařízení se opisují ručně. `parking/parkingZones/prices` odpovídá 404.

## SMS kódy

- **Odkud:** opis PDF DPMP
  [SMS kódy platné od 1. 10. 2025](https://www.dpmp.cz/galerie/tinymce/parkovani/sms_kody_oblasti_v_jednotlivych_lokalitach_2510_02.pdf)
  v `data/parkovani/sms-kody.json` (102 řádků, 61 kódů v použití), s parkovištěm se spojí přes
  `configParking.zoneNumber`.
- **Ověřeno 7. 11. 2026:** všech 102 řádků sedí na PDF.
- **Vady:** PDF je z října 2025, nařízení o oblastech i ceník se od té doby změnily; jestli
  i kódy, nevíme. Zborovské náměstí nemá v tabulce zónu. Špatný kód znamená zaplatit jinou
  oblast a pokutu.
- **Co chtít od DPMP:** potvrzení kódů k dnešku a jejich tabulka s platností, strojově,
  včetně nábřeží Závodu míru.

## Automaty

- **Odkud:** `data/parkovani/automaty.json`, 102 automatů, převzaté z aplikace
  (`design/automaty.json`). Počet sedí na seznam DPMP, 92 názvů přesně.
- **Vady:** seznam DPMP souřadnice nemá a jejich původ není doložený.
- **Co chtít od DPMP:** automaty se souřadnicemi.

## Zóny, lokality a úseky

- **Odkud:** přílohy 1–4 a 6 nařízení 2/2026 ve znění 5/2026 (účinnost 7. 9. 2026) na
  [pardubice.eu/parkovani](https://pardubice.eu/parkovani). Výkresy nemají souřadnice; na mapu je
  převádí datový nástroj aplikace (`data-tools/parkovani/`) přes symboly automatů a hranice
  zón a výsledek se přenáší do `data/parkovani/`. Postup a kontroly (RMS 4 m, 98 z 98
  parkovišť ve své zóně, párování pásů s čidly) popisuje
  [dokument aplikace](https://github.com/xaralis/otevrene-pardubice/blob/main/docs/DATA-SOURCES.md#zóny).
- **Vady:** chyba kolem 4 m z převodu plus šířka čáry. L.6 (příloha 5) se nečte. Oficiální GIS
  data ani platný seznam ulic neexistují, geoportál vrstvy neexportuje.
- **Co chtít od města:** GIS vrstvu zón, lokalit a placených úseků.

## Podněty

- **Odkud:** Dej Tip, endpoint veřejné mapy
  [amg.dejtip.eu/pardubice](https://amg.dejtip.eu/pardubice/) za celé město, do obvodů podle
  kódu RÚIAN (`src/petka/podnety/source.py`, [`docs/dejtip.md`](dejtip.md)).
- **Vady:** nedokumentované, pozicová pole. Odpověď nese i e-maily úředníků, admin URL
  a poznámky úřadu; Pětka si nechá jen to, co ukazuje veřejná mapa, bez čísla domu, s maskovanými
  telefony a e-maily, fotku jen zveřejněnou oznamovatelem.

## Rozpočet

- **Odkud:** rozklikávací rozpočet města (GORDIC, Reporting Services nad GINIS)
  [rozpocet.pardubice.eu](https://rozpocet.pardubice.eu/gordic/Rozpocet/), MO V jako pseudo-IČO
  05274046, roky 2018+, export Excel s rozbaleným stromem (`src/petka/rozpocet/source.py`).
  Kapitoly a závazné ukazatele z měsíčního „čerpání rozpočtu“ ekonomického odboru ÚMO V
  (xls, import `petka rozpocet-kapitoly`).
- **Vady:** CSV a XML export je vypnutý (404), Excel jde jen přes relaci ReportViewer.
  Kapitoly (ORJ) a závazné ukazatele GORDIC neumí. „Úroky z vklad. účtu“ jsou ve skutečnosti
  převod podílu z poplatku za odpad.
- **Co chtít od města:** CSV export a kapitoly se závaznými ukazateli strojově.

## Místa

- **Odkud:** OpenStreetMap přes Overpass, jeden dotaz denně za celé město
  (`src/petka/mista/osm.py`, [`docs/mista.md`](mista.md)), ODbL. Otevírací doby doplňuje
  [All The Places](https://alltheplaces.xyz) (CC0), JSON-LD vlastních webů míst a ručně vedený
  `data/mista/hodiny.json` (úřady, knihovny, bazény).
- **Vady:** úplnost neznámá (kontejnery, stojany). Oficiální vrstvy kontejnerů geoportál
  neexportuje.
- **Co chtít od města:** zapnout export vrstev geoportálu (odpady, kontejnery, sběrné dvory).

## Ulice a obvody

RÚIAN přes [prohlížecí službu ČÚZK](https://ags.cuzk.gov.cz/arcgis/rest/services/RUIAN/Prohlizeci_sluzba_nad_daty_RUIAN/MapServer):
ulice města s geometrií (`ulice-update`, cache `ruian_cache`) a hranice obvodů. Licence ČÚZK
s uvedením zdroje.

## Mapové podklady

`src/petka/web/static/map/style.json` a výřez `pardubice.pmtiles` z OSM a Protomaps, ortofoto
ČÚZK. Datum výřezu nikde uvedené není.

## Knihovna

- **Odkud:** měsíční statistika, kterou si vede Knihovna MO Pardubice V (ul. Josefa Ressla,
  [stránka na pardubice.eu](https://www.pardubice.eu/knihovna-mo5)). Xls „1.1_Knihovna_statistika_do 2026“
  (list „Přehled“, roky 2022–2026) posílá knihovnice Filipovi e-mailem: 12. 10. 2026 do září, 1. 12. 2026
  do listopadu (úřední pošta, s přehledem akcí za listopad). Se zveřejněním souhlasí (2. 12. 2026). Soubor je v `data/knihovna/`, `petka knihovna-import <xls> --doruceno RRRR-MM-DD`
  z něj udělá `statistiky.csv` a `zdroj.json` (`src/petka/knihovna/source.py`). Stránka
  [/radnice/knihovna](https://otevrenapetka.cz/radnice/knihovna), data `/radnice/knihovna/data/statistiky.csv|json`
  a `/api/v1/knihovna/statistiky`. Nic se nestahuje, žádný job.
- **Jak čteme:** sloupec poznáme podle záhlaví, ne podle pořadí, protože se mezi roky liší. Neznámé
  záhlaví import zastaví. „x“ i prázdná buňka = `null` (knihovna číslo nevedla, nebo měsíc ještě
  neskončil); řádek „celkem“ nepřebíráme, součty počítáme z měsíců (pro 2025 sedí s tabulkou).
  Vlastní výklad, s knihovnou neověřený: „výpůjčky (sl.10)“ do roku 2025 bereme jako výpůjčky
  bez prodloužení, protože se s nimi sčítají druhy výpůjček stejně jako v roce 2026 „výpůjčky bez
  prolongace“; „registrovaní čtenáři“ za měsíc jsou nové i obnovené registrace (2026 „všichni
  registrovaní“ vedle „nových“). Čísla sloupců „sl.N“ v záhlaví odpovídají nejspíš ročnímu výkazu
  knihoven Kult (MK) 12-01 (neověřeno).
- **Vady:** bez pevného termínu, zatím jednou za měsíc nebo dva. Akce knihovna počítá od 10/2024 (kulturní
  od 2025), časopisy od 4/2025, on-line katalog od 3/2025 a jen jako součet od začátku roku.
  Únor 2022 chybí celý. Součet návštěv katalogu za listopad 2026 (4 399) je nižší než za říjen (6 936); bereme nejvyšší součet roku. Dva sloupce (vstupy do katalogu mimo knihovnu a do čtenářského konta)
  nejsou vyplněné nikdy.
- **Co chtít od knihovny:** stejnou tabulku každý měsíc nebo čtvrtletí, se stálými sloupci,
  a potvrdit náš výklad výpůjček a registrací.

## Ankety

Vlastní data Pětky (`/api/v1/ankety`), jeden hlas na zařízení.
