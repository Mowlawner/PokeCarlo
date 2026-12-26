"""Lead-pair effects from the random-choice data: for each pair, the win rate of leading it minus the same brought four's mean over its six lead pairs
(so bring quality cancels), averaged over the brings containing the pair and over the 12 matchups of a team; vs how often the scorer leads it."""
import json, math, sys
from collections import defaultdict
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from teamfinder.regret import slug
D = Path("data/runs/randchoice"); feat = json.load(open(D / "features.json"))
SH = {"Search No Species Prior/Top 1 (g7-17) (91.0%)": "no-prior", "Fixtures/Sand": "Sand", "Fixtures/Pest Control": "Pest Control"}
eff = defaultdict(list); picks = defaultdict(int)
for key, t in feat.items():
    team, opp = key.split("||")
    rows = [json.loads(l) for l in (D / f"{slug(team)}__{slug(opp)}.jsonl").open()]
    names = t["names"]; opt = defaultdict(lambda: [0.0, 0])
    for r in rows:
        k = (frozenset(r["lead"]), frozenset(r["lead"]) | frozenset(r["back"]))
        opt[k][0] += 1.0 if r["winner"] == "a" else 0.0; opt[k][1] += 1
    bybring = defaultdict(list)
    for (l, b), (w, n) in opt.items():
        bybring[b].append((l, w / n, n))
    dev = defaultdict(list)
    for b, ls in bybring.items():
        mean = sum(x[1] for x in ls) / len(ls)
        for l, p, n in ls:
            dev[l].append((p - mean, p * (1 - p) / n))
    pick_lead = frozenset(names[i] for i in t["pick"][:2]); picks[(team, pick_lead)] += 1
    for l, v in dev.items():
        eff[(team, l)].append((sum(d for d, _ in v) / len(v), math.sqrt(sum(s for _, s in v)) / len(v)))
rows = []
for (team, l), v in eff.items():
    m = sum(x[0] for x in v) / len(v); se = math.sqrt(sum(x[1] ** 2 for x in v)) / len(v)
    rows.append((team, sorted(l), 100 * m, 196 * se, picks.get((team, l), 0), len(v)))
for team in SH:
    rs = [r for r in rows if r[0] == team]
    print(f"\n{SH[team]}: lead pairs the scorer uses, and the best/worst unused (effect vs the same four's other leads, points, 95% CI)")
    used = sorted([r for r in rs if r[4]], key=lambda r: -r[4])
    for r in used:
        print(f"  used x{r[4]:2}  {'+'.join(r[1]):28} {r[2]:+5.1f} +- {r[3]:.1f}")
    unused = sorted([r for r in rs if not r[4]], key=lambda r: -r[2])
    print("  best unused:", "; ".join(f"{'+'.join(r[1])} {r[2]:+.1f}+-{r[3]:.1f}" for r in unused[:3]))
    print("  worst unused:", "; ".join(f"{'+'.join(r[1])} {r[2]:+.1f}+-{r[3]:.1f}" for r in unused[-2:]))
