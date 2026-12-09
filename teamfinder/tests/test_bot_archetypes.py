"""Archetype play: Perish Song + trapping, screens, speed control with cover, setup behind Follow Me, stalling.

General heuristics shared by both sides. Pure rule functions first, then the greedy bot's scoring on stub battles."""

from types import SimpleNamespace

import pytest
from poke_env.battle import Effect, Field

from teamfinder.bot import rules
from teamfinder.bot.state import perish_counter

from .conftest import needs_showdown
from .test_bot_rules import (DRAGONITE, GARCHOMP, INDEEDEE, KINGAMBIT, SNEASLER, ctx, make_view, mon, option,  # noqa: F401
                             policy)

GENGAR = """Gengar @ Focus Sash
Ability: Shadow Tag
EVs: 2 HP / 32 SpA / 32 Spe
Timid Nature
- Perish Song
- Shadow Ball
- Sludge Bomb
- Protect"""
GENGAR_FREE = GENGAR.replace("Shadow Tag", "Cursed Body")
WALL = ("Corviknight @ Leftovers\nAbility: Pressure\nEVs: 32 HP / 32 Def / 2 SpD\nImpish Nature\n"
        "- Brave Bird\n- Iron Head\n- Roost\n- Protect")
SWEEPER = ("Salamence @ Life Orb\nAbility: Moxie\nEVs: 2 HP / 32 Atk / 32 Spe\nJolly Nature\n"
           "- Dragon Dance\n- Dragon Claw\n- Earthquake\n- Protect")
TR_SETTER = ("Farigiraf @ Sitrus Berry\nAbility: Armor Tail\nEVs: 19 HP / 22 Def / 5 SpA / 19 SpD / 1 Spe\n"
             "Modest Nature\n- Trick Room\n- Psychic\n- Helping Hand\n- Protect")
PASSIVE = ("Farigiraf @ Sitrus Berry\nAbility: Armor Tail\nEVs: 32 HP / 32 Def / 2 SpD\nBold Nature\n"
           "- Trick Room\n- Helping Hand\n- Protect")
SLOW = "Torkoal @ Charcoal\nAbility: Drought\nEVs: 32 HP / 32 SpA\nQuiet Nature\n- Eruption\n- Protect"


# ---- pure rules ---------------------------------------------------------------------------------------

def _foe(types=("Normal",), ability="pressure", item=""):
    return SimpleNamespace(types=types, ability=ability, item=item)


def test_trap_chance():
    assert rules.trap_chance([("shadowtag", [])], _foe()) == 1.0
    assert rules.trap_chance([("shadowtag", [])], _foe(("Ghost",))) == 0.0          # Ghosts always escape
    assert rules.trap_chance([("shadowtag", [])], _foe(item="shedshell")) == 0.0
    assert rules.trap_chance([("arenatrap", [])], _foe(("Flying",))) == 0.0         # grounded only
    assert rules.trap_chance([("magnetpull", [])], _foe(("Steel",))) == 1.0
    assert rules.trap_chance([("magnetpull", [])], _foe()) == 0.0
    assert 0 < rules.trap_chance([("cursedbody", ["meanlook"])], _foe()) < 1
    assert rules.trap_chance([("pressure", ["tackle"])], _foe()) == 0.0


def test_perish_song_is_only_worth_it_when_foes_are_trapped():
    trapped = rules.perish_song_value([1.0, 1.0], [False, False], 2, True)
    free = rules.perish_song_value([0.0, 0.0], [False, False], 2, True)
    assert trapped > 0.6 > free
    assert rules.perish_song_value([1.0, 1.0], [True, True], 2, True) < 0          # already counting down
    assert rules.perish_song_value([1.0], [False], 2, False) < rules.perish_song_value([1.0], [False], 2, True)


def test_perish_leave_and_stall():
    assert rules.perish_leave_value(1, 1, 0) > 1                                     # about to faint: leave
    assert rules.perish_leave_value(1, 1, 2) == 0                                    # we trade 1 for 2 trapped foes
    assert rules.perish_leave_value(3, 0, 0) == 0 and rules.perish_leave_value(None, 0, 0) == 0
    assert rules.perish_stall_value([3, 2], [1.0, 1.0], 1.0) > rules.perish_stall_value([3, None], [1.0, 1.0], 1.0)
    assert rules.perish_stall_value([None, None], [1.0, 1.0], 1.0) == 0


def test_hostile_field_stall_only_when_it_hurts_and_runs_on():
    assert rules.hostile_field_stall(True, 4, 1.0) > rules.hostile_field_stall(True, 2, 1.0) > 0
    assert rules.hostile_field_stall(False, 4, 1.0) == 0 and rules.hostile_field_stall(True, 1, 1.0) == 0


def test_screens_value_scales_with_incoming_damage():
    assert rules.screens_value(1.5, 1.0) > rules.screens_value(0.3, 1.0) >= 0.1
    assert rules.screens_value(1.5, 0.0) == 0.1                                       # a screen that covers nothing
    assert rules.screens_value(10, 1.0) == 0.8
    assert rules.setup_cover_bonus(0.4, 0.1) == pytest.approx(0.7 * 0.3)


# ---- the bot ------------------------------------------------------------------------------------------

pytestmark = needs_showdown


def _foes(ctx, a=WALL, b=WALL):
    return [mon(ctx.dex, a, mine=False, slot=0), mon(ctx.dex, b, mine=False, slot=1)]


def test_bot_uses_perish_song_only_with_trapping(ctx, policy):
    foes = _foes(ctx)
    bench = [mon(ctx.dex, DRAGONITE, mine=True, slot=None)]
    trap = make_view(ctx, [mon(ctx.dex, GENGAR, mine=True, slot=0), mon(ctx.dex, SNEASLER, mine=True, slot=1)], foes,
                     bench=bench)
    free = make_view(ctx, [mon(ctx.dex, GENGAR_FREE, mine=True, slot=0), mon(ctx.dex, SNEASLER, mine=True, slot=1)],
                     foes, bench=bench)
    assert option(policy, trap, 0, "perishsong", 0).misc > 0.8
    assert option(policy, free, 0, "perishsong", 0).misc < 0.2
    for f in trap.opp:                      # already counting down: do not sing again
        f.poke.effects = {Effect.PERISH3: 1}
    assert option(policy, trap, 0, "perishsong", 0).misc < 0


def test_bot_switches_out_a_perished_mon_unless_the_trade_favours_us(ctx, policy):
    me = [mon(ctx.dex, DRAGONITE, mine=True, slot=0), mon(ctx.dex, SNEASLER, mine=True, slot=1)]
    bench = mon(ctx.dex, KINGAMBIT, mine=True, slot=None)
    v = make_view(ctx, me, _foes(ctx), bench=[bench])
    threats = policy._threats(v)
    probs = policy._target_probs(v, threats)
    calm = policy._switch_value(v, threats, probs, 0, bench.poke)
    me[0].poke.effects = {Effect.PERISH1: 1}
    assert perish_counter(me[0].poke) == 1
    assert policy._switch_value(v, threats, probs, 0, bench.poke) > calm + 1.0     # leave before fainting
    v2 = make_view(ctx, [mon(ctx.dex, GENGAR, mine=True, slot=0), mon(ctx.dex, SNEASLER, mine=True, slot=1)],
                   _foes(ctx), bench=[bench])
    v2.me[0].poke.effects = {Effect.PERISH1: 1}
    for f in v2.opp:
        f.poke.effects = {Effect.PERISH1: 1}
    assert policy._perish_switch_bonus(v2, 0) == 0          # one of ours for two trapped foes: stay in
    v2.opp[1].poke.effects = {}
    assert policy._perish_switch_bonus(v2, 0) > 1


def test_protect_is_a_stall_when_trapped_foes_count_down(ctx, policy):
    v = make_view(ctx, [mon(ctx.dex, GENGAR, mine=True, slot=0), mon(ctx.dex, SNEASLER, mine=True, slot=1)], _foes(ctx))
    before = option(policy, v, 0, "protect", 0).misc
    for f in v.opp:
        f.poke.effects = {Effect.PERISH2: 1}
    assert option(policy, v, 0, "protect", 0).misc > before + 0.4


def test_protect_burns_a_hostile_trick_room_that_runs_on(ctx, policy):
    me = [mon(ctx.dex, DRAGONITE, mine=True, slot=0), mon(ctx.dex, SNEASLER, mine=True, slot=1)]   # fast: TR hurts us
    slow = "Torkoal @ Charcoal\nAbility: Drought\nEVs: 32 HP / 32 SpA\nQuiet Nature\n- Eruption\n- Protect"
    foes = [mon(ctx.dex, slow, mine=False, slot=0), mon(ctx.dex, slow, mine=False, slot=1)]
    v = make_view(ctx, me, foes)
    v.battle.fields = {Field.TRICK_ROOM: 5}
    v.battle.turn = 6                                                               # set on turn 5: 4 turns left
    for m in v.me + v.opp:
        v._speeds(m, m.mine)
    assert v.field_turns_left("trickroom") == 4
    stalled = option(policy, v, 0, "protect", 0).misc
    v.battle.turn = 9                                                               # last turn: no point
    assert v.field_turns_left("trickroom") == 1
    assert stalled > option(policy, v, 0, "protect", 0).misc + 0.1


def test_screens_are_worth_more_when_foes_hit_hard(ctx, policy):
    screens = ("Grimmsnarl @ Light Clay\nAbility: Prankster\nEVs: 32 HP / 32 Atk\nImpish Nature\n"
               "- Reflect\n- Light Screen\n- Spirit Break\n- Protect")
    me = [mon(ctx.dex, screens, mine=True, slot=0), mon(ctx.dex, SNEASLER, mine=True, slot=1)]
    physical = make_view(ctx, me, _foes(ctx, GARCHOMP, KINGAMBIT))
    walls = make_view(ctx, me, _foes(ctx, PASSIVE, PASSIVE))
    hard = option(policy, physical, 0, "reflect", 0).misc
    assert hard > option(policy, walls, 0, "reflect", 0).misc
    assert hard > option(policy, physical, 0, "lightscreen", 0).misc               # Reflect vs physical attackers


def test_fake_out_covers_a_speed_setter(ctx, policy):
    me = [mon(ctx.dex, TR_SETTER, mine=True, slot=0), mon(ctx.dex, SLOW, mine=True, slot=1)]
    v = make_view(ctx, me, _foes(ctx, GARCHOMP, KINGAMBIT))
    tr = option(policy, v, 0, "trickroom", 0)
    fo = option(policy, v, 1, "fakeout", 1)
    fo.move, fo.dmg = "fakeout", {0: (0.2, 0.0)}      # the slow partner has no Fake Out: stand one in
    assert tr.speed_setter and not option(policy, v, 0, "psychic", 1).speed_setter
    w = {0: 0.5, 1: 0.5}
    with_cover = policy._joint_value(tr, fo, w, v)
    tr.speed_setter = False
    assert with_cover - policy._joint_value(tr, fo, w, v) == pytest.approx(rules.SETTER_COVER_FAKE_OUT)


def test_follow_me_makes_setup_worth_more(ctx, policy):
    me = [mon(ctx.dex, INDEEDEE, mine=True, slot=0), mon(ctx.dex, SWEEPER, mine=True, slot=1)]
    v = make_view(ctx, me, _foes(ctx, GARCHOMP, KINGAMBIT))
    dd = option(policy, v, 1, "dragondance", 0)
    assert dd.setup and dd.setup_raw > dd.setup_got                                  # danger discounts the setup
    fm = option(policy, v, 0, "followme", 0)
    protect = option(policy, v, 0, "protect", 0)
    threats = policy._threats(v)
    policy._no_attack = {0: True, 1: False}
    policy._redir = {(0, "followme"): policy._redirect_ctx(v, threats, policy._target_probs(v, threats), 0, "followme")}
    w = {0: 0.5, 1: 0.5}
    gap = policy._joint_value(fm, dd, w, v) - policy._joint_value(protect, dd, w, v)
    assert gap > rules.setup_cover_bonus(dd.setup_raw, dd.setup_got) * 0.5
