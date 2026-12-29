"""Overnight rich run: every check, 3-check averages, and whether it was still improving at the end (repo root; python with numpy).

Metrics per check: unseen pairs vs simple_heuristics (100 pairs, 40 games/pair), train pairs vs heuristics, and vs our bot (100 pairs, 4 games/pair at checks).
Noise: all CIs resample the 100 pairs (paired across checks). Trend = least-squares slope per check over the last n checks, and last-3 mean minus previous-3 mean."""
import json
from pathlib import Path
import numpy as np

REPO = Path(__file__).resolve().parents[3]
D = REPO / "vendor/pikapro/work/rich_overnight/evals"
rng = np.random.default_rng(9001); BS = rng.integers(0, 100, (10000, 100))
ci = lambda x: (100 * float(x.mean()), 100 * float(np.percentile(x[BS].mean(1), 2.5)), 100 * float(np.percentile(x[BS].mean(1), 97.5)))

ev = [json.loads(f.read_text()) for f in sorted(D.glob("eval_??.json"))]
n = len(ev)
unseen = np.array([e["vs_heuristics_hourly"]["pair_rates"] for e in ev]); train = np.array([e["vs_heuristics_train_pairs"]["pair_rates"] for e in ev])
bot = np.zeros((n, 100))
for i in range(n):
    jobs = json.loads((D / f"bot_{i + 1:02d}.json").read_text()); w = np.zeros(100); g = np.zeros(100)
    for j in jobs:
        w[j["pair"]] += j["wins"]; g[j["pair"]] += j["games"]   # wins are the NET's wins in every job, whoever challenged
    bot[i] = w / np.maximum(g, 1)
print(f"{'chk':>3} {'min':>4} {'unseen heur':>12} {'3-chk':>6} {'train heur':>10} {'3-chk':>6} {'vs bot (400g)':>14} {'3-chk':>6}")
roll = lambda a, i: 100 * a[max(0, i - 2):i + 1].mean() if i >= 2 else float("nan")
for i in range(n):
    print(f"{i + 1:>3} {30 * (i + 1):>4} {100 * unseen[i].mean():>12.1f} {roll(unseen, i):>6.1f} {100 * train[i].mean():>10.1f} {roll(train, i):>6.1f} {100 * bot[i].mean():>14.1f} {roll(bot, i):>6.1f}")
for name, a in (("unseen heuristics", unseen), ("train heuristics", train), ("vs our bot", bot)):
    print(f"\n{name}:")
    for k in (4, 6, 8):
        t = np.arange(k) - (k - 1) / 2; s = (t[:, None] * a[-k:]).sum(0) / (t ** 2).sum(); m, lo, hi = ci(s)
        print(f"  slope over last {k} checks: {m:+.2f} points/check [{lo:+.2f}, {hi:+.2f}]")
    m, lo, hi = ci(a[-3:].mean(0) - a[-6:-3].mean(0)); print(f"  last 3 checks minus previous 3: {m:+.2f} [{lo:+.2f}, {hi:+.2f}]")
    m, lo, hi = ci(a[-3:].mean(0) - a[-9:-6].mean(0)); print(f"  last 3 checks minus checks 8-10: {m:+.2f} [{lo:+.2f}, {hi:+.2f}]")
    m, lo, hi = ci(a[-3:].mean(0)); print(f"  last 3 checks mean: {m:.1f} [{lo:.1f}, {hi:.1f}]")
