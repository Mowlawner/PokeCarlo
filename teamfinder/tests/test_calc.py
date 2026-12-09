import pytest

from teamfinder.calc import CalcField, apply_mod, calc_stats, chain, damage, modify, mon_from_set
from teamfinder.teams import parse_set

from .conftest import needs_showdown

TTAR = parse_set("""Tyranitar @ Tyranitarite
Ability: Sand Stream
EVs: 18 HP / 16 Atk / 32 Spe
Jolly Nature
- Rock Slide""")
RAPTOR = parse_set("""Staraptor @ Staraptite
Ability: Intimidate
EVs: 29 HP / 1 Atk / 4 SpD / 32 Spe
Jolly Nature
- Brave Bird""")


def test_modifier_arithmetic():
    assert modify(100, 1.5) == 150
    assert modify(57, 0.75) == 43                 # pokeRound: .75 rounds down
    assert chain([(5324, 4096)]) == 5324          # Life Orb
    assert chain([0.5, (5324, 4096)]) == 2662
    assert apply_mod(200, 5324) == 260


def test_champions_stats():
    # server-reported stats for Adamant 32 HP / 32 Atk / 2 Spe Tyranitar in the smoke battle
    base = {"hp": 100, "atk": 134, "def": 110, "spa": 95, "spd": 100, "spe": 61}
    st = calc_stats(base, (32, 32, 0, 0, 0, 2), {"plus": "atk", "minus": "spa"})
    assert st == {"hp": 207, "atk": 204, "def": 130, "spa": 103, "spd": 120, "spe": 83}


@needs_showdown
def test_mega_tyranitar_rock_slide_matches_simulator(dex_md):
    # reference rolls taken from Showdown's getDamage (tools/bridge.js `calc`)
    a = mon_from_set(dex_md, TTAR, mega=True)
    d = mon_from_set(dex_md, RAPTOR)
    res = damage(dex_md, a, d, "rockslide", CalcField(weather="sandstorm"), spread=True)
    assert res.rolls == [168, 164, 162, 162, 158, 158, 156, 156, 152, 150, 150, 146, 146, 144, 144, 140]
    assert a.species == "Tyranitar-Mega" and a.stats["atk"] == 200


@needs_showdown
def test_immunities_and_blocks(dex_md):
    a = mon_from_set(dex_md, parse_set("Excadrill @ Focus Sash\nAbility: Sand Rush\nEVs: 32 Atk\n- High Horsepower"))
    flyer = mon_from_set(dex_md, RAPTOR)
    assert damage(dex_md, a, flyer, "highhorsepower", CalcField()).rolls == []
    rilla = mon_from_set(dex_md, parse_set("Rillaboom @ Miracle Seed\nAbility: Grassy Surge\n- Fake Out"))
    target = mon_from_set(dex_md, parse_set("Incineroar @ Sitrus Berry\nAbility: Intimidate\n- Fake Out"))
    assert damage(dex_md, rilla, target, "fakeout", CalcField(terrain="psychicterrain")).rolls == []
    assert damage(dex_md, rilla, target, "fakeout", CalcField()).rolls


@needs_showdown
@pytest.mark.parametrize("fmt,seed", [("doubles-md", 0), ("singles-md", 1)])
def test_calc_matches_simulator_on_usage_scenarios(fmt, seed):
    from teamfinder.calccheck import run_check
    from teamfinder.dex import Dex
    from teamfinder.formats import get_format
    from teamfinder.pool import CandidatePool
    from teamfinder.stats import UsageStats
    spec = get_format(fmt)
    pool = CandidatePool.build(UsageStats.load(spec.stats), Dex.load(spec.sim_format))
    rep = run_check(pool, n=1500, seed=seed)
    assert not rep.errors and rep.stats_mismatch == 0
    assert rep.rate >= 0.998, [s.describe() for s, _, _ in rep.mismatches[:5]]
