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


# ---- dead items and off-role moves (the finalists' leftovers: Leek, Hyper Beam, Wood Hammer, Normal Gem) -----------------------

def team_of(*sets):
    from teamfinder.teams import Team
    return Team(tuple(sets), name="t", format="gen9championsvgc2026regmd")


def test_dead_items_are_flagged(dex_md):
    from teamfinder.deadweight import unusable_items
    leek = pset("Abomasnow", ["Facade", "Ice Punch", "Solar Beam", "Body Slam"], "Hasty", (0, 2, 0, 0, 32, 32), "Leek")
    gem = pset("Sneasler", ["Close Combat", "Dire Claw", "Swords Dance", "Throat Chop"], "Adamant", (14, 10, 29, 0, 0, 13), "Normal Gem")
    seed = pset("Hippowdon", ["Earth Power", "Rock Tomb", "Bite", "Crunch"], "Impish", (32, 0, 17, 0, 17, 0), "Metal Coat")
    ok = pset("Sneasler", ["Close Combat", "Fake Out", "Swords Dance", "Throat Chop"], "Adamant", (14, 10, 29, 0, 0, 13), "Fighting Gem")
    flagged = {sp for sp, _, _ in unusable_items(team_of(leek, gem, seed), dex_md)}
    assert flagged == {"Abomasnow", "Sneasler", "Hippowdon"}
    assert not unusable_items(team_of(ok), dex_md)


def test_junk_and_off_role_moves(dex_md):
    rose = pset("Roserade", ["Petal Dance", "Leaf Storm", "Hyper Beam", "Uproar"], "Timid", (2, 0, 0, 32, 0, 32), "Sitrus Berry")
    assert {m for m in ss.bad_moves(rose, dex_md)} == {"Hyper Beam", "Uproar"}
    mimi = pset("Mimikyu", ["Play Rough", "Shadow Sneak", "Wood Hammer", "Shadow Claw"], "Adamant", (31, 30, 5, 0, 0, 0), "Life Orb")
    assert ss.off_role_moves(mimi, dex_md) == ["Wood Hammer"]
    pivot = pset("Greninja", ["Ice Beam", "Dark Pulse", "Flip Turn", "Water Shuriken"], "Timid", (7, 0, 0, 32, 0, 27), "Focus Sash")
    assert ss.off_role_moves(pivot, dex_md) == []        # a pivot / priority move on the wrong stat is utility, not junk
    r = ss.repair_set(mimi, dex_md, random.Random(0))
    assert "Wood Hammer" not in r.moves


def test_choice_item_on_the_minor_stat(dex_md):
    s = pset("Decidueye", ["Pluck", "Air Slash", "Grassy Glide", "Knock Off"], "Adamant", (2, 32, 0, 0, 0, 32), "Choice Specs")
    assert "item-mismatch" in codes(s, dex_md)
