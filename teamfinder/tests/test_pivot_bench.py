"""The pivot bonus (U-turn / Flip Turn / Volt Switch) only counts when a teammate is left to pivot to.

Found in the Choice-item audit (results/2026-12-15-speed-scorer.md): a Choice Scarf Quaquaval that was our last Pokemon picked
Flip Turn on the +0.05 pivot bonus when every move KO'd, then stayed locked into a resisted 60 BP move."""

import pytest

from teamfinder.formats import get_format

from .conftest import needs_showdown
from .test_bot_rules import GARCHOMP, make_view, mon

pytestmark = needs_showdown

QUAQUAVAL = """Quaquaval @ Choice Scarf
Ability: Moxie
EVs: 2 HP / 32 Atk / 32 Spe
Adamant Nature
- Aqua Step
- Close Combat
- Flip Turn
- Ice Spinner"""
CHARIZARD = """Charizard @ Charizardite Y
Ability: Blaze
EVs: 32 HP / 20 Def / 13 SpA / 1 Spe
Modest Nature
- Solar Beam
- Flamethrower
- Weather Ball
- Dragon Pulse"""


@pytest.fixture(scope="module")
def ctx():
    from teamfinder.battle import policy_context
    return policy_context(get_format("singles-md"))


def extras(ctx, bench_texts, bench_hp=1.0):
    from teamfinder.battle import make_policy
    pol = make_policy("search-d1-allystay", ctx, 1)
    bench = [mon(ctx.dex, t, mine=True, slot=None, hp_frac=bench_hp) for t in bench_texts]
    v = make_view(ctx, [mon(ctx.dex, QUAQUAVAL, mine=True, slot=0)], [mon(ctx.dex, GARCHOMP, mine=False, slot=0)], bench=bench)
    v.battle.opponent_team = {}
    v.opp_bench = []
    ft, step = ctx.dex.moves["flipturn"], ctx.dex.moves["aquastep"]
    return (pol._damaging_extras(v, 0, ft, [0], False, 1.0, {0: 1.0}, None),
            pol._damaging_extras(v, 0, step, [0], False, 1.0, {0: 1.0}, None))


def test_flip_turn_pivot_bonus_needs_a_teammate(ctx):
    with_bench, _ = extras(ctx, (CHARIZARD,))
    alone, _ = extras(ctx, ())
    assert with_bench - alone == pytest.approx(0.05)


def test_last_pokemon_flip_turn_gets_no_pivot_edge(ctx):
    ft, step = extras(ctx, ())
    # Aqua Step's own extras (Speed boost) are unchanged; Flip Turn no longer carries a pivot bonus over them
    assert ft <= step
