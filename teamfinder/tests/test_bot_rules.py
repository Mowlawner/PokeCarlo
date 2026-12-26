"""Bot behaviours found wrong in Battle Lab calibration, checked through the bot's own scoring code.

Each test builds a tiny stub battle (no server) around real BattleView/MonView objects and the real
Showdown dex, then asks the greedy policy for option values.
"""

from types import SimpleNamespace

import pytest
from poke_env.battle import Field

from teamfinder.bot import rules
from teamfinder.bot.greedy import FOE_PROTECT_P, GreedyPolicy
from teamfinder.bot.state import BattleView, MonView
from teamfinder.calc import CalcField, mon_from_set, priority_blocked, total_damage
from teamfinder.dex import to_id
from teamfinder.formats import get_format
from teamfinder.teams import parse_set

from .conftest import needs_server, needs_showdown

pytestmark = needs_showdown

SNEASLER = """Sneasler @ White Herb
Ability: Unburden
EVs: 2 HP / 32 Atk / 32 Spe
Jolly Nature
- Close Combat
- Dire Claw
- Fake Out
- Protect"""
KINGAMBIT = """Kingambit @ Focus Sash
Ability: Defiant
EVs: 2 HP / 32 Atk / 32 Spe
Adamant Nature
- Kowtow Cleave
- Iron Head
- Sucker Punch
- Protect"""
GARCHOMP = """Garchomp @ Life Orb
Ability: Rough Skin
EVs: 2 HP / 32 Atk / 32 Spe
Jolly Nature
- Dragon Claw
- Earthquake
- Rock Slide
- Protect"""
INDEEDEE = """Indeedee-F @ Sitrus Berry
Ability: Psychic Surge
EVs: 32 HP / 32 Def / 2 SpD
Relaxed Nature
- Follow Me
- Helping Hand
- Psychic
- Protect"""
DRAGONITE = """Dragonite @ Leftovers
Ability: Multiscale
EVs: 2 HP / 32 SpA / 32 Spe
Modest Nature
- Dragon Pulse
- Hyper Voice
- Tailwind
- Protect"""
ZOROARK = """Zoroark-Hisui @ Choice Scarf
Ability: Illusion
EVs: 2 HP / 32 SpA / 32 Spe
Timid Nature
- Icy Wind
- Shadow Ball
- Snarl
- Hyper Voice"""


@pytest.fixture(scope="module")
def ctx():
    from teamfinder.battle import policy_context
    return policy_context(get_format("doubles-mc"))


@pytest.fixture(scope="module")
def policy(ctx):
    return GreedyPolicy(ctx.dex, ctx.prior, seed=0, temperature=0)


def mon(dex, text: str, *, mine: bool, slot: int | None, hp_frac: float = 1.0, item: str | None = None,
        view: BattleView | None = None, first_turn: bool = True) -> MonView:
    s = parse_set(text, scale="sp")
    if item is not None:
        s = s.__class__(**{**s.__dict__, "item": item})
    calc = mon_from_set(dex, s)
    if hp_frac < 1.0:
        calc.hp = max(1, round(calc.max_hp * hp_frac))
    poke = SimpleNamespace(fainted=False, protect_counter=0, first_turn=first_turn, revealed=True, active=True)
    m = MonView(poke, mine, slot, s, calc, None, tuple(to_id(x) for x in s.moves), hp_frac)
    if view is not None:
        view._speeds(m, mine)
    return m


def make_view(ctx, me: list, foes: list, *, fields=(), bench=()) -> BattleView:
    battle = SimpleNamespace(weather={}, fields=set(fields), side_conditions={}, opponent_side_conditions={})
    v = BattleView(battle, ctx.dex, None, {})
    for lst, mine in ((me, True), (foes, False)):
        for m in lst:
            if m is not None:
                v._speeds(m, mine)
    v.me, v.opp, v.my_bench = list(me), list(foes), list(bench)
    for b in bench:
        v._speeds(b, True)
    return v


def option(policy, view: BattleView, slot: int, move: str, target: int):
    threats = policy._threats(view)
    probs = policy._target_probs(view, threats)
    weights = {j: policy._foe_weight(view, threats, probs, j) for j, f in enumerate(view.opp) if f}
    return policy._move_option(None, view, slot, move, target, False, threats, probs, weights)


# ---- 3. Follow Me / Rage Powder -----------------------------------------------------------------------

def test_redirect_split_rules(ctx):
    dex = ctx.dex
    attacker = mon_from_set(dex, parse_set(KINGAMBIT, scale="sp"))
    foes = [SimpleNamespace(moves=("dragonclaw",)), SimpleNamespace(moves=("followme", "psychic"))]
    assert rules.redirect_split(dex.moves["ironhead"], attacker, foes, 0) == (1, rules.REDIRECT_P)
    assert rules.redirect_split(dex.moves["ironhead"], attacker, foes, 1) is None        # aimed at the redirector
    assert rules.redirect_split(dex.moves["hypervoice"], attacker, foes, 0) is None      # spread moves ignore it
    snipe = dict(dex.moves["ironhead"], id="snipeshot")
    assert rules.redirect_split(snipe, attacker, foes, 0) is None
    stalwart = mon_from_set(dex, parse_set(KINGAMBIT.replace("Defiant", "Stalwart"), scale="sp"))
    assert rules.redirect_split(dex.moves["ironhead"], stalwart, foes, 0) is None
    powder = [SimpleNamespace(moves=("dragonclaw",)), SimpleNamespace(moves=("ragepowder",))]
    grass = mon_from_set(dex, parse_set("Rillaboom\nAbility: Grassy Surge\n- Wood Hammer", scale="sp"))
    assert rules.redirect_split(dex.moves["woodhammer"], grass, powder, 0) is None      # Grass ignores Rage Powder
    assert rules.redirect_split(dex.moves["ironhead"], attacker, powder, 0) is not None


def test_single_target_move_is_split_with_the_follow_me_user(ctx, policy):
    me = [mon(ctx.dex, KINGAMBIT, mine=True, slot=0), mon(ctx.dex, SNEASLER, mine=True, slot=1)]
    plain = make_view(ctx, me, [mon(ctx.dex, GARCHOMP, mine=False, slot=0),
                                mon(ctx.dex, GARCHOMP.replace("Garchomp", "Dragonite").replace("Rough Skin", "Multiscale"),
                                    mine=False, slot=1)])
    base = option(policy, plain, 0, "ironhead", 1)
    foes = [mon(ctx.dex, GARCHOMP, mine=False, slot=0), mon(ctx.dex, INDEEDEE, mine=False, slot=1)]
    v = make_view(ctx, me, foes)
    o = option(policy, v, 0, "ironhead", 1)
    assert o.dmg[0][0] == pytest.approx((1 - rules.REDIRECT_P) * base.dmg[0][0], rel=0.05)
    assert 1 in o.dmg and o.dmg[1][0] > 0                       # the rest lands on the Follow Me user
    aimed_at_redirector = option(policy, v, 0, "ironhead", 2)
    assert set(aimed_at_redirector.dmg) == {1}                    # aiming at it is not diluted


def test_spread_moves_are_not_diluted_by_follow_me(ctx, policy):
    me = [mon(ctx.dex, DRAGONITE, mine=True, slot=0), mon(ctx.dex, SNEASLER, mine=True, slot=1)]
    other = mon(ctx.dex, KINGAMBIT, mine=False, slot=1)
    plain = make_view(ctx, me, [mon(ctx.dex, GARCHOMP, mine=False, slot=0), other])
    redirecting = make_view(ctx, me, [mon(ctx.dex, GARCHOMP, mine=False, slot=0),
                                      mon(ctx.dex, INDEEDEE, mine=False, slot=1)])
    spread_plain, spread_fm = option(policy, plain, 0, "hypervoice", 0), option(policy, redirecting, 0, "hypervoice", 0)
    single_plain, single_fm = option(policy, plain, 0, "dragonpulse", 1), option(policy, redirecting, 0, "dragonpulse", 1)
    assert spread_fm.dmg[0] == pytest.approx(spread_plain.dmg[0])                 # still reaches the Garchomp in full
    assert single_fm.dmg[0][0] < 0.6 * single_plain.dmg[0][0]                     # the single-target move is split
    # the share that was lost from the Garchomp is not lost altogether: it lands on the Follow Me user
    assert single_fm.dmg[1][0] > 0


# ---- 8. Rocky Helmet / Rough Skin / Iron Barbs --------------------------------------------------------

def test_contact_recoil_amounts(ctx):
    dex = ctx.dex
    atk = mon_from_set(dex, parse_set(SNEASLER, scale="sp"))
    helmet = mon_from_set(dex, parse_set(INDEEDEE.replace("Sitrus Berry", "Rocky Helmet"), scale="sp"))
    skin = mon_from_set(dex, parse_set(GARCHOMP, scale="sp"))
    both = mon_from_set(dex, parse_set(GARCHOMP.replace("Life Orb", "Rocky Helmet"), scale="sp"))
    cc, flame = dex.moves["closecombat"], dex.moves["flamethrower"]
    assert rules.contact_recoil(cc, atk, helmet) == pytest.approx(1 / 6)
    assert rules.contact_recoil(cc, atk, skin) == pytest.approx(1 / 8)
    assert rules.contact_recoil(cc, atk, both) == pytest.approx(1 / 6 + 1 / 8)
    assert rules.contact_recoil(flame, atk, both) == 0.0                           # no contact
    pads = mon_from_set(dex, parse_set(SNEASLER.replace("White Herb", "Protective Pads"), scale="sp"))
    assert rules.contact_recoil(cc, pads, both) == 0.0
    long_reach = mon_from_set(dex, parse_set(SNEASLER.replace("Unburden", "Long Reach"), scale="sp"))
    assert rules.contact_recoil(cc, long_reach, both) == 0.0


def test_bot_avoids_contact_into_rocky_helmet(ctx, policy):
    me = [mon(ctx.dex, SNEASLER, mine=True, slot=0), mon(ctx.dex, KINGAMBIT, mine=True, slot=1)]
    dragonite = DRAGONITE.replace("Leftovers", "Sitrus Berry")
    clean = make_view(ctx, me, [mon(ctx.dex, dragonite, mine=False, slot=0), mon(ctx.dex, GARCHOMP, mine=False, slot=1)])
    helmet = make_view(ctx, me, [mon(ctx.dex, dragonite.replace("Sitrus Berry", "Rocky Helmet"), mine=False, slot=0),
                                 mon(ctx.dex, GARCHOMP, mine=False, slot=1)])
    a = option(policy, clean, 0, "closecombat", 1)
    b = option(policy, helmet, 0, "closecombat", 1)
    # the foe may Protect (no contact then), so the expected loss is 1/6 of own HP x P(the hit connects)
    assert a.misc - b.misc == pytest.approx(rules.ROCKY_HELMET * (1 - FOE_PROTECT_P), abs=0.02)
    flame = option(policy, helmet, 0, "direclaw", 1)                               # Dire Claw makes contact too
    assert flame.misc < option(policy, clean, 0, "direclaw", 1).misc
    c = option(policy, helmet, 1, "ironhead", 1)
    assert c.misc < option(policy, clean, 1, "ironhead", 1).misc


def test_multi_hit_contact_recoil_is_per_hit(ctx, policy):
    maushold = "Maushold @ Wide Lens\nAbility: Technician\nEVs: 2 HP / 32 Atk / 32 Spe\nJolly Nature\n- Population Bomb\n- Follow Me"
    me = [mon(ctx.dex, maushold, mine=True, slot=0), mon(ctx.dex, SNEASLER, mine=True, slot=1)]
    rocky = INDEEDEE.replace("Sitrus Berry", "Rocky Helmet")
    clean = option(policy, make_view(ctx, me, [mon(ctx.dex, INDEEDEE, mine=False, slot=0), None]), 0, "populationbomb", 1)
    hurt = option(policy, make_view(ctx, me, [mon(ctx.dex, rocky, mine=False, slot=0), None]), 0, "populationbomb", 1)
    assert clean.misc - hurt.misc > 3 * rules.ROCKY_HELMET                          # many hits, many recoils


# ---- 6. Icy Wind under Trick Room ---------------------------------------------------------------------

def test_speed_drop_value_flips_under_trick_room():
    assert rules.speed_drop_value(False, 2) > 0 > rules.speed_drop_value(True, 2)


def test_icy_wind_is_discouraged_under_trick_room(ctx, policy):
    me = [mon(ctx.dex, ZOROARK, mine=True, slot=0), mon(ctx.dex, SNEASLER, mine=True, slot=1)]
    foes = [mon(ctx.dex, GARCHOMP, mine=False, slot=0), mon(ctx.dex, KINGAMBIT, mine=False, slot=1)]
    normal = option(policy, make_view(ctx, me, foes), 0, "icywind", 1)
    tr = option(policy, make_view(ctx, me, foes, fields=[Field.TRICK_ROOM]), 0, "icywind", 1)
    assert normal.misc - tr.misc >= 0.15
    # the same damage-only move with no Speed drop is not affected by Trick Room
    sb_normal = option(policy, make_view(ctx, me, foes), 0, "shadowball", 1)
    sb_tr = option(policy, make_view(ctx, me, foes, fields=[Field.TRICK_ROOM]), 0, "shadowball", 1)
    assert sb_normal.misc == pytest.approx(sb_tr.misc)


# ---- 4. Psychic Terrain and priority ------------------------------------------------------------------

def test_psychic_terrain_blocks_priority_on_grounded_targets(ctx):
    dex = ctx.dex
    fake_out = dex.moves["fakeout"]
    grounded_foe = mon_from_set(dex, parse_set(GARCHOMP, scale="sp"))
    flier = mon_from_set(dex, parse_set("Staraptor\nAbility: Intimidate\n- Brave Bird", scale="sp"))
    atk = mon_from_set(dex, parse_set(SNEASLER, scale="sp"))
    terrain, none = CalcField(doubles=True, terrain="psychicterrain"), CalcField(doubles=True)
    assert priority_blocked(fake_out, atk, grounded_foe, [], terrain)
    assert not priority_blocked(fake_out, atk, flier, [], terrain)                  # Flying types are not grounded
    assert not priority_blocked(fake_out, atk, grounded_foe, [], none)
    assert not priority_blocked(dex.moves["closecombat"], atk, grounded_foe, [], terrain)   # no priority
    assert priority_blocked(fake_out, atk, flier, [], CalcField(doubles=True, terrain="psychicterrain", gravity=True))
    # Prankster turns a status move into priority, which Psychic Terrain then stops
    prank = mon_from_set(dex, parse_set("Grimmsnarl\nAbility: Prankster\n- Taunt", scale="sp"))
    assert priority_blocked(dex.moves["taunt"], prank, grounded_foe, [], terrain)
    assert total_damage(dex, atk, grounded_foe, "fakeout", terrain).rolls == []     # the damage calc agrees


def test_bot_does_not_fake_out_into_psychic_terrain(ctx, policy):
    me = [mon(ctx.dex, SNEASLER, mine=True, slot=0), mon(ctx.dex, KINGAMBIT, mine=True, slot=1)]
    foes = [mon(ctx.dex, GARCHOMP, mine=False, slot=0), mon(ctx.dex, DRAGONITE, mine=False, slot=1)]
    free = option(policy, make_view(ctx, me, foes), 0, "fakeout", 1)
    blocked = option(policy, make_view(ctx, me, foes, fields=[Field.PSYCHIC_TERRAIN]), 0, "fakeout", 1)
    assert free.dmg and free.misc > 0
    assert not blocked.dmg and blocked.misc < 0                                     # a wasted turn, scored as one


# ---- 2. Protect when low ------------------------------------------------------------------------------

def test_low_hp_protect_bonus_shape():
    assert rules.low_hp_protect(0.2, 0.8, 1.0) > rules.low_hp_protect(0.35, 0.8, 1.0) > 0
    assert rules.low_hp_protect(0.9, 0.9, 1.0) == 0.0               # healthy: no bonus
    assert rules.low_hp_protect(0.2, 0.1, 1.0) == 0.0               # not threatened: no bonus
    assert rules.low_hp_protect(0.2, 0.8, 1 / 3) < rules.low_hp_protect(0.2, 0.8, 1.0)   # consecutive Protect


def test_nearly_dead_mon_that_will_be_hit_prefers_protect(ctx, policy):
    foes = [mon(ctx.dex, GARCHOMP, mine=False, slot=0), mon(ctx.dex, KINGAMBIT, mine=False, slot=1)]

    def protect_edge(hp):
        me = [mon(ctx.dex, SNEASLER, mine=True, slot=0, hp_frac=hp), mon(ctx.dex, DRAGONITE, mine=True, slot=1)]
        v = make_view(ctx, me, foes)
        prot = option(policy, v, 0, "protect", 0)
        atk = option(policy, v, 0, "closecombat", 1)
        return prot.misc - (atk.misc + sum(e + 0.6 * k for e, k in atk.dmg.values()))
    assert protect_edge(0.2) > protect_edge(1.0) + 0.2              # being low makes Protect much more attractive


# ---- 1. Switching out of a predicted super-effective hit ---------------------------------------------

def test_switch_out_of_a_super_effective_hit(ctx, policy):
    rock = GARCHOMP.replace("- Dragon Claw\n- Earthquake\n- Rock Slide", "- Rock Slide\n- Rock Slide\n- Rock Slide")
    harmless = ("Farigiraf @ Sitrus Berry\nAbility: Armor Tail\nEVs: 32 HP / 32 Def / 2 SpD\nBold Nature\n"
                "- Trick Room\n- Protect")
    charizard = ("Charizard @ Sitrus Berry\nAbility: Blaze\nEVs: 2 HP / 32 SpA / 32 Spe\nTimid Nature\n"
                 "- Heat Wave\n- Protect")
    excadrill = ("Excadrill @ Sitrus Berry\nAbility: Sand Rush\nEVs: 2 HP / 32 Atk / 32 Spe\nJolly Nature\n"
                 "- Iron Head\n- Protect")                           # Ground/Steel: Rock Slide does a quarter
    foes = [mon(ctx.dex, rock, mine=False, slot=0), mon(ctx.dex, harmless, mine=False, slot=1)]
    resist = mon(ctx.dex, excadrill, mine=True, slot=None)
    same_weakness = mon(ctx.dex, charizard, mine=True, slot=None)
    v = make_view(ctx, [mon(ctx.dex, charizard, mine=True, slot=0), mon(ctx.dex, SNEASLER, mine=True, slot=1)], foes,
                  bench=[resist, same_weakness])
    threats = policy._threats(v)
    probs = policy._target_probs(v, threats)
    assert threats[(0, 0)][0] + threats[(0, 0)][1] > 1.0              # Rock Slide into Charizard (4x): a predicted KO
    good = policy._switch_value(v, threats, probs, 0, resist.poke)
    bad = policy._switch_value(v, threats, probs, 0, same_weakness.poke)
    assert good > bad + 0.5                                           # into the resist, not into the same weakness
    assert good > 0                                                   # and worth the switch cost
    # with nothing predicted to hit this slot, the same switch is not attractive
    calm = make_view(ctx, [mon(ctx.dex, DRAGONITE, mine=True, slot=0), mon(ctx.dex, SNEASLER, mine=True, slot=1)],
                     [mon(ctx.dex, harmless, mine=False, slot=0), mon(ctx.dex, harmless, mine=False, slot=1)],
                     bench=[resist])
    t2 = policy._threats(calm)
    assert policy._switch_value(calm, t2, policy._target_probs(calm, t2), 0, resist.poke) < 0




# ---- 7. Illusion --------------------------------------------------------------------------------------

def test_illusion_weights():
    assert rules.illusion_weight(["audino", "staraptor"], 0) == [0.0, 0.0]            # no Zoroark on their sheet
    w = rules.illusion_weight(["audino", "staraptor"], 1)
    assert w == [pytest.approx(1 / 3), pytest.approx(1 / 3)]
    assert rules.illusion_weight(["audino", "audino"], 1) == [0.5, 0.5]               # a duplicate gives it away
    assert rules.illusion_weight(["audino", ""], 1)[1] == 0.0                         # an empty slot is not a foe


def test_illusion_brought_prior():
    assert rules.illusion_brought_p(0, 4, 6) == pytest.approx(4 / 6)     # nothing seen: brought 4 of 6
    assert rules.illusion_brought_p(2, 4, 6) == pytest.approx(0.5)
    assert rules.illusion_brought_p(3, 4, 6) == pytest.approx(1 / 3)
    assert rules.illusion_brought_p(4, 4, 6) == 0.0                      # the whole bring seen without it
    w = rules.illusion_weight(["audino", "staraptor"], 1, 4, p_brought=0.5)
    assert w == [pytest.approx(0.125), pytest.approx(0.125)]
    assert rules.illusion_weight(["audino", "audino"], 1, 4, p_brought=0.0) == [0.5, 0.5]   # a duplicate is proof


def _illusion_view(ctx, revealed: list[str], active: list[str]):
    """An open-sheet doubles view: the foe's sheet has an unrevealed Zoroark plus the given revealed members."""
    def foe(sp, rev=True, ability=""):
        return SimpleNamespace(species=sp, fainted=False, revealed=rev, ability=ability)
    team = {f"p2: {sp}": foe(sp) for sp in revealed}
    team["p2: Zoroark"] = foe("Zoroark", rev=False, ability="illusion")
    sheet = ["Audino", "Staraptor", "Snorlax", "Kangaskhan", "Maushold", "Zoroark"]
    battle = SimpleNamespace(opponent_team=team, teampreview_opponent_team=[foe(x) for x in sheet])
    v = BattleView(battle, ctx.dex, None, {})
    v._opp = lambda p, slot: ("zoroark-view", p.species)
    v._find_illusion([team[f"p2: {sp}"] for sp in active])
    return v


def test_no_illusion_suspicion_once_the_whole_bring_is_seen(ctx):
    # regression (2026-12-14 no-prior run): an unbrought Zoroark kept a 1/3 suspicion on every foe all game
    v = _illusion_view(ctx, ["Audino", "Staraptor", "Snorlax", "Kangaskhan"], ["Audino", "Staraptor"])
    assert v.illusion_q(0) == 0.0 and v.illusion_q(1) == 0.0 and v.illusion is None
    # turn 1, only the two leads seen: scaled by P(brought) = (4-2)/(6-2), spread over 4 unconfirmed slots
    v = _illusion_view(ctx, ["Audino", "Staraptor"], ["Audino", "Staraptor"])
    assert v.illusion_q(0) == pytest.approx(0.5 / 4) and v.illusion is not None
    # three distinct seen, one of them benched: P(brought) = 1/3, 3 unconfirmed slots
    v = _illusion_view(ctx, ["Audino", "Staraptor", "Snorlax"], ["Audino", "Staraptor"])
    assert v.illusion_q(1) == pytest.approx((1 / 3) / 3)


def test_possible_hidden_zoroark_changes_the_threat_estimate(ctx, policy):
    me = [mon(ctx.dex, DRAGONITE, mine=True, slot=0), mon(ctx.dex, SNEASLER, mine=True, slot=1)]
    harmless = "Farigiraf @ Sitrus Berry\nAbility: Armor Tail\nEVs: 32 HP / 32 Def / 2 SpD\nBold Nature\n- Trick Room\n- Protect"
    foes = [mon(ctx.dex, harmless, mine=False, slot=0), mon(ctx.dex, harmless, mine=False, slot=1)]
    v = make_view(ctx, me, foes)
    base = policy._threats(v)
    v.illusion = mon(ctx.dex, ZOROARK, mine=False, slot=None)
    v._illusion_q = [1 / 3, 1 / 3]
    mixed = policy._threats(v)
    assert mixed[(0, 0)][0] > base[(0, 0)][0]                         # Zoroark's moves are now a possibility
    assert v.illusion_q(0) == pytest.approx(1 / 3)
    assert v.illusion_view(1).slot == 1


# ---- 5. One Mega per side (integration) ---------------------------------------------------------------

@needs_server
def test_two_mega_benchmark_teams_still_mega_once_per_side():
    import asyncio

    from teamfinder import benchmark
    from teamfinder.battle import MatchRunner, make_policy, policy_context
    spec = get_format("doubles-mc")
    c = policy_context(spec)
    teams, _ = benchmark.load_pool()
    two_megas = [t for t in teams if t.name in ("Charizard Tailwind", "Blastoise Salamence", "Sun TR")]
    pol = make_policy("greedy", c, 2)
    r = MatchRunner(spec.sim_format, pol, make_policy("greedy", c, 3))
    r.player_a.tracking.log = {}
    asyncio.run(r.play(two_megas[0], two_megas[1], 4))
    asyncio.run(r.play(two_megas[2], two_megas[0], 4))
    assert r.player_a.tracking.log
    for log in r.player_a.tracking.log.values():
        megas = [m[2][:2] for m in log if m[1] == "-mega"]
        assert megas.count("p1") <= 1 and megas.count("p2") <= 1
    assert pol.failures == 0
