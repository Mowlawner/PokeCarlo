"""Learned singles bring model (bot/learned.py; protocol benchmarks/preregistered/learned_bring_protocol.md)."""

import numpy as np
import pytest

from teamfinder.bot import learned
from teamfinder.battle import policy_context
from teamfinder.formats import get_format
from teamfinder.teams import parse_set

from .conftest import needs_showdown

CS = learned.combos()


def test_twenty_combos_of_three():
    assert len(CS) == 20 and len(set(CS)) == 20 and all(len(c) == 3 for c in CS)


def _data(rng, n_opp=33, noise=0.02):
    """Planted truth: member 2 is good when its feature 0 is high; member 4 is always a bit worse."""
    X = rng.integers(0, 4, size=(n_opp, 6, 3)).astype(float)
    def truth(c, x):
        return 0.5 + sum((0.10 * x[m, 0] / 3 if m == 2 else -0.05 if m == 4 else 0.0) for m in c)
    Y = np.array([[truth(c, X[o]) + rng.normal(0, noise) for o in range(n_opp)] for c in CS])
    return X, Y, truth


def test_model_recovers_a_planted_effect():
    rng = np.random.default_rng(0)
    X, Y, truth = _data(rng)
    x = np.zeros((6, 3)); x[2, 0] = 3.0                   # an opponent that member 2 handles well
    pred = learned.fit_predict(CS, X, Y, x)
    want = np.array([truth(c, x) for c in CS])
    assert np.corrcoef(pred, want)[0, 1] > 0.9
    assert 2 in CS[int(np.argmax(pred))] and 4 not in CS[int(np.argmax(pred))]


def test_choose_falls_back_when_the_gain_is_small():
    flat = np.full(20, 0.5) + np.linspace(0, 0.05, 20)      # best is 0.05 above the minimum, ~0.025 above the mean
    assert learned.choose(flat) is None
    clear = np.full(20, 0.5); clear[7] = 0.7
    assert learned.choose(clear) == 7


def test_noise_only_data_mostly_falls_back():
    rng = np.random.default_rng(1)
    X = rng.integers(0, 4, size=(33, 6, 3)).astype(float)
    Y = rng.normal(0.5, 0.15, size=(20, 33))               # outcomes unrelated to the features
    picks = [learned.choose(learned.fit_predict(CS, X, Y, rng.integers(0, 4, size=(6, 3)).astype(float))) for _ in range(40)]
    assert sum(p is None for p in picks) >= 30              # ridge keeps predictions near the mean


@needs_showdown
def test_features_count_speed_and_types():
    ctx = policy_context(get_format("singles-md"))
    garchomp = parse_set("""Garchomp @ Choice Scarf
Ability: Rough Skin
EVs: 2 HP / 32 Atk / 32 Spe
Jolly Nature
- Earthquake""", scale="sp")
    slowbro = parse_set("""Slowbro @ Leftovers
Ability: Regenerator
EVs: 32 HP / 32 Def / 2 SpD
Relaxed Nature
- Scald""", scale="sp")
    f = learned.features(ctx.dex, [garchomp, slowbro], ["Dragonite", "Weavile", "Corviknight"])
    assert f.shape == (2, 3)
    assert f[0, 0] == 0 and f[1, 0] == 3                    # Scarf Garchomp outspeeds all three, Slowbro none
    assert f[0, 1] == 2                                      # Weavile (Ice) and Dragonite (Ice? STAB Dragon/Flying): Ice and Dragon hit Garchomp
    assert f[0, 2] >= 1                                      # Ground hits Steel Corviknight
