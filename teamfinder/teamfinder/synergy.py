"""Pair synergy: does a species pair win more than its two members' individual effects predict?

Input: team-level results (species on the team, wins, games) from search checkpoints (every team the search evaluated)
and from readable battle logs of earlier runs.

Each species' individual effect comes from an additive logistic model fitted on all teams:
logit P(win) = b0 + the sum of the six members' effects (ridge-penalised). An effect is what the species adds *with its
teammates held fixed*, so a strong pair elsewhere doesn't inflate everyone it shares teams with (plain per-species averages
do, which makes unrelated pairs look synergistic). For a pair (A, B):

- observed  = game-weighted win rate of the teams containing both;
- predicted = the model's mean prediction on those same teams (A's and B's effects plus their teammates', no pair term);
- lift      = observed - predicted.

The CI is a normal interval with a team-clustered variance of the residuals (a team's games are not independent), floored
at the binomial variance; the fitted effects' own uncertainty is ignored (they rest on far more games than one pair).
Near-copy teams (search neighbours) count as separate teams, so intervals are somewhat optimistic for pairs carried by one
lineage. Pairs where either member has fewer than `min_apart` teams without the other are reported as "inseparable": the
model can't tell their individual effects from the pair's, so no lift is given. Even for separable pairs the members'
effects absorb part of a real interaction (they are fitted on the pair's teams too), so lifts are conservative: a planted
+25-point interaction shows as about +7 (tests/test_synergy.py), while pairs with no interaction centre on 0.
"""
from __future__ import annotations

import math
import pickle
import re
from collections import defaultdict
from dataclasses import dataclass
from itertools import combinations
from pathlib import Path

from .teams import parse_team_file, Team

Z = 1.959964


@dataclass
class TeamResult:
    species: frozenset
    wins: float
    games: int
    source: str


@dataclass
class PairStat:
    a: str
    b: str
    teams: int
    games: int
    observed: float
    predicted: float | None
    lift: float | None
    ci: tuple[float, float] | None
    teams_a_only: int
    teams_b_only: int


def from_checkpoint(path: Path, source: str | None = None) -> list[TeamResult]:
    """Every team a search evaluated (its search games), from `<run dir>/checkpoint.pkl`."""
    with open(path, "rb") as fh:
        state = pickle.load(fh)
    src = source or path.parent.name
    return [TeamResult(frozenset(s.species for s in r.team.sets), r.wins, r.games, src)
            for r in state["records"].values() if r.games > 0]


_GAME = re.compile(r"^##### .* - (WIN|LOSS|TIE)\s*$", re.M)


def from_logs(run_dir: Path, teams_file: Path | None = None) -> list[TeamResult]:
    """Logged games of an earlier run: `<run>/logs/<team>.txt`, the team looked up in the run's finalists.txt (or the
    team file for baselines) by the file name, which is the team name with non-word characters replaced by '_'."""
    known: dict[str, Team] = {}
    for f in [run_dir / "finalists.txt"] + ([teams_file] if teams_file else []):
        if f and f.exists():
            for t in parse_team_file(f.read_text(encoding="utf-8")):
                known.setdefault(re.sub(r"\W", "_", t.name), t)
    out = []
    for log in sorted((run_dir / "logs").glob("*.txt")):
        team = known.get(log.stem)
        if team is None:
            continue
        res = _GAME.findall(log.read_text(encoding="utf-8"))
        if not res:
            continue
        wins = sum(1.0 if r == "WIN" else 0.5 if r == "TIE" else 0.0 for r in res)
        out.append(TeamResult(frozenset(s.species for s in team.sets), wins, len(res), f"logs:{run_dir.name}"))
    return out


def fit_main_effects(results: list[TeamResult], ridge: float = 1.0, iters: int = 25):
    """Additive logistic model: logit P(win) = b0 + sum of the six members' effects (ridge-penalised, Newton steps).
    Returns (species list, effects array, intercept, per-team predicted win probability)."""
    import numpy as np
    species = sorted({s for r in results for s in r.species})
    col = {s: j for j, s in enumerate(species)}
    X = np.zeros((len(results), len(species) + 1))
    X[:, -1] = 1.0
    for i, r in enumerate(results):
        for s in r.species:
            X[i, col[s]] = 1.0
    w = np.array([r.wins for r in results])
    g = np.array([r.games for r in results], dtype=float)
    beta = np.zeros(X.shape[1])
    pen = np.full(X.shape[1], ridge)
    pen[-1] = 0.0
    for _ in range(iters):
        p = 1 / (1 + np.exp(-(X @ beta)))
        grad = X.T @ (w - g * p) - pen * beta
        H = (X * (g * p * (1 - p))[:, None]).T @ X + np.diag(pen)
        step = np.linalg.solve(H, grad)
        beta += step
        if np.max(np.abs(step)) < 1e-8:
            break
    p = 1 / (1 + np.exp(-(X @ beta)))
    return species, beta[:-1], beta[-1], p


def pair_synergy(results: list[TeamResult], min_teams: int = 30, min_apart: int = 10,
                 ridge: float = 1.0) -> tuple[list[PairStat], dict]:
    species, eff, b0, pred = fit_main_effects(results, ridge)
    by_species: dict[str, set[int]] = defaultdict(set)
    pair_idx: dict[tuple, list[int]] = defaultdict(list)
    for i, r in enumerate(results):
        for s in r.species:
            by_species[s].add(i)
        for a, b in combinations(sorted(r.species), 2):
            pair_idx[(a, b)].append(i)
    out = []
    for (a, b), idx in pair_idx.items():
        if len(idx) < min_teams:
            continue
        g = sum(results[i].games for i in idx)
        obs = sum(results[i].wins for i in idx) / g
        exp_ = sum(results[i].games * pred[i] for i in idx) / g
        a_only, b_only = len(by_species[a] - by_species[b]), len(by_species[b] - by_species[a])
        if a_only < min_apart or b_only < min_apart:
            out.append(PairStat(a, b, len(idx), g, obs, None, None, None, a_only, b_only))
            continue
        k = len(idx)
        resid = sum((results[i].wins - results[i].games * pred[i]) ** 2 for i in idx)
        var = max(resid / g ** 2 * k / (k - 1), obs * (1 - obs) / g)     # team-clustered, floored at binomial
        lift = float(obs - exp_)
        exp_ = float(exp_)
        se = math.sqrt(var)
        out.append(PairStat(a, b, k, g, obs, exp_, lift, (lift - Z * se, lift + Z * se), a_only, b_only))
    total_g = sum(r.games for r in results)
    meta = {"teams": len(results), "games": total_g, "overall": sum(r.wins for r in results) / total_g,
            "effects": dict(zip(species, eff)), "intercept": b0,
            "sources": {s: (sum(1 for r in results if r.source == s), sum(r.games for r in results if r.source == s))
                        for s in sorted({r.source for r in results})}}
    return out, meta


def report(stats: list[PairStat], meta: dict, top: int = 20, min_teams: int = 30) -> str:
    lines = [f"{meta['teams']:,} teams, {meta['games']:,} games, overall win rate {meta['overall']:.1%}",
             "sources: " + "; ".join(f"{s} {k:,} teams / {g:,} games" for s, (k, g) in meta["sources"].items()), ""]
    lifted = sorted((p for p in stats if p.lift is not None and p.teams >= min_teams), key=lambda p: -p.lift)
    lines.append(f"Top {top} pairs by lift (n >= {min_teams} teams; predicted = additive model of individual effects):")
    lines.append("| pair | teams | games | observed | predicted | lift | 95% CI |")
    lines.append("| --- | --- | --- | --- | --- | --- | --- |")
    for p in lifted[:top]:
        lines.append(f"| {p.a} + {p.b} | {p.teams:,} | {p.games:,} | {p.observed:.1%} | {p.predicted:.1%} | "
                     f"{p.lift * 100:+.1f} | {p.ci[0] * 100:+.1f}, {p.ci[1] * 100:+.1f} |")
    insep = sorted((p for p in stats if p.lift is None and p.teams >= min_teams), key=lambda p: -p.games)
    if insep:
        lines += ["", f"Inseparable pairs (one member has under the minimum number of teams without the other), by games:"]
        for p in insep[:10]:
            lines.append(f"- {p.a} + {p.b}: {p.teams:,} teams, {p.games:,} games, observed {p.observed:.1%} "
                         f"(apart: {p.teams_a_only} / {p.teams_b_only} teams)")
    return "\n".join(lines)
