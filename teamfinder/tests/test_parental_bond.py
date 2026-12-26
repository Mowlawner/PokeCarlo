"""Parental Bond (Mega Kangaskhan) and Focus Sash / Sturdy in the damage calc (2026-12-26 rules correction).

Champions rule (Showdown data/mods/champions/scripts.ts): the second hit's base damage is modified by 0.25 after the +2,
before weather / crit / roll / STAB / type. `calc.damage` reports both hits as totals and keeps the pairs for KO chances.
"""
import pytest

from teamfinder import calc
from teamfinder.calc import CalcField, DamageResult, calc_rules, damage, mon_from_set, parental_bond_applies
from teamfinder.teams import parse_set

from .conftest import needs_showdown

KANGA = parse_set("""Kangaskhan @ Kangaskhanite
Ability: Scrappy
EVs: 2 HP / 32 Atk / 32 Spe
Jolly Nature
- Body Slam
- Earthquake
- Sucker Punch
- Fake Out""")
WEAVILE = parse_set("""Weavile @ Life Orb
Ability: Pressure
EVs: 32 Atk / 2 SpD / 32 Spe
Jolly Nature
- Knock Off""")
CHANDELURE = parse_set("""Chandelure @ Focus Sash
Ability: Flash Fire
EVs: 2 HP / 32 SpA / 32 Spe
Timid Nature
- Shadow Ball""")
MIMIKYU = parse_set("""Mimikyu @ Expert Belt
Ability: Disguise
EVs: 2 HP / 32 Atk / 32 Spe
Adamant Nature
- Play Rough""")
SKARMORY = parse_set("""Skarmory @ Leftovers
Ability: Sturdy
EVs: 32 HP / 32 Def / 2 SpD
Impish Nature
- Brave Bird""")
GARCHOMP = parse_set("""Garchomp @ Choice Band
Ability: Rough Skin
EVs: 2 HP / 32 Atk / 32 Spe
Jolly Nature
- Earthquake""")

SINGLES = CalcField(doubles=False)


@pytest.fixture(scope="module")
def dex():
    from teamfinder.dex import Dex
    return Dex.load("gen9championsbssregmd")


def kanga(dex):
    return mon_from_set(dex, KANGA, mega=True)


def test_mega_kangaskhan_has_parental_bond(dex):
    assert kanga(dex).ability == "parentalbond"
    assert mon_from_set(dex, KANGA).ability == "scrappy"


def test_second_hit_is_a_quarter_and_rolls_are_totals(dex):
    res = damage(dex, kanga(dex), mon_from_set(dex, WEAVILE), "bodyslam", SINGLES)
    assert res.pb is not None and res.hits == 1
    r1, r2 = res.pb
    assert res.rolls == [a + b for a, b in zip(r1, r2)]
    for a, b in zip(r1, r2):
        assert 0.2 * a <= b <= 0.3 * a + 1
    with calc_rules(frozenset({"pb"})):           # the old rules: one hit
        old = damage(dex, kanga(dex), mon_from_set(dex, WEAVILE), "bodyslam", SINGLES)
    assert old.pb is None and old.rolls == r1


def test_ko_chance_convolves_both_hits():
    res = DamageResult([15, 12], "Normal", pb=([10, 8], [5, 4]))
    # pairs: 15, 14, 13, 12 -> from 13 HP: 3 of 4 KO
    assert res.ko_chance(13) == 0.75
    assert res.ko_chance(16) == 0.0
    assert res.ko_chance(12) == 1.0


def test_focus_sash_and_sturdy_stop_one_hit_but_not_parental_bond(dex):
    chand = mon_from_set(dex, CHANDELURE)
    band_chomp = mon_from_set(dex, GARCHOMP)
    single = damage(dex, band_chomp, chand, "earthquake", SINGLES)
    assert min(single.rolls) >= chand.max_hp and single.endure_hp == chand.max_hp
    assert single.ko_chance(chand.max_hp) == 0.0            # Sash at full HP
    assert single.ko_chance(chand.max_hp - 1) == 1.0        # not at full HP: no Sash
    with calc_rules(frozenset({"endure"})):
        assert single.ko_chance(chand.max_hp) == 1.0        # the old rules ignore the Sash
    pb = damage(dex, kanga(dex), chand, "earthquake", SINGLES)
    assert pb.ko_chance(chand.max_hp) == 1.0                # hit 1 leaves 1 HP, hit 2 finishes
    skarm = mon_from_set(dex, SKARMORY)
    assert damage(dex, kanga(dex), skarm, "bodyslam", SINGLES).endure_hp == skarm.max_hp   # Sturdy


def test_mold_breaker_ignores_sturdy_not_sash(dex):
    skarm, chand = mon_from_set(dex, SKARMORY), mon_from_set(dex, CHANDELURE)
    a = mon_from_set(dex, GARCHOMP)
    assert damage(dex, a, skarm, "stoneedge", SINGLES).endure_hp == skarm.max_hp
    a.ability = "moldbreaker"
    assert damage(dex, a, skarm, "stoneedge", SINGLES).endure_hp == 0        # Sturdy broken
    assert damage(dex, a, chand, "earthquake", SINGLES).endure_hp == chand.max_hp   # an item: still there


def test_disguise_pops_on_the_first_hit_and_the_second_lands(dex):
    mimi = mon_from_set(dex, MIMIKYU)
    one = damage(dex, mon_from_set(dex, GARCHOMP), mimi, "earthquake", SINGLES)
    assert one.disguised and not one.pb_popped              # unchanged single-hit behaviour
    pb = damage(dex, kanga(dex), mimi, "bodyslam", SINGLES)  # Normal can't touch Ghost without Scrappy...
    assert not pb.rolls                                      # ...and Mega Kangaskhan has Parental Bond, not Scrappy
    pb = damage(dex, kanga(dex), mimi, "earthquake", SINGLES)
    assert pb.pb_popped and not pb.disguised and pb.pb is None
    chip = mimi.max_hp // 8
    busted = mimi.__class__(**{**mimi.__dict__, "species": "Mimikyu-Busted", "hp": mimi.max_hp - chip})
    second = calc._damage(dex, kanga(dex), busted, "earthquake", SINGLES, _pb_hit=2)
    assert pb.rolls == [chip + r for r in second.rolls]


@pytest.mark.parametrize("move,applies", [
    ("bodyslam", True), ("suckerpunch", True), ("fakeout", True), ("earthquake", True), ("seismictoss", True),
    ("explosion", False), ("endeavor", False), ("fling", False), ("finalgambit", False),   # noparentalbond
    ("solarbeam", False),                                                                   # charge
    ("bulletseed", False), ("doublehit", False),                                            # already multi-hit
    ("swordsdance", False),                                                                 # status
])
def test_which_moves_hit_twice(dex, move, applies):
    if move not in dex.moves:
        pytest.skip(f"{move} not in this dex")
    assert parental_bond_applies(dex.moves[move], "parentalbond") is applies
    assert parental_bond_applies(dex.moves[move], "scrappy") is False


def test_spread_hits_in_doubles_do_not_hit_twice(dex):
    assert parental_bond_applies(dex.moves["earthquake"], "parentalbond", spread=True) is False


def test_fixed_damage_hits_twice_in_full(dex):
    res = damage(dex, kanga(dex), mon_from_set(dex, WEAVILE), "seismictoss", SINGLES)
    assert set(res.rolls) == {100}


def test_contact_counts_two_hits(dex):
    # greedy's contact-recoil cost multiplies by the number of hits; Parental Bond contact moves count 2
    assert dex.moves["bodyslam"]["flags"].get("contact") and parental_bond_applies(dex.moves["bodyslam"], "parentalbond")


@needs_showdown
def test_calc_check_parental_bond_totals_match_showdown():
    from teamfinder.calccheck import run_check
    from teamfinder.dex import Dex
    from teamfinder.formats import get_format
    from teamfinder.pool import CandidatePool
    from teamfinder.stats import load_usage
    spec = get_format("singles-md")
    pool = CandidatePool.build(load_usage(spec), Dex.load(spec.sim_format))
    rep = run_check(pool, n=120, seed=3, parental_bond=True)
    assert rep.parental_bond > 80 and rep.rate == 1.0, rep.mismatches[:3]
