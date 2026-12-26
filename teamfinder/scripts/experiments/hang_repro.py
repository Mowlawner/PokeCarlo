"""Try to reproduce the search's hung games (2026-12-25 no-prior islands): candidates from the four islands' records vs
the training pool, 1 game per job on 2 worker processes, exactly the search's policies. Hang reports and slow decisions
go to data/runs/hangs/{hangs,slow_decisions}.jsonl (battle.HANG_LOG).

  hang_repro.py JOBS [SEED]
"""
from __future__ import annotations

import os, pickle, random, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from teamfinder import battle, mdusage, showdown                      # noqa: E402
from teamfinder.battlepool import Job, ProcessBattlePool              # noqa: E402
from teamfinder.formats import get_format                             # noqa: E402

OUT = Path("data/runs/hangs")


def main(n_jobs: int, seed: int = 0):
    showdown.ensure_server(); OUT.mkdir(parents=True, exist_ok=True)
    os.environ["TF_HANG_LOG"] = str(OUT / "hangs.jsonl"); battle.HANG_LOG = OUT / "hangs.jsonl"
    rng = random.Random(seed)
    teams = []
    for i in range(1, 5):
        c = pickle.load(open(f"data/runs/noprior/island{i}/checkpoint.pkl", "rb"))
        teams += [r.team for r in c["records"].values()]
    opps = mdusage.load_pool("train")
    print(f"{len(teams)} candidate teams, {len(opps)} training opponents, {n_jobs} one-game jobs", flush=True)
    jobs = [Job(rng.choice(teams), rng.choice(opps), 1, tag=k) for k in range(n_jobs)]
    spec = get_format("singles-md")
    t0 = time.perf_counter()
    with ProcessBattlePool(spec, workers=2, pairs=6, policy="search-d1-allystay+lab50b0~oldcalc",
                           opponent_policy="search-d1-allystay~oldcalc", seed=seed) as bp:
        for i in range(0, len(jobs), 2000):
            res = bp.run(jobs[i:i + 2000])
            print(f"{i + len(res)} jobs, {sum(r.wins + r.losses + r.ties == 0 for r in res)} failed in this batch, "
                  f"{time.perf_counter() - t0:.0f}s", flush=True)


if __name__ == "__main__":
    main(int(sys.argv[1]), int(sys.argv[2]) if len(sys.argv) > 2 else 0)
