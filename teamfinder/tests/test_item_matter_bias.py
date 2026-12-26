"""The opt-in item_matter_bias: item mutations lean away from rarely-mattering items (itemuse.matter_factor, generator mutation draws)."""
import random
from collections import Counter

import pytest

from teamfinder.itemuse import matter_factor, matter_rates
from teamfinder.search import SearchConfig


def test_off_by_default():
    assert SearchConfig().item_matter_bias == 0.0
    assert matter_factor("Miracle Seed", 0.0) == 1.0 and matter_factor(None, 1.0) == 1.0


def test_factor_orders_items_by_how_often_they_matter():
    f = {i: matter_factor(i, 1.0) for i in ("Expert Belt", "Miracle Seed", "Life Orb", "Focus Sash")}
    assert f["Expert Belt"] < f["Miracle Seed"] < f["Life Orb"] < f["Focus Sash"] and f["Miracle Seed"] < 1.0 < f["Focus Sash"]
    assert matter_factor("Some Unknown Item", 1.0) == 1.0               # no data: neutral
    assert matter_factor("Expert Belt", 2.0) == pytest.approx(f["Expert Belt"] ** 2)


def test_small_samples_are_shrunk_toward_the_mean():
    rates = {"a": (0.0, 1), "b": (0.5, 5000), "c": (0.0, 5000)}
    assert matter_factor("a", 1.0, rates) > matter_factor("c", 1.0, rates)   # one game of evidence moves the weight less than 5,000 do


def test_the_rates_table_loads():
    assert matter_rates()["expertbelt"][0] < matter_rates()["focussash"][0]


def test_mutations_move_away_from_rare_items(dex_md):
    from teamfinder.battle import policy_context
    from teamfinder.formats import get_format
    from teamfinder.generator import TeamSampler
    ctx = policy_context(get_format("doubles-md"))
    base = TeamSampler(ctx.prior, validate=False, sanity=False)
    biased = TeamSampler(ctx.prior, validate=False, sanity=False, item_matter_bias=2.0)
    team = base.sample(random.Random(5), "t")

    def run(sampler, n=400):
        c = Counter()
        rng = random.Random(11)
        for _ in range(n):
            try:
                t, desc = sampler.mutate(team, rng, kind="item")
            except Exception:
                continue
            c[desc.split(" -> ")[-1].split(" (")[0]] += 1
        return c
    a, b = run(base), run(biased)
    rare = lambda c: sum(v for k, v in c.items() if k in ("Expert Belt", "Miracle Seed", "Fairy Feather", "Lum Berry"))
    assert rare(b) <= rare(a)
    assert sum(b.values()) > 100 and sum(a.values()) > 100
