"""Six-team validation of the mechanics fixes and the bring-robust score. Protocol:
benchmarks/preregistered/bring_robust_validation.md.

  bring_validation.py run       # own / lab arms (new code) x lab copy / pkmn M-C x 6 teams, strong opponents, CRN 1
  bring_validation.py analyse   # MAE / bias / Spearman vs real for current, mechanics-only, blend (primary), penalty, w = 1

Run under `nice -n 19`; 2 concurrent battles.
"""
from __future__ import annotations

import asyncio, gzip, json, sys, time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2])); sys.path.insert(0, str(Path(__file__).resolve().parent))
from teamfinder import battle, benchmark, pkmnteams, showdown                    # noqa: E402
from teamfinder.dex import to_id                                                # noqa: E402
from teamfinder.evaluate import Evaluator, OpponentPool, ResultCache            # noqa: E402
from teamfinder.formats import get_format                                       # noqa: E402
from teamfinder.teams import TeamFile                                           # noqa: E402
from lab_1b import paired, rate, spearman                                       # noqa: E402
from lab_bring_fit import TEAMS                                                 # noqa: E402

OUT = Path("data/runs/bring_validation.json")
PILOT = "search-d1-allystay"
ARMS = {"own": PILOT, "lab": PILOT + "+lab100"}
CONC = 2
REAL = {"dec11": 66.9, "top1": 30.9, "anti25": 45.3, "glimmora": 61.0, "1b": 44.3, "island4": 44.6}
FIT_TEAMS = {"anti25", "glimmora"}
LABRES = json.loads(Path("benchmarks/battle_lab_results.json").read_text())
REAL_CELLS = {"top1": LABRES["Search/Top 1"]["by_opponent"], "anti25": LABRES["Lead/Anti25 Top 2 Repaired"]["by_opponent"],
              "glimmora": LABRES["Lead/Top 7 Glimmora"]["by_opponent"], "1b": LABRES["Search No Prior Long/1b"]["by_opponent"],
              "island4": LABRES["Search No Prior Long/2 Island 4"]["by_opponent"],
              "dec11": {"Sand": 100 * 5 / 30, "Blastoise Salamence": 100 * 13 / 30, "Volcarona Glimmora": 100.0,
                        "Sun TR": 100 * 26 / 30, "Golisopod Raichu": 100 * 25 / 30}}     # results/2026-12-11-real-lab-no-prior.md
PENALTY = 3.0          # points per member our scorer brings in under 10% (secondary score)


async def _arm(spec, ctx, opps, games, arm, cache, res, tf):
    ev = Evaluator(spec, ctx, OpponentPool(opps, seed=0), policy=ARMS[arm], opponent_policy=PILOT,
                   games_per_opponent=games, concurrency=CONC, cache=cache, crn=1)
    runner = await ev._get_runner()
    for tag, tn in TEAMS.items():
        key = f"{arm}|{res['_pool']}|{tag}"
        if key in res:
            continue
        before = set(runner.player_a.tracking.brought)
        t0 = time.perf_counter()
        r = await ev.evaluate(tf.get(tn))
        new = [v for k, v in runner.player_a.tracking.brought.items() if k not in before]
        res[key] = {"opp": {m.opponent.name: [m.wins, m.games] for m in r.matchups},
                    "brought": dict(Counter(to_id(s) for b in new for s in b)), "bring_games": len(new),
                    "wall": time.perf_counter() - t0}
        print(f"  {key:28} {rate(res[key]['opp'])[0]:5.1f}%  ({len(new)} new games, {res[key]['wall']:.0f}s)", flush=True)
        yield key


def run():
    showdown.ensure_server()
    res = json.loads(OUT.read_text()) if OUT.exists() else {}
    cache = ResultCache(OUT.with_suffix(".sqlite"))
    spec = get_format("doubles-mc"); ctx = battle.policy_context(spec)
    tf = TeamFile.load("my_teams.txt")
    pools = (("lab", benchmark.load_pool()[0], 60), ("pkmn-mc", [t for _, _, t in pkmnteams.held_out("doubles-mc")], 4))

    async def go():
        for pool, opps, games in pools:
            for arm in ARMS:
                res["_pool"] = pool
                async for _ in _arm(spec, ctx, opps, games, arm, cache, res, tf):
                    OUT.write_text(json.dumps(res))
    asyncio.run(go())
    res.pop("_pool", None)
    OUT.write_text(json.dumps(res))


# ---------------------------------------------------------------------------------------------- analysis
def current():
    """Old code, own bring: {pool: {tag: {opp: [w, n]}}}."""
    old = json.loads(gzip.open("results/data/2026-12-13/strong-rescore.json.gz").read())
    b1 = json.loads(gzip.open("results/data/2026-12-14/lab-1b.json.gz").read())
    i4 = json.loads(gzip.open("results/data/2026-12-14/lab-island4.json.gz").read())
    out = {"lab": {}, "pkmn-mc": {}}
    for tag, tn in TEAMS.items():
        for pool in out:
            if tag == "1b":
                out[pool][tag] = b1[f"{pool}|strong"]["opp"]
            elif tag == "island4":
                out[pool][tag] = i4[f"{pool}|strong"]["opp"]
            else:
                out[pool][tag] = old[f"{pool}|{tn}"]["opp"]
    return out


def dead(entry, thr=0.10):
    n = entry["bring_games"]
    return [s for s, c in entry["brought"].items() if n and c / n < thr], n


def metrics(pred, tags):
    e = [pred[t] - REAL[t] for t in tags]
    return sum(abs(x) for x in e) / len(e), sum(e) / len(e), spearman([pred[t] for t in tags], [REAL[t] for t in tags])


def analyse():
    res = json.loads(OUT.read_text())
    cur = current()
    tags = list(TEAMS)
    out_tags = [t for t in tags if t not in FIT_TEAMS]
    report = {}
    for pool in ("lab", "pkmn-mc"):
        print(f"\n== {pool} ({'12 x 60' if pool == 'lab' else '180 x 4'}), strong opponents, CRN 1")
        own = {t: rate(res[f"own|{pool}|{t}"]["opp"])[0] for t in tags}
        lab = {t: rate(res[f"lab|{pool}|{t}"]["opp"])[0] for t in tags}
        old = {t: rate(cur[pool][t])[0] for t in tags}
        # members our scorer brings in under 10%, from the own arm's games (all members of the 6 teams listed)
        tf = TeamFile.load("my_teams.txt")
        n_dead = {}
        for t in tags:
            e = res[f"own|{pool}|{t}"]
            members = [to_id(s.species) for s in tf.get(TEAMS[t]).sets]
            n = e["bring_games"]
            rates = {m: e["brought"].get(m, 0) / n for m in members}
            n_dead[t] = [m for m, r in rates.items() if r < 0.10]
        scores = {"current (old code, own bring)": old,
                  "mechanics only (new code, own bring)": own,
                  "PRIMARY blend w=0.5": {t: 0.5 * own[t] + 0.5 * lab[t] for t in tags},
                  f"blend w=0.5 - {PENALTY:g}/dead member": {t: 0.5 * own[t] + 0.5 * lab[t] - PENALTY * len(n_dead[t]) for t in tags},
                  "w=1 (lab-like bring only)": lab}
        print(f"  {'team':10} {'real':>5} " + " ".join(f"{k.split(' (')[0][:14]:>14}" for k in scores) + "  dead members (own arm)")
        for t in tags:
            print(f"  {t:10} {REAL[t]:5.1f} " + " ".join(f"{v[t]:14.1f}" for v in scores.values()) + f"  {', '.join(n_dead[t]) or '-'}")
        report[pool] = {}
        for k, v in scores.items():
            m6 = metrics(v, tags); m4 = metrics(v, out_tags)
            err_better = sum(abs(v[t] - REAL[t]) < abs(old[t] - REAL[t]) for t in tags)
            report[pool][k] = {"mae": m6[0], "bias": m6[1], "spearman": m6[2], "mae_oos4": m4[0], "spearman_oos4": m4[2],
                               "teams_better_than_current": err_better, "values": v}
            print(f"  {k:42} MAE {m6[0]:5.1f}  bias {m6[1]:+5.1f}  spearman {m6[2]:+.2f} | 4 out-of-sample: MAE {m4[0]:5.1f} "
                  f"spearman {m4[2]:+.2f} | |error| below current for {err_better}/6")
        if pool == "lab":     # per matchup
            print("  per-matchup MAE over cells with real values (Dec 11: 5 cells, others 12):")
            for k, v_key in (("current", None), ("mechanics only", "own"), ("PRIMARY blend", "blend"), ("w=1", "lab")):
                errs = []
                for t in tags:
                    for o, real in REAL_CELLS[t].items():
                        if v_key is None:
                            w, n = cur["lab"][t][o]; p = 100 * w / n
                        elif v_key == "blend":
                            a = res[f"own|lab|{t}"]["opp"][o]; b = res[f"lab|lab|{t}"]["opp"][o]
                            p = 50 * a[0] / a[1] + 50 * b[0] / b[1]
                        else:
                            w, n = res[f"{v_key}|lab|{t}"]["opp"][o]; p = 100 * w / n
                        errs.append(abs(p - real))
                print(f"    {k:16} {sum(errs) / len(errs):5.1f} over {len(errs)} cells")
                report[pool][f"cells_{k}"] = sum(errs) / len(errs)
            # mechanics effect per team (own arm new vs old), paired over the 12 opponents
            print("  mechanics effect per team (new - old code, own bring), paired over the 12 lab opponents:")
            for t in tags:
                names = list(cur["lab"][t])
                a = [100 * res[f"own|lab|{t}"]["opp"][o][0] / res[f"own|lab|{t}"]["opp"][o][1] for o in names]
                b = [100 * cur["lab"][t][o][0] / cur["lab"][t][o][1] for o in names]
                m, lo, hi = paired(a, b)
                print(f"    {t:10} {m:+5.1f} [{lo:+.1f}, {hi:+.1f}]")
    # decision rule
    L, P = report["lab"], report["pkmn-mc"]
    c, n = "current (old code, own bring)", "PRIMARY blend w=0.5"
    r1 = L[n]["mae"] <= L[c]["mae"] - 3 and L[n]["teams_better_than_current"] >= 5
    r2 = P[n]["mae"] <= P[c]["mae"]
    r3 = L[n]["mae_oos4"] < L[c]["mae_oos4"]
    print(f"\n== decision rule: (1) lab MAE -3 and 5/6 teams better: {r1}; (2) pkmn MAE no worse: {r2}; "
          f"(3) out-of-sample lab MAE lower: {r3} -> change search defaults: {r1 and r2 and r3}")
    report["decision"] = {"rule1": r1, "rule2": r2, "rule3": r3, "change_defaults": r1 and r2 and r3}
    Path("data/runs/bring_validation_report.json").write_text(json.dumps(report, indent=1))


if __name__ == "__main__":
    {"run": run, "analyse": analyse}[sys.argv[1]]()
