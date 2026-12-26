"""Bring-rate tracking, dead-slot mutation and unusable-item flags."""

from __future__ import annotations

import random

from teamfinder import deadweight as dw
from teamfinder.teams import Team, parse_set

from .conftest import needs_showdown


def team(*texts):
    return Team([parse_set(t, scale="sp") for t in texts])


def mon(species, item, ability="Pressure", moves=("Protect",)):
    return f"{species} @ {item}\nAbility: {ability}\n" + "\n".join(f"- {m}" for m in moves)


def test_seed_without_a_setter_is_flagged_and_with_one_is_not():
    t = team(mon("Sneasler", "Psychic Seed", "Unburden"), mon("Garchomp", "Life Orb"))
    flags = dw.unusable_items(t)
    assert len(flags) == 1 and flags[0][:2] == ("Sneasler", "Psychic Seed") and "Unburden" in flags[0][2]
    ok = team(mon("Sneasler", "Psychic Seed", "Unburden"), mon("Indeedee-F", "Sitrus Berry", "Psychic Surge"))
    assert dw.unusable_items(ok) == []
    grass = team(mon("Scolipede", "Electric Seed"), mon("Rillaboom", "Miracle Seed", "Grassy Surge"))
    assert [f[0] for f in dw.unusable_items(grass)] == ["Scolipede"]      # Electric Seed needs Electric Terrain


def test_room_service_and_weather_rocks():
    assert dw.unusable_items(team(mon("Snorlax", "Room Service")))
    assert not dw.unusable_items(team(mon("Snorlax", "Room Service"), mon("Hatterene", "Sitrus Berry", moves=("Trick Room",))))
    assert dw.unusable_items(team(mon("Politoed", "Damp Rock", "Water Absorb", ("Protect",))))[0][1] == "Damp Rock"
    assert not dw.unusable_items(team(mon("Politoed", "Damp Rock", "Drizzle", ("Rain Dance",))))


def test_bring_rates_and_dead_slots():
    t = team(mon("Sneasler", "Leftovers"), mon("Garchomp", "Life Orb"), mon("Dragonite", "Leftovers"))
    brought = {"sneasler": 5, "garchomp": 90, "dragonite": 100}
    assert dw.bring_rates(t, brought, 100)["Sneasler"] == 0.05
    assert dw.dead_slots(t, brought, 100, 0.10) == [0]
    assert dw.dead_slots(t, brought, 10, 0.10) == []          # too few games to judge
    assert dw.dead_slots(t, brought, 100, 0.0) == []          # off


@needs_showdown
def test_mutation_targets_the_dead_slot():
    from teamfinder.battle import policy_context
    from teamfinder.formats import get_format
    from teamfinder.generator import TeamSampler
    ctx = policy_context(get_format("doubles-md"))
    sampler = TeamSampler(ctx.prior)
    rng = random.Random(3)
    base = sampler.sample(rng, name="base")
    for slot in (0, 4):
        for _ in range(4):
            child, desc = sampler.mutate(base, rng, kind="member", targets=[slot])
            gone = {s.species for s in base.sets} - {s.species for s in child.sets}
            assert base.sets[slot].species in gone, desc
