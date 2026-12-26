import json, math
from pathlib import Path

OUT = Path("C:/Users/elias/PycharmProjects/PokeCarlo/teamfinder/data/runs/lead-power")
A, B = "search-d1-mt", "search-d1-mtbw"
N = 400


def se(p, n):
    return math.sqrt(max(p * (1 - p), 1e-9) / n)


rows = []
res = {}
for slug, name in (("Top-7-Glimmora", "Top 7 Glimmora"), ("Anti25-Top-2-fixed", "Anti25 Top 2 fixed")):
    picks = json.loads((OUT / f"{slug}-picks.json").read_text())
    best = json.loads((OUT / f"{slug}-best.json").read_text())
    cells = {}
    for l in (OUT / f"{slug}-cells.jsonl").read_text().splitlines():
        r = json.loads(l)
        cells[(r["opt"], r["opp"])] = (r["w"] + 0.5 * r["t"]) / N
    reg_a, reg_b, diff, same = [], [], [], 0
    for o in range(12):
        pa, pb, bs = picks[A][str(o)], picks[B][str(o)], best[str(o)]
        ra, rb, rbest = cells[(pa, o)], cells[(pb, o)], cells[(bs, o)]
        # the "best" is re-measured on the fresh games, and may itself be below a pick: regret is floored at the larger of the three
        top = max(ra, rb, rbest)
        reg_a.append(top - ra); reg_b.append(top - rb)
        diff.append(ra - rb)          # positive: A (current default) picks better
        same += pa == pb
        res.setdefault(name, []).append((o, pa == pb, round(100 * ra, 1), round(100 * rb, 1), round(100 * rbest, 1)))
    n = len(diff)
    # independent games per cell: se of a pick rate is sqrt(p(1-p)/400); a cell difference has se ~ sqrt(2)*that (identical picks give 0)
    var = sum(0 if r[1] else (se(r[2] / 100, N) ** 2 + se(r[3] / 100, N) ** 2) for r in res[name])
    hw = 1.96 * math.sqrt(var) / n
    rows.append((name, 100 * sum(reg_a) / n, 100 * sum(reg_b) / n, 100 * sum(diff) / n, 100 * hw, same, n))
print("team | regret A (mt) | regret B (mt+fit weights) | A - B pick rate | 95% half-width | identical picks")
for r in rows:
    print(f"{r[0]:20} {r[1]:5.1f} {r[2]:5.1f} {r[3]:+5.1f} +-{r[4]:.1f}  {r[5]}/{r[6]}")
tot = sum(r[3] for r in rows) / len(rows)
print(f"pooled A-B: {tot:+.1f}")
json.dump({k: v for k, v in res.items()}, open(OUT / "analysis.json", "w"), indent=1)
