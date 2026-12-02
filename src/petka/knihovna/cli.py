"""Commands of the Knihovna section (`petka knihovna-…`)."""

import datetime as dt
import json
from pathlib import Path

from ..section import Command


def import_xls(a) -> int:
    """Turn the library's spreadsheet into data/knihovna/statistiky.csv and zdroj.json (both in
    git: the library sends a new version by e-mail, nothing to download)."""
    from . import data, source
    rows = source.read_xls(Path(a.soubor))
    data.ROOT.mkdir(parents=True, exist_ok=True)
    (data.ROOT / "statistiky.csv").write_text(source.to_csv(rows))
    last = rows[-1]
    meta = {"file": Path(a.soubor).name, "received": a.doruceno, "through": f"{last['rok']}-{last['mesic']:02d}",
            "imported": dt.date.today().isoformat()}
    (data.ROOT / "zdroj.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1) + "\n")
    print(json.dumps({"rows": len(rows), **meta}, ensure_ascii=False))
    return 0


def _args(p):
    p.add_argument("soubor", help="xls od knihovny (list „Přehled“)")
    p.add_argument("--doruceno", required=True, help="kdy knihovna soubor poslala, RRRR-MM-DD")


COMMANDS = [
    Command("knihovna-import", "read the library's monthly statistics from its xls into data/knihovna", import_xls, _args),
]
