"""Mega now or later (greedy.py, mega_timing="timed"): the bonus follows the form's real gain and what waiting risks."""

from types import SimpleNamespace

import pytest

from teamfinder.bot.greedy import GreedyPolicy, PreviewInfo
from teamfinder.calc import mon_from_set
from teamfinder.formats import get_format
from teamfinder.teams import parse_set

from .conftest import needs_showdown
from .test_bot_rules import make_view, mon

pytestmark = needs_showdown

DRAGONITE = """Dragonite @ Dragoninite
Ability: Inner Focus
EVs: 2 HP / 32 Atk / 32 Spe
Adamant Nature
- Extreme Speed
- Dragon Claw
- Fake Out
- Protect"""
INCINEROAR = """Incineroar @ Sitrus Berry
Ability: Intimidate
EVs: 32 HP / 32 Atk / 2 Def
Adamant Nature
- Flare Blitz
- Knock Off
- Fake Out
- Parting Shot"""
GARCHOMP = """Garchomp @ Life Orb
Ability: Rough Skin
EVs: 2 HP / 32 Atk / 32 Spe
Jolly Nature
- Dragon Claw
- Earthquake
- Rock Slide
- Protect"""


@pytest.fixture(scope="module")
def ctx():
    from teamfinder.battle import policy_context
    return policy_context(get_format("doubles-md"))


def mega_mon(dex, text, **kw):
    m = mon(dex, text, mine=True, slot=0, **kw)
    m.mega_calc = mon_from_set(dex, parse_set(text, scale="sp"), mega=True)
    return m


def battle_for(species):
    return SimpleNamespace(battle_tag="b1", turn=1)


def setup(ctx, foe_text, timing):
    p = GreedyPolicy(ctx.dex, ctx.prior, seed=0, temperature=0, mega_timing=timing)
    me = mega_mon(ctx.dex, DRAGONITE)
    foe = mon(ctx.dex, foe_text, mine=False, slot=0)
    view = make_view(ctx, [me, None], [foe, None])
    p.preview["b1"] = PreviewInfo({"dragonite": 0.5}, "dragonite")
    th = p._threats(view)
    return p, view, th, p._target_probs(view, th)


def test_always_mode_is_the_flat_bonus(ctx):
    p, view, th, pr = setup(ctx, INCINEROAR, "always")
    assert p._mega_bonus(battle_for("dragonite"), view, 0, th, pr) == pytest.approx(0.45)


def test_inner_focus_dragonite_waits_for_a_fake_out(ctx):
    p, view, th, pr = setup(ctx, INCINEROAR, "timed")
    assert p._flinch_swing(view, 0, pr) < 0               # Multiscale does not block the flinch, Inner Focus does
    assert p._mega_bonus(battle_for("dragonite"), view, 0, th, pr) < 0.1
    quiet = INCINEROAR.replace("- Fake Out\n", "- Close Combat\n")
    p2, view2, th2, pr2 = setup(ctx, quiet, "timed")
    assert p2._flinch_swing(view2, 0, pr2) == 0
    assert p2._mega_bonus(battle_for("dragonite"), view2, 0, th2, pr2) > p._mega_bonus(battle_for("dragonite"), view, 0, th, pr)


def test_bonus_grows_with_the_risk_of_losing_the_mega(ctx):
    p, view, th, pr = setup(ctx, GARCHOMP, "timed")
    th_lo = {k: (v[0], 0.0, *v[2:]) for k, v in th.items()}
    th_hi = {k: (v[0], 0.9, *v[2:]) for k, v in th.items()}
    assert (p._mega_bonus(battle_for("dragonite"), view, 0, th_hi, pr)
            > p._mega_bonus(battle_for("dragonite"), view, 0, th_lo, pr))


def test_mega_events_are_logged(ctx):
    p, view, th, pr = setup(ctx, GARCHOMP, "timed")
    battle = SimpleNamespace(battle_tag="b1", turn=3, can_mega_evolve=[True, False])
    order = SimpleNamespace(first_order=SimpleNamespace(mega=False), second_order=SimpleNamespace(mega=False))
    p._log_mega(battle, view, order)
    assert p.mega_events and p.mega_events[0]["now"] is False and p.mega_events[0]["mon"] == "Dragonite"
