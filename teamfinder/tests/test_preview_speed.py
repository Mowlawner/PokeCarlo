"""Bring scorer speed mode "ko" (bot/greedy.py, protocol benchmarks/preregistered/speed_scorer_protocol.md):
first-strike OHKO discounts the foe's hit, Moxie and pivot moves get a modest value; "flat" keeps the old +0.1 speed edge."""

import pytest

from teamfinder.bot import greedy
from teamfinder.formats import get_format

from .conftest import needs_showdown
from .test_bot_rules import make_view, mon

pytestmark = needs_showdown

QUAQ = """Quaquaval @ Choice Scarf
Ability: Moxie
EVs: 2 HP / 32 Atk / 32 Spe
Adamant Nature
- Aqua Step
- Close Combat
- Flip Turn
- Ice Spinner"""
ZARD = """Charizard @ Life Orb
Ability: Blaze
EVs: 2 HP / 32 SpA / 32 Spe
Timid Nature
- Flamethrower
- Air Slash
- Protect
- Roost"""
MIMIKYU = """Mimikyu @ Life Orb
Ability: Disguise
EVs: 31 HP / 30 Atk / 5 Def
Adamant Nature
- Play Rough
- Shadow Sneak
- Wood Hammer
- Shadow Claw"""


@pytest.fixture(scope="module")
def ctx():
    from teamfinder.battle import policy_context
    return policy_context(get_format("singles-md"))


@pytest.fixture(scope="module")
def pol(ctx):
    from teamfinder.battle import make_policy
    return make_policy("search-d1-allystay-ko", ctx, 1)


def pair(ctx, me_text, foe_text, item=None):
    a, b = mon(ctx.dex, me_text, mine=True, slot=0, item=item), mon(ctx.dex, foe_text, mine=False, slot=0)
    return make_view(ctx, [a], [b]), a, b


def with_text(text, old, new):
    assert old in text
    return text.replace(old, new)


def test_faster_ohko_counts_slower_does_not(ctx, pol):
    v, a, b = pair(ctx, QUAQ, ZARD)
    assert a.spe > b.spe and pol._first_ko(v, a, b, mega=False) == pytest.approx(1.0)     # Scarf Aqua Step OHKOs a 2 HP Charizard
    v, a, b = pair(ctx, QUAQ, ZARD, item="leftovers")
    assert a.spe < b.spe and pol._first_ko(v, a, b, mega=False) == 0.0                     # same hit, but Charizard moves first


def test_priority_counts_even_when_slower(ctx, pol):
    band_jet = with_text(with_text(QUAQ, "Choice Scarf", "Choice Band"), "- Ice Spinner", "- Aqua Jet")
    v, a, b = pair(ctx, band_jet, ZARD)
    assert a.spe < b.spe and pol._first_ko(v, a, b, mega=False) > 0.0
    no_jet = with_text(QUAQ, "Choice Scarf", "Choice Band")
    v, a, b = pair(ctx, no_jet, ZARD)
    assert pol._first_ko(v, a, b, mega=False) == 0.0


def test_intact_disguise_is_never_ohkod(ctx, pol):
    v, a, b = pair(ctx, QUAQ, MIMIKYU)
    assert a.spe > b.spe and pol._first_ko(v, a, b, mega=False) == 0.0


def test_ko_mode_discounts_the_foes_hit_and_drops_the_flat_edge(ctx, pol):
    v, a, b = pair(ctx, QUAQ, ZARD)
    off_f, dfn_f, o, *_ = pol._preview_pair(v, a, b, False)
    off_k, dfn_k, o_k, *_ = pol._preview_pair(v, a, b, True)
    p = pol._first_ko(v, a, b, mega=False)
    assert off_f == pytest.approx(o + 0.1) and dfn_f > 0.3                                  # flat: +0.1 for speed, full hit
    assert dfn_k == pytest.approx(dfn_f * (1 - greedy.KO_DISCOUNT * p))
    assert off_k == pytest.approx(o + greedy.MOXIE_VALUE * p)                               # no flat edge; Moxie instead


def test_no_ko_no_discount(ctx, pol):
    v, a, b = pair(ctx, QUAQ, MIMIKYU)
    off_f, dfn_f, o, *_ = pol._preview_pair(v, a, b, False)
    off_k, dfn_k, *_ = pol._preview_pair(v, a, b, True)
    assert dfn_k == pytest.approx(dfn_f) and off_k == pytest.approx(off_f - 0.1)


def test_moxie_value_only_for_moxie(ctx, pol):
    v, a, b = pair(ctx, QUAQ, ZARD)
    with_moxie = pol._preview_pair(v, a, b, True)[0]
    v2, a2, b2 = pair(ctx, with_text(QUAQ, "Ability: Moxie", "Ability: Torrent"), ZARD)
    assert with_moxie - pol._preview_pair(v2, a2, b2, True)[0] == pytest.approx(greedy.MOXIE_VALUE)


def test_pivot_support_in_ko_mode_only(ctx, pol):
    pivot = mon(ctx.dex, QUAQ, mine=True, slot=None)
    plain = mon(ctx.dex, with_text(QUAQ, "- Flip Turn", "- Liquidation"), mine=True, slot=None)
    assert pol._preview_support(pivot, True) - pol._preview_support(plain, True) == pytest.approx(greedy.PIVOT_VALUE)
    assert pol._preview_support(pivot, False) == pol._preview_support(plain, False)


def test_modes_and_defaults(ctx):
    from teamfinder.battle import make_policy
    assert make_policy("search-d1-allystay-ko", ctx, 1)._preview_speed_mode() == "ko"
    assert make_policy("search-d1-allystay-flat", ctx, 1)._preview_speed_mode() == "flat"
    assert make_policy("search-d1-allystay", ctx, 1)._preview_speed_mode() == greedy.PREVIEW_SPEED_DEFAULT["singles"]
    assert greedy.PREVIEW_SPEED_DEFAULT["doubles"] == "flat"            # doubles are not tested by the protocol
