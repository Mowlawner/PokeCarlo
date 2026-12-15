"""Audit of the singles bot's entry-hazard handling (2026-12-14): one test per gap found, plus what already worked.

Models: hazards="none" (ignore hazards), "basic" (bot/hazards.py as first written, the default), "full" (the audited model).
Each gap test shows the "basic" behaviour (the gap) and the "full" fix; the first block documents what basic already did right."""
import pytest
from poke_env.battle import SideCondition as SC

from teamfinder.bot import hazards
from teamfinder.bot.greedy import GreedyPolicy

from .conftest import needs_showdown
from .test_bot_rules import GARCHOMP, KINGAMBIT, mon, option
from .test_hazards import CHARIZARD, SKARM, ctx, view_with  # noqa: F401  (ctx: module fixture)

pytestmark = needs_showdown

TOXAPEX = """Toxapex @ Black Sludge
Ability: Regenerator
EVs: 32 HP / 2 Def / 32 SpD
Bold Nature
- Toxic
- Recover
- Surf
- Toxic Spikes"""
CORVI = """Corviknight @ Leftovers
Ability: Pressure
EVs: 32 HP / 2 Atk / 32 Def
Impish Nature
- Brave Bird
- Defog
- Roost
- Iron Defense"""
HATTERENE = """Hatterene @ Sitrus Berry
Ability: Magic Bounce
EVs: 32 HP / 32 SpA / 2 Def
Quiet Nature
- Psychic
- Mystical Fire
- Trick Room
- Protect"""
GENGAR = """Gengar @ Life Orb
Ability: Cursed Body
EVs: 2 HP / 32 SpA / 32 Spe
Timid Nature
- Shadow Ball
- Sludge Bomb
- Focus Blast
- Protect"""
FOE_SPINNER = """Excadrill @ Life Orb
Ability: Mold Breaker
EVs: 2 HP / 32 Atk / 32 Spe
Jolly Nature
- Rapid Spin
- Earthquake
- Iron Head
- Rock Slide"""


def pol(ctx, model):
    return GreedyPolicy(ctx.dex, ctx.prior, seed=0, temperature=0, hazards=model)


def test_bot_values_laying_rocks_and_a_second_layer_of_spikes(ctx):
    """Already worked: setters are valued by the foes still to come, and a maxed hazard is worth less than nothing."""
    v = view_with(ctx, me_text=SKARM)
    assert hazards.setter_value(v, "stealthrock") > 0.1 and hazards.setter_value(v, "spikes") > 0
    v.battle.opponent_side_conditions = {SC.SPIKES: 3}
    assert hazards.setter_value(v, "spikes") < 0


def test_stealth_rock_is_chosen_over_a_chip_attack_when_the_foe_has_a_bench(ctx):
    v = view_with(ctx, me_text=SKARM)
    for model in ("basic", "full"):
        p = pol(ctx, model)
        assert option(p, v, 0, "stealthrock", 0).misc > 0                  # rocks are scored as a worthwhile status move
    assert option(pol(ctx, "none"), v, 0, "stealthrock", 0).misc < option(pol(ctx, "basic"), v, 0, "stealthrock", 0).misc   # off: no value


def test_removal_is_valued_by_our_bench_and_hazards_are_ignored_when_off(ctx):
    v = view_with(ctx, mine=(SC.STEALTH_ROCK,), me_text=CORVI, bench_texts=(CHARIZARD,))
    assert hazards.removal_value(ctx.dex, v) > 0.2
    p = pol(ctx, "none")
    th = p._threats(v)
    off = p._switch_value(v, th, p._target_probs(v, th), 0, v.my_bench[0].poke)
    v2 = view_with(ctx, me_text=CORVI, bench_texts=(CHARIZARD,))
    th2 = p._threats(v2)
    assert off == pytest.approx(p._switch_value(v2, th2, p._target_probs(v2, th2), 0, v2.my_bench[0].poke))   # rocks change nothing


# ---- gaps ---------------------------------------------------------------------------------------------

def test_gap_switch_in_chip_is_not_in_the_ko_calculation(ctx):
    """GAP 1: the entry chip is charged as a flat cost but the foe's hit is computed on the switch-in's HP before the chip, so a Pokemon that
    the hazards leave in range of a KO is not seen as KO'd. Full: the hit lands on what is left (`hazards.entered`, used by _switch_value)."""
    v = view_with(ctx, foe_text=KINGAMBIT)
    p, foe = pol(ctx, "full"), v.opp[0]
    ko_at = {}
    for pct in range(100, 20, -5):
        c = mon(ctx.dex, GARCHOMP, mine=True, slot=None, hp_frac=pct / 100)
        ko_at[pct] = (p._best_threat(v, foe, c, [], False)[1], p._best_threat(v, foe, hazards.entered(c, 0.25), [], False)[1])
    assert all(after >= before for before, after in ko_at.values())
    assert any(after > before + 0.2 for before, after in ko_at.values()), ko_at


def test_gap_switch_in_chip_changes_the_switch_value_through_the_ko_term(ctx):
    """Same gap through _switch_value: with Spikes x3 on our side a bench mon hovering just above the KO line is worth less in full than basic's flat chip."""
    v = view_with(ctx, foe_text=KINGAMBIT, bench_texts=(GARCHOMP,))
    v.battle.side_conditions = {SC.SPIKES: 3}
    outs = {}
    for pct in range(100, 30, -5):
        v.my_bench[0] = mon(ctx.dex, GARCHOMP, mine=True, slot=None, hp_frac=pct / 100)
        res = []
        for model in ("basic", "full"):
            p = pol(ctx, model)
            th = p._threats(v)
            res.append(p._switch_value(v, th, p._target_probs(v, th), 0, v.my_bench[0].poke))
        outs[pct] = res
    assert any(full < basic - 0.1 for basic, full in outs.values()), outs
    assert all(full <= basic + 1e-9 for basic, full in outs.values())


def test_gap_a_switch_in_that_rocks_would_faint_is_not_penalised_beyond_its_hp(ctx):
    """GAP 2: Stealth Rock on a 4x-weak Charizard at 30% HP costs min(50%, 30%) of HP in the basic model, i.e. a cheap switch; it faints on entry."""
    v = view_with(ctx, mine=(SC.STEALTH_ROCK,), bench_texts=(CHARIZARD,))
    v.my_bench[0] = mon(ctx.dex, CHARIZARD, mine=True, slot=None, hp_frac=0.3)
    sw = v.my_bench[0].poke
    outs = {}
    for model in ("basic", "full"):
        p = pol(ctx, model)
        th = p._threats(v)
        outs[model] = p._switch_value(v, th, p._target_probs(v, th), 0, sw)
    assert outs["full"] <= -1.0 < outs["basic"]


def test_gap_defog_also_clears_the_hazards_we_laid(ctx):
    """GAP 3a: Defog removes the foe's side too: with our rocks up on their side, clearing ours is worth less."""
    mine = view_with(ctx, mine=(SC.STEALTH_ROCK,), me_text=CORVI, bench_texts=(CHARIZARD,))
    both = view_with(ctx, mine=(SC.STEALTH_ROCK,), theirs=(SC.STEALTH_ROCK, SC.SPIKES), me_text=CORVI, bench_texts=(CHARIZARD,))
    basic = hazards.removal_value(ctx.dex, both)
    assert hazards.removal_value(ctx.dex, both, 3, "defog", None, True) < hazards.removal_value(ctx.dex, mine, 3, "defog", None, True)
    assert hazards.removal_value(ctx.dex, both, 3, "defog", None, True) < basic
    # Rapid Spin only clears our side
    assert hazards.removal_value(ctx.dex, both, 3, "rapidspin", None, True) == pytest.approx(hazards.removal_value(ctx.dex, mine, 3, "rapidspin", None, True))


def test_gap_court_change_swaps_and_can_hand_us_their_hazards(ctx):
    """GAP 3b: Court Change swaps the sides: with hazards only on the foe's side it is a loss; with ours only, it is a bigger gain than a spin."""
    theirs_only = view_with(ctx, theirs=(SC.STEALTH_ROCK,), me_text=CORVI, bench_texts=(CHARIZARD,))
    ours_only = view_with(ctx, mine=(SC.STEALTH_ROCK,), me_text=CORVI, bench_texts=(CHARIZARD,))
    assert hazards.removal_value(ctx.dex, theirs_only) == 0.0            # basic: nothing to remove, so no cost
    assert hazards.removal_value(ctx.dex, theirs_only, 3, "courtchange", None, True) < 0
    assert hazards.removal_value(ctx.dex, ours_only, 3, "courtchange", None, True) > hazards.removal_value(ctx.dex, ours_only, 3, "rapidspin", None, True)


def test_gap_rapid_spin_into_a_ghost_does_nothing(ctx):
    """GAP 4: Rapid Spin is a Normal-type move: a Ghost-type target is immune and the hazards stay."""
    v = view_with(ctx, mine=(SC.STEALTH_ROCK,), me_text=CORVI, bench_texts=(CHARIZARD,), foe_text=GENGAR)
    ghost = v.opp[0]
    assert hazards.removal_value(ctx.dex, v) > 0.2                                           # basic spins anyway
    assert hazards.removal_value(ctx.dex, v, 3, "rapidspin", ghost, True) == 0.0
    assert hazards.removal_value(ctx.dex, v, 3, "mortalspin", ghost, True) > 0.2            # Poison-type: not blocked


def test_gap_setting_rocks_into_magic_bounce(ctx):
    """GAP 5: a foe with Magic Bounce sends the hazard back to our side."""
    v = view_with(ctx, me_text=SKARM, foe_text=HATTERENE)
    assert hazards.setter_value(v, "stealthrock") > 0.1                                      # basic: laughs
    assert hazards.setter_value(v, "stealthrock", 3, True) < 0


def test_gap_toxic_spikes_are_absorbed_by_a_grounded_poison_switch_in(ctx):
    """GAP 6: a grounded Poison-type coming in clears Toxic Spikes; basic charges it nothing but never credits the clearing."""
    v = view_with(ctx, bench_texts=(TOXAPEX,))
    v.battle.side_conditions = {SC.TOXIC_SPIKES: 2}
    toxapex = v.my_bench[0]
    assert hazards.entry_cost(ctx.dex, v, toxapex, True) == 0.0
    assert hazards.entry_cost(ctx.dex, v, toxapex, True, True) < 0
    assert hazards.entry_cost(ctx.dex, v, v.me[0], True, True) == 0.0                           # Kingambit is Steel: immune, no credit
    garchomp = mon(ctx.dex, GARCHOMP, mine=True, slot=None)
    assert hazards.entry_cost(ctx.dex, v, garchomp, True, True) == pytest.approx(0.24)            # a grounded non-Poison still pays in both models
    assert hazards.entry_cost(ctx.dex, v, garchomp, True) == pytest.approx(0.24)


def test_gap_rocks_are_worth_more_against_a_bench_that_is_weak_to_them(ctx):
    """GAP 7: the basic setter value is one flat number per switch-in; full uses the foe bench's typing and Heavy-Duty Boots."""
    weak = view_with(ctx, me_text=SKARM)
    weak.opp_bench = [mon(ctx.dex, CHARIZARD, mine=False, slot=None), mon(ctx.dex, CHARIZARD, mine=False, slot=None)]
    resist = view_with(ctx, me_text=SKARM)
    resist.opp_bench = [mon(ctx.dex, KINGAMBIT, mine=False, slot=None), mon(ctx.dex, KINGAMBIT, mine=False, slot=None)]
    booted = view_with(ctx, me_text=SKARM)
    booted.opp_bench = [mon(ctx.dex, CHARIZARD.replace("Life Orb", "Heavy-Duty Boots"), mine=False, slot=None)] * 2
    assert hazards.setter_value(weak, "stealthrock") == pytest.approx(hazards.setter_value(resist, "stealthrock"))   # basic: blind to it
    w, r, b = (hazards.setter_value(x, "stealthrock", 3, True) for x in (weak, resist, booted))
    assert w > 2 * r and b == 0.0


def test_default_model_is_the_audited_one(ctx):
    assert GreedyPolicy(ctx.dex, ctx.prior, seed=0).hazard_model == "full"
    from teamfinder import battle
    assert [battle.make_policy(n, ctx, 0).hazard_model for n in ("search-d1-allystay", "search-d1-allystay-hzbasic", "search-d1-allystay-hznone")] == ["full", "basic", "none"]
