"""Learned singles bring (protocol benchmarks/preregistered/learned_bring_protocol.md).

Per team: from simulated outcomes of all 20 brings of 3 against training opponents, fit a linear model of the win rate on the
opponent's preview features of each brought member, then pick the best bring against a new opponent, or fall back to the scorer's
own bring when the predicted gain over the average bring is below TAU."""

from __future__ import annotations

import itertools

import numpy as np

from ..calc import mon_from_set, type_mod
from ..dex import to_id
from .forced import ForcedSearch

LAMBDA = 5.0       # ridge penalty (all weights but the intercept), on standardized features
TAU = 0.08         # least predicted gain of the argmax bring over the mean of the 20 brings
FOE_SPEED_PLUS = 52     # foe speed tier = base Spe + 52 (= base + 20 + 32 SP, neutral nature)
N_FEATURES = 3


def combos(n: int = 6, k: int = 3) -> list[tuple[int, ...]]:
    return list(itertools.combinations(range(n), k))


def our_speed(dex, s) -> float:
    cm = mon_from_set(dex, s)
    spe = cm.stats[5] if not isinstance(cm.stats, dict) else cm.stats["spe"]
    return spe * (1.5 if to_id(s.item) == "choicescarf" else 1.0)


def features(dex, sets, foe_species) -> np.ndarray:
    """(len(sets), 3): per member of ours, [foes faster, foes with a STAB type super effective on it, foes its types hit super effectively]."""
    foes = [dex.get_species(f) for f in foe_species]
    out = np.zeros((len(sets), N_FEATURES))
    for i, s in enumerate(sets):
        mine = dex.get_species(s.species)["types"]
        spe = our_speed(dex, s)
        for f in foes:
            out[i, 0] += (f["baseStats"]["spe"] + FOE_SPEED_PLUS) > spe
            out[i, 1] += any((type_mod(dex, t, mine, "", "") or 0) > 0 for t in f["types"])
            out[i, 2] += any((type_mod(dex, t, f["types"], "", "") or 0) > 0 for t in mine)
    return out


def _design(cs, X, mu, sd) -> np.ndarray:
    """Rows = brings for one opponent: [1, then per member m: in_c(m) x (1, standardized x_m)]."""
    n = X.shape[0]
    Z = (X - mu) / sd
    rows = np.zeros((len(cs), 1 + n * (1 + N_FEATURES)))
    rows[:, 0] = 1.0
    for r, c in enumerate(cs):
        for m in c:
            base = 1 + m * (1 + N_FEATURES)
            rows[r, base] = 1.0
            rows[r, base + 1: base + 1 + N_FEATURES] = Z[m]
    return rows


def fit_predict(cs, X_train: np.ndarray, Y: np.ndarray, x_test: np.ndarray, lam: float = LAMBDA) -> np.ndarray:
    """X_train (n_opp, n_members, 3), Y (n_combos, n_opp) win rates, x_test (n_members, 3) -> predicted win rate per combo."""
    mu, sd = X_train.mean(axis=0), X_train.std(axis=0)
    sd = np.where(sd < 1e-9, 1.0, sd)
    A = np.vstack([_design(cs, X_train[o], mu, sd) for o in range(X_train.shape[0])])
    y = np.concatenate([Y[:, o] for o in range(X_train.shape[0])])
    pen = lam * np.eye(A.shape[1]); pen[0, 0] = 0.0
    w = np.linalg.solve(A.T @ A + pen, A.T @ y)
    return _design(cs, x_test, mu, sd) @ w


def choose(pred: np.ndarray, tau: float = TAU) -> int | None:
    """Index of the best bring, or None (fall back to the scorer) when it does not beat the mean prediction by tau."""
    b = int(np.argmax(pred))
    return b if pred[b] - pred.mean() >= tau else None


class LearnedBring(ForcedSearch):
    """search-d1-allystay whose bring comes from `table` {sorted foe species ids: 3 of our species | None}; None / unknown = the scorer's bring."""
    table: dict = {}
    fixed: tuple | None = None          # a fixed bring (the training grid and the best-fixed arm): used for every opponent

    def _preview_choice(self, battle, bring):
        key = tuple(sorted(to_id(p.species) for p in battle.teampreview_opponent_team))
        self.force_bring = self.fixed or self.table.get(key)
        stats = getattr(self, "bring_stats", None)
        if stats is not None:
            stats["known" if key in self.table else "unknown"] += 1
            stats["forced" if self.force_bring else "scorer"] += 1
        return super()._preview_choice(battle, bring)
