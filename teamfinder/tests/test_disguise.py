"""Intact Disguise (Mimikyu): a hit pops it for 1/8 HP and has value; extra hits of a multi-hit move land; later hits are in full."""

import pytest

from teamfinder.formats import get_format

from .conftest import needs_showdown
from .test_bot_rules import GARCHOMP, make_view, mon

pytestmark = needs_showdown

MIMIKYU = """Mimikyu @ Life Orb
Ability: Disguise
EVs: 2 HP / 32 Atk / 32 Spe
Adamant Nature
- Play Rough
- Shadow Sneak
- Swords Dance
- Shadow Claw"""
ATTACKER = """Incineroar @ Sitrus Berry
Ability: Intimidate
EVs: 32 HP / 32 Atk / 2 Def
Adamant Nature
- Knock Off
- Fake Out
- Flare Blitz
- Parting Shot"""


@pytest.fixture(scope="module")
def ctx():
    from teamfinder.battle import policy_context
    return policy_context(get_format("doubles-md"))


def test_view_flags_and_busted_form(ctx):
    m = mon(ctx.dex, MIMIKYU, mine=False, slot=0)
    assert m.disguise_up and not m.busted().disguise_up
    assert m.busted().calc.species == "Mimikyu-Busted"


def test_busted_form_takes_full_damage(ctx):
    from teamfinder.bot.greedy import GreedyPolicy
    me = mon(ctx.dex, ATTACKER, mine=True, slot=0)
    foe = mon(ctx.dex, MIMIKYU, mine=False, slot=0)
    view = make_view(ctx, [me, mon(ctx.dex, GARCHOMP, mine=True, slot=1)], [foe, mon(ctx.dex, GARCHOMP, mine=False, slot=1)])
    intact = view.dmg(me, foe, "knockoff")
    assert intact.disguised
    full = view.dmg(me, foe.busted(), "knockoff")
    assert full.rolls and not full.disguised and full.mean > 0


def test_attacking_an_intact_disguise_has_value(ctx):
    from teamfinder.bot.greedy import GreedyPolicy
    p = GreedyPolicy(ctx.dex, ctx.prior, seed=0, temperature=0)
    me = mon(ctx.dex, ATTACKER, mine=True, slot=0)
    foe = mon(ctx.dex, MIMIKYU, mine=False, slot=0)
    view = make_view(ctx, [me, mon(ctx.dex, GARCHOMP, mine=True, slot=1)], [foe, mon(ctx.dex, GARCHOMP, mine=False, slot=1)])
    th = p._threats(view)
    pr = p._target_probs(view, th)
    w = {j: p._foe_weight(view, th, pr, j) for j, f in enumerate(view.opp) if f}
    o = p._move_option(None, view, 0, "knockoff", 1, False, th, pr, w)
    assert 0 in o.dmg and 0.05 < o.dmg[0][0] < 0.4 and o.dmg[0][1] == 0.0      # chip + shield, never a KO
