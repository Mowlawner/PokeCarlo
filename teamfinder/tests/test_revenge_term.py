"""Revenge-kill bring term (bot/greedy.py `revenge`, protocol benchmarks/preregistered/revenge_scorer_protocol.md).

rk(i, j): member i KOs foe j from half HP before j moves (speed incl. Scarf, or priority); w_j: foe j's speed threat to our six.
The bring part is weight x mean_j w_j x max over the bring of rk."""

import pytest

from teamfinder.bot import greedy
from teamfinder.formats import get_format

from .conftest import needs_showdown
from .test_bot_rules import make_view, mon

pytestmark = needs_showdown

SCARF_CHOMP = """Garchomp @ Choice Scarf
Ability: Rough Skin
EVs: 2 HP / 32 Atk / 32 Spe
Jolly Nature
- Earthquake
- Dragon Claw
- Stone Edge
- Fire Fang"""
SLOW_CHOMP = SCARF_CHOMP.replace("Choice Scarf", "Life Orb").replace("Jolly", "Brave").replace("2 HP / 32 Atk / 32 Spe", "32 HP / 32 Atk / 2 Def")
MIMIKYU = """Mimikyu @ Life Orb
Ability: Disguise
EVs: 31 HP / 30 Atk / 5 Def
Adamant Nature
- Play Rough
- Shadow Sneak
- Wood Hammer
- Swords Dance"""
# a fast special attacker that outspeeds an unscarfed Garchomp
GENGAR = """Gengar @ Focus Sash
Ability: Cursed Body
EVs: 2 HP / 32 SpA / 32 Spe
Timid Nature
- Shadow Ball
- Sludge Bomb
- Focus Blast
- Protect"""
SLOWBRO = """Slowbro @ Leftovers
Ability: Regenerator
EVs: 32 HP / 32 Def / 2 SpD
Relaxed Nature
- Scald
- Psychic
- Slack Off
- Calm Mind"""


@pytest.fixture(scope="module")
def ctx():
    from teamfinder.battle import policy_context
    return policy_context(get_format("singles-md"))


@pytest.fixture(scope="module")
def pol(ctx):
    from teamfinder.battle import make_policy
    return make_policy("search-d1-allystay-revenge", ctx, 1)


def pair(ctx, me_text, foe_text):
    a, b = mon(ctx.dex, me_text, mine=True, slot=0), mon(ctx.dex, foe_text, mine=False, slot=0)
    return make_view(ctx, [a], [b]), a, b


def test_revenge_ko_needs_to_move_first(ctx, pol):
    v, a, b = pair(ctx, SCARF_CHOMP, GENGAR)
    assert a.spe > b.spe and pol._revenge_ko(v, a, b) > 0.5          # Scarf outspeeds Gengar and KOs it from half HP
    v, a, b = pair(ctx, SLOW_CHOMP, GENGAR)
    assert a.spe < b.spe and pol._revenge_ko(v, a, b) == 0.0         # the same hits, but Gengar moves first


def test_priority_counts_as_moving_first(ctx, pol):
    v, a, b = pair(ctx, MIMIKYU, GENGAR)
    assert a.spe < b.spe and pol._revenge_ko(v, a, b) > 0.0           # Shadow Sneak into a half-HP Gengar


def test_threat_weight_favours_fast_hard_hitters(ctx, pol):
    me = [mon(ctx.dex, t, mine=True, slot=None) for t in (SLOW_CHOMP, MIMIKYU)]
    foes = [mon(ctx.dex, t, mine=False, slot=None) for t in (GENGAR, SLOWBRO)]
    v = make_view(ctx, [], [], bench=me)
    for f in foes:
        v._speeds(f, False)
    dfn = [[pol._best_frac(v, f, a, mega=False, foe_mega=False) for f in foes] for a in me]
    rk, w = pol._revenge_tables(v, me, foes, dfn)
    assert w[0] > w[1] == 0.0                                          # Slowbro outspeeds nobody here


def test_term_is_singles_only_and_off_by_default(ctx):
    from teamfinder.battle import make_policy, policy_context
    assert greedy.REVENGE_DEFAULT == {"singles": 0.0, "doubles": 0.0}
    assert make_policy("search-d1-allystay", ctx, 1)._revenge_weight() == 0.0
    assert make_policy("search-d1-allystay-revenge", ctx, 1)._revenge_weight() == greedy.REVENGE_WEIGHT
    dctx = policy_context(get_format("doubles-mc"))
    assert make_policy("search-d1-allystay-revenge", dctx, 1)._revenge_weight() == 0.0


def test_bring_value_credits_the_revenge_killer(ctx, pol):
    """The revenge part, computed from the tables, is larger for a bring with the Scarf user than for one with the slow one."""
    me = [mon(ctx.dex, t, mine=True, slot=None) for t in (SCARF_CHOMP, SLOW_CHOMP)]
    foes = [mon(ctx.dex, t, mine=False, slot=None) for t in (GENGAR, SLOWBRO)]
    v = make_view(ctx, [], [], bench=me)
    for f in foes:
        v._speeds(f, False)
    dfn = [[pol._best_frac(v, f, a, mega=False, foe_mega=False) for f in foes] for a in me]
    rk, w = pol._revenge_tables(v, me, foes, dfn)
    part = lambda i: greedy.REVENGE_WEIGHT * sum(w[j] * rk[i][j] for j in range(2)) / 2
    assert part(0) > part(1)
