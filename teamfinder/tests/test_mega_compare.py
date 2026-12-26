"""mega_compare (search.py): the search prices the best Mega line against the best plain line, with the base form's own typing,
ability and stats on the plain side. Delay cases (Dragonite vs Fake Out, Sceptile vs Ice Beam) and a Mega-now case (Charizard Y)."""

import time
from types import SimpleNamespace

import pytest

from teamfinder.bot.greedy import PreviewInfo
from teamfinder.bot.search import SearchPolicy, Side, SimState
from teamfinder.calc import mon_from_set
from teamfinder.teams import parse_set

from .conftest import needs_showdown
from .test_bot_rules import ctx, make_view, mon  # noqa: F401

pytestmark = needs_showdown

DRAGONITE = """Dragonite @ Dragoninite
Ability: Inner Focus
EVs: 2 HP / 32 Atk / 32 Spe
Adamant Nature
- Extreme Speed
- Dragon Claw
- Fake Out
- Protect"""
SCEPTILE = """Sceptile @ Sceptilite
Ability: Overgrow
EVs: 2 HP / 32 SpA
Modest Nature
- Leaf Storm
- Dragon Pulse
- Focus Blast
- Protect"""
CHARIZARD = """Charizard @ Charizardite Y
Ability: Blaze
EVs: 2 HP / 32 SpA / 32 Spe
Timid Nature
- Heat Wave
- Solar Beam
- Air Slash
- Protect"""
INCINEROAR = """Incineroar @ Sitrus Berry
Ability: Intimidate
EVs: 32 HP / 32 Atk / 2 Def
Adamant Nature
- Flare Blitz
- Knock Off
- Fake Out
- Parting Shot"""
WEAVILE = """Weavile @ Sitrus Berry
Ability: Pressure
EVs: 2 HP / 32 Atk / 32 Spe
Jolly Nature
- Ice Beam
- Knock Off
- Low Kick
- Protect"""
FAKEOUTER = """Incineroar @ Sitrus Berry
Ability: Intimidate
EVs: 32 HP / 32 Atk / 2 Def
Adamant Nature
- Fake Out
- Protect
- Helping Hand
- Taunt"""
PRIMARINA = """Primarina @ Sitrus Berry
Ability: Torrent
EVs: 2 HP / 32 SpA / 32 Spe
Modest Nature
- Hydro Pump
- Moonblast
- Sparkling Aria
- Protect"""
VENUSAUR = """Venusaur @ Sitrus Berry
Ability: Overgrow
EVs: 32 HP / 32 SpA
Modest Nature
- Giga Drain
- Sludge Bomb
- Sleep Powder
- Protect"""
SINISTCHA = """Sinistcha @ Sitrus Berry
Ability: Hospitality
EVs: 32 HP / 32 Def / 2 SpD
Bold Nature
- Matcha Gotcha
- Rage Powder
- Life Dew
- Protect"""


def mega_mon(dex, text, slot=0):
    m = mon(dex, text, mine=True, slot=slot)
    m.mega_calc = mon_from_set(dex, parse_set(text, scale="sp"), mega=True)
    return m


def run(ctx, me_text, foe_texts, desig, compare=True, margin=0.03):
    p = SearchPolicy(ctx.dex, ctx.prior, seed=0, temperature=0, depth=1, ally_cost=True, ally_stay=True, mega_compare=compare, mega_margin=margin)
    me = [mega_mon(ctx.dex, me_text), None]
    foes = [mon(ctx.dex, t, mine=False, slot=i) for i, t in enumerate(foe_texts)]
    v = make_view(ctx, me, foes)
    v.opp_bench = []
    st = SimState(Side(list(v.me), list(v.my_bench)), Side(list(v.opp), list(v.opp_bench)), {}, {}, 1)
    pv, shim = p._perspective(st, "a")
    p.preview["sim"] = PreviewInfo({desig: 0.5}, desig)
    order = p._search(shim, pv, time.perf_counter())
    return p, order


def test_the_option_is_off_by_default_and_registered(ctx):
    from teamfinder.battle import POLICIES, make_policy
    assert make_policy("search-d1-allystay", ctx).mega_compare is False
    assert make_policy("search-d1-megacmp", ctx).mega_compare is True and "search-d1-megacmp" in POLICIES


def test_compare_mode_has_no_flat_bonus(ctx):
    p = SearchPolicy(ctx.dex, ctx.prior, seed=0, temperature=0, mega_compare=True)
    me = [mega_mon(ctx.dex, DRAGONITE), None]
    v = make_view(ctx, me, [mon(ctx.dex, INCINEROAR, mine=False, slot=0), None])
    p.preview["b"] = PreviewInfo({"dragonite": 0.5}, "dragonite")
    assert p._mega_bonus(SimpleNamespace(battle_tag="b", turn=1), v, 0) == 0.0 and p._cmp_ok


def test_dragonite_waits_behind_inner_focus_against_a_fake_out_lead(ctx):
    p, order = run(ctx, DRAGONITE, [FAKEOUTER, SINISTCHA], "dragonite")
    print(p.last_mega, [(round(v, 2), [(o.kind, o.move, o.mega) for o in ab]) for v, _, ab in p.last["ours"]])
    assert p.last_mega["waited"] is True and p.last_mega["wait"] > p.last_mega["mega"]
    assert not any(o.mega for o in p.last["ours"][0][2])


def test_dragonite_evolves_when_no_fake_out_is_coming(ctx):
    quiet = FAKEOUTER.replace("- Fake Out\n", "- Close Combat\n")
    p, order = run(ctx, DRAGONITE, [quiet, SINISTCHA], "dragonite")
    assert p.last_mega["waited"] is False and any(o.mega for o in p.last["ours"][0][2])


def test_sceptile_stays_pure_grass_against_ice_beam(ctx):
    p, order = run(ctx, SCEPTILE, [WEAVILE, SINISTCHA], "sceptile")
    print(p.last_mega, [(round(v, 2), [(o.kind, o.move, o.mega) for o in ab]) for v, _, ab in p.last["ours"]])
    assert p.last_mega["waited"] is True
    assert not any(o.mega for o in p.last["ours"][0][2])


def test_charizard_y_wants_its_sun_on_turn_one(ctx):
    p, order = run(ctx, CHARIZARD, [PRIMARINA, VENUSAUR], "charizard")
    print(p.last_mega, [(round(v, 2), [(o.kind, o.move, o.mega) for o in ab]) for v, _, ab in p.last["ours"]])
    assert p.last_mega["waited"] is False and p.last_mega["mega"] > p.last_mega["wait"]
    assert any(o.mega for o in p.last["ours"][0][2])


def test_one_mega_per_battle_still_holds(ctx):
    p, order = run(ctx, DRAGONITE, [FAKEOUTER, SINISTCHA], "dragonite")
    assert all(not (a.mega and b.mega) for _, _, (a, b) in p.last["ours"])


def test_the_plain_branch_keeps_the_base_forms_typing_ability_and_stats(ctx):
    base = mega_mon(ctx.dex, SCEPTILE)
    assert list(base.calc.types) == ["Grass"] and base.mega_calc.types == ("Grass", "Dragon") or list(base.mega_calc.types) == ["Grass", "Dragon"]
    assert base.calc.ability == "overgrow" and base.mega_calc.ability == "lightningrod"
    assert base.mega_calc.stats["spe"] > base.calc.stats["spe"]
    d = mega_mon(ctx.dex, DRAGONITE)
    assert d.calc.ability == "innerfocus" and d.mega_calc.ability == "multiscale"
