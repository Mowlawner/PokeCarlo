"""The search bot's one-turn simulator and policy plumbing (no battles, only the real dex and calc)."""

from types import SimpleNamespace

import pytest
from poke_env.battle import Field, SideCondition

from teamfinder.battle import POLICIES, make_policy
from teamfinder.bot.greedy import GreedyPolicy
from teamfinder.bot.search import SearchPolicy, Side, SimState

from .conftest import needs_showdown
from .test_bot_rules import (DRAGONITE, GARCHOMP, INDEEDEE, KINGAMBIT, SNEASLER, ctx, make_view, mon)  # noqa: F401
from .test_bot_archetypes import SLOW, SWEEPER, WALL

pytestmark = needs_showdown


@pytest.fixture(scope="module")
def sp(ctx):
    return SearchPolicy(ctx.dex, ctx.prior, seed=0, temperature=0)


def state(view, turn=3, fields=None):
    return SimState(Side(list(view.me), list(view.my_bench)), Side(list(view.opp), list(view.opp_bench)),
                    {}, dict(fields or {}), turn)


def opt(sp, view, slot, move, target, mega=False):
    threats = sp._threats(view)
    probs = sp._target_probs(view, threats)
    weights = {j: sp._foe_weight(view, threats, probs, j) for j, f in enumerate(view.opp) if f}
    o = sp._move_option(SimpleNamespace(battle_tag="sim"), view, slot, move, target, mega, threats, probs, weights)
    o.order = SimpleNamespace(move_target=target)
    return o


def idle(sp, view, slot):
    """Does nothing: the slot we do not care about."""
    return SimpleNamespace(kind="pass", move=None, mega=False, switch_to=None, misc=0.0,
                           order=SimpleNamespace(move_target=0))


def two(ctx, me, foes, bench_me=(), bench_foe=()):
    v = make_view(ctx, me, foes, bench=bench_me)
    v.opp_bench = list(bench_foe)
    return v


def test_policies_are_selectable_and_greedy_stays_default(ctx):
    assert {"greedy", "search", "search-d1", "search-minimax"} <= set(POLICIES)
    assert type(make_policy("greedy", ctx)) is GreedyPolicy
    s = make_policy("search", ctx, seed=1)
    assert isinstance(s, SearchPolicy) and isinstance(s, GreedyPolicy) and s.depth == 2 and s.top_ours == 5
    assert make_policy("search-d1", ctx).depth == 1 and make_policy("search-minimax", ctx).mode == "minimax"


def test_an_attack_lowers_hp_by_the_calc_mean_and_scores_for_us(ctx, sp):
    me = [mon(ctx.dex, GARCHOMP, mine=True, slot=0), mon(ctx.dex, SNEASLER, mine=True, slot=1)]
    foes = [mon(ctx.dex, WALL, mine=False, slot=0), mon(ctx.dex, WALL, mine=False, slot=1)]
    v = two(ctx, me, foes)
    s0 = state(v)
    s1, r = sp._step(s0, (opt(sp, v, 0, "dragonclaw", 1), idle(sp, v, 1)), (idle(sp, v, 0), idle(sp, v, 1)))
    expect = v.dmg(me[0], foes[0], "dragonclaw").mean
    lost = foes[0].calc.cur_hp - s1.b.active[0].calc.cur_hp
    assert lost == pytest.approx(expect, abs=2) or s1.b.active[0] is None
    assert r > 0 and s1.turn == 4


def test_protect_blocks_the_hit(ctx, sp):
    me = [mon(ctx.dex, GARCHOMP, mine=True, slot=0), mon(ctx.dex, DRAGONITE, mine=True, slot=1)]
    foes = [mon(ctx.dex, WALL, mine=False, slot=0), mon(ctx.dex, WALL, mine=False, slot=1)]
    v = two(ctx, me, foes)
    s1, _ = sp._step(state(v), (opt(sp, v, 0, "dragonclaw", 1), idle(sp, v, 1)),
                     (opt(sp, v, 0, "protect", 0), idle(sp, v, 1)))
    assert s1.b.active[0].calc.cur_hp == foes[0].calc.cur_hp
    assert s1.b.active[0].poke.protect_counter == 1                    # and the next Protect is likelier to fail


def test_the_faster_mon_can_ko_before_the_slower_one_moves(ctx, sp):
    frail = mon(ctx.dex, KINGAMBIT, mine=False, slot=0, hp_frac=0.05)
    me = [mon(ctx.dex, SNEASLER, mine=True, slot=0), mon(ctx.dex, DRAGONITE, mine=True, slot=1)]
    v = two(ctx, me, [frail, mon(ctx.dex, WALL, mine=False, slot=1)])
    s1, r = sp._step(state(v), (opt(sp, v, 0, "closecombat", 1), idle(sp, v, 1)),
                     (opt(sp, v, 0, "ironhead", 1), idle(sp, v, 1)))
    assert s1.b.active[0] is None                                       # KO'd first: Kingambit never hit back
    assert s1.a.active[0].calc.cur_hp == me[0].calc.cur_hp
    assert r > 0.5


def test_follow_me_redirects_a_single_target_move(ctx, sp):
    me = [mon(ctx.dex, KINGAMBIT, mine=True, slot=0), mon(ctx.dex, SNEASLER, mine=True, slot=1)]
    foes = [mon(ctx.dex, WALL, mine=False, slot=0), mon(ctx.dex, INDEEDEE, mine=False, slot=1)]
    v = two(ctx, me, foes)
    s1, _ = sp._step(state(v), (opt(sp, v, 0, "ironhead", 1), idle(sp, v, 1)),
                     (idle(sp, v, 0), opt(sp, v, 1, "followme", 0)))
    assert s1.b.active[0].calc.cur_hp == foes[0].calc.cur_hp           # aimed here, redirected there
    assert s1.b.active[1].calc.cur_hp < foes[1].calc.cur_hp


def test_trick_room_tailwind_and_their_timers(ctx, sp):
    me = [mon(ctx.dex, DRAGONITE, mine=True, slot=0), mon(ctx.dex, SNEASLER, mine=True, slot=1)]
    foes = [mon(ctx.dex, SLOW, mine=False, slot=0), mon(ctx.dex, SLOW, mine=False, slot=1)]
    v = two(ctx, me, foes)
    s1, _ = sp._step(state(v, turn=3), (opt(sp, v, 0, "tailwind", 0), idle(sp, v, 1)), (idle(sp, v, 0), idle(sp, v, 1)))
    assert s1.a.sc.get(SideCondition.TAILWIND) == 3
    for _ in range(3):                                                  # four turns including the first
        s1, _ = sp._step(s1, (idle(sp, v, 0), idle(sp, v, 1)), (idle(sp, v, 0), idle(sp, v, 1)))
    assert SideCondition.TAILWIND not in s1.a.sc
    tr = [mon(ctx.dex, DRAGONITE.replace("Tailwind", "Trick Room"), mine=True, slot=0), me[1]]
    v2 = two(ctx, tr, foes)
    s2, _ = sp._step(state(v2, turn=1), (opt(sp, v2, 0, "trickroom", 0), idle(sp, v2, 1)), (idle(sp, v2, 0), idle(sp, v2, 1)))
    assert s2.fields.get(Field.TRICK_ROOM) == 1
    s3, _ = sp._step(s2, (opt(sp, v2, 0, "trickroom", 0), idle(sp, v2, 1)), (idle(sp, v2, 0), idle(sp, v2, 1)))
    assert Field.TRICK_ROOM not in s3.fields                            # a second Trick Room reverses it


def test_setup_boosts_and_switch_resets_them(ctx, sp):
    me = [mon(ctx.dex, SWEEPER, mine=True, slot=0), mon(ctx.dex, SNEASLER, mine=True, slot=1)]
    foes = [mon(ctx.dex, WALL, mine=False, slot=0), mon(ctx.dex, WALL, mine=False, slot=1)]
    bench = mon(ctx.dex, DRAGONITE, mine=True, slot=None)
    v = two(ctx, me, foes, bench_me=[bench])
    s1, _ = sp._step(state(v), (opt(sp, v, 0, "dragondance", 0), idle(sp, v, 1)), (idle(sp, v, 0), idle(sp, v, 1)))
    boosted = s1.a.active[0].calc.boosts
    assert boosted.get("atk") == 1 and boosted.get("spe") == 1
    sw = SimpleNamespace(kind="switch", switch_to=bench.poke, misc=-0.25, move=None, mega=False,
                         order=SimpleNamespace(move_target=0))
    v1, _ = sp._perspective(s1, "a")
    s2, _ = sp._step(s1, (sw, idle(sp, v1, 1)), (idle(sp, v, 0), idle(sp, v, 1)))
    assert s2.a.active[0].calc.species == "Dragonite" and s2.a.active[0].poke.first_turn
    back = next(m for m in s2.a.bench if m.calc.species == "Salamence")
    assert not back.calc.boosts                                         # boosts are lost on the way out


def test_only_one_mega_per_side_in_the_simulation(ctx, sp):
    from teamfinder.bot.state import MonView
    a = mon(ctx.dex, SNEASLER, mine=True, slot=0)
    b = mon(ctx.dex, DRAGONITE, mine=True, slot=1)
    a.mega_calc = a.calc
    b.mega_calc = b.calc
    foes = [mon(ctx.dex, WALL, mine=False, slot=0), mon(ctx.dex, WALL, mine=False, slot=1)]
    v = two(ctx, [a, b], foes)
    s1, _ = sp._step(state(v), (opt(sp, v, 0, "closecombat", 1, mega=True), idle(sp, v, 1)),
                     (idle(sp, v, 0), idle(sp, v, 1)))
    assert s1.a.mega_used and all(m is None or m.mega_calc is None for m in s1.a.active + s1.a.bench)
    assert isinstance(s1.a.active[0], MonView)


def test_signature_ignores_nothing_that_matters(ctx, sp):
    me = [mon(ctx.dex, GARCHOMP, mine=True, slot=0), mon(ctx.dex, SNEASLER, mine=True, slot=1)]
    foes = [mon(ctx.dex, WALL, mine=False, slot=0), mon(ctx.dex, WALL, mine=False, slot=1)]
    v = two(ctx, me, foes)
    s0 = state(v)
    s1, _ = sp._step(s0, (opt(sp, v, 0, "dragonclaw", 1), idle(sp, v, 1)), (idle(sp, v, 0), idle(sp, v, 1)))
    assert s0.signature() != s1.signature() and s0.signature() == state(v).signature()


def test_terminal_values_and_leaf_sign(ctx, sp):
    me = [mon(ctx.dex, GARCHOMP, mine=True, slot=0), None]
    foes = [mon(ctx.dex, WALL, mine=False, slot=0), None]
    v = two(ctx, me, foes)
    s = state(v)
    assert sp._terminal(s) is None
    s.b.active = [None, None]
    assert sp._terminal(s) > 0
    s.a.active = [None, None]
    assert sp._terminal(s) == 0                                         # nobody left: a draw
    ahead = two(ctx, [mon(ctx.dex, GARCHOMP, mine=True, slot=0), None],
                [mon(ctx.dex, WALL, mine=False, slot=0, hp_frac=0.1), None])
    behind = two(ctx, [mon(ctx.dex, WALL, mine=True, slot=0, hp_frac=0.1), None],
                 [mon(ctx.dex, GARCHOMP, mine=False, slot=0), None])
    assert sp._leaf(state(ahead), {}) > 0 > sp._leaf(state(behind), {})


# ---- Intimidate reactions and pivots -----------------------------------------------------------------

INTIMIDATOR = ("Incineroar @ Life Orb\nAbility: Intimidate\nEVs: 32 HP / 32 Atk / 2 Def\nBrave Nature\n"
               "- Fake Out\n- Flare Blitz\n- Throat Chop\n- Close Combat")
EMPOLEON = ("Empoleon @ Leftovers\nAbility: Competitive\nEVs: 32 HP / 2 Def / 32 SpA\nModest Nature\n"
            "- Flash Cannon\n- Protect\n- Hydro Pump\n- Ice Beam")
TSAREENA = ("Tsareena @ Wide Lens\nAbility: Queenly Majesty\nEVs: 2 HP / 32 Atk / 32 Spe\nAdamant Nature\n"
            "- High Jump Kick\n- Triple Axel\n- Protect\n- Power Whip")
BEEDRILL = ("Beedrill @ Beedrillite\nAbility: Sniper\nEVs: 2 HP / 32 Atk / 32 Spe\nJolly Nature\n"
            "- Poison Jab\n- Fell Stinger\n- U-turn\n- Drill Run")
GARDEVOIR = ("Gardevoir @ Gardevoirite\nAbility: Trace\nEVs: 32 HP / 22 Def / 6 SpA / 1 SpD / 5 Spe\nQuiet Nature\n"
             "- Expanding Force\n- Hyper Voice\n- Trick Room\n- Protect")


def test_intimidate_rules():
    from teamfinder.bot import rules
    assert rules.intimidate_boosts("pressure") == {"atk": -1}
    assert rules.intimidate_boosts("competitive") == {"atk": -1, "spa": 2}
    assert rules.intimidate_boosts("defiant") == {"atk": 1}                 # -1 then +2
    assert rules.intimidate_boosts("clearbody") == {} and rules.intimidate_boosts("innerfocus") == {}
    assert rules.intimidate_boosts("contrary") == {"atk": 1}
    assert rules.stat_drop_reaction("competitive", {"spa": -1, "atk": -1}) == {"spa": 4}


def test_switching_into_intimidate_triggers_competitive_in_the_simulation(ctx, sp):
    bench = mon(ctx.dex, INTIMIDATOR, mine=True, slot=None)
    me = [mon(ctx.dex, SNEASLER, mine=True, slot=0), mon(ctx.dex, DRAGONITE, mine=True, slot=1)]
    foes = [mon(ctx.dex, EMPOLEON, mine=False, slot=0), mon(ctx.dex, WALL, mine=False, slot=1)]
    v = two(ctx, me, foes, bench_me=[bench])
    sw = SimpleNamespace(kind="switch", switch_to=bench.poke, misc=-0.25, move=None, mega=False,
                         order=SimpleNamespace(move_target=0))
    s1, _ = sp._step(state(v), (sw, idle(sp, v, 1)), (idle(sp, v, 0), idle(sp, v, 1)))
    assert s1.b.active[0].calc.boosts == {"atk": -1, "spa": 2}             # Empoleon gets the Competitive boost
    assert s1.b.active[1].calc.boosts == {"atk": -1}


def test_u_turn_damages_then_the_user_leaves(ctx, sp):
    bench = mon(ctx.dex, TSAREENA, mine=True, slot=None)
    me = [mon(ctx.dex, BEEDRILL, mine=True, slot=0), mon(ctx.dex, EMPOLEON, mine=True, slot=1)]
    foes = [mon(ctx.dex, GARDEVOIR, mine=False, slot=0), mon(ctx.dex, WALL, mine=False, slot=1)]
    v = two(ctx, me, foes, bench_me=[bench])
    s1, r = sp._step(state(v), (opt(sp, v, 0, "uturn", 1), idle(sp, v, 1)), (idle(sp, v, 0), idle(sp, v, 1)))
    assert s1.a.active[0].calc.species == "Tsareena" and s1.a.active[0].poke.first_turn
    assert any(m.calc.species == "Beedrill" for m in s1.a.bench)
    assert s1.b.active[0].calc.cur_hp < foes[0].calc.cur_hp               # the hit landed before the pivot


# ---- the user's Pest Control lines as capability checks (not scripted) --------------------------------

def test_queenly_majesty_in_the_back_blanks_fake_out(ctx, sp):
    """The Fake Out into the slot that switched to Tsareena fails in the simulation; into Beedrill it lands."""
    tsa = mon(ctx.dex, TSAREENA, mine=True, slot=None)
    me = [mon(ctx.dex, BEEDRILL, mine=True, slot=0), mon(ctx.dex, EMPOLEON, mine=True, slot=1)]
    foes = [mon(ctx.dex, INTIMIDATOR, mine=False, slot=0), mon(ctx.dex, GARDEVOIR, mine=False, slot=1)]
    v = two(ctx, me, foes, bench_me=[tsa])
    sw = SimpleNamespace(kind="switch", switch_to=tsa.poke, misc=-0.25, move=None, mega=False,
                         order=SimpleNamespace(move_target=0))
    fake_out = opt(sp, v, 0, "fakeout", 1)
    s_stay, _ = sp._step(state(v), (opt(sp, v, 0, "poisonjab", 1), idle(sp, v, 1)), (fake_out, idle(sp, v, 1)))
    s_swap, _ = sp._step(state(v), (sw, idle(sp, v, 1)), (fake_out, idle(sp, v, 1)))
    assert s_stay.a.active[0].calc.cur_hp < me[0].calc.cur_hp
    assert s_swap.a.active[0].calc.cur_hp == s_swap.a.active[0].calc.max_hp   # Fake Out blocked by Queenly Majesty


def _pest_control_lead(ctx):
    tsa = mon(ctx.dex, TSAREENA, mine=True, slot=None)
    me = [mon(ctx.dex, BEEDRILL, mine=True, slot=0), mon(ctx.dex, EMPOLEON, mine=True, slot=1)]
    foes = [mon(ctx.dex, INTIMIDATOR, mine=False, slot=0), mon(ctx.dex, GARDEVOIR, mine=False, slot=1)]
    return two(ctx, me, foes, bench_me=[tsa]), tsa


def test_switch_cover_against_fake_out_is_priced_by_the_scorer(ctx, sp):
    """Empoleon is the likely Fake Out target; switching it to Tsareena blocks the hit before it happens."""
    v, tsa = _pest_control_lead(ctx)
    threats = sp._threats(v)
    probs = sp._target_probs(v, threats)
    assert sp._priority_cover(v, 1, v.my_bench[0], probs) > 0.15
    plain = mon(ctx.dex, WALL, mine=True, slot=None)                      # no priority-blocking ability
    assert sp._priority_cover(v, 1, plain, probs) == 0.0
    # Fake Out is only a threat on the foe's first turn out
    for f in v.opp:
        f.poke.first_turn = False
    assert sp._priority_cover(v, 1, v.my_bench[0], probs) == 0.0


def test_search_picks_the_tsareena_switch_over_taking_the_fake_out(ctx, sp):
    """With a Fake Out lead facing Beedrill + Empoleon and Tsareena in the back, the top line should bring Tsareena in
    (its side-wide Queenly Majesty blocks the Fake Out before it lands) while Empoleon attacks, and it should beat the
    same turn without the switch. The ranking is printed so a regression is visible."""
    import time
    v, tsa = _pest_control_lead(ctx)
    pv, shim = sp._perspective(state(v), "a")
    sp._search(shim, pv, time.perf_counter())
    ours = sp.last["ours"]
    rank = [(round(val, 2), [(o.kind, o.move) for o in ab]) for val, _, ab in ours]
    print("search ranking:", rank)
    print("replies:", [(round(w, 2), [(o.kind, o.move) for o in ab]) for w, _, ab in sp.last["replies"]])
    top = ours[0][2]
    assert any(o.kind == "switch" for o in top), f"top line has no switch: {rank}"
    attacker = next(o for o in top if o.kind == "move")
    assert attacker.move in ("hydropump", "flashcannon", "icebeam"), rank           # Empoleon attacks, behind Tsareena
    best_stay = max(val for val, _, ab in ours if all(o.kind != "switch" for o in ab))
    assert ours[0][0] > best_stay + 0.3, rank


# ---- position evaluation (leaf="position") ------------------------------------------------------------

def test_position_eval_orders_hp_pokemon_left_and_speed_control(ctx):
    pos = make_policy("search-pos", ctx, seed=0)
    assert pos.leaf == "position" and pos.depth == 1
    me = [mon(ctx.dex, GARCHOMP, mine=True, slot=0), None]
    foes = [mon(ctx.dex, WALL, mine=False, slot=0), None]
    even = state(two(ctx, me, foes))
    assert pos._position(even) == pytest.approx(0.0)
    hurt = state(two(ctx, me, [mon(ctx.dex, WALL, mine=False, slot=0, hp_frac=0.2), None]))
    assert pos._position(hurt) > 0 > pos._position(state(two(
        ctx, [mon(ctx.dex, GARCHOMP, mine=True, slot=0, hp_frac=0.2), None], foes)))
    tw = state(two(ctx, me, foes))
    tw.a.sc[SideCondition.TAILWIND] = tw.turn
    assert pos._position(tw) > 0 > (lambda s: (s.b.sc.update({SideCondition.TAILWIND: s.turn}), pos._position(s))[1])(
        state(two(ctx, me, foes)))
    one_less = state(two(ctx, me, foes))
    one_less.b.bench = []
    two_foes = state(two(ctx, me, foes, bench_foe=[mon(ctx.dex, WALL, mine=False, slot=None)]))
    assert pos._position(two_foes) < pos._position(one_less)
