"""Generator, neighbours, mutations and modes (milestone 4)."""

import random
import statistics

import pytest

from teamfinder.constraints import Constraints, MemberInfo
from teamfinder.dex import to_id
from teamfinder.generator import LOCKED_ITEMS, GenerationError, TeamSampler
from teamfinder.pool import PROTECT_LIKE, CandidatePool

from .conftest import needs_showdown

pytestmark = needs_showdown


@pytest.fixture(scope="module")
def stats():
    from teamfinder.formats import get_format
    from teamfinder.stats import UsageStats
    return UsageStats.load(get_format("doubles-md").stats)


def pool_for(stats, dex, **cons):
    return CandidatePool.build(stats, dex, Constraints(**cons))


def gen(stats, dex, n=25, seed=0, **cons):
    pool = pool_for(stats, dex, **cons)
    s = TeamSampler(pool)
    return pool, s, s.generate(random.Random(seed), n)


def assert_basic(team, dex, cons=Constraints()):
    assert cons.check_team(team, dex) == []
    for s in team.sets:
        assert 1 <= len(s.moves) <= 4 and len(set(s.moves)) == len(s.moves)
        assert sum(to_id(m) in PROTECT_LIKE for m in s.moves) <= 1
        if to_id(s.item) in LOCKED_ITEMS:
            assert all(dex.moves[to_id(m)]["category"] != "Status" for m in s.moves)


# ---- every mode yields valid, Showdown-legal teams -------------------------------------

MODES = {
    "default": {},
    "exclude_top_10": {"exclude_top_n": 10},
    "normal_only": {"allowed_types": {"Normal"}},
    "normal_battle_forme": {"allowed_types": {"Normal"}, "type_forme": "battle"},
    "min_megas_3": {"min_megas": 3},
    "banned": {"banned_species": {"Incineroar"}, "banned_items": {"Focus Sash"}, "banned_moves": {"Fake Out"}},
    "required": {"required_items": {"Choice Scarf"}, "required_moves": {"Tailwind", "Trick Room"}},
    "build_around_heatran_no_usage": {"build_around": ("Heatran",)},
}


@pytest.mark.parametrize("mode", MODES)
def test_modes_generate_valid_legal_teams(mode, stats, dex_md):
    from teamfinder.showdown import validate_teams
    cons = Constraints(**MODES[mode])
    pool, sampler, teams = gen(stats, dex_md, n=15, **MODES[mode])
    for t in teams:
        assert_basic(t, dex_md, cons)
        assert cons.check_team(t, dex_md, pool.excluded_top) == []
    assert validate_teams(dex_md.format.id, [t.to_showdown() for t in teams]) == [[]] * len(teams)


def test_build_around_full_sets_kept_verbatim(stats, dex_md, sand):
    keep = (sand.sets[0], sand.sets[1])          # the fixture's Tyranitar and Excadrill
    _, _, teams = gen(stats, dex_md, n=10, build_around=keep)
    for t in teams:
        assert {s.key() for s in keep} <= {s.key() for s in t.sets}


def test_exclusions_apply_to_candidates_not_opponents(stats, dex_md):
    pool, _, teams = gen(stats, dex_md, n=30, exclude_top_n=5)
    excluded = pool.excluded_top
    assert excluded
    for t in teams:
        assert not {to_id(MemberInfo.of_set(s, dex_md).base_species) for s in t.sets} & excluded
    # the opponent pool (unconstrained) still contains them
    opp_pool = CandidatePool.build(stats, dex_md)
    assert all(any(to_id(c.base_species) == b for c in opp_pool) for b in excluded)


def test_min_megas_floor_and_no_cap(stats, dex_md):
    _, _, floor = gen(stats, dex_md, n=20, min_megas=3)
    assert all(len(t.megas(dex_md)) >= 3 for t in floor)
    pool = pool_for(stats, dex_md)
    s = TeamSampler(pool, validate=False)
    rng = random.Random(4)
    counts = [len(s.sample(rng).megas(dex_md)) for _ in range(300)]
    assert max(counts) >= 3               # multi-Mega teams arise naturally
    assert sum(c >= 2 for c in counts) > 60


def test_type_check_forme_choice(stats, dex_md):
    _, _, base = gen(stats, dex_md, n=30, seed=1, allowed_types={"Normal"})
    _, _, battle = gen(stats, dex_md, n=30, seed=1, allowed_types={"Normal"}, type_forme="battle")
    formes = lambda ts: {MemberInfo.of_set(s, dex_md).forme for t in ts for s in t.sets}
    assert "Staraptor-Mega" in formes(base)            # base forme Normal/Flying
    assert "Staraptor-Mega" not in formes(battle)      # Mega forme Fighting/Flying


def test_impossible_constraints_fail_clearly(stats, dex_md):
    base = pool_for(stats, dex_md, allowed_types={"Normal"}, type_match="all")
    n_mega_species = len({c.base_species for c in base.megas()})
    assert n_mega_species < 6
    pool = pool_for(stats, dex_md, allowed_types={"Normal"}, type_match="all", min_megas=n_mega_species + 1)
    with pytest.raises(GenerationError, match="Megas"):
        TeamSampler(pool, max_tries=5).sample(random.Random(0))


# ---- fidelity to the usage statistics ----------------------------------------------

def test_generation_matches_usage_statistics(stats, dex_md):
    pool = pool_for(stats, dex_md)
    s = TeamSampler(pool, validate=False)
    rng = random.Random(5)
    teams = [{s._forme_of_set(x) for x in s.sample(rng).sets} for _ in range(1500)]
    implied = sum(c.usage for c in pool if c.is_mega)
    made = statistics.mean(sum(pool[f].is_mega for f in t) for t in teams)
    assert abs(made - implied) < 0.15
    top = list(pool)[:20]
    freq = [sum(c.forme in t for t in teams) / len(teams) for c in top]
    assert statistics.correlation([c.usage for c in top], freq) > 0.9
    with_t = [t for t in teams if "Tyranitar-Mega" in t]
    assert sum("Excadrill" in t for t in with_t) / len(with_t) > 0.45      # stats: 0.74


# ---- neighbours and mutations --------------------------------------------------------

def test_neighbor_keeps_k_members(stats, dex_md, pest):
    pool = pool_for(stats, dex_md)
    s = TeamSampler(pool)
    rng = random.Random(6)
    for _ in range(8):
        nb = s.neighbor(pest, rng, k=4)
        assert len({x.key() for x in nb.sets} & {x.key() for x in pest.sets}) >= 4
        assert nb.key() != pest.key()
        assert_basic(nb, dex_md)


def test_neighbor_respects_mandatory_members(stats, dex_md, sand):
    keep = sand.sets[0]
    pool = pool_for(stats, dex_md, build_around=(keep,), min_megas=2)
    s = TeamSampler(pool)
    rng = random.Random(7)
    for _ in range(8):
        nb = s.neighbor(sand, rng, k=1)
        assert keep.key() in {x.key() for x in nb.sets}
        assert len(nb.megas(dex_md)) >= 2


def test_mutations_change_one_thing(stats, dex_md, pest):
    pool = pool_for(stats, dex_md)
    s = TeamSampler(pool)
    rng = random.Random(8)
    for kind in ("item", "move", "spread", "ability", "member"):
        for _ in range(3):
            t, desc = s.mutate(pest, rng, kind=kind)
            assert desc.startswith(kind)
            changed = [i for i, (a, b) in enumerate(zip(pest.sets, t.sets)) if a.key() != b.key()]
            assert len(changed) == 1 if kind != "member" else len(changed) >= 1
            assert_basic(t, dex_md)


def test_prior_free_rate_is_respected(stats, dex_md, sand):
    pool = CandidatePool.build(stats, dex_md, include_unused=True)
    s = TeamSampler(pool, prior_free_rate=0.5)
    rng = random.Random(9)
    descs = [s.mutate(sand, rng)[1] for _ in range(80)]
    share = sum("(prior-free)" in d for d in descs) / len(descs)
    assert 0.3 < share < 0.7
    none = TeamSampler(pool, prior_free_rate=0.0)
    assert not any("(prior-free)" in none.mutate(sand, rng)[1] for _ in range(20))


def test_include_unused_reaches_species_without_usage(stats, dex_md, sand):
    pool = CandidatePool.build(stats, dex_md, include_unused=True)
    unused = {c.forme for c in pool if c.source == "dex"}
    assert "Heatran" in unused
    s = TeamSampler(pool, prior_free_rate=1.0)
    rng = random.Random(10)
    seen = set()
    for _ in range(40):
        t, _ = s.mutate(sand, rng, kind="member")
        seen |= {s._forme_of_set(x) for x in t.sets}
    assert seen & unused
    # the usage prior alone never picks them
    plain = TeamSampler(pool, validate=False)
    assert not any(plain._forme_of_set(x) in unused for _ in range(50) for x in plain.sample(rng).sets)
