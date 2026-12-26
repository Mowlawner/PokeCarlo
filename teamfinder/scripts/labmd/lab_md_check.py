"""Why is our sim so far off the real Reg M-D Battle Lab? (2026-12-26; protocol benchmarks/preregistered/lab_md_gap_protocol.md)

Teams: the Dec 11 team, Clean Break, Island 2 Cryogonal. Pilot `greedy-mt` (the search pilot) on both sides, CRN, sides as
in the search (our team is player A), 2 worker processes, nice 19.

Arms (key arm|pool|team):
  own        ours greedy-mt               vs greedy-mt              our scorer's bring
  labbring   ours greedy-mt+lab100        vs greedy-mt              the lab-like bring model; blend = (own + labbring) / 2
  forced     ours greedy-mt-labmd-ours    vs greedy-mt              our bring and leads forced to the lab's lineups (reports)
  forcedboth ours greedy-mt-labmd-ours    vs greedy-mt-labmd-opp    both sides forced to the lab's lineups
Pools: lab = the M-D lab copy (benchmarks/battle_lab_md.json, 12 x GAMES_LAB); heldout = the search's held-out pool
(seed 9001, 150 opponents, GAMES_HO games each; own + labbring only).

    lab_md_check.py run        # resumable: data/runs/lab_md_check.json
"""
from __future__ import annotations

import json, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from teamfinder import battle, benchmark, showdown                     # noqa: E402
from teamfinder.battlepool import Job, ProcessBattlePool               # noqa: E402
from teamfinder.evaluate import OpponentPool                           # noqa: E402
from teamfinder.formats import get_format                              # noqa: E402
from teamfinder.teams import TeamFile                                  # noqa: E402

OUT = ROOT / "data" / "runs" / "lab_md_check.json"
LAB_POOL = ROOT / "benchmarks" / "battle_lab_md.json"
TEAMS = {"dec11": "Search No Species Prior/Top 1 (g7-17) (91.0%)",
         "cleanbreak": "User/Clean Break",
         "cryogonal": "Search No Prior Long/1 Island 2 Top 1 (g29-22) Milotic Ceruledge Annihilape, no Mega (79.3%)"}
REPORT = {"dec11": "2026-12-26-dec11-zoroark-reg-md", "cleanbreak": "2026-12-26-heist-crew-reg-md",
          "cryogonal": "2026-12-26-island2-cryogonal-reg-md"}
ARMS = {"own": ("greedy-mt", "greedy-mt"), "labbring": ("greedy-mt+lab100", "greedy-mt"),
        "forced": ("greedy-mt-labmd-ours", "greedy-mt"), "forcedboth": ("greedy-mt-labmd-ours", "greedy-mt-labmd-opp")}
GAMES_LAB = 200
GAMES_HO = 4
HO_N, HO_SEED = 150, 9001
CRN = 20261226
PLAN = ([(a, "lab") for a in ARMS] + [("own", "heldout"), ("labbring", "heldout")])


def lab_pool():
    return benchmark.load_pool(LAB_POOL)[0]


def heldout_pool(spec):
    ctx = battle.policy_context(spec)
    return OpponentPool.sample(ctx, HO_N, seed=HO_SEED, format_id=spec.sim_format).teams


def run():
    showdown.ensure_server()
    res = json.loads(OUT.read_text()) if OUT.exists() else {}
    spec = get_format("doubles-md")
    tf = TeamFile.load(str(ROOT / "my_teams.txt"))
    teams = {k: tf.get(v) for k, v in TEAMS.items()}
    pools = {"lab": (lab_pool(), GAMES_LAB), "heldout": (heldout_pool(spec), GAMES_HO)}
    t0 = time.perf_counter()
    for arm, pool in PLAN:
        todo = [k for k in teams if f"{arm}|{pool}|{k}" not in res]
        if not todo:
            continue
        pa, pb = ARMS[arm]
        opps, games = pools[pool]
        with ProcessBattlePool(spec, workers=2, pairs=6, policy=pa, opponent_policy=pb, seed=1) as bp:
            for k in todo:
                # split each opponent's games into 10-game jobs (shorter jobs balance the workers)
                per = 10 if games >= 10 else games
                jobs = [Job(teams[k], o, per, tag=(i, s), crn=CRN + s) for i, o in enumerate(opps)
                        for s in range(games // per)]
                r = bp.run(jobs)
                cells: dict = {}
                for j, z in zip(jobs, r):
                    c = cells.setdefault(opps[j.tag[0]].name, [0, 0, 0, 0])
                    c[0] += z.wins; c[1] += z.losses; c[2] += z.ties; c[3] += z.games
                res[f"{arm}|{pool}|{k}"] = {"cells": cells, "short_jobs": sum(1 for j, z in zip(jobs, r) if z.games < j.games)}
                OUT.write_text(json.dumps(res))
                w = sum(c[0] for c in cells.values()); n = sum(c[3] for c in cells.values())
                print(f"{arm}|{pool}|{k}: {100 * w / n:.1f}% of {n} ({time.perf_counter() - t0:.0f}s)", flush=True)


if __name__ == "__main__":
    {"run": run}[sys.argv[1]]()
