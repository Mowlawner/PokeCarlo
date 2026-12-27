"""Diagnosis 2026-12-27 (any python with numpy; run from the repo root): the 10 hourly checks, 3-check averages, and whether any change exceeds the noise.

  dbl_diag_curve.py RECHECK_DIR OUT.json

vs our bot: pair rates per check from vendor/pikapro/work/doubles/evals/bot_NN.json (100 unseen pairs, 4 games each).
vs simple_heuristics (unseen and train pairs): pair rates from RECHECK_DIR/recheck_NN.npz (the checks re-run from their saved weights; they match the logged means).
Every interval resamples the 100 PAIRS (the same pairs in every check, so differences between checks are paired)."""
import json, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent))
import dbl_pairs as P

REPO = Path(__file__).resolve().parents[3]; EV = REPO / "vendor/pikapro/work/doubles/evals"; RD = Path(sys.argv[1])
bot = np.zeros((10, 100))
for k in range(1, 11):
    w = np.zeros(100); g = np.zeros(100)
    for r in json.loads((EV / f"bot_{k:02d}.json").read_text()): w[r["pair"]] += r["wins"]; g[r["pair"]] += r["games"]
    bot[k - 1] = w / np.maximum(g, 1)
heur = np.stack([np.load(RD / f"recheck_{k:02d}.npz")["hourly"].mean(1) for k in range(1, 11)])
trn = np.stack([np.load(RD / f"recheck_{k:02d}.npz")["train"].mean(1) for k in range(1, 11)])
rng = np.random.default_rng(9001); B = rng.integers(0, 100, (10000, 100))


def ci(per_pair_stat):                      # per_pair_stat: (100,) -> mean and CI by resampling pairs
    m = per_pair_stat[B].mean(1); return float(per_pair_stat.mean()), float(np.percentile(m, 2.5)), float(np.percentile(m, 97.5))


def slope(x):                               # OLS slope per check, per pair -> resample
    t = np.arange(x.shape[0]) - (x.shape[0] - 1) / 2; return (t[:, None] * x).sum(0) / (t ** 2).sum()


res = {}
for name, M in (("vs_bot_unseen", bot), ("vs_heuristics_unseen", heur), ("vs_heuristics_train", trn)):
    r = {"per_check": [dict(zip(("mean", "lo", "hi"), ci(M[k]))) for k in range(10)]}
    r["avg3_sliding"] = [dict(checks=f"{k + 1}-{k + 3}", **dict(zip(("mean", "lo", "hi"), ci(M[k:k + 3].mean(0))))) for k in range(8)]
    for a, b in (((0, 3), (7, 10)), ((4, 7), (7, 10)), ((0, 3), (4, 7)), ((1, 4), (7, 10))):
        d = M[b[0]:b[1]].mean(0) - M[a[0]:a[1]].mean(0); r[f"avg{a[0] + 1}-{a[1]}_to_avg{b[0] + 1}-{b[1]}"] = dict(zip(("diff", "lo", "hi"), ci(d)))
    s = slope(M[1:]); r["slope_per_check_from_check2"] = dict(zip(("slope", "lo", "hi"), ci(s)))
    # single-check noise: spread of per-check means around their own 3-check average (descriptive)
    r["sd_of_check_means_checks_2_10"] = float(M[1:].mean(1).std(ddof=1))
    res[name] = r
Path(sys.argv[2]).write_text(json.dumps(res, indent=1))
pc = lambda x: f"{100 * x:5.1f}"
print("check |  vs bot (unseen)      |  vs heuristics unseen |  vs heuristics train")
for k in range(10):
    print(f"{k + 1:5} | " + " | ".join(f"{pc(res[n]['per_check'][k]['mean'])} [{pc(res[n]['per_check'][k]['lo'])},{pc(res[n]['per_check'][k]['hi'])}]" for n in res))
print("\n3-check sliding averages")
for k in range(8):
    print(f"{k + 1}-{k + 3:<3}| " + " | ".join(f"{pc(res[n]['avg3_sliding'][k]['mean'])} [{pc(res[n]['avg3_sliding'][k]['lo'])},{pc(res[n]['avg3_sliding'][k]['hi'])}]" for n in res))
print("\nchanges between 3-check averages (points, paired by pair) and the slope from check 2 to 10 (points per check)")
for n in res:
    for key, v in res[n].items():
        if key.startswith("avg") and "_to_" in key: print(f"{n:22} {key:22} {100 * v['diff']:+5.1f} [{100 * v['lo']:+.1f},{100 * v['hi']:+.1f}]")
    v = res[n]["slope_per_check_from_check2"]; print(f"{n:22} slope/check 2..10       {100 * v['slope']:+5.2f} [{100 * v['lo']:+.2f},{100 * v['hi']:+.2f}]   sd of check means {100 * res[n]['sd_of_check_means_checks_2_10']:.1f}")
