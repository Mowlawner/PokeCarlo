"""Use a slow policy as a finalist checker: one team against the 12 Battle Lab teams, our policy vs a cheap one.

The opponents are split across worker processes (MCTS is far too slow for one process), each with a private
result cache. The parent merges the counts and reports, for each policy given:

    Spearman of the per-opponent win rates against the lab (with a 95% bootstrap interval), the overall rate,
    the practice check against the user's real games, and the speed (decisions per second where reported).

    python benchmarks/finalist_check.py "Top 1" greedy search-d1 mcts --games 50 --workers 12 [--opponent greedy]
    python benchmarks/finalist_check.py "Top 1" mcts --games 50 --sheets closed

Results are cached as benchmarks/calibration/finalist_<team>_<policy>_vs_<opp>_<sheets>.json and reused.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from teamfinder import benchmark                          # noqa: E402

LAB = json.loads((HERE / "battle_lab_results.json").read_text(encoding="utf-8"))


def worker(policy: str, opp_policy: str, team_name: str, games: int, sheets: str, out: Path, names: list[str]) -> None:
    from teamfinder import showdown
    from teamfinder.battle import policy_context
    from teamfinder.cli import DEFAULT_TEAMS, _spec
    from teamfinder.evaluate import Evaluator, OpponentPool, ResultCache
    from teamfinder.teams import TeamFile
    a = SimpleNamespace(config=None, format="doubles-mc", month=None, cutoff=None, stats_format=None,
                        stats_source=None)
    spec = _spec(a)
    ctx = policy_context(spec)
    team = TeamFile.load(DEFAULT_TEAMS).get(team_name)
    opps, _ = benchmark.load_pool()
    pool = OpponentPool([o for o in opps if o.name in names], seed=0)
    showdown.ensure_server(8000)
    cache = ResultCache(out.with_suffix(".sqlite"))
    ev = Evaluator(spec, ctx, pool, policy=policy, opponent_policy=opp_policy, games_per_opponent=games,
                   concurrency=4, cache=cache, sheets=sheets, seconds_per_game=40.0)
    t0 = time.perf_counter()
    res = ev.evaluate_sync([team])[0]
    runner = ev._runner
    stats = getattr(runner.player_a.policy, "stats", None) if runner else None
    out.write_text(json.dumps({
        "by_opponent": {m.opponent.name: {"wins": m.wins, "games": m.games} for m in res.matchups},
        "seconds": time.perf_counter() - t0,
        "stats": None if stats is None else {"decisions": stats.decisions, "seconds": stats.seconds,
                                             "searched": stats.searched, "iters": stats.iters}}), encoding="utf-8")


def run_policy(team: str, policy: str, opp: str, games: int, sheets: str, workers: int) -> dict:
    tag = f"{team.replace(' ', '')}_{policy}_vs_{opp}_{sheets}_{games}"
    path = HERE / "calibration" / f"finalist_{tag}.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    names = list(benchmark.LAB_NAMES)
    shards = [names[i::workers] for i in range(workers) if names[i::workers]]
    procs = []
    outs = []
    for k, shard in enumerate(shards):
        out = HERE / "calibration" / f"_tmp_{tag}_{k}.json"
        outs.append(out)
        procs.append(subprocess.Popen([sys.executable, str(Path(__file__)), "--worker", team, policy, opp, str(games),
                                       sheets, str(out), *shard]))
    t0 = time.perf_counter()
    for p in procs:
        p.wait()
    merged, dec, sec, iters, searched = {}, 0, 0.0, 0, 0
    for out in outs:
        d = json.loads(out.read_text(encoding="utf-8"))
        merged.update(d["by_opponent"])
        if d["stats"]:
            dec += d["stats"]["decisions"]
            sec += d["stats"]["seconds"]
            iters += d["stats"]["iters"]
            searched += d["stats"]["searched"]
        out.unlink()
        out.with_suffix(".sqlite").unlink(missing_ok=True)
    res = {"team": team, "policy": policy, "opponent_policy": opp, "sheets": sheets, "games": games,
           "by_opponent": merged, "wall_seconds": time.perf_counter() - t0,
           "decisions": dec, "decision_seconds": sec, "iterations": iters, "searched": searched}
    path.write_text(json.dumps(res, indent=2), encoding="utf-8")
    return res


def report(res: dict, full: str) -> dict:
    counts = {n: (v["wins"], v["games"]) for n, v in res["by_opponent"].items()}
    lab = LAB[full]["by_opponent"]
    point, lo, hi = benchmark.spearman_bootstrap(counts, lab)
    ours = {n: w / g for n, (w, g) in counts.items()}
    print(f"\n{res['policy']} (vs {res['opponent_policy']}, {res['sheets']} sheets, {res['games']} games per opponent, "
          f"{res['wall_seconds']:.0f}s wall)")
    print(f"  Spearman vs lab {point:+.2f}  95% CI [{lo:+.2f}, {hi:+.2f}]   overall "
          f"{sum(ours.values()) / len(ours):.1%}   Blastoise Salamence {ours['Blastoise Salamence']:.0%}")
    if res["decisions"]:
        per_s = res["decisions"] / max(res["decision_seconds"], 1e-9)
        extra = f", {res['iterations'] / max(res['searched'], 1):.0f} iterations per search" if res["iterations"] else ""
        print(f"  speed: {per_s:.2f} decisions/s per process{extra}")
    for c in benchmark.practice_check(full, ours):
        print(f"  practice vs {c['opponent']}: real {c['record']}, bot {c['bot_rate']:.0%}, "
              f"P(record this bad) {c['p_this_bad']:.2f}, log-lik {c['loglik']:.2f}: {c['verdict']}")
    return {"spearman": point, "ci": (lo, hi)}


def main() -> None:
    if len(sys.argv) > 1 and sys.argv[1] == "--worker":
        team, policy, opp, games, sheets, out = sys.argv[2:8]
        worker(policy, opp, team, int(games), sheets, Path(out), sys.argv[8:])
        return
    ap = argparse.ArgumentParser()
    ap.add_argument("team")
    ap.add_argument("policies", nargs="+")
    ap.add_argument("--opponent", default="greedy")
    ap.add_argument("--games", type=int, default=50)
    ap.add_argument("--workers", type=int, default=12)
    ap.add_argument("--sheets", choices=["open", "closed"], default="open")
    a = ap.parse_args()
    full = {"Top 1": "Search/Top 1", "Sand": "Fixtures/Sand", "Pest Control": "Fixtures/Pest Control"}[a.team]
    for pol in a.policies:
        report(run_policy(a.team, pol, a.opponent, a.games, a.sheets, a.workers), full)


if __name__ == "__main__":
    main()
