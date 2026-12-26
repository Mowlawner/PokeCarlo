"""Takeout pilot statistics (teamfinder venv). Per opponent team: win rate = wins / games over both directions. Group statistic = mean of team rates;
95% CI = percentiles of 10,000 bootstrap resamples of the TEAMS (seed 9001).
  pilot_stats.py rate  A.json [B.json ...]            one line per file: mean of teams, CI, games, problems
  pilot_stats.py paired NET.json BOT.json            net minus bot paired by opponent team: all / generated (HOLD) / real (REAL) / hourly-check (HC)"""
import json, sys
import numpy as np

def per_team(path):
    rows = json.load(open(path, encoding="utf-8")); t = {}
    for r in rows:
        a = t.setdefault(r["opp"], [0, 0]); a[0] += r["wins"]; a[1] += r["games"]
    return t, rows

def ci(x, seed=9001, n=10000):
    x = np.asarray(x, float); rng = np.random.default_rng(seed)
    m = x[rng.integers(0, len(x), (n, len(x)))].mean(1)
    return x.mean(), np.percentile(m, 2.5), np.percentile(m, 97.5)

def problems(rows):
    return {k: sum(r.get(k, 0) for r in rows) for k in ("invalid", "unavailable", "fallbacks", "unfinished", "errors", "bot_errors")} | {"failed_jobs": sum("error" in r for r in rows)}

if sys.argv[1] == "rate":
    for p in sys.argv[2:]:
        t, rows = per_team(p); rates = [w / g for w, g in t.values() if g]
        m, lo, hi = ci(rates)
        print(f"{p}: mean of {len(rates)} teams {100*m:.1f}% [{100*lo:.1f}, {100*hi:.1f}] | {sum(g for _, g in t.values())} games (asked {sum(r['asked'] for r in rows)}) | {problems(rows)}")
elif sys.argv[1] == "paired":
    tn, rn = per_team(sys.argv[2]); tb, rb = per_team(sys.argv[3])
    common = sorted(set(tn) & set(tb)); print(f"opponent teams: net {len(tn)}, bot {len(tb)}, paired {len(common)}")
    print("net problems:", problems(rn)); print("bot problems:", problems(rb))
    groups = {"ALL": lambda k: True, "generated (HOLD)": lambda k: k.startswith("HOLD"), "real (REAL)": lambda k: k.startswith("REAL"), "hourly-check (HC)": lambda k: k.startswith("HC")}
    for name, f in groups.items():
        ks = [k for k in common if f(k)]
        if not ks: continue
        rn_ = np.array([tn[k][0] / tn[k][1] for k in ks]); rb_ = np.array([tb[k][0] / tb[k][1] for k in ks])
        d = rn_ - rb_; m, lo, hi = ci(d); mn, nl, nh = ci(rn_); mb, bl, bh = ci(rb_, seed=9002)
        print(f"{name:20} teams {len(ks):3}: net {100*mn:5.1f}% [{100*nl:.1f}, {100*nh:.1f}] | bot {100*mb:5.1f}% [{100*bl:.1f}, {100*bh:.1f}] | net - bot {100*m:+.1f} [{100*lo:+.1f}, {100*hi:+.1f}] points "
              f"| games net {sum(tn[k][1] for k in ks)}, bot {sum(tb[k][1] for k in ks)}")
