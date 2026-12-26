"""Team-resampled CIs for the final test. python final_stats.py <label=path.json> ...  (any python; bridge_run.py outputs)
Per team: net win rate over its games (both directions). Group statistic: mean of the team rates; 95% CI: percentile interval of 10,000 bootstrap
resamples of the teams (seed 9001). Groups: TRAINED (our five), UNSEEN = HO + REAL + I1T2, and HO, REAL, I1T2, POOL separately; POOL-HO difference
by independent resampling of both groups. A one-team group (I1T2) has no team resampling: Wilson over its games instead."""
import json, math, sys
import numpy as np
TRAINED = {"Takeout", "I1T5", "I2T3", "I1T1", "TheLastInLine"}
rng = np.random.default_rng(9001)
per = {}                                           # team -> [wins, games]
moves = {}
for arg in sys.argv[1:]:
    for row in json.loads(open(arg.split("=", 1)[-1]).read()):
        a = per.setdefault(row["team"], [0, 0])
        for g in row["net"]["games"]: a[0] += bool(g["won"]); a[1] += 1
def grp(t): return "TRAINED" if t in TRAINED else "I1T2" if t == "I1T2" else t.split("_")[0]
def rates(pred): return np.array([w / n for t, (w, n) in sorted(per.items()) if pred(t) and n])
def boot(x, B=10000): return np.array([x[rng.integers(0, len(x), len(x))].mean() for _ in range(B)])
def wilson(w, n, z=1.96):
    p = w / n; q = 1 + z * z / n; c = p + z * z / (2 * n); h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)); return (c - h) / q, (c + h) / q
def show(name, x):
    b = boot(x); lo, hi = np.percentile(b, [2.5, 97.5])
    print(f"{name:<28} teams {len(x):4d}  mean team win rate {100*x.mean():5.1f}%  95% CI (teams resampled) [{100*lo:.1f}, {100*hi:.1f}]  {'ABOVE 50' if lo > .5 else 'not above 50'}")
    return b
tot = {g: [sum(v[0] for t, v in per.items() if grp(t) == g), sum(v[1] for t, v in per.items() if grp(t) == g)] for g in {grp(t) for t in per}}
print("games per group:", {g: v[1] for g, v in tot.items()})
show("TRAINED (our five)", rates(lambda t: grp(t) == "TRAINED"))
show("UNSEEN (HO+REAL+I1T2)", rates(lambda t: grp(t) in ("HO", "REAL", "I1T2")))
bh = show("  generated held-out (HO)", rates(lambda t: grp(t) == "HO"))
show("  real pkmn (REAL)", rates(lambda t: grp(t) == "REAL"))
if "I1T2" in per: w, n = per["I1T2"]; lo, hi = wilson(w, n); print(f"  I1T2 (1 team)               games {n}  {100*w/n:.1f}% Wilson [{100*lo:.1f}, {100*hi:.1f}] (games, not teams)")
if any(grp(t) == "POOL" for t in per):
    bp = show("DIAGNOSTIC pool teams (POOL)", rates(lambda t: grp(t) == "POOL"))
    d = bp - bh; lo, hi = np.percentile(d, [2.5, 97.5]); print(f"POOL - HO difference: {100*(rates(lambda t: grp(t)=='POOL').mean()-rates(lambda t: grp(t)=='HO').mean()):+.1f} points, 95% CI [{100*lo:+.1f}, {100*hi:+.1f}]")
print("per team (trained / I1T2):", {t: f"{v[0]}/{v[1]}" for t, v in sorted(per.items()) if grp(t) in ("TRAINED", "I1T2")})
