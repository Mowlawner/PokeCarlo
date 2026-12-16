"""Choice-lock model (bot/greedy.py `choice_lock`, protocol benchmarks/preregistered/choice_lock_protocol.md).

1. Choosing: with a Choice item, a move is charged next turn's lock regret against the current foe and its likely switch-ins.
2. Locked: staying carries the same charge, and switching compares against the locked move (not the best move)."""

from types import SimpleNamespace

import pytest

from teamfinder.bot import greedy
from teamfinder.formats import get_format

from .conftest import needs_showdown
from .test_bot_rules import make_view, mon, option

pytestmark = needs_showdown

SCARF_CHOMP = """Garchomp @ Choice Scarf
Ability: Rough Skin
EVs: 2 HP / 32 Atk / 32 Spe
Jolly Nature
- Earthquake
- Dragon Claw
- Stone Edge
- Fire Fang"""
KINGAMBIT = """Kingambit @ Leftovers
Ability: Defiant
EVs: 32 HP / 32 Atk / 2 Def
Adamant Nature
- Kowtow Cleave
- Iron Head
- Sucker Punch
- Protect"""
GYARADOS = """Gyarados @ Leftovers
Ability: Intimidate
EVs: 32 HP / 32 Atk / 2 Def
Adamant Nature
- Waterfall
- Bounce
- Dragon Dance
- Protect"""
QUAQ = """Quaquaval @ Choice Scarf
Ability: Moxie
EVs: 2 HP / 32 Atk / 32 Spe
Adamant Nature
- Aqua Step
- Close Combat
- Flip Turn
- Ice Spinner"""


@pytest.fixture(scope="module")
def ctx():
    from teamfinder.battle import policy_context
    return policy_context(get_format("singles-md"))


@pytest.fixture(scope="module")
def on(ctx):
    from teamfinder.battle import make_policy
    return make_policy("search-d1-allystay-choice", ctx, 1)


@pytest.fixture(scope="module")
def off(ctx):
    from teamfinder.battle import make_policy
    return make_policy("search-d1-allystay-nochoice", ctx, 1)


def view(ctx, me_text, foe_text, *, foe_bench=(), my_bench=(), item=None):
    me = mon(ctx.dex, me_text, mine=True, slot=0, item=item)
    v = make_view(ctx, [me], [mon(ctx.dex, foe_text, mine=False, slot=0)],
                  bench=[mon(ctx.dex, t, mine=True, slot=None) for t in my_bench])
    v.opp_bench = [mon(ctx.dex, t, mine=False, slot=None) for t in foe_bench]
    for b in v.opp_bench:
        v._speeds(b, False)
    return v


# ---- 1. choosing a move is a commitment ----------------------------------------------------------------

def test_lock_regret_counts_the_switch_in_that_walls_the_move(ctx, on):
    alone = view(ctx, SCARF_CHOMP, KINGAMBIT)
    assert on._lock_regret(alone, 0, "earthquake", False, 0.0) == pytest.approx(0.0)   # best move into the only foe
    assert on._lock_regret(alone, 0, "dragonclaw", False, 0.0) > 0.0
    walled = view(ctx, SCARF_CHOMP, KINGAMBIT, foe_bench=(GYARADOS,))                  # Gyarados is immune to Earthquake
    eq = on._lock_regret(walled, 0, "earthquake", False, 0.0)
    assert eq > 0.0
    # a KO this turn brings a replacement in for sure: the bench share of the regret grows
    assert on._lock_regret(walled, 0, "earthquake", False, 1.0) > eq


def test_choice_holder_move_options_are_charged_and_others_are_not(ctx, on, off):
    v = view(ctx, SCARF_CHOMP, KINGAMBIT, foe_bench=(GYARADOS,))
    eq_on, eq_off = option(on, v, 0, "earthquake", 0), option(off, v, 0, "earthquake", 0)
    cost = eq_off.misc - eq_on.misc
    assert 0.0 < cost <= greedy.LOCK_EXIT + 1e-9
    assert eq_on.dmg == eq_off.dmg                          # this turn's damage is unchanged; only the commitment is priced
    lo = view(ctx, SCARF_CHOMP, KINGAMBIT, foe_bench=(GYARADOS,), item="Life Orb")
    assert option(on, lo, 0, "earthquake", 0).misc == pytest.approx(option(off, lo, 0, "earthquake", 0).misc)


def test_lock_charge_is_capped_at_the_exit_cost(ctx, on, off):
    v = view(ctx, SCARF_CHOMP, GYARADOS, foe_bench=(GYARADOS,))      # Earthquake does nothing to anything in front of us
    cost = option(off, v, 0, "earthquake", 0).misc - option(on, v, 0, "earthquake", 0).misc
    assert on._lock_regret(v, 0, "earthquake", False, 0.0) > greedy.LOCK_EXIT
    assert cost <= greedy.LOCK_EXIT + 1e-9 and cost > 0.5 * greedy.LOCK_EXIT


def test_pivot_with_a_teammate_carries_no_lock(ctx, on, off):
    with_bench = view(ctx, QUAQ, KINGAMBIT, foe_bench=(GYARADOS,), my_bench=(SCARF_CHOMP,))
    assert option(on, with_bench, 0, "flipturn", 0).misc == pytest.approx(option(off, with_bench, 0, "flipturn", 0).misc)
    alone = view(ctx, QUAQ, KINGAMBIT, foe_bench=(GYARADOS,))         # last Pokemon: Flip Turn locks like any move
    assert option(on, alone, 0, "flipturn", 0).misc < option(off, alone, 0, "flipturn", 0).misc


# ---- 2. already locked: stay or switch -------------------------------------------------------------------

def test_locked_move_detection(ctx, on, off):
    me = mon(ctx.dex, SCARF_CHOMP, mine=True, slot=0)
    one = [SimpleNamespace(id="earthquake")]
    assert on._locked_move(me, one) == "earthquake"
    assert on._locked_move(me, one + [SimpleNamespace(id="dragonclaw")]) is None    # not locked yet: every move offered
    assert off._locked_move(me, one) is None
    lo = mon(ctx.dex, SCARF_CHOMP, mine=True, slot=0, item="Life Orb")
    assert on._locked_move(lo, one) is None


def test_switching_out_of_a_bad_lock_compares_against_the_locked_move(ctx, on):
    v = view(ctx, SCARF_CHOMP, GYARADOS, my_bench=(QUAQ,))
    threats = on._threats(v)
    probs = on._target_probs(v, threats)
    sw = v.my_bench[0].poke
    free = on._switch_value(v, threats, probs, 0, sw)
    stuck = on._switch_value(v, threats, probs, 0, sw, locked="earthquake")
    assert stuck > free                                    # locked into a move Gyarados is immune to: our damage is 0, not Stone Edge's
    good = on._switch_value(v, threats, probs, 0, sw, locked="stoneedge")
    assert good == pytest.approx(free)                     # locked into the best move: no change


def test_staying_in_a_bad_lock_is_charged(ctx, on, off):
    v = view(ctx, SCARF_CHOMP, GYARADOS, my_bench=(QUAQ,))
    # locked into Earthquake: the stay option costs next turn's lock regret on top of this turn's zero damage
    assert option(on, v, 0, "earthquake", 0).misc < option(off, v, 0, "earthquake", 0).misc
    assert option(on, v, 0, "stoneedge", 0).misc == pytest.approx(option(off, v, 0, "stoneedge", 0).misc)


def test_defaults_singles_on_doubles_off(ctx):
    """Singles: passed benchmarks/preregistered/choice_lock_power_protocol.md. Doubles: no passing doubles test yet."""
    from teamfinder.battle import make_policy
    assert greedy.CHOICE_LOCK_DEFAULT == {"singles": True, "doubles": False}
    assert make_policy("search-d1-allystay", ctx, 1)._choice_lock_on() is True
    assert make_policy("search-d1-allystay-nochoice", ctx, 1)._choice_lock_on() is False
