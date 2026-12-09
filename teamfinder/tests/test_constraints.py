from dataclasses import replace

import pytest

from teamfinder.constraints import ConstraintError, Constraints, constraints_from_dict
from teamfinder.teams import parse_set

from .conftest import needs_showdown

pytestmark = needs_showdown


def test_fixtures_pass_default_constraints(sand, pest, dex_md):
    assert Constraints().check_team(sand, dex_md) == []
    assert Constraints().check_team(pest, dex_md) == []


def test_mega_counts(sand, pest, dex_md):
    assert sand.megas(dex_md) == ["Tyranitar-Mega", "Staraptor-Mega"]
    assert pest.megas(dex_md) == ["Pinsir-Mega", "Beedrill-Mega", "Dragonite-Mega"]


def test_min_megas_is_a_floor_not_a_cap(sand, pest, dex_md):
    c = Constraints(min_megas=3)
    assert c.check_team(pest, dex_md) == []
    assert any("min_megas" in p for p in c.check_team(sand, dex_md))
    assert Constraints(min_megas=1).check_team(pest, dex_md) == []   # 3 Megas is fine


def test_item_and_species_clause(sand, dex_md):
    dup_item = sand.with_set(1, replace(sand.sets[1], item="Life Orb"))     # Gholdengo already has it
    assert any("item clause" in p for p in Constraints().check_team(dup_item, dex_md))
    dup_species = sand.with_set(1, replace(sand.sets[0], item="Leftovers"))
    assert any("species clause" in p for p in Constraints().check_team(dup_species, dex_md))


def test_banned_and_required(sand, dex_md):
    assert any("banned move" in p for p in Constraints(banned_moves={"Tailwind"}).check_team(sand, dex_md))
    assert any("is banned" in p for p in Constraints(banned_species={"Tyranitar"}).check_team(sand, dex_md))
    # "Tyranitar-Mega" bans only the Mega; the sand team's Tyranitar holds its stone, so it is the Mega
    assert any("is banned" in p for p in Constraints(banned_species={"Tyranitar-Mega"}).check_team(sand, dex_md))
    assert Constraints(required_moves={"Rage Powder"}, required_items={"Focus Sash"}).check_team(sand, dex_md) == []
    assert any("required move" in p for p in Constraints(required_moves={"Fake Out"}).check_team(sand, dex_md))


def test_allowed_types(pest, dex_md):
    bug = Constraints(allowed_types={"Bug"})
    probs = bug.check_team(pest, dex_md)
    assert {p.split()[0] for p in probs} == {"Tsareena", "Clefable", "Empoleon", "Dragonite-Mega"}


def test_build_around_full_set(sand, dex_md):
    c = Constraints(build_around=(sand.sets[2],))
    assert c.check_team(sand, dex_md) == []
    other = replace(sand.sets[2], nature="Bold")
    assert any("build-around" in p for p in Constraints(build_around=(other,)).check_team(sand, dex_md))


def test_build_around_accepts_export_text(sand, dex_md):
    c = Constraints(build_around=(sand.sets[0].to_showdown(),))
    assert c.build_around_sets[0].key() == sand.sets[0].key()


def test_merge_is_at_least_as_strict():
    a = Constraints(exclude_top_n=3, banned_species={"Incineroar"}, allowed_types={"Normal", "Flying"})
    b = Constraints(exclude_top_n=5, min_megas=2, allowed_types={"Normal"})
    m = a.merge(b)
    assert (m.exclude_top_n, m.min_megas, m.allowed_types) == (5, 2, frozenset({"Normal"}))
    assert m.banned_species == {"Incineroar"}


def test_from_dict_rejects_unknown_keys():
    assert constraints_from_dict({"min_megas": 2}).min_megas == 2
    with pytest.raises(ConstraintError):
        constraints_from_dict({"max_megas": 1})


def test_parse_set_validation():
    with pytest.raises(ConstraintError):
        Constraints(type_forme="mega")
    assert parse_set("Ditto\n- Transform").moves == ("Transform",)
