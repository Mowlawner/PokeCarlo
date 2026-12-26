"""Two-turn semi-invulnerable moves (Phantom Force, Fly, Dig, Dive), Glaive Rush's drawback, Rage Fist's hit counter, and
Contrary on self-lowering attacks: calc, battle-state tracking, greedy valuation and the search's one-turn simulation."""

from dataclasses import replace
from types import SimpleNamespace

import pytest

from teamfinder.bot import rules
from teamfinder.bot.greedy import CONTRARY_STAGE, GreedyPolicy, TWO_TURN_DELAY, self_drop_value
from teamfinder.bot.search import SearchPolicy
from teamfinder.bot.state import HitCounter, charging
from teamfinder.calc import CalcField, can_hit_invulnerable, damage, mon_from_set
from teamfinder.teams import parse_set

from .conftest import needs_showdown
from .test_bot_rules import ctx, make_view, mon, option  # noqa: F401
from .test_search import idle, opt, state

pytestmark = needs_showdown

ANNIHILAPE = """Annihilape @ Choice Scarf
Ability: Defiant
EVs: 2 HP / 32 Atk / 32 Spe
Jolly Nature
- Rage Fist
- Phantom Force
- Close Combat
- Bulk Up"""
GARCHOMP = """Garchomp @ Life Orb
Ability: Rough Skin
EVs: 2 HP / 32 Atk / 32 Spe
Jolly Nature
- Earthquake
- Dig
- Dragon Claw
- Protect"""
BAXCALIBUR = """Baxcalibur @ Loaded Dice
Ability: Thermal Exchange
EVs: 2 HP / 32 Atk / 32 Spe
Jolly Nature
- Glaive Rush
- Icicle Crash
- Ice Shard
- Protect"""
SERPERIOR = """Serperior @ Life Orb
Ability: Contrary
EVs: 2 HP / 32 SpA / 32 Spe
Timid Nature
- Leaf Storm
- Dragon Pulse
- Glare
- Protect"""
SLOW_TANK = """Snorlax @ Leftovers
Ability: Thick Fat
EVs: 32 HP / 32 Atk / 2 Def
Brave Nature
- Body Slam
- Heavy Slam
- Rest
- Protect"""
METAGROSS = """Metagross @ Life Orb
Ability: Clear Body
EVs: 2 HP / 32 Atk / 32 Spe
Jolly Nature
- Iron Head
- Zen Headbutt
- Bullet Punch
- Protect"""


def calc_mon(dex, text, **kw):
    c = mon_from_set(dex, parse_set(text, scale="sp"))
    for k, v in kw.items():
        setattr(c, k, v)
    return c


# ---- calc --------------------------------------------------------------------------------------------------------------

def test_rage_fist_power_grows_with_hits_and_caps_at_350(ctx):
    dex = ctx.dex
    tank = calc_mon(dex, METAGROSS)
    base = damage(dex, calc_mon(dex, ANNIHILAPE), tank, "ragefist", CalcField())
    two = damage(dex, calc_mon(dex, ANNIHILAPE, times_hit=2), tank, "ragefist", CalcField())
    assert not base.unmodeled                                     # no longer "move:ragefist" unmodeled
    assert 2.8 <= two.rolls[0] / base.rolls[0] <= 3.2              # 150 vs 50 base power
    six = damage(dex, calc_mon(dex, ANNIHILAPE, times_hit=6), tank, "ragefist", CalcField())
    many = damage(dex, calc_mon(dex, ANNIHILAPE, times_hit=12), tank, "ragefist", CalcField())
    assert six.rolls == many.rolls                                 # 50 + 50 x 6 = 350 is the cap


def test_glaive_rush_user_takes_double_damage(ctx):
    dex = ctx.dex
    a = calc_mon(dex, METAGROSS)
    plain = damage(dex, a, calc_mon(dex, BAXCALIBUR), "ironhead", CalcField())
    after = damage(dex, a, calc_mon(dex, BAXCALIBUR, glaive_rush=True), "ironhead", CalcField())
    assert all(abs(y - 2 * x) <= 1 for x, y in zip(plain.rolls, after.rolls))


def test_semi_invulnerable_targets(ctx):
    dex = ctx.dex
    chomp = calc_mon(dex, GARCHOMP)
    ape = calc_mon(dex, ANNIHILAPE)
    hidden = calc_mon(dex, ANNIHILAPE, invuln="phantomforce")
    assert damage(dex, chomp, hidden, "earthquake", CalcField()).rolls == []      # nothing touches Phantom Force
    assert damage(dex, chomp, hidden, "dragonclaw", CalcField()).rolls == []
    dug = calc_mon(dex, SLOW_TANK, invuln="dig")
    open_ = calc_mon(dex, SLOW_TANK)
    eq_open = damage(dex, chomp, open_, "earthquake", CalcField()).rolls
    eq_dug = damage(dex, chomp, dug, "earthquake", CalcField()).rolls
    assert all(abs(y - 2 * x) <= 1 for x, y in zip(eq_open, eq_dug))             # Earthquake hits Dig users for double
    assert damage(dex, chomp, dug, "dragonclaw", CalcField()).rolls == []
    assert can_hit_invulnerable("hurricane", "fly") and not can_hit_invulnerable("airslash", "fly")
    assert can_hit_invulnerable("airslash", "fly", attacker_ability="noguard")
    assert damage(dex, ape, open_, "closecombat", CalcField()).rolls             # unaffected without the volatile


# ---- battle-state tracking ---------------------------------------------------------------------------------------------

def test_hit_counter_follows_showdown_rules():
    h = HitCounter()
    feed = lambda *ms: [h.feed(["", *m.split("|")]) for m in ms]
    feed("switch|p1a: Annihilape|Annihilape, L50|100/100", "turn|1",
         "move|p2a: Garchomp|Dragon Claw|p1a: Annihilape", "-damage|p1a: Annihilape|70/100",
         "move|p2b: Cinccino|Bullet Seed|p1a: Annihilape", "-damage|p1a: Annihilape|60/100",
         "-damage|p1a: Annihilape|50/100", "-damage|p1a: Annihilape|40/100",          # three hits of one move
         "-damage|p1a: Annihilape|30/100|[from] item: Rocky Helmet|[of] p2b: Cinccino",  # indirect: not a hit
         "move|p1a: Annihilape|Close Combat|p2a: Garchomp", "-damage|p2a: Garchomp|10/100",
         "-damage|p1a: Annihilape|25/100|[from] item: Life Orb")
    assert h.hits["p1: Annihilape"] == 4 and h.hits["p2: Garchomp"] == 1
    feed("turn|2", "-damage|p1a: Annihilape|20/100|[from] Sandstorm")                # residual
    assert h.hits["p1: Annihilape"] == 4
    feed("switch|p1a: Annihilape|Annihilape, L50|20/100")                              # Champions: reset on switching
    assert h.hits.get("p1: Annihilape", 0) == 0
    # self-inflicted damage from the user's own move is not a hit
    feed("move|p1b: Slowbro|Struggle|p2a: Garchomp", "-damage|p1b: Slowbro|80/100")
    assert h.hits.get("p1: Slowbro", 0) == 0


def test_charging_reads_poke_env_preparation():
    poke = SimpleNamespace(preparing=True, preparing_move=SimpleNamespace(id="phantomforce"))
    assert charging(poke) == "phantomforce"
    assert charging(SimpleNamespace(preparing=True, preparing_move=SimpleNamespace(id="solarbeam"))) == ""
    assert charging(SimpleNamespace(preparing=False, preparing_move=None)) == ""
    assert charging(SimpleNamespace(preparing=True, preparing_move=SimpleNamespace(id="bounce"))) == "fly"


# ---- Contrary --------------------------------------------------------------------------------------------------------

def test_self_move_boosts_and_contrary(ctx):
    mv = ctx.dex.moves
    assert rules.self_move_boosts(mv["leafstorm"]) == {"spa": -2}
    assert rules.self_move_boosts(mv["leafstorm"], "contrary") == {"spa": 2}
    assert rules.self_move_boosts(mv["closecombat"], "contrary") == {"def": 1, "spd": 1}
    assert rules.self_move_boosts(mv["flamecharge"]) == {"spe": 1}
    assert rules.self_move_boosts(mv["earthquake"]) == {}
    assert rules.contrary_boosts({"atk": 1, "def": 1}, "contrary") == {"atk": -1, "def": -1}


def test_greedy_values_leaf_storm_on_contrary_as_a_boost(ctx):
    dex = ctx.dex
    data = dex.moves["leafstorm"]
    serp = mon(dex, SERPERIOR, mine=True, slot=0)
    plain = replace(serp, calc=replace(serp.calc, ability="overgrow"))
    assert self_drop_value(plain, data, 1.0) == -0.05
    assert self_drop_value(serp, data, 1.0) == pytest.approx(2 * CONTRARY_STAGE)
    high = replace(serp, calc=replace(serp.calc, boosts={"spa": 3}))
    assert self_drop_value(high, data, 1.0) == pytest.approx(CONTRARY_STAGE)       # half value past +2
    capped = replace(serp, calc=replace(serp.calc, boosts={"spa": 6}))
    assert self_drop_value(capped, data, 1.0) == 0.0


def _search(ctx):
    return SearchPolicy(ctx.dex, ctx.prior, seed=0, temperature=0, depth=1, ally_cost=True, ally_stay=True)


def test_search_applies_contrary_boost_after_leaf_storm(ctx):
    dex = ctx.dex
    p = _search(ctx)
    foe = mon(dex, SLOW_TANK, mine=False, slot=0)
    serp = mon(dex, SERPERIOR, mine=True, slot=0)
    other = mon(dex, METAGROSS, mine=True, slot=1)
    v = make_view(ctx, [serp, other], [foe, None])
    st1, _ = p._step(state(v), (opt(p, v, 0, "leafstorm", 1), idle(p, v, 1)), (idle(p, v, 0), idle(p, v, 1)))
    assert st1.a.active[0].calc.boosts.get("spa") == 2
    plain = replace(serp, calc=replace(serp.calc, ability="overgrow"))
    v2 = make_view(ctx, [plain, other], [foe, None])
    st2, _ = p._step(state(v2), (opt(p, v2, 0, "leafstorm", 1), idle(p, v2, 1)), (idle(p, v2, 0), idle(p, v2, 1)))
    assert not st2.a.active[0].calc.boosts.get("spa")     # non-Contrary drops keep the scorer's flat cost (not simulated)


# ---- two-turn moves and Glaive Rush in the greedy scorer ----------------------------------------------------------------

def test_charging_foe_is_not_worth_attacking_and_its_threat_is_its_move(ctx):
    dex = ctx.dex
    pol = GreedyPolicy(dex, ctx.prior, seed=0, temperature=0)
    ape = mon(dex, ANNIHILAPE, mine=False, slot=0)
    ape.poke.preparing_move = SimpleNamespace(id="phantomforce")
    ape.poke.preparing = True
    hidden = replace(ape, calc=replace(ape.calc, invuln="phantomforce"))
    me = [mon(dex, METAGROSS, mine=True, slot=0), mon(dex, SLOW_TANK, mine=True, slot=1)]
    v = make_view(ctx, me, [hidden, None])
    o = option(pol, v, 0, "ironhead", 1)
    assert o.dmg.get(0, (0.0, 0.0))[0] == 0.0
    threats = pol._threats(v)
    # its only threat this turn is Phantom Force (Ghost: nothing into Snorlax), not Close Combat
    assert threats[(0, 1)][0] == 0.0 and threats[(0, 0)][0] > 0.0
    ape.poke.preparing_target = me[1].poke
    probs = pol._target_probs(v, threats)
    assert probs[(0, 1)] == 1.0 and probs[(0, 0)] == 0.0


def test_own_charge_turn_discounts_damage_and_dodges(ctx):
    dex = ctx.dex
    pol = GreedyPolicy(dex, ctx.prior, seed=0, temperature=0)
    me = [mon(dex, ANNIHILAPE, mine=True, slot=0), None]
    foes = [mon(dex, SLOW_TANK.replace("Snorlax", "Metagross").replace("Thick Fat", "Clear Body")
                .replace("Body Slam", "Zen Headbutt"), mine=False, slot=0), None]
    v = make_view(ctx, me, foes)
    pf = option(pol, v, 0, "phantomforce", 1)
    raw = v.dmg(me[0], foes[0], "phantomforce")
    hp = foes[0].calc.cur_hp
    assert 0 < pf.dmg[0][0] <= TWO_TURN_DELAY * min(1.0, raw.mean / hp) + 1e-9
    assert pf.misc > 0 and pf.sim_dup > 0                    # dodges a slower foe's attack, which the search simulates


def test_glaive_rush_costs_and_draws_fire(ctx):
    dex = ctx.dex
    pol = GreedyPolicy(dex, ctx.prior, seed=0, temperature=0)
    bax = mon(dex, BAXCALIBUR, mine=True, slot=0)
    foes = [mon(dex, METAGROSS.replace("Jolly", "Brave").replace("32 Spe", "2 Def"), mine=False, slot=0), None]
    v = make_view(ctx, [bax, None], foes)
    gr = option(pol, v, 0, "glaiverush", 1)
    ic = option(pol, v, 0, "iciclecrash", 1)
    assert gr.misc < ic.misc                                 # the drawback is priced
    assert gr.sim_dup < 0                                    # this turn's share is left to the search to simulate
    # a foe under Glaive Rush takes double damage: our attack into it is worth more
    target = mon(dex, BAXCALIBUR, mine=False, slot=0)
    weak = replace(target, calc=replace(target.calc, glaive_rush=True))
    me = [mon(dex, METAGROSS, mine=True, slot=0), None]
    a = option(pol, make_view(ctx, me, [target, None]), 0, "zenheadbutt", 1).dmg[0]
    b = option(pol, make_view(ctx, me, [weak, None]), 0, "zenheadbutt", 1).dmg[0]
    assert b[0] > a[0] and b[1] >= a[1]


def test_search_sim_hides_the_charging_user_and_marks_glaive_rush(ctx):
    dex = ctx.dex
    p = _search(ctx)
    ape = mon(dex, ANNIHILAPE, mine=True, slot=0)
    bax = mon(dex, BAXCALIBUR, mine=True, slot=1)
    slow = mon(dex, SLOW_TANK, mine=False, slot=0)
    v = make_view(ctx, [ape, bax], [slow, None])
    st = state(v)
    vb, _ = p._perspective(st, "b")
    st1, _ = p._step(st, (opt(p, v, 0, "phantomforce", 1), opt(p, v, 1, "glaiverush", 1)),
                     (opt(p, vb, 0, "heavyslam", 1), idle(p, vb, 1)))
    a0, a1 = st1.a.active
    assert a0.calc.invuln == "phantomforce"                   # still in the air for the next turn's resolution
    assert a1.calc.glaive_rush is True
    assert a0.calc.cur_hp == ape.calc.cur_hp                  # the slower Snorlax's Heavy Slam can't touch it


def test_heavy_slam_lands_when_the_user_is_not_charging(ctx):
    """Control for the test above: the same Heavy Slam does hit Annihilape when it attacks normally."""
    dex = ctx.dex
    p = _search(ctx)
    ape = mon(dex, ANNIHILAPE, mine=True, slot=0)
    bax = mon(dex, BAXCALIBUR, mine=True, slot=1)
    slow = mon(dex, SLOW_TANK, mine=False, slot=0)
    v = make_view(ctx, [ape, bax], [slow, None])
    st = state(v)
    vb, _ = p._perspective(st, "b")
    st1, _ = p._step(st, (opt(p, v, 0, "closecombat", 1), idle(p, v, 1)), (opt(p, vb, 0, "heavyslam", 1), idle(p, vb, 1)))
    assert st1.a.active[0].calc.cur_hp < ape.calc.cur_hp
