"""Step 4b: fitted scorer vs the current one (search-d1-allystay), same protocol as the lead_fragility validation.

  lab-test: the 6 held-out lab opponents (not used for fitting) x 3 teams, 300 games each, greedy opponents
  pool:     the 180 pre-registered opponents (benchmarks/preregistered/lead_fragility_pool_20261212.txt) x 3 teams, 4 games each
Weights: benchmarks/preregistered/fitted_scorer_weights.json (frozen before this script is run)."""
import json, math, os, sys
from pathlib import Path
os.environ["FIT_JSON"] = "benchmarks/preregistered/fitted_scorer_weights.json"
sys.path.insert(0, str(Path(__file__).resolve().parents[2])); sys.path.insert(0, str(Path(__file__).resolve().parent))
from teamfinder import battle, benchmark, showdown                              # noqa: E402
from teamfinder.evaluate import Evaluator, OpponentPool, ResultCache           # noqa: E402
from teamfinder.formats import get_format                                       # noqa: E402
from teamfinder.teams import TeamFile, parse_team_file                          # noqa: E402
import scorerfit                                                                # noqa: E402
from frag_validation import TEAMS, POOL_FILE, wilson                            # noqa: E402

OUT = Path("data/runs/fit_validation.json")
MODE = sys.argv[1]


def analyse(res, tag, teams=TEAMS):
    print(f"== {tag}")
    for tn in teams + ["ALL"]:
        names = [tn] if tn != "ALL" else teams
        arm = {v: [sum(x[0] for t in names for x in res[f"{tag}|{t}|{v}"].values()), sum(x[1] for t in names for x in res[f"{tag}|{t}|{v}"].values())] for v in ("off", "fit")}
        d = [100 * (res[f"{tag}|{t}|fit"][o][0] / res[f"{tag}|{t}|fit"][o][1] - res[f"{tag}|{t}|off"][o][0] / res[f"{tag}|{t}|off"][o][1]) for t in names for o in res[f"{tag}|{t}|off"]]
        m = sum(d) / len(d); sd = (sum((x - m) ** 2 for x in d) / (len(d) - 1)) ** 0.5; h = 1.96 * sd / len(d) ** 0.5
        lo0, hi0 = wilson(*arm["off"]); lo1, hi1 = wilson(*arm["fit"])
        print(f"{tn[:30]:30} off {100 * arm['off'][0] / arm['off'][1]:5.1f} [{lo0:.1f},{hi0:.1f}]  fit {100 * arm['fit'][0] / arm['fit'][1]:5.1f} [{lo1:.1f},{hi1:.1f}]  paired diff {m:+.1f} [{m - h:+.1f},{m + h:+.1f}] (n={len(d)})")


def main():
    spec = get_format("doubles-md"); ctx = battle.policy_context(spec); showdown.ensure_server()
    tf = TeamFile.load("my_teams.txt")
    fitj = json.load(open(os.environ["FIT_JSON"]))
    if MODE == "lab":
        lab = {t.name: t for t in benchmark.load_pool()[0]}
        opps, games, tag = [lab[n] for n in fitj["test_opps"]], 300, "lab"
    else:
        opps, games, tag = parse_team_file(POOL_FILE.read_text()), 4, "pool"
    pols = {"off": "search-d1-allystay", "fit": scorerfit.register()}
    res = json.loads(OUT.read_text()) if OUT.exists() else {}
    cache = ResultCache(OUT.with_suffix(".sqlite"))
    for tn in TEAMS:
        for v, pol in pols.items():
            key = f"{tag}|{tn}|{v}"
            if key in res:
                continue
            ev = Evaluator(spec, ctx, OpponentPool(opps, seed=0), policy=pol, opponent_policy="greedy", games_per_opponent=games,
                           concurrency=2, cache=cache, crn=1)
            ms = ev.evaluate_sync([tf.get(tn)])[0].matchups
            res[key] = {m.opponent.name: [m.wins, m.games] for m in ms}
            print(f"{tag} {tn[:28]:28} {v:4} {100 * sum(m.wins for m in ms) / sum(m.games for m in ms):5.1f}%", flush=True)
            OUT.write_text(json.dumps(res))
    analyse(res, tag)


main()
