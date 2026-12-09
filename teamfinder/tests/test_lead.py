"""Lead/bring terms (bot/lead.py): Intimidate, Fake Out pressure and cover, priority, redirection."""

from __future__ import annotations

import pytest

from teamfinder.bot import lead
from teamfinder.bot.greedy import GreedyPolicy

from .conftest import needs_showdown
from .test_bot_rules import DRAGONITE, GARCHOMP, INDEEDEE, KINGAMBIT, SNEASLER, ctx, mon  # noqa: F401

pytestmark = needs_showdown

INCINEROAR = """Incineroar @ Sitrus Berry
Ability: Intimidate
EVs: 32 HP / 32 Atk / 2 Def
Adamant Nature
- Flare Blitz
- Knock Off
- Fake Out
- Parting Shot"""
TSAREENA = """Tsareena @ Sitrus Berry
Ability: Queenly Majesty
EVs: 32 HP / 32 Atk / 2 Def
Adamant Nature
- Power Whip
- High Jump Kick
- Triple Axel
- Protect"""


def views(ctx, texts, mine):
    return [mon(ctx.dex, t, mine=mine, slot=None) for t in texts]


def test_foe_pressure_counts_leaders(ctx):
    foes = views(ctx, [INCINEROAR, GARCHOMP, DRAGONITE], False)
    p = lead.foe_pressure(ctx.dex, foes)
    assert p.p_int > 0.3 and p.p_fo > 0.3
    assert p.lead_p[0] > p.lead_p[1]            # Fake Out + Intimidate user leads more often than a plain attacker
    none = lead.foe_pressure(ctx.dex, views(ctx, [GARCHOMP, DRAGONITE], False))
    assert none.p_int == 0.0 and none.p_fo == 0.0


def test_traits(ctx):
    king, tsa, garch = (lead.traits(ctx.dex, v) for v in views(ctx, [KINGAMBIT, TSAREENA, GARCHOMP], True))
    assert king.punish > 0 and king.hurt == 0       # Defiant physical attacker gains from Intimidate
    assert tsa.blocker and not king.blocker
    assert garch.hurt > 0 and garch.punish == 0     # plain physical attacker loses
    assert lead.traits(ctx.dex, views(ctx, [INDEEDEE], True)[0]).redirector


def test_intimidate_lead_prefers_punisher_over_victim(ctx):
    mine = views(ctx, [KINGAMBIT, GARCHOMP, DRAGONITE], True)
    tr = [lead.traits(ctx.dex, v) for v in mine]
    p = lead.foe_pressure(ctx.dex, views(ctx, [INCINEROAR, DRAGONITE], False))
    flat = [0.5] * 3
    with_king = lead.lead_extra((0, 2), (0, 1, 2), tr, p, flat, flat)
    with_garch = lead.lead_extra((1, 2), (0, 1, 2), tr, p, flat, flat)
    assert with_king > with_garch


def test_blocker_in_lead_or_back_cuts_fake_out_cost(ctx):
    mine = views(ctx, [GARCHOMP, DRAGONITE, TSAREENA], True)
    tr = [lead.traits(ctx.dex, v) for v in mine]
    p = lead.foe_pressure(ctx.dex, views(ctx, [SNEASLER, GARCHOMP], False))
    flat = [0.5] * 3
    no_cover = lead.lead_extra((0, 1), (0, 1), tr, p, flat, flat)      # no blocker brought
    back = lead.lead_extra((0, 1), (0, 1, 2), tr, p, flat, flat)       # blocker in the back
    front = lead.lead_extra((0, 2), (0, 1, 2), tr, p, flat, flat)      # blocker in the lead
    assert no_cover < back < front


def test_bring_wants_blocker_and_punisher_when_threatened(ctx):
    mine = views(ctx, [GARCHOMP, DRAGONITE, TSAREENA, KINGAMBIT], True)
    tr = [lead.traits(ctx.dex, v) for v in mine]
    p = lead.foe_pressure(ctx.dex, views(ctx, [INCINEROAR, SNEASLER], False))
    assert lead.bring_extra((0, 1, 2), tr, p) > lead.bring_extra((0, 1), tr, p)
    assert lead.bring_extra((0, 1, 3), tr, p) > lead.bring_extra((0, 1), tr, p)
    quiet = lead.foe_pressure(ctx.dex, views(ctx, [GARCHOMP, DRAGONITE], False))
    assert lead.bring_extra((0, 1, 2), tr, quiet) < lead.bring_extra((0, 1, 2), tr, p)


def test_lead_aware_flag_exists(ctx):
    assert GreedyPolicy(ctx.dex, ctx.prior, seed=0).lead_aware
    assert not GreedyPolicy(ctx.dex, ctx.prior, seed=0, lead_aware=False).lead_aware
