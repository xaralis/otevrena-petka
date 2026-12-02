"""Knihovna as a section of the portal (see petka.section): the monthly statistics of Knihovna
MO Pardubice V on the page /radnice/knihovna and as data (petka.knihovna.web), from files the
command `knihovna-import` makes out of the library's spreadsheet. Not listed on /prehled; in Data
a API (/data#knihovna)."""

from ..section import Section


def _routers() -> list:
    from . import web
    return [web.pages, web.api]


def _commands():
    from .cli import COMMANDS
    return COMMANDS


def _catalog() -> dict:
    from . import data
    rs = data.rows()
    return {"kn_cat": {"rows": len(rs), "first": rs[0]["rok"] if rs else None, "meta": data.meta()}}


SECTION = Section(
    "knihovna", "Knihovna", "Knihovna",
    "Kolik lidí chodí do knihovny a co si půjčují?", "live", listed=False,
    sources=[("Knihovna MO Pardubice V, měsíční statistika", "/radnice/knihovna")],
    routers=_routers, commands=_commands, catalog=_catalog,
)
