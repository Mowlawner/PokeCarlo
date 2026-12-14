"""Slot-fill: replace one dead slot of a team (5 members fixed) with the best filler, then re-score on the held-out pool.

Candidates for the slot: member mutations of that slot drawn exactly like the search draws them (the run config's
species prior, prior-free rate and set-sanity rules), plus the ablation's usage-informed picks (usage x teammate lift,
most common set). Selection is successive halving on fresh opponents that exclude the held-out pool: every candidate
and the original vs `--stage1` opponents x 1 game, then the top `--keep` (and the original) vs `--stage2` more. Only the
single winner is then played on the held-out pool (seed 9001, 150 x 2), paired per opponent with the original.

    python benchmarks/slot_fill.py --config configs/no_species_prior.toml \
        --team data/runs/noprior-long/island1of6/finalists.txt "Top 4 (g26-25)" Zoroark --out results.json
"""

from __future__ import annotations

import argparse
import json
import math
import random
import sys
from dataclasses import replace
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from teamfinder.ablation import _paired_ci, alternatives        # noqa: E402
from teamfinder.battle import policy_context                    # noqa: E402
from teamfinder.battlepool import ProcessBattlePool             # noqa: E402
from teamfinder.config import RunConfig                         # noqa: E402
from teamfinder.evaluate import policy_version                  # noqa: E402
from teamfinder.generator import GenerationError, TeamSampler   # noqa: E402
from teamfinder.pool import CandidatePool                       # noqa: E402
from teamfinder.search import SearchConfig, batch_evaluate, heldout_for, OpponentStream   # noqa: E402
from teamfinder.stats import load_rank_stats, load_usage        # noqa: E402
from teamfinder.teams import TeamFile                           # noqa: E402


def filler(team, others: set):
    """The set of `team` that isn't one of the five fixed ones (mutations may reorder the team)."""
    return next(s for s in team.sets if s.key() not in others)


def candidates(sampler: TeamSampler, team, slot: int, n_mut: int, n_usage: int, rng: random.Random):
    others = {s.key() for j, s in enumerate(team.sets) if j != slot}
    out = {}
    tries = 0
    while sum(1 for v in out.values() if v[1] == "search prior") < n_mut and tries < n_mut * 10:
        tries += 1
        try:
            t, _ = sampler.mutate(team, rng, kind="member", targets=[slot])
        except GenerationError:
            continue
        # keep only teams with the other five sets unchanged (the mutation may fall back to another slot)
        if not others <= {x.key() for x in t.sets} or filler(t, others).species == team.sets[slot].species:
            continue
        out.setdefault(t.key(), (t, "search prior"))
    for t in alternatives(sampler, team, slot, n_usage, 0, rng):
        out.setdefault(t.key(), (t, "usage x lift"))
    return [(replace(t, name=f"{team.name} [{team.sets[slot].species}->{filler(t, others).species}]"), src)
            for t, src in out.values()]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--team", nargs=3, action="append", required=True, metavar=("FILE", "NAME", "SPECIES"),
                    help="team file, team name, species of the slot to fill (repeatable)")
    ap.add_argument("--teams-file", default="my_teams.txt")
    ap.add_argument("--mutations", type=int, default=32)
    ap.add_argument("--usage-picks", type=int, default=12)
    ap.add_argument("--stage1", type=int, default=64)
    ap.add_argument("--stage2", type=int, default=160)
    ap.add_argument("--keep", type=int, default=8)
    ap.add_argument("--seed", type=int, default=77)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--out")
    a = ap.parse_args()

    cfg = RunConfig.load(a.config, TeamFile.load(a.teams_file))
    spec = cfg.spec
    ctx = policy_context(spec)
    pool = CandidatePool.build(load_usage(spec), ctx.dex, cfg.constraints, include_unused=cfg.include_unused,
                               rank_stats=load_rank_stats(spec, cfg.constraints), rb_sets=cfg.rb_sets)
    sampler = TeamSampler(pool, prior_free_rate=cfg.prior_free_rate, species_prior=cfg.species_prior,
                          sane_sets=cfg.sane_sets)
    sc = SearchConfig()
    heldout = heldout_for(ctx, sc, spec)
    pid = f"{policy_version(sc.policy)}/vs/{policy_version(sc.policy)}"
    fmt = spec.sim_format
    results = []
    with ProcessBattlePool(spec, workers=a.workers, policy=sc.policy, seed=a.seed) as bp:
        for k, (file, name, species) in enumerate(a.team):
            team = TeamFile.load(Path(file)).get(name)
            slot = next(i for i, s in enumerate(team.sets) if s.species == species)
            others = {s.key() for j, s in enumerate(team.sets) if j != slot}
            rng = random.Random(a.seed + k)
            cands = candidates(sampler, team, slot, a.mutations, a.usage_picks, rng)
            src = {c.key(): s for c, s in cands}
            stream = OpponentStream(ctx, seed=a.seed * 101 + k, exclude={t.key() for t in heldout.teams})
            pool1 = [team] + [c for c, _ in cands]
            s1, _ = batch_evaluate(bp, pool1, stream.draw(a.stage1), 1, fmt, pid)
            ranked = sorted(s1[1:], key=lambda e: -e.rate)[: a.keep]
            s2, _ = batch_evaluate(bp, [team] + [e.team for e in ranked], stream.draw(a.stage2), 1, fmt, pid)
            r1 = {e.team.key(): e for e in s1}
            combined = []
            for e in s2:
                e1 = r1[e.team.key()]
                w = e.rate * e.games + e1.rate * e1.games
                combined.append((w / (e.games + e1.games), e.games + e1.games, e.team))
            best = max(combined[1:], key=lambda x: x[0])
            (h0, h1), _ = batch_evaluate(bp, [team, best[2]], heldout.teams, sc.heldout_games, fmt, pid)
            mean, lo, hi = _paired_ci(h1, h0)
            row = {"team": name, "file": file, "slot": species, "candidates": len(cands),
                   "original_selection": round(combined[0][0], 4),
                   "stage2": [{"filler": filler(t, others).species, "source": src[t.key()], "rate": round(r, 4), "games": g}
                              for r, g, t in sorted(combined[1:], key=lambda x: -x[0])],
                   "filler": filler(best[2], others).species, "filler_set": filler(best[2], others).to_showdown(),
                   "filler_source": src[best[2].key()],
                   "heldout_original": [round(h0.rate, 4), [round(x, 4) for x in h0.ci]],
                   "heldout_filled": [round(h1.rate, 4), [round(x, 4) for x in h1.ci]],
                   "paired_delta": [round(mean, 4), round(lo, 4), round(hi, 4)],
                   "team_filled": best[2].to_showdown()}
            results.append(row)
            print(f"{name} [{species}]: {len(cands)} candidates; stage 2: "
                  + ", ".join(f"{x['filler']} {x['rate']:.1%}" for x in row["stage2"])
                  + f" (original {combined[0][0]:.1%})")
            print(f"  -> {row['filler']} ({row['filler_source']}): held-out {h1.rate:.1%} [{h1.ci[0]:.1%}, {h1.ci[1]:.1%}] "
                  f"vs original {h0.rate:.1%}; paired delta {mean * 100:+.1f} [{lo * 100:+.1f}, {hi * 100:+.1f}]")
    if a.out:
        Path(a.out).write_text(json.dumps(results, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
