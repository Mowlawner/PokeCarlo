"""Steps 1-2: cost/accuracy of the sim preview against the random-choice dataset, and its regret vs the current scorer.

For every matchup: the candidates (top 5 brings x top 3 leads) with their sim values (first n of the 16 shared draws); the dataset gives each option's win
rate over its 20 random-choice games. Reported per sims n and depth: mean dataset rate of the sim's pick, of the scorer's pick (same option level), of the
mean candidate and of the best candidate (oracle inside the candidate set), the within-matchup Spearman rho between sim value and dataset rate, and
seconds per preview (16 sims measured; scales ~linearly). Regret = best option's rate measured on half B (chosen on half A) - rate of the pick (all games).
`--half even|odd|all` restricts to lab opponents with that index parity (the sim count is chosen on the even half and reported on the odd half)."""
import json, math, sys
from collections import defaultdict
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[2])); sys.path.insert(0, str(Path(__file__).resolve().parent))
from randchoice_analyse import split, score, feat                                # noqa: E402
from teamfinder.regret import slug                                              # noqa: E402

D = Path("data/runs/randchoice")


def spearman(a, b):
    ra, rb = np.argsort(np.argsort(a)), np.argsort(np.argsort(b))
    return float(np.corrcoef(ra, rb)[0, 1]) if np.std(ra) and np.std(rb) else float("nan")


def load_cells():
    cells = {}
    for k, (key, t) in enumerate(feat.items()):
        team, opp = key.split("||")
        rows = [json.loads(l) for l in (D / f"{slug(team)}__{slug(opp)}.jsonl").open()]
        names = t["names"]; idx = {n: i for i, n in enumerate(names)}
        allr = defaultdict(lambda: [0.0, 0]); half = {0: defaultdict(lambda: [0.0, 0]), 1: defaultdict(lambda: [0.0, 0])}
        for blk, (lead, back), r in split(rows):
            o = (tuple(sorted(idx[x] for x in lead)), tuple(sorted(idx[x] for x in back)))
            s = score(r)
            allr[o][0] += s; allr[o][1] += 1; half[blk % 2][o][0] += s; half[blk % 2][o][1] += 1
        cells[key] = dict(opp_idx=k % 12, t=t, all=allr, half=half)
    return cells


def option_of(order_or_cand, pick=None):
    return None


def evaluate(depth, half_sel="all", cells=None):
    chk = json.load(open(f"data/runs/simprev/check_full{depth}.json"))
    out = {}
    for n in (1, 2, 4, 8) if str(depth).endswith('odd') else (1, 2, 4, 8, 16):
        rows = []
        for key, c in chk.items():
            cell = cells[key]
            if half_sel == "even" and cell["opp_idx"] % 2: continue
            if half_sel == "odd" and cell["opp_idx"] % 2 == 0: continue
            rate = lambda o: cell["all"][o][0] / cell["all"][o][1]
            opts = [(tuple(sorted(pr)), tuple(sorted(i for i in S if i not in pr))) for S, pr in c["cands"]]
            vals = [float(np.mean(v[:n])) for v in c["per_sim"]]
            cr = [rate(o) for o in opts]
            pick = cell["t"]["pick"]; po = (tuple(sorted(pick[:2])), tuple(sorted(pick[2:])))
            best_half = max(cell["half"][0], key=lambda o: cell["half"][0][o][0] / cell["half"][0][o][1])
            # sim pick: highest value, ties -> scorer order (first)
            j = max(range(len(vals)), key=lambda i: (round(vals[i], 6), -i))
            bestB = max(cell["half"][1], key=lambda o: cell["half"][1][o][0] / cell["half"][1][o][1]) if False else best_half
            rows.append(dict(sim=cr[j], scorer=rate(po), mean=float(np.mean(cr)), best_cand=max(cr), rho=spearman(vals, cr), sec=c["seconds"],
                             bestB=cell["half"][1][best_half][0] / cell["half"][1][best_half][1]))
        out[n] = {k: float(np.mean([r[k] for r in rows])) for k in rows[0]} | {"n": len(rows),
                  "sim_se": float(np.std([r["sim"] for r in rows], ddof=1) / len(rows) ** .5)}
        out[n]["diff_vs_scorer"] = float(np.mean([r["sim"] - r["scorer"] for r in rows]))
        out[n]["diff_se"] = float(np.std([r["sim"] - r["scorer"] for r in rows], ddof=1) / len(rows) ** .5)
        out[n]["regret_sim"] = out[n]["bestB"] - out[n]["sim"]; out[n]["regret_scorer"] = out[n]["bestB"] - out[n]["scorer"]
    return out


if __name__ == "__main__":
    cells = load_cells()
    for half_sel in sys.argv[1:] or ["even"]:
        for depth in ("40_odd" if half_sel == "odd" else 40,):
            if not Path(f"data/runs/simprev/check_full{depth}.json").exists(): continue
            r = evaluate(depth, half_sel, cells)
            print(f"\n== depth {depth}, matchups: {half_sel} ({r[1]['n']}), seconds per preview at max sims {r[max(r)]['sec']:.1f}")
            print("sims  sim_pick  scorer  mean_cand  best_cand  rho   sim-scorer (se)    regret sim / scorer  sec(est)")
            for n, v in r.items():
                print(f"{n:4} {100 * v['sim']:8.1f} {100 * v['scorer']:7.1f} {100 * v['mean']:9.1f} {100 * v['best_cand']:10.1f} {v['rho']:5.2f}  {100 * v['diff_vs_scorer']:+6.1f} ({100 * v['diff_se']:.1f})   {100 * v['regret_sim']:+6.1f} / {100 * v['regret_scorer']:+6.1f}   {v['sec'] * n / 16:5.1f}")
