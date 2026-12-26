"""Singles hazards (bot/hazards.py): entry costs, setter and remover values."""

from types import SimpleNamespace

import pytest
from poke_env.battle import SideCondition

from teamfinder.bot import hazards
from teamfinder.formats import get_format

from .conftest import needs_showdown
from .test_bot_rules import GARCHOMP, KINGAMBIT, make_view, mon

pytestmark = needs_showdown

CHARIZARD = """Charizard @ Life Orb
Ability: Blaze
EVs: 2 HP / 32 SpA / 32 Spe
Timid Nature
- Flamethrower
- Air Slash
- Protect
- Roost"""
SKARM = """Skarmory @ Rocky Helmet
Ability: Sturdy
EVs: 32 HP / 2 Atk / 32 Def
Impish Nature
- Brave Bird
- Stealth Rock
- Roost
- Spikes"""


@pytest.fixture(scope="module")
def ctx():
    from teamfinder.battle import policy_context
    return policy_context(get_format("singles-md"))


def view_with(ctx, mine=(), theirs=(), me_text=KINGAMBIT, foe_text=GARCHOMP, bench_texts=()):
    v = make_view(ctx, [mon(ctx.dex, me_text, mine=True, slot=0)], [mon(ctx.dex, foe_text, mine=False, slot=0)],
                  bench=[mon(ctx.dex, t, mine=True, slot=None) for t in bench_texts])
    v.battle.side_conditions = dict.fromkeys(mine, 1)
    v.battle.opponent_side_conditions = dict.fromkeys(theirs, 1)
    v.battle.opponent_team = {}
    v.opp_bench = [mon(ctx.dex, GARCHOMP, mine=False, slot=None), mon(ctx.dex, KINGAMBIT, mine=False, slot=None)]
    return v


def test_stealth_rock_costs_a_fire_flyer_half(ctx):
    v = view_with(ctx, mine=(SideCondition.STEALTH_ROCK,), bench_texts=(CHARIZARD,))
    zard = v.my_bench[0]
    assert hazards.entry_cost(ctx.dex, v, zard, True) == pytest.approx(0.5)       # 4x weak: half the HP
    assert hazards.entry_cost(ctx.dex, v, v.me[0], True) == pytest.approx(0.0625)  # Kingambit (Dark/Steel) resists Rock


def test_spikes_skip_flyers_and_boots_skip_everything(ctx):
    v = view_with(ctx, bench_texts=(CHARIZARD,))
    v.battle.side_conditions = {SideCondition.SPIKES: 2}
    assert hazards.entry_cost(ctx.dex, v, v.my_bench[0], True) == 0.0
    assert hazards.entry_cost(ctx.dex, v, v.me[0], True) == pytest.approx(1 / 6)
    boots = view_with(ctx, bench_texts=(CHARIZARD.replace("Life Orb", "Heavy-Duty Boots"),))
    boots.battle.side_conditions = {SideCondition.STEALTH_ROCK: 1}
    assert hazards.entry_cost(ctx.dex, boots, boots.my_bench[0], True) == 0.0


def test_setter_value_needs_foes_left_and_stops_at_the_cap(ctx):
    v = view_with(ctx)
    assert hazards.setter_value(v, "stealthrock") > 0.1
    v.battle.opponent_side_conditions = {SideCondition.STEALTH_ROCK: 1}
    assert hazards.setter_value(v, "stealthrock") < 0
    v.opp_bench = []
    v.battle.opponent_side_conditions = {}
    assert hazards.setter_value(v, "stealthrock") == 0.0


def test_removal_value_follows_the_bench(ctx):
    clean = view_with(ctx, bench_texts=(CHARIZARD,))
    rocks = view_with(ctx, mine=(SideCondition.STEALTH_ROCK,), bench_texts=(CHARIZARD,))
    assert hazards.removal_value(ctx.dex, clean) == 0.0
    assert hazards.removal_value(ctx.dex, rocks) > 0.2


def test_switch_value_pays_the_rocks(ctx):
    from teamfinder.bot.greedy import GreedyPolicy
    p = GreedyPolicy(ctx.dex, ctx.prior, seed=0, temperature=0)
    clean = view_with(ctx, bench_texts=(CHARIZARD,))
    rocks = view_with(ctx, mine=(SideCondition.STEALTH_ROCK,), bench_texts=(CHARIZARD,))
    sw = clean.my_bench[0].poke
    th = p._threats(clean)
    pr = p._target_probs(clean, th)
    a = p._switch_value(clean, th, pr, 0, sw)
    th2 = p._threats(rocks)
    b = p._switch_value(rocks, th2, p._target_probs(rocks, th2), 0, rocks.my_bench[0].poke)
    assert a - b == pytest.approx(0.5, abs=0.01)


def test_nohazards_option_drops_the_entry_cost(ctx):
    """`~nohazards` (A/B switch, 2026-12-26): the switch-in no longer pays the rocks."""
    from teamfinder.battle import make_policy
    p = make_policy("greedy~nohazards", ctx, seed=0)
    assert p.hazard_model is False and make_policy("greedy", ctx, seed=0).hazard_model is True
    p.temperature = 0
    clean = view_with(ctx, bench_texts=(CHARIZARD,))
    rocks = view_with(ctx, mine=(SideCondition.STEALTH_ROCK,), bench_texts=(CHARIZARD,))
    th, th2 = p._threats(clean), p._threats(rocks)
    a = p._switch_value(clean, th, p._target_probs(clean, th), 0, clean.my_bench[0].poke)
    b = p._switch_value(rocks, th2, p._target_probs(rocks, th2), 0, rocks.my_bench[0].poke)
    assert a == pytest.approx(b)
