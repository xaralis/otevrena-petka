"""Starosta, místostarosta a radní z config/usneseni/funkce.yaml."""

from petka.usneseni import members
from petka.usneseni.web import role_name


def test_roles_name_members_of_the_registry():
    regs, terms = members.registry()
    by_id = {t.id: t for t in terms}
    for term, ms in members.roles().items():
        assert term in by_id, term
        for mid in ms:
            assert mid in by_id[term].lists, (term, mid)


def test_board_2026_has_five():
    r = members.roles()["2026-2030"]
    assert list(r.values()).count("starosta") == 1
    assert list(r.values()).count("mistostarosta") == 1
    assert len(r) == 5


def test_role_name():
    assert role_name({"name": "Ing. Filip Vařecha", "role": "starosta"}) == "starosta"
    assert role_name({"name": "Ing. Jana Nováková", "role": "mistostarosta"}) == "místostarostka"
    assert role_name({"name": "Matěj Slanař", "role": "mistostarosta"}) == "místostarosta"
    assert role_name({"name": "Vojtěch Zigmund", "role": "rada"}) == "v radě"
    assert role_name({"name": "Petr Novák", "role": None, "in_rada": True}) == "v radě"
    assert role_name({"role": "mistostarosta", "in_rada": True}, "Ing. Jana Nováková") == "místostarostka"
