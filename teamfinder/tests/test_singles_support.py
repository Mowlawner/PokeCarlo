"""Singles-specific support weights (bot/greedy.py SINGLES_SUPPORT_*, protocol benchmarks/preregistered/singles_support_protocol.md).

The weights are opt-in (`singles_support`), singles only, replace exactly four entries, and leave every other support value alone."""

import pytest

from teamfinder.battle import make_policy, policy_context
from teamfinder.bot import greedy
from teamfinder.formats import get_format

from .conftest import needs_showdown
from .test_bot_rules import make_view, mon

pytestmark = needs_showdown

KANGA = """Kangaskhan @ Kangaskhanite
Ability: Scrappy
EVs: 32 HP / 32 Atk / 2 Spe
Adamant Nature
- Fake Out
- Double-Edge
- Sucker Punch
- Earthquake"""
GYARADOS = """Gyarados @ Leftovers
Ability: Intimidate
EVs: 32 HP / 32 Atk / 2 Spe
Adamant Nature
- Waterfall
- Dragon Dance
- Earthquake
- Protect"""
NINETALES = """Ninetales-Alola @ Light Clay
Ability: Snow Warning
EVs: 32 HP / 32 SpA / 2 Spe
Timid Nature
- Aurora Veil
- Blizzard
- Moonblast
- Protect"""
MIMIKYU_TR = """Mimikyu @ Life Orb
Ability: Disguise
EVs: 31 HP / 30 Atk / 5 Def
Brave Nature
- Trick Room
- Play Rough
- Shadow Sneak
- Shadow Claw"""
SNORLAX = """Snorlax @ Leftovers
Ability: Thick Fat
EVs: 32 HP / 32 Atk / 2 Def
Adamant Nature
- Body Slam
- Rest
- Sleep Talk
- Protect"""


@pytest.fixture(scope="module")
def sctx():
    return policy_context(get_format("singles-md"))


def support(pol, ctx, text):
    return pol._support_value(mon(ctx.dex, text, mine=True, slot=None))


def test_off_by_default_and_values_unchanged(sctx):
    pol = make_policy("search-d1-allystay", sctx, 1)
    assert pol.singles_support is False
    assert support(pol, sctx, KANGA) == pytest.approx(greedy.SUPPORT_MOVES["fakeout"])
    assert support(pol, sctx, GYARADOS) == pytest.approx(greedy.SUPPORT_ABILITIES["intimidate"])


def test_singles_weights_replace_only_the_four_entries(sctx):
    pol = make_policy("search-d1-allystay-sgsupport", sctx, 1)
    assert pol.singles_support and pol._revenge_weight() == 0.0
    assert support(pol, sctx, KANGA) == pytest.approx(greedy.SINGLES_SUPPORT_MOVES["fakeout"])
    assert support(pol, sctx, GYARADOS) == pytest.approx(greedy.SINGLES_SUPPORT_ABILITIES["intimidate"])
    assert support(pol, sctx, NINETALES) == pytest.approx(greedy.SINGLES_SUPPORT_MOVES["auroraveil"])
    assert support(pol, sctx, MIMIKYU_TR) == pytest.approx(greedy.SINGLES_SUPPORT_MOVES["trickroom"])
    assert support(pol, sctx, SNORLAX) == 0.0
    assert set(greedy.SINGLES_SUPPORT_MOVES) == {"fakeout", "auroraveil", "trickroom"}
    assert set(greedy.SINGLES_SUPPORT_ABILITIES) == {"intimidate"}


def test_other_support_values_stay_doubles_values(sctx):
    for k in greedy.SINGLES_SUPPORT_MOVES:
        assert k in greedy.SUPPORT_MOVES                     # an override, never a new entry
    assert "intimidate" in greedy.SUPPORT_ABILITIES
    # the doubles tables themselves are untouched
    assert greedy.SUPPORT_MOVES["fakeout"] == 0.15 and greedy.SUPPORT_MOVES["trickroom"] == 0.15
    assert greedy.SUPPORT_MOVES["auroraveil"] == 0.12 and greedy.SUPPORT_ABILITIES["intimidate"] == 0.15


def test_doubles_ignores_the_option():
    dctx = policy_context(get_format("doubles-mc"))
    pol = make_policy("search-d1-allystay-sgsupport", dctx, 1)
    assert support(pol, dctx, KANGA) == pytest.approx(greedy.SUPPORT_MOVES["fakeout"])
    assert support(pol, dctx, GYARADOS) == pytest.approx(greedy.SUPPORT_ABILITIES["intimidate"])


def test_weights_are_in_the_preregistered_range():
    vals = list(greedy.SINGLES_SUPPORT_MOVES.values()) + list(greedy.SINGLES_SUPPORT_ABILITIES.values())
    assert all(0.0 <= v <= 0.30 and round(v, 2) == v for v in vals)       # the rule: clip(round(v, 2), 0, 0.30)


def test_slow_matchup_flag():
    """The stall watchdog (evaluate.is_slow_matchup): a matchup far above the arm's median and the absolute floor."""
    from teamfinder.evaluate import is_slow_matchup
    normal = [1.0, 1.2, 1.1, 1.3, 1.2, 1.0]
    assert not is_slow_matchup(3.0, normal)               # 3x the median, under the floor
    assert not is_slow_matchup(25.0, normal[:3])           # too little history to judge
    assert is_slow_matchup(25.0, normal)                   # 20x the median and above the floor
    assert not is_slow_matchup(25.0, [3.0] * 6)            # a uniformly slow arm (slow machine) is not a stall
