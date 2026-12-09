"""The portal's scheduled tasks. Each is a CronJob in deploy/cronjobs.yaml running
`usneseni beh <name>`; its schedule lives there (tests/test_deploy.py keeps the two in step).

`mezera` is the longest a task may go without a finished run before `hlidac` says it did not run:
the schedule's interval plus room for a slow run. `hlasit` is when a run notifies a person:
- "vzdy": after every run (what Filip watches: cards on the board, places without a position);
- "pozornost": when something needs a person, or on errors;
- "chyba": only on errors (frequent background jobs).
Errors and items that need a person always go to GlitchTip as well, whatever the rule.
"""

import datetime as dt
from dataclasses import dataclass

H = dt.timedelta(hours=1)
D = dt.timedelta(days=1)


@dataclass(frozen=True)
class Uloha:
    name: str                   # the CronJob's name
    prikaz: list[str]           # the command, as for `usneseni …`
    popis: str                  # how a notification calls it
    mezera: dt.timedelta
    hlasit: str = "chyba"       # vzdy | pozornost | chyba

    def hlasit_ted(self, ok: bool, pozornost: bool) -> bool:
        if not ok:
            return True
        return self.hlasit == "vzdy" or (self.hlasit == "pozornost" and pozornost)


ULOHY = [
    Uloha("update", ["update"], "Usnesení a hlasování", D + 2 * H, "pozornost"),
    Uloha("deska", ["deska-update"], "Úřední deska (stažení)", 3 * H),
    # overnight 18:23 → 7:23 is the longest gap
    Uloha("deska-karty", ["deska-auto"], "Úřední deska – karty pro lidi", 14 * H, "vzdy"),
    Uloha("doprava", ["doprava-update"], "Uzavírky", H),
    Uloha("cisteni", ["cisteni-update"], "Blokové čištění", D + 2 * H, "pozornost"),
    Uloha("parkovani", ["parkovani-update"], "Parkoviště", D + 2 * H),
    Uloha("mista", ["mista-update"], "Místa", D + 2 * H),
    Uloha("odpady", ["odpady-update"], "Separační dvory", D + 2 * H),
    Uloha("mista-doplnky", ["mista-doplnky"], "Místa – doplňky", 7 * D + 3 * H),
    Uloha("rozpocet", ["rozpocet-update"], "Rozpočet", D + 2 * H),
    Uloha("podnety", ["podnety-update"], "Podněty", 6 * H),
    Uloha("ulice", ["ulice-update"], "Ulice a obvody", 32 * D),
    Uloha("muj-prehled-push", ["muj-prehled-push"], "Můj přehled – upozornění", 12 * H),
]

BY_NAME = {u.name: u for u in ULOHY}
