"""Where our Battle Lab copy disagrees with the real lab, and which finalists depend on those cells.

The real lab numbers (`benchmarks/battle_lab_results.json`: one entry per team, 100 games per opponent) are calibration
points. Per opponent, the copy and the real lab differ by `diff = ours - real`; with 100 real games (sd about 5 points) and
400 copy games (sd about 2.5) a difference beyond ~2.5 sd (`Z_OFF`, about 14 points) is not noise. A cell is *known off* when
that happens for at least `MIN_TEAMS` real-lab teams in the same direction. A finalist's rank *depends on* known-off cells when
dropping them changes its rank by `RANK_SHIFT` places or moves it in or out of the top `TOP_K`.
"""

from __future__ import annotations

import math

from .benchmark import LAB_NAMES

Z_OFF = 2.5
MIN_TEAMS = 1      # with only a few real-lab teams, one team beyond the threshold already makes a cell suspect
RANK_SHIFT = 2
TOP_K = 3


def diff_sd(p_ours: float, p_real: float, n_ours: int = 400, n_real: int = 100) -> float:
    """Standard deviation of (ours - real) in points, from binomial noise on both sides."""
    po, pr = min(0.99, max(0.01, p_ours)), min(0.99, max(0.01, p_real))
    return 100 * math.sqrt(po * (1 - po) / n_ours + pr * (1 - pr) / n_real)


def cell_diffs(ours: dict[str, float], real: dict[str, float], n_ours: int = 400, n_real: int = 100) -> dict[str, tuple[float, float]]:
    """opponent -> (diff in points, z, centered z) for one team; `ours` and `real` in percent.

    The centered z subtracts the team's mean difference first: our bots play weaker than the lab's AI, so every cell is too
    high by a similar amount; only the departures from that level say which opponents the copy models badly."""
    names = [n for n in LAB_NAMES if n in ours and n in real]
    mean = sum(ours[n] - real[n] for n in names) / len(names) if names else 0.0
    out = {}
    for n in names:
        sd = diff_sd(ours[n] / 100, real[n] / 100, n_ours, n_real)
        out[n] = (ours[n] - real[n], (ours[n] - real[n]) / sd, (ours[n] - real[n] - mean) / sd)
    return out


def known_off(per_team: dict[str, dict[str, tuple[float, float, float]]], z_off: float = Z_OFF, min_teams: int = MIN_TEAMS) -> dict[str, int]:
    """opponent -> +1 (copy too optimistic for it, beyond the team's average gap) / -1 when >= `min_teams` teams are beyond `z_off`."""
    out = {}
    for n in LAB_NAMES:
        hi = sum(1 for d in per_team.values() if n in d and d[n][2] >= z_off)
        lo = sum(1 for d in per_team.values() if n in d and d[n][2] <= -z_off)
        if hi >= min_teams and lo >= min_teams:
            out[n] = 0
        elif hi >= min_teams and not lo:
            out[n] = 1
        elif lo >= min_teams and not hi:
            out[n] = -1
    return out


def _ranks(scores: dict[str, float]) -> dict[str, int]:
    order = sorted(scores, key=lambda t: -scores[t])
    return {t: i + 1 for i, t in enumerate(order)}


def rank_flags(finalists: dict[str, dict[str, float]], off: set[str] | dict, shift: int = RANK_SHIFT, top_k: int = TOP_K) -> list[dict]:
    """Per finalist: mean over all 12 opponents vs over the opponents the copy gets right, with both ranks.

    `finalists`: name -> {opponent: win rate in percent}. A finalist is flagged when its rank moves by `shift` or more, or it
    enters/leaves the top `top_k`, once the known-off opponents are dropped."""
    keep = [n for n in LAB_NAMES if n not in off]
    if not keep or not off:
        return []
    full = {t: sum(v[n] for n in LAB_NAMES) / len(LAB_NAMES) for t, v in finalists.items()}
    part = {t: sum(v[n] for n in keep) / len(keep) for t, v in finalists.items()}
    r_full, r_part = _ranks(full), _ranks(part)
    out = []
    for t in finalists:
        moved = r_part[t] - r_full[t]
        out.append({"team": t, "mean_all": full[t], "mean_kept": part[t], "rank_all": r_full[t], "rank_kept": r_part[t],
                    "flag": abs(moved) >= shift or (r_full[t] <= top_k) != (r_part[t] <= top_k)})
    return sorted(out, key=lambda r: r["rank_all"])


def table_lines(name: str, ours: dict[str, float], real: dict[str, float], off: dict[str, int] | None = None) -> list[str]:
    off = off or {}
    d = cell_diffs(ours, real)
    lines = [f"  {name}", f"    {'opponent':20} {'copy':>6} {'real':>6} {'diff':>6} {'z*':>5}"]
    for n in LAB_NAMES:
        if n in d:
            mark = " <- suspect" if n in off else (" *" if abs(d[n][2]) >= Z_OFF else "")
            lines.append(f"    {n:20} {ours[n]:5.0f}% {real[n]:5.0f}% {d[n][0]:+6.0f} {d[n][2]:+5.1f}{mark}")
    mine = sum(ours[n] for n in d) / len(d)
    lab = sum(real[n] for n in d) / len(d)
    lines.append(f"    {'MEAN':20} {mine:5.1f}% {lab:5.1f}% {mine - lab:+6.1f}   (z* = departure from the team's mean gap, in sd)")
    return lines
