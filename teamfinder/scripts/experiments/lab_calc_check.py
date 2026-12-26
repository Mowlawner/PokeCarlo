"""Real Battle Lab check of the 2026-12-26 calc rules (Parental Bond, Focus Sash / Sturdy) in doubles. Protocol:
benchmarks/preregistered/doubles_calc_check_protocol.md, item 3.

Same settings as results/2026-12-14-bring-robust.md (scripts/experiments/bring_validation.py): the six doubles teams with
real lab results, the lab copy (12 x 60) and the pkmn M-C pool (180 x 4), doubles-mc, CRN 1, 2 concurrent battles, our
bot's own bring and the lab-like bring (+lab100; the search score is the w = 0.5 blend). Old calc = `~oldcalc` on BOTH
sides (the sim as it was), new calc = the current code on both sides.

  lab_calc_check.py run        # resumable: data/runs/lab_calc_check.json (run under nice -n 19)
  lab_calc_check.py analyse    # sim vs real per team; MAE / bias / Spearman, old vs new; paired new - old per team
"""
from __future__ import annotations

import asyncio, json, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2])); sys.path.insert(0, str(Path(__file__).resolve().parent))
from teamfinder import battle, benchmark, pkmnteams, showdown                    # noqa: E402
from teamfinder.evaluate import Evaluator, OpponentPool, ResultCache            # noqa: E402
from teamfinder.formats import get_format                                       # noqa: E402
from teamfinder.teams import TeamFile                                           # noqa: E402
from lab_1b import paired, rate, spearman                                       # noqa: E402
from lab_bring_fit import TEAMS                                                 # noqa: E402
from bring_validation import REAL, REAL_CELLS                                   # noqa: E402

OUT = Path("data/runs/lab_calc_check.json")
PILOT = "search-d1-allystay"
CALCS = {"new": "", "old": "~oldcalc"}
BRINGS = {"own": "", "lab": "+lab100"}
CONC = 2


def run():
    showdown.ensure_server()
    res = json.loads(OUT.read_text()) if OUT.exists() else {}
    cache = ResultCache(OUT.with_suffix(".sqlite"))
    spec = get_format("doubles-mc"); ctx = battle.policy_context(spec)
    tf = TeamFile.load("my_teams.txt")
    pools = (("lab", benchmark.load_pool()[0], 60), ("pkmn-mc", [t for _, _, t in pkmnteams.held_out("doubles-mc")], 4))

    async def go():
        for pool, opps, games in pools:
            for calc, copt in CALCS.items():
                for bring, bopt in BRINGS.items():
                    if all(f"{calc}|{bring}|{pool}|{t}" in res for t in TEAMS):
                        continue
                    ev = Evaluator(spec, ctx, OpponentPool(opps, seed=0), policy=PILOT + bopt + copt,
                                   opponent_policy=PILOT + copt, games_per_opponent=games, concurrency=CONC, cache=cache,
                                   crn=1)
                    (await ev._get_runner()).keep_battles = False      # memory: only the counts are needed
                    for tag, tn in TEAMS.items():
                        key = f"{calc}|{bring}|{pool}|{tag}"
                        if key in res:
                            continue
                        t0 = time.perf_counter()
                        r = await ev.evaluate(tf.get(tn))
                        res[key] = {"opp": {m.opponent.name: [m.wins, m.games] for m in r.matchups},
                                    "wall": time.perf_counter() - t0}
                        OUT.write_text(json.dumps(res))
                        print(f"  {key:28} {rate(res[key]['opp'])[0]:5.1f}%  ({res[key]['wall']:.0f}s)", flush=True)
    asyncio.run(go())


def metrics(pred, tags):
    e = [pred[t] - REAL[t] for t in tags]
    return sum(abs(x) for x in e) / len(e), sum(e) / len(e), spearman([pred[t] for t in tags], [REAL[t] for t in tags])


def analyse():
    res = json.loads(OUT.read_text())
    tags = list(TEAMS)
    report = {}
    for pool in ("lab", "pkmn-mc"):
        print(f"\n== {pool} ({'12 x 60' if pool == 'lab' else '180 x 4'}), CRN 1")
        val = {}
        for calc in CALCS:
            own = {t: rate(res[f"{calc}|own|{pool}|{t}"]["opp"])[0] for t in tags}
            lab = {t: rate(res[f"{calc}|lab|{pool}|{t}"]["opp"])[0] for t in tags}
            val[f"{calc} own"] = own
            val[f"{calc} blend"] = {t: 0.5 * own[t] + 0.5 * lab[t] for t in tags}
        print(f"  {'team':10} {'real':>5} " + " ".join(f"{k:>11}" for k in val))
        for t in tags:
            print(f"  {t:10} {REAL[t]:5.1f} " + " ".join(f"{v[t]:11.1f}" for v in val.values()))
        report[pool] = {}
        for k, v in val.items():
            mae, bias, rho = metrics(v, tags)
            report[pool][k] = {"mae": mae, "bias": bias, "spearman": rho, "values": v}
            print(f"  {k:11} MAE {mae:5.2f}  bias {bias:+6.2f}  Spearman {rho:+.2f}")
        # paired new - old per team over opponents (same CRN seeds)
        print("  new - old per team, paired over opponents (own bring | lab-like bring):")
        report[pool]["paired"] = {}
        for t in tags:
            row = []
            for bring in BRINGS:
                a, b = res[f"new|{bring}|{pool}|{t}"]["opp"], res[f"old|{bring}|{pool}|{t}"]["opp"]
                names = list(a)
                row.append(paired([100 * a[o][0] / a[o][1] for o in names], [100 * b[o][0] / b[o][1] for o in names]))
            report[pool]["paired"][t] = row
            print(f"    {t:10} " + " | ".join(f"{m:+5.1f} [{lo:+.1f}, {hi:+.1f}]" for m, lo, hi in row))
        if pool == "lab":
            for k in val:
                calc, kind = k.split()
                errs = []
                for t in tags:
                    for o, real in REAL_CELLS[t].items():
                        a = res[f"{calc}|own|lab|{t}"]["opp"][o]; b = res[f"{calc}|lab|lab|{t}"]["opp"][o]
                        p = 100 * a[0] / a[1] if kind == "own" else 50 * a[0] / a[1] + 50 * b[0] / b[1]
                        errs.append(abs(p - real))
                report[pool][k]["cells_mae"] = sum(errs) / len(errs)
                print(f"  per-matchup MAE {k:11} {sum(errs) / len(errs):5.2f} over {len(errs)} cells")
    Path("data/runs/lab_calc_check_report.json").write_text(json.dumps(report, indent=1))


if __name__ == "__main__":
    {"run": run, "analyse": analyse}[sys.argv[1]]()
