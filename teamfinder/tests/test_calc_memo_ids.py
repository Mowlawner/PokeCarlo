"""Damage memos must never serve one Pokemon's calc for another.

Found while chasing run-to-run nondeterminism in teams with our own Mimikyu and Zoroark-Hisui
(results/2026-12-15-choice-lock.md): `BattleView.dmg` keyed its memo on `id()` of the two MonViews, and the
temporary views built for an intact Disguise (`busted()`) and a hidden Illusion user (`illusion_view()`) are freed right
after use, so a later temporary could reuse the id and get the earlier one's damage. Whether ids get reused depends on
memory allocation, so identical-seed runs could play different games."""

import gc

import pytest

from teamfinder.bot.state import _calc_key
from teamfinder.formats import get_format

from .conftest import needs_showdown
from .test_bot_rules import GARCHOMP, make_view, mon

pytestmark = needs_showdown

MIMIKYU = """Mimikyu @ Life Orb
Ability: Disguise
EVs: 31 HP / 30 Atk / 5 Def
Adamant Nature
- Play Rough
- Shadow Sneak
- Wood Hammer
- Shadow Claw"""
ZOROARK = """Zoroark-Hisui @ Focus Sash
Ability: Illusion
EVs: 2 HP / 32 SpA / 32 Spe
Timid Nature
- Shadow Ball
- Hyper Voice
- Flamethrower
- Focus Blast"""


@pytest.fixture(scope="module")
def ctx():
    from teamfinder.battle import policy_context
    return policy_context(get_format("singles-md"))


def test_temporary_views_never_share_a_memo_entry(ctx):
    """Alternate freed temporaries (busted Mimikyu, the hidden Zoroark at the shown HP) through one view's memo: every
    result must match a fresh calc for that very Pokemon."""
    me = mon(ctx.dex, GARCHOMP, mine=True, slot=0)
    shown = mon(ctx.dex, MIMIKYU, mine=False, slot=0, hp_frac=0.6)
    v = make_view(ctx, [me], [shown])
    v.illusion = mon(ctx.dex, ZOROARK, mine=False, slot=None)
    v._illusion_q = [0.5, 0.0]
    for _ in range(200):
        for make in (shown.busted, lambda: v.illusion_view(0)):
            tmp = make()
            got = v.dmg(me, tmp, "earthquake").rolls
            fresh = make_view(ctx, [me], [shown]).dmg(me, tmp, "earthquake").rolls
            assert got == fresh, f"memo served another Pokemon's damage for {tmp.calc.species}"
            del tmp
            gc.collect()


def test_shared_calc_key_uses_stat_values_not_object_identity(ctx):
    a = mon(ctx.dex, GARCHOMP, mine=True, slot=0).calc
    b = mon(ctx.dex, GARCHOMP.replace("Jolly", "Adamant"), mine=False, slot=0).calc
    assert a.stats != b.stats and _calc_key(a) != _calc_key(b)
    c = mon(ctx.dex, GARCHOMP, mine=False, slot=0).calc       # same set rebuilt: equal contents give the same key
    assert c.stats is not a.stats and _calc_key(a) == _calc_key(c)
