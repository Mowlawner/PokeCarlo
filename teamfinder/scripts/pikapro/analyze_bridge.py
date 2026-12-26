"""Summarize a bridge_run.py output: per-team net win rate (Wilson 95%), training vs unseen, Trick/Shed Tail use and failure, invalid/fallback/forfeit counts.
python analyze_bridge.py baseline.json [train_teams_csv]   (teamfinder venv or any python)"""
import json, math, sys
from collections import defaultdict

def wilson(w, n, z=1.96):
    if n == 0: return (0.0, 0.0)
    p = w / n; d = 1 + z * z / n; c = p + z * z / (2 * n); h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return ((c - h) / d, (c + h) / d)

rows = json.load(open(sys.argv[1]))
train = set((sys.argv[2] if len(sys.argv) > 2 else "Takeout,I1T5,I2T3,I1T1").split(","))
per = defaultdict(lambda: dict(w=0, n=0, t=0, inv=0, una=0, fb=0, unf=0, err=0, bw=0, bn=0, mv=defaultdict(lambda: [0, 0])))
for r in rows:
    a = per[r["team"]]
    for g in r["net"]["games"]:
        a["n"] += 1; a["w"] += bool(g["won"]); a["t"] += bool(g.get("tie")); a["inv"] += g["invalid"]; a["una"] += g["unavailable"]; a["fb"] += g["fallbacks"]; a["unf"] += (not g["finished"])
    for g in r["bot_games"]:
        a["bn"] += 1; a["bw"] += bool(g["bot_won"]); a["err"] += len(g["errors"])
        for who, key in (("ours", "bot"), ("theirs", "net")):
            for mv, (uses, fails) in g["moves"][who].items():
                a["mv"][(key, mv)][0] += uses; a["mv"][(key, mv)][1] += fails
def line(name, a):
    lo, hi = wilson(a["w"], a["n"])
    return f"| {name} | {a['n']} | {a['w']} | {100*a['w']/a['n']:.1f}% [{100*lo:.1f}, {100*hi:.1f}] | {a['inv']}/{a['una']}/{a['fb']}/{a['unf']} | {a['err']} |"
print("| team | games | net wins | net win rate [95% Wilson] | invalid/unavail/fallback/unfinished | bot errors |\n|---|---|---|---|---|---|")
for t, a in per.items(): print(line(t + (" (train)" if t in train else " (unseen)"), a))
for label, sel in (("training pooled", lambda t: t in train), ("unseen pooled", lambda t: t not in train), ("all pooled", lambda t: True)):
    agg = dict(w=0, n=0, inv=0, una=0, fb=0, unf=0, err=0)
    for t, a in per.items():
        if sel(t):
            for k in agg: agg[k] += a[k]
    print(line(label, agg))
print("\nMove stats (uses, fails) summed over teams; fail = the move's next event was -fail/-notarget")
tot = defaultdict(lambda: [0, 0])
for a in per.values():
    for k, (u, f) in a["mv"].items(): tot[k][0] += u; tot[k][1] += f
for k in sorted(tot): print(k, tot[k])
for t, a in per.items():
    print(t, {f"{k[0]}:{k[1]}": v for k, v in a["mv"].items() if v[0]})
