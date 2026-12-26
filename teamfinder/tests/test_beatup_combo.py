"""Beat Up at a Justified partner (greedy._beatup_ally_value): each hit is a Dark hit, so the partner gains an Attack stage."""

import pytest

from teamfinder.formats import get_format

from .conftest import needs_showdown
from .test_bot_rules import GARCHOMP, make_view, mon

pytestmark = needs_showdown

WHIMSICOTT = """Whimsicott @ Focus Sash
Ability: Prankster
EVs: 2 HP / 32 SpA / 32 Spe
Timid Nature
- Beat Up
- Moonblast
- Tailwind
- Protect"""
VIRIZION = """Virizion @ Life Orb
Ability: Justified
EVs: 2 HP / 32 Atk / 32 Spe
Jolly Nature
- Close Combat
- Leaf Blade
- Stone Edge
- Protect"""
INCINEROAR = """Incineroar @ Sitrus Berry
Ability: Intimidate
EVs: 32 HP / 32 Atk / 2 Def
Adamant Nature
- Flare Blitz
- Knock Off
- Fake Out
- Parting Shot"""


@pytest.fixture(scope="module")
def ctx():
    from teamfinder.battle import policy_context
    return policy_context(get_format("doubles-md"))


def scene(ctx, ally_text=VIRIZION, bench=()):
    from teamfinder.bot.greedy import GreedyPolicy
    p = GreedyPolicy(ctx.dex, ctx.prior, seed=0, temperature=0)
    p.beatup_combo = True          # opt-in since 2026-12-26 (`~beatup`)
    me = mon(ctx.dex, WHIMSICOTT, mine=True, slot=0)
    ally = mon(ctx.dex, ally_text, mine=True, slot=1)
    foes = [mon(ctx.dex, INCINEROAR, mine=False, slot=0), mon(ctx.dex, GARCHOMP, mine=False, slot=1)]
    benched = [mon(ctx.dex, t, mine=True, slot=None) for t in bench]
    view = make_view(ctx, [me, ally], foes, bench=benched)
    th = p._threats(view)
    pr = p._target_probs(view, th)
    w = {j: p._foe_weight(view, th, pr, j) for j, f in enumerate(view.opp) if f}
    return p, view, th, pr, w


def test_beat_up_at_justified_partner_is_worth_it(ctx):
    p, view, th, pr, w = scene(ctx, bench=(INCINEROAR, GARCHOMP))
    at_ally = p._move_option(None, view, 0, "beatup", -2, False, th, pr, w)
    at_foe = p._move_option(None, view, 0, "beatup", 1, False, th, pr, w)
    assert at_ally.misc > 0.25
    assert at_ally.misc > at_foe.misc + 0.2


def test_value_saturates_once_the_boost_is_enough(ctx):
    few = scene(ctx)
    many = scene(ctx, bench=(INCINEROAR, GARCHOMP))
    a = few[0]._move_option(None, few[1], 0, "beatup", -2, False, few[2], few[3], few[4]).misc
    b = many[0]._move_option(None, many[1], 0, "beatup", -2, False, many[2], many[3], many[4]).misc
    assert a > 0.25 and abs(b - a) < 0.1        # two hits already put most targets in KO range; more hits add little


def test_no_justified_no_combo(ctx):
    plain = VIRIZION.replace("Justified", "Overgrow")
    p, view, th, pr, w = scene(ctx, ally_text=plain, bench=(INCINEROAR,))
    assert p._beatup_ally_value(view, 0, view.me[1], w, 1.0) == 0.0


def test_scorer_leads_the_combo(ctx):
    from teamfinder.bot import lead
    me = mon(ctx.dex, WHIMSICOTT, mine=True, slot=None)
    vz = mon(ctx.dex, VIRIZION, mine=True, slot=None)
    gar = mon(ctx.dex, GARCHOMP, mine=True, slot=None)
    tr = [lead.traits(ctx.dex, v) for v in (me, vz, gar)]
    assert tr[0].beatup and tr[1].justified and not tr[2].beatup
    p = lead.Pressure([0.5, 0.5], 0.0, 0.0, 0.0, 0)
    flat = [0.5] * 3
    assert lead.lead_extra((0, 1), (0, 1, 2), tr, p, flat, flat) > lead.lead_extra((0, 2), (0, 1, 2), tr, p, flat, flat) + 0.4
    assert lead.bring_extra((0, 1, 2), tr, p) > lead.bring_extra((0, 2), tr, p)


def test_partner_protect_cancels_the_combo(ctx):
    p, view, th, pr, w = scene(ctx, bench=(INCINEROAR, GARCHOMP))
    bu = p._move_option(None, view, 0, "beatup", -2, False, th, pr, w)
    prot = p._move_option(None, view, 1, "protect", 0, False, th, pr, w)
    cc = p._move_option(None, view, 1, "closecombat", 1, False, th, pr, w)
    assert bu.beatup_ally and prot.protects
    assert p._joint_value(bu, prot, w, view) < p._joint_value(bu, cc, w, view) - 1.0


def test_nobeatup_option_drops_the_combo(ctx):
    """The combo is off by default and opt-in through `~beatup` (2026-12-26 defaults audit); `~nobeatup` still switches it
    off. Off: Beat Up at the partner gets no combo value and the bring traits lose it."""
    from teamfinder.battle import make_policy
    p, view, th, pr, w = scene(ctx, bench=(INCINEROAR, GARCHOMP))
    on = p._move_option(None, view, 0, "beatup", -2, False, th, pr, w)
    assert make_policy("greedy", ctx, seed=0).beatup_combo is False
    assert make_policy("greedy~beatup", ctx, seed=0).beatup_combo is True
    off_p = make_policy("greedy~nobeatup", ctx, seed=0)
    assert off_p.beatup_combo is False and p.beatup_combo is True
    off_p.temperature = 0
    off = off_p._move_option(None, view, 0, "beatup", -2, False, th, pr, w)
    assert not off.beatup_ally and off.misc < on.misc - 0.25
