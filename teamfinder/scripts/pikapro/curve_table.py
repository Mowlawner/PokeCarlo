"""Hourly-curve markdown table from <run>/evals/eval_NN.json and bot_NN.json. python curve_table.py <run dir>"""
import json, sys, math
from pathlib import Path
d = Path(sys.argv[1]) / "evals"
def wil(w, n, z=1.96):
    p = w / n; q = 1 + z*z/n; c = p + z*z/(2*n); h = z*math.sqrt(p*(1-p)/n + z*z/(4*n*n)); return (c-h)/q, (c+h)/q
f = lambda r: f"{100*r['win_rate']:.1f} [{100*r['wilson'][0]:.0f},{100*r['wilson'][1]:.0f}]"
teams = ["Takeout", "I1T5", "I2T3", "I1T1", "TheLastInLine", "I1T2"]
print("| eval | update | vs bot pooled (n) | " + " | ".join(teams) + " | vs heuristics | vs anchor | vs prev | vs 3 back |\n|" + "---|" * (len(teams) + 7))
for p in sorted(d.glob("eval_??.json")):
    r = json.loads(p.read_text()); b = r["vs_bot"]; vp = r["vs_past"]
    per = {}
    if "error" not in b:
        bj = json.loads((d / f"bot_{r['eval']:02d}.json").read_text())
        for row in bj:
            per.setdefault(row["team"], [0, 0])
            for g in row["net"]["games"]: per[row["team"]][0] += bool(g["won"]); per[row["team"]][1] += 1
    i = r["eval"]; get = lambda k: f(vp[k]) if k in vp else "-"
    cells = " | ".join(f"{100*per[t][0]/per[t][1]:.0f}" if t in per else "-" for t in teams)
    print(f"| {i} | {r['update']} | {f(b) if 'win_rate' in b else b} (n={b.get('games')}) | {cells} | {f(r['vs_simple_heuristics'])} | {get('anchor')} | {get(f'eval_{i-1:02d}')} | {get(f'eval_{i-3:02d}')} |")
