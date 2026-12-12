"""Validation 2 of the fitted bring/lead scorer on teams outside the fit, on a new frozen 180-opponent pool.

  fit_validation2.py make-pool   # sample seed 20261213, write benchmarks/preregistered/fitted_scorer_pool_20261213.txt (commit before running)
  fit_validation2.py run         # off vs fit (weights fitted_scorer_weights_all36.json) on the 4 frozen teams
Protocol: benchmarks/preregistered/fitted_scorer_v2_protocol.md"""
import json, os, sys
from pathlib import Path
os.environ["FIT_JSON"] = "benchmarks/preregistered/fitted_scorer_weights_all36.json"
sys.path.insert(0, str(Path(__file__).resolve().parents[2])); sys.path.insert(0, str(Path(__file__).resolve().parent))
from teamfinder import battle, showdown                                         # noqa: E402
from teamfinder.evaluate import Evaluator, OpponentPool, ResultCache           # noqa: E402
from teamfinder.formats import get_format                                       # noqa: E402
from teamfinder.teams import TeamFile, parse_team_file                          # noqa: E402
import scorerfit                                                                # noqa: E402
from frag_validation import wilson                                              # noqa: E402

SEED, N, GAMES = 20261213, 180, 4
POOL_FILE = Path("benchmarks/preregistered/fitted_scorer_pool_20261213.txt")
TEAMS = ["Search Mono Grass/3 Top 1 (g6-11) (39.7%)", "Search Mono Grass/Beat Up Top 1 (34.0% held-out)",
         "Search Usage Prior/Top 3 (g8-47) (85.3%)", "Search MD Anti25/Top 1 (g8-46)"]
OUT = Path("data/runs/fit_validation2.json")


def analyse(res):
    for tn in TEAMS + ["ALL"]:
        names = [tn] if tn != "ALL" else TEAMS
        arm = {v: [sum(x[0] for t in names for x in res[f"{t}|{v}"].values()), sum(x[1] for t in names for x in res[f"{t}|{v}"].values())] for v in ("off", "fit")}
        d = [100 * (res[f"{t}|fit"][o][0] / res[f"{t}|fit"][o][1] - res[f"{t}|off"][o][0] / res[f"{t}|off"][o][1]) for t in names for o in res[f"{t}|off"]]
        m = sum(d) / len(d); sd = (sum((x - m) ** 2 for x in d) / (len(d) - 1)) ** 0.5; h = 1.96 * sd / len(d) ** 0.5
        lo0, hi0 = wilson(*arm["off"]); lo1, hi1 = wilson(*arm["fit"])
        print(f"{tn[:40]:40} off {100 * arm['off'][0] / arm['off'][1]:5.1f} [{lo0:.1f},{hi0:.1f}]  fit {100 * arm['fit'][0] / arm['fit'][1]:5.1f} [{lo1:.1f},{hi1:.1f}]  paired diff {m:+.1f} [{m - h:+.1f},{m + h:+.1f}] (n={len(d)})")


def main():
    spec = get_format("doubles-md"); ctx = battle.policy_context(spec); showdown.ensure_server()
    if sys.argv[1] == "make-pool":
        if POOL_FILE.exists():
            sys.exit("pool already frozen")
        pool = OpponentPool.sample(ctx, N, seed=SEED, format_id=spec.sim_format)
        POOL_FILE.write_text("\n\n".join(f"=== [{spec.sim_format}] Preregistered/{t.name} ===\n\n{t.to_showdown()}" for t in pool.teams) + "\n")
        print("wrote", len(pool.teams)); return
    opps = parse_team_file(POOL_FILE.read_text()); assert len(opps) == N
    tf = TeamFile.load("my_teams.txt")
    pols = {"off": "search-d1-allystay", "fit": scorerfit.register()}
    res = json.loads(OUT.read_text()) if OUT.exists() else {}
    cache = ResultCache(OUT.with_suffix(".sqlite"))
    for tn in TEAMS:
        for v, pol in pols.items():
            if f"{tn}|{v}" in res:
                continue
            ev = Evaluator(spec, ctx, OpponentPool(opps, seed=0), policy=pol, opponent_policy="greedy", games_per_opponent=GAMES,
                           concurrency=2, cache=cache, crn=1)
            ms = ev.evaluate_sync([tf.get(tn)])[0].matchups
            res[f"{tn}|{v}"] = {m.opponent.name: [m.wins, m.games] for m in ms}
            print(f"{tn[:40]:40} {v:4} {100 * sum(m.wins for m in ms) / sum(m.games for m in ms):5.1f}%", flush=True)
            OUT.write_text(json.dumps(res))
    analyse(res)


if __name__ == "__main__":
    main()
