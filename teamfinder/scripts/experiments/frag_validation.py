"""Item 1 (pre-registered): lead_fragility off vs frag100 on a held-out opponent pool never used for tuning.

  python scripts/experiments/frag_validation.py make-pool     # sample + freeze the opponent list, then COMMIT it before running
  python scripts/experiments/frag_validation.py run           # play it (reads the frozen list, refuses to resample)

Protocol is in benchmarks/preregistered/lead_fragility_protocol.md.
"""
from __future__ import annotations

import argparse, json, math, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from teamfinder import battle, showdown                                         # noqa: E402
from teamfinder.evaluate import Evaluator, OpponentPool, ResultCache           # noqa: E402
from teamfinder.formats import get_format                                       # noqa: E402
from teamfinder.teams import TeamFile                                           # noqa: E402

POOL_SEED, POOL_N, GAMES = 20261212, 180, 4
POOL_FILE = Path("benchmarks/preregistered/lead_fragility_pool_20261212.txt")
TEAMS = ["Search No Species Prior/Top 1 (g7-17) (91.0%)", "Fixtures/Sand", "Fixtures/Pest Control"]
OUT = Path("data/runs/frag_validation.json")


def wilson(w, n, z=1.96):
    p = w / n
    d = 1 + z * z / n
    c = (p + z * z / 2 / n) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / 4 / n / n) / d
    return 100 * (c - h), 100 * (c + h)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["make-pool", "run"])
    a = ap.parse_args()
    spec = get_format("doubles-md")
    ctx = battle.policy_context(spec)
    showdown.ensure_server()
    if a.cmd == "make-pool":
        if POOL_FILE.exists():
            sys.exit("pool already frozen; refusing to resample")
        pool = OpponentPool.sample(ctx, POOL_N, seed=POOL_SEED, format_id=spec.sim_format)
        POOL_FILE.write_text("\n\n".join(f"=== [{spec.sim_format}] Preregistered/{t.name} ===\n\n{t.to_showdown()}" for t in pool.teams) + "\n")
        print(f"wrote {len(pool.teams)} opponents to {POOL_FILE}")
        return
    from teamfinder.teams import parse_team_file
    import item3
    opps = parse_team_file(POOL_FILE.read_text())
    assert len(opps) == POOL_N, len(opps)
    pools = OpponentPool(opps, seed=0)
    tf = TeamFile.load("my_teams.txt")
    res = json.loads(OUT.read_text()) if OUT.exists() else {}
    cache = ResultCache(OUT.with_suffix(".sqlite"))
    pols = {"off": "search-d1-allystay", "frag100": item3.register("frag100")}
    for tn in TEAMS:
        team = tf.get(tn)
        for v, pol in pols.items():
            key = f"{tn}|{v}"
            if key in res:
                continue
            ev = Evaluator(spec, ctx, pools, policy=pol, opponent_policy="greedy", games_per_opponent=GAMES, concurrency=2,
                           cache=cache, crn=1)
            ms = ev.evaluate_sync([team])[0].matchups
            res[key] = {m.opponent.name: [m.wins, m.games] for m in ms}
            w = sum(m.wins for m in ms); n = sum(m.games for m in ms)
            print(f"{tn[:30]:30} {v:8} {100 * w / n:5.1f}%  ({w:.0f}/{n})", flush=True)
            OUT.write_text(json.dumps(res))
    analyse(res)


def analyse(res):
    rows, allsd = [], []
    for tn in TEAMS + ["ALL"]:
        names = [tn] if tn != "ALL" else TEAMS
        arm = {}
        for v in ("off", "frag100"):
            w = sum(x[0] for t in names for x in res[f"{t}|{v}"].values())
            n = sum(x[1] for t in names for x in res[f"{t}|{v}"].values())
            arm[v] = (w, n)
        d = []
        for t in names:
            for o in res[f"{t}|off"]:
                a, b = res[f"{t}|off"][o], res[f"{t}|frag100"][o]
                d.append(100 * (b[0] / b[1] - a[0] / a[1]))
        m = sum(d) / len(d)
        sd = (sum((x - m) ** 2 for x in d) / (len(d) - 1)) ** 0.5
        h = 1.96 * sd / len(d) ** 0.5
        lo0, hi0 = wilson(*arm["off"]); lo1, hi1 = wilson(*arm["frag100"])
        print(f"{tn[:34]:34} off {100 * arm['off'][0] / arm['off'][1]:5.1f} [{lo0:.1f},{hi0:.1f}]  frag100 {100 * arm['frag100'][0] / arm['frag100'][1]:5.1f} [{lo1:.1f},{hi1:.1f}]  paired diff {m:+.1f} [{m - h:+.1f},{m + h:+.1f}] (n opp {len(d)})")


if __name__ == "__main__":
    main()
