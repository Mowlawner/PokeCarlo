"""Step 3: sim preview vs the current scorer on the 4 out-of-fit teams, newest 180-opponent pool (protocol benchmarks/preregistered/simprev_protocol.md).
The `off` arm is read from the earlier run (same pool, CRN seeds) so only simprev is played."""
import json, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2])); sys.path.insert(0, str(Path(__file__).resolve().parent))
from teamfinder import battle, showdown                                         # noqa: E402
from teamfinder.bot.simpreview import SimPreview                                # noqa: E402
from teamfinder.evaluate import Evaluator, OpponentPool, ResultCache           # noqa: E402
from teamfinder.formats import get_format                                       # noqa: E402
from teamfinder.teams import TeamFile, parse_team_file                          # noqa: E402
from frag_validation import wilson                                              # noqa: E402
from fit_validation2 import TEAMS, POOL_FILE, GAMES                             # noqa: E402  (module-level main() guarded below)

OUT = Path("data/runs/simprev_validation.json")
ARM = sys.argv[1] if len(sys.argv) > 1 else "simprev"      # simprev | weak (step 4)


def analyse(res, old, arm):
    for tn in TEAMS + ["ALL"]:
        names = [tn] if tn != "ALL" else TEAMS
        a = {"off": [sum(x[0] for t in names for x in old[f"{t}|off"].values()), sum(x[1] for t in names for x in old[f"{t}|off"].values())],
             arm: [sum(x[0] for t in names for x in res[f"{t}|{arm}"].values()), sum(x[1] for t in names for x in res[f"{t}|{arm}"].values())]}
        d = [100 * (res[f"{t}|{arm}"][o][0] / res[f"{t}|{arm}"][o][1] - old[f"{t}|off"][o][0] / old[f"{t}|off"][o][1]) for t in names for o in old[f"{t}|off"]]
        m = sum(d) / len(d); sd = (sum((x - m) ** 2 for x in d) / (len(d) - 1)) ** 0.5; h = 1.96 * sd / len(d) ** 0.5
        lo0, hi0 = wilson(*a["off"]); lo1, hi1 = wilson(*a[arm])
        print(f"{tn[:40]:40} off {100 * a['off'][0] / a['off'][1]:5.1f} [{lo0:.1f},{hi0:.1f}]  {arm} {100 * a[arm][0] / a[arm][1]:5.1f} [{lo1:.1f},{hi1:.1f}]  paired diff {m:+.1f} [{m - h:+.1f},{m + h:+.1f}] (n={len(d)})")


def main():
    spec = get_format("doubles-md"); ctx = battle.policy_context(spec); showdown.ensure_server()
    opps = parse_team_file(POOL_FILE.read_text()); tf = TeamFile.load("my_teams.txt")
    old = json.load(open("results/data/2026-12-12/fit-validation2.json"))
    pol = "search-d1-simprev" if ARM == "simprev" else "search-d1-weak"
    res = json.loads(OUT.with_name(f"{ARM}_validation.json").read_text()) if OUT.with_name(f"{ARM}_validation.json").exists() else {}
    path = OUT.with_name(f"{ARM}_validation.json")
    cache = ResultCache(path.with_suffix(".sqlite"))
    for tn in TEAMS:
        if f"{tn}|{ARM}" in res:
            continue
        ev = Evaluator(spec, ctx, OpponentPool(opps, seed=0), policy=pol, opponent_policy="greedy", games_per_opponent=GAMES, concurrency=2, cache=cache, crn=1)
        t0 = time.time(); s0 = list(SimPreview.TOTAL)
        ms = ev.evaluate_sync([tf.get(tn)])[0].matchups
        dt = time.time() - t0; ng = sum(m.games for m in ms)
        res[f"{tn}|{ARM}"] = {m.opponent.name: [m.wins, m.games] for m in ms}
        res[f"{tn}|{ARM}|secs"] = [dt, ng, SimPreview.TOTAL[0] - s0[0], SimPreview.TOTAL[1] - s0[1]]
        print(f"{tn[:40]:40} {ARM} {100 * sum(m.wins for m in ms) / ng:5.1f}%  {dt / ng:.2f}s/game wall, sim stage {(SimPreview.TOTAL[0] - s0[0]) / max(ng, 1):.2f}s/game", flush=True)
        path.write_text(json.dumps(res))
    analyse({k: v for k, v in res.items() if "secs" not in k}, old, ARM)
    tot = [sum(res[f"{t}|{ARM}|secs"][i] for t in TEAMS) for i in range(4)]
    print(f"time cost: {tot[0] / tot[1]:.2f} s/game wall (4 teams x 720 games, 2 in flight)  sim stage {tot[2] / tot[1]:.2f} s/game")


if __name__ == "__main__":
    main()
