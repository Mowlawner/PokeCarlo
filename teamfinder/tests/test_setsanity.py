"""Set sanity: the validator flags nonsense sets and the repair fixes them without touching fixed sets."""

from __future__ import annotations

import random

from teamfinder import setsanity as ss
from teamfinder.teams import PokemonSet


def pset(species, moves, nature, evs, item="Leftovers", ability=None):
    return PokemonSet(species=species, moves=tuple(moves), ability=ability, item=item, nature=nature, evs=tuple(evs), level=50)


def codes(s, dex):
    return {c for c, _ in ss.check_set(s, dex)}


def test_swampert_physical_with_spa_points(dex_md):
    s = pset("Swampert", ["Stone Edge", "Rock Slide", "Dig", "Superpower"], "Adamant", (32, 0, 0, 32, 0, 2))
    assert "wasted-points" in codes(s, dex_md)
    r = ss.repair_set(s, dex_md, random.Random(0))
    assert r.evs[3] == 0 and r.evs[1] == 32 and sum(r.evs) == sum(s.evs) and not codes(r, dex_md)


def test_garchomp_points_on_the_minor_stat(dex_md):
    s = pset("Garchomp", ["Rock Slide", "Poison Jab", "Power Gem", "Brutal Swing"], "Impish", (0, 0, 32, 32, 2, 0))
    assert "points-on-minor-stat" in codes(s, dex_md)
    r = ss.repair_set(s, dex_md, random.Random(0))
    assert r.evs[1] == 32 and r.evs[3] == 0 and not codes(r, dex_md)


def test_fast_attacker_with_speed_dropping_nature_and_bad_moves(dex_md):
    s = pset("Aerodactyl", ["Rock Slide", "Swagger", "Wide Guard", "Dual Wingbeat"], "Quiet", (2, 32, 0, 0, 0, 32), "Focus Sash")
    assert {"bad-move", "slow-nature", "nature-raises-unused"} <= codes(s, dex_md)
    r = ss.repair_set(s, dex_md, random.Random(0))
    assert "Swagger" not in r.moves and r.nature == "Adamant" and not codes(r, dex_md)
    k = pset("Kommo-o", ["X-Scissor", "Double-Edge", "Stealth Rock", "Facade"], "Relaxed", (32, 0, 2, 0, 0, 32), "Sitrus Berry")
    r = ss.repair_set(k, dex_md, random.Random(0))
    assert "Stealth Rock" not in r.moves and not codes(r, dex_md)
    assert all(dex_md.moves[ss.to_id(m)]["category"] != "Special" for m in r.moves)   # a physical set stays physical


def test_trick_room_set_keeps_its_minus_speed_nature(dex_md):
    s = pset("Hatterene", ["Psychic", "Dazzling Gleam", "Trick Room", "Protect"], "Quiet", (32, 0, 2, 32, 0, 0))
    assert not codes(s, dex_md)
    assert ss.repair_set(s, dex_md, random.Random(0)) is s


def test_protected_moves_survive(dex_md):
    s = pset("Aerodactyl", ["Rock Slide", "Swagger", "Wide Guard", "Dual Wingbeat"], "Adamant", (2, 32, 0, 0, 0, 32))
    assert "Swagger" in ss.repair_set(s, dex_md, random.Random(0), protected_moves=frozenset({"swagger"})).moves


def test_item_repair_swaps_untriggerable_items(dex_md):
    from teamfinder.teams import Team
    g = pset("Grimmsnarl", ["Foul Play", "Ice Punch", "Bite", "Rest"], "Careful", (32, 32, 2, 0, 0, 0), "Light Clay")
    t = Team((g,), name="t", format=dex_md.format.id)
    assert any(c == "item-cannot-trigger" for c, _ in ss.check_team(t, dex_md))
    out = ss.repair_items([g], [0], dex_md, {0: {"Light Clay": 0.9, "Leftovers": 0.1}})
    assert out[0].item == "Leftovers"
    keep = ss.repair_items([g], [0], dex_md, {0: {"Leftovers": 1.0}}, protected_items=frozenset({"lightclay"}))
    assert keep[0].item == "Light Clay"


def test_uninvested_attack_is_an_advisory_only(dex_md):
    s = pset("Kommo-o", ["X-Scissor", "Double-Edge", "Protect", "Facade"], "Impish", (32, 0, 2, 0, 0, 32))
    assert [c for c, _ in ss.advisories(s, dex_md)] == ["uninvested-attack"]
    assert not codes(s, dex_md)                                   # not a problem the generator repairs
    assert ss.repair_set(s, dex_md, random.Random(0)) == s        # and never auto-fixed
    assert not ss.advisories(pset("Kommo-o", ["X-Scissor", "Facade"], "Adamant", (32, 0, 2, 0, 0, 32)), dex_md)
    assert not ss.advisories(pset("Kommo-o", ["X-Scissor", "Facade"], "Impish", (32, 20, 2, 0, 0, 12)), dex_md)
