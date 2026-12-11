import random

from teamfinder.generator import TeamSampler
from teamfinder.pool import CandidatePool, dex_candidate

from .conftest import needs_showdown

pytestmark = needs_showdown


def test_rb_sets_give_dex_species_their_real_sets(dex_md):
    c = dex_candidate(dex_md, "Virizion", rb=True)
    assert c.abilities == {"Justified": 1.0}
    assert {"Close Combat", "Leaf Blade", "Swords Dance"} <= {m for m, p in c.moves.items() if p > 0.5}
    plain = dex_candidate(dex_md, "Virizion")
    assert c.moves != plain.moves


def test_rb_sets_keep_a_tail_and_drop_singles_only_moves(dex_md):
    c = dex_candidate(dex_md, "Roserade", rb=True)
    assert c.abilities == {"Natural Cure": 1.0}
    assert "Spikes" not in c.moves and "Toxic Spikes" not in c.moves
    assert len(c.moves) > 8


def test_even_species_prior_is_uniform_over_species(mini_stats, dex_md):
    pool = CandidatePool.build(mini_stats, dex_md)
    s = TeamSampler(pool, species_prior="even", validate=False)
    rng = random.Random(3)
    bases = {}
    for _ in range(600):
        f = s._even_forme(list(pool), rng)
        b = pool[f].base_species
        bases[b] = bases.get(b, 0) + 1
    assert max(bases.values()) < 3 * min(bases.values())
