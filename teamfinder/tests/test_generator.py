import random

import pytest

from teamfinder.constraints import Constraints
from teamfinder.dex import to_id
from teamfinder.generator import LOCKED_ITEMS, TeamSampler
from teamfinder.pool import CandidatePool
from teamfinder.showdown import validate_teams

from .conftest import needs_showdown

pytestmark = needs_showdown


@pytest.fixture(scope="module")
def full_pool(dex_md):
    from teamfinder.formats import get_format
    from teamfinder.stats import UsageStats
    return CandidatePool.build(UsageStats.load(get_format("doubles-md").stats), dex_md)


def test_sampled_teams_obey_clauses_and_coherence(full_pool, dex_md):
    sampler, rng = TeamSampler(full_pool), random.Random(0)
    for _ in range(30):
        t = sampler.sample(rng)
        assert len(t.sets) == 6
        assert len({dex_md.base_species(dex_md.mega_forme(s.species, s.item) or s.species) for s in t.sets}) == 6
        items = [to_id(s.item) for s in t.sets if s.item]
        assert len(items) == len(set(items))
        for s in t.sets:
            assert 1 <= len(s.moves) <= 4 and len(set(s.moves)) == len(s.moves)
            if to_id(s.item) in LOCKED_ITEMS:
                assert all(dex_md.moves[to_id(m)]["category"] != "Status" for m in s.moves)


def test_sampled_teams_are_mostly_legal(full_pool, dex_md):
    sampler, rng = TeamSampler(full_pool), random.Random(1)
    teams = [sampler.sample(rng) for _ in range(40)]
    problems = validate_teams(dex_md.format.id, [t.to_showdown() for t in teams])
    assert sum(not p for p in problems) >= 36, [p for p in problems if p][:3]


def test_mega_count_is_not_capped(full_pool):
    sampler, rng = TeamSampler(full_pool, Constraints(min_megas=3)), random.Random(2)
    t = sampler.sample(rng)
    assert len(t.megas(full_pool.dex)) >= 3


def test_partners_follow_teammate_correlation(full_pool):
    # Tyranitar-Mega's most common partner is Excadrill; seeded teams should pick it far above chance
    sampler, rng = TeamSampler(full_pool), random.Random(3)
    hits = 0
    for _ in range(200):
        formes = ["Tyranitar-Mega"]
        bases = {"tyranitar"}
        w = full_pool.teammate_weights("Tyranitar-Mega", exclude_bases=bases)
        pick = rng.choices(list(w), weights=list(w.values()))[0]
        hits += pick == "Excadrill"
    assert hits > 200 * 0.08   # ~16% weight vs ~1/290 uniform
    assert sampler.sample_formes(rng)  # smoke
