"""Commands of the rozpočet section (`petka rozpocet-…`)."""

import json
import sys

from ..section import Command


def _args(p) -> None:
    from .. import obvody
    p.add_argument("--unit", default=obvody.DEFAULT.id, metavar="mo5|mmp|all")
    p.add_argument("years", nargs="*", type=int, metavar="ROK")


def update(a) -> int:
    from . import jobs, source
    units = list(source.UNITS) if a.unit == "all" else [a.unit]
    if any(u not in source.UNITS for u in units):
        print(f"unknown unit, use one of: {', '.join(source.UNITS)}, all", file=sys.stderr)
        return 2
    report = jobs.update(units, a.years or None)
    print(json.dumps(report, ensure_ascii=False, indent=1, default=str))
    return 1 if report["failures"] else 0


def kapitoly_import(a) -> int:
    from . import kapitoly
    data = kapitoly.parse(a.file)
    if not data["year"]:
        print("no year in the sheet headers (Aktuální rozpočet na r. RRRR)", file=sys.stderr)
        return 2
    for w in kapitoly.check(data):
        print("warning:", w, file=sys.stderr)
    print(kapitoly.save(data))
    return 0


COMMANDS = [
    Command("rozpocet-update",
            "download the city's rozklikávací rozpočet (GORDIC) for the unit's due years (or the given "
            "ones) and replace changed years (idempotent)", update, _args),
    Command("rozpocet-kapitoly",
            "import a monthly Čerpání rozpočtu (.xls from the ekonomický odbor) as the year's kapitoly "
            "and závazné ukazatele, into data/rozpocet/kapitoly/<rok>.json",
            kapitoly_import, lambda p: p.add_argument("file", metavar="SOUBOR.xls")),
]
