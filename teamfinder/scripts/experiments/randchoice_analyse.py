"""Step 3: regret of the current scorer's pick vs the random-choice dataset, and over/under-rated members and pairs.

Split-half: schedule blocks alternate A/B (each option once per block). The 'best' option is chosen on A and measured on B, as is the
scorer's pick, so the regret is not inflated by taking a maximum of noisy rates. 'naive' = max over all games - pick (upper bound)."""
import itertools, json, math, sys
from collections import defaultdict
from pathlib import Path

D = Path("data/runs/randchoice")
feat = json.load(open(D / "features.json"))
TEAMS = ["Search No Species Prior/Top 1 (g7-17) (91.0%)", "Fixtures/Sand", "Fixtures/Pest Control"]
SHORT = {TEAMS[0]: "no-prior", TEAMS[1]: "Sand", TEAMS[2]: "Pest Control"}


def load(team, opp):
    from teamfinder.regret import slug
    p = D / f"{slug(team)}__{slug(opp)}.jsonl"
    rows = [json.loads(l) for l in p.open()]
    return rows


def score(r):
    return 1.0 if r["winner"] == "a" else (0.5 if r["winner"] is None else 0.0)


def split(rows):
    """block index = order of appearance within the schedule: option o's k-th appearance is block k"""
    seen = defaultdict(int); out = []
    for r in rows:
        k = (tuple(r["lead"]), tuple(r["back"]))
        out.append((seen[k], k, r)); seen[k] += 1
    return out


def cells():
    for key, t in feat.items():
        team, opp = key.split("||")
        yield team, opp, t


def mean_se(x):
    n = len(x); m = sum(x) / n
    v = sum((a - m) ** 2 for a in x) / (n - 1) if n > 1 else 0
    return m, math.sqrt(v / n)


def main(min_games=1800):
    res = []; members = defaultdict(list); leadm = defaultdict(list); pickfreq = defaultdict(lambda: [0, 0, 0])
    for team, opp, t in cells():
        try:
            rows = load(team, opp)
        except FileNotFoundError:
            continue
        if len(rows) < min_games:
            continue
        names = t["names"]; pick = t["pick"]
        pick_bring = frozenset(names[i] for i in pick); pick_lead = frozenset(names[i] for i in pick[:2])
        data = split(rows)
        # bring-level rates per half
        agg = {h: defaultdict(lambda: [0.0, 0]) for h in (0, 1)}
        opt = {h: defaultdict(lambda: [0.0, 0]) for h in (0, 1)}
        for blk, (lead, back), r in data:
            h = blk % 2; b = frozenset(lead) | frozenset(back)
            s = score(r)
            agg[h][b][0] += s; agg[h][b][1] += 1
            opt[h][(frozenset(lead), b)][0] += s; opt[h][(frozenset(lead), b)][1] += 1
        rate = lambda d, k: d[k][0] / d[k][1]
        brings = list(agg[0])
        best = max(brings, key=lambda b: rate(agg[0], b))
        allr = {b: (agg[0][b][0] + agg[1][b][0]) / (agg[0][b][1] + agg[1][b][1]) for b in brings}
        reg_b = rate(agg[1], best) - rate(agg[1], pick_bring)
        se_b = math.sqrt(rate(agg[1], best) * (1 - rate(agg[1], best)) / agg[1][best][1] + rate(agg[1], pick_bring) * (1 - rate(agg[1], pick_bring)) / agg[1][pick_bring][1])
        naive = max(allr.values()) - allr[pick_bring]
        rank = 1 + sum(allr[b] > allr[pick_bring] for b in brings)
        # random-bring null: same procedure with a random bring in place of the pick (mean over the 15)
        null = sum(rate(agg[1], best) - rate(agg[1], b) for b in brings) / len(brings)
        # lead regret inside the picked bring
        leads = [l for l in opt[0] if l[1] == pick_bring]
        lbest = max(leads, key=lambda l: rate(opt[0], l))
        pl = (pick_lead, pick_bring)
        reg_l = rate(opt[1], lbest) - rate(opt[1], pl)
        se_l = math.sqrt(sum(rate(opt[1], x) * (1 - rate(opt[1], x)) / opt[1][x][1] for x in (lbest, pl)))
        overall = sum(score(r) for _, _, r in data) / len(data)
        res.append(dict(team=team, opp=opp, overall=overall, pick_rate_bring=allr[pick_bring], best_rate_bring=max(allr.values()), reg_b=reg_b, se_b=se_b,
                        naive=naive, rank=rank, null=null, reg_l=reg_l, se_l=se_l, pick_bring=sorted(pick_bring), pick_lead=sorted(pick_lead)))
        # member effects at bring level: games with member vs without (per matchup, binomial SE)
        for m in names:
            w = [score(r) for _, (lead, back), r in data if m in lead or m in back]
            wo = [score(r) for _, (lead, back), r in data if not (m in lead or m in back)]
            e = sum(w) / len(w) - sum(wo) / len(wo)
            se = math.sqrt(sum(w) / len(w) * (1 - sum(w) / len(w)) / len(w) + sum(wo) / len(wo) * (1 - sum(wo) / len(wo)) / len(wo))
            members[(team, m)].append((e, se, m in pick_bring, m in pick_lead))
            lw = [score(r) for _, (lead, back), r in data if m in lead]
            bw = [score(r) for _, (lead, back), r in data if m in back]
            if lw and bw:
                e2 = sum(lw) / len(lw) - sum(bw) / len(bw)
                se2 = math.sqrt(sum(lw) / len(lw) * (1 - sum(lw) / len(lw)) / len(lw) + sum(bw) / len(bw) * (1 - sum(bw) / len(bw)) / len(bw))
                leadm[(team, m)].append((e2, se2, m in pick_lead))
    print(f"{len(res)} matchups complete")
    for team in TEAMS + ["ALL"]:
        rs = [r for r in res if team == "ALL" or r["team"] == team]
        if not rs:
            continue
        f = lambda k: sum(r[k] for r in rs) / len(rs)
        se = lambda k: math.sqrt(sum(r[k] ** 2 for r in rs)) / len(rs)
        print(f"\n{SHORT.get(team, team)} ({len(rs)} matchups): mean win rate over random options {100 * f('overall'):.1f}; scorer's bring {100 * f('pick_rate_bring'):.1f}; best bring (all games) {100 * f('best_rate_bring'):.1f}")
        print(f"  bring regret (split-half): {100 * f('reg_b'):+.1f} +- {196 * se('se_b'):.1f}   naive {100 * f('naive'):+.1f}   random-bring null {100 * f('null'):+.1f}   mean rank of pick {f('rank'):.1f}/15")
        print(f"  lead regret within the picked bring (split-half): {100 * f('reg_l'):+.1f} +- {196 * se('se_l'):.1f}")
    print("\nper matchup (team, opponent): scorer-bring WR / best-bring WR / rank / split-half regret")
    for r in res:
        print(f"  {SHORT[r['team']]:12} {r['opp']:22} {100 * r['pick_rate_bring']:5.1f} {100 * r['best_rate_bring']:5.1f}  #{r['rank']:2}  {100 * r['reg_b']:+5.1f} +- {196 * r['se_b']:.1f}   random pick avg {100 * r['overall']:.1f}")
    print("\nmember effect = WR(brought) - WR(not brought), points, mean over matchups with 95% CI; 'scorer' = matchups where the scorer brings / leads it")
    for (team, m), v in sorted(members.items()):
        es = [x[0] for x in v]; mu = sum(es) / len(es); se = math.sqrt(sum(x[1] ** 2 for x in v)) / len(v)
        lv = leadm.get((team, m), [])
        le = (sum(x[0] for x in lv) / len(lv), 1.96 * math.sqrt(sum(x[1] ** 2 for x in lv)) / len(lv)) if lv else (float("nan"), 0)
        print(f"  {SHORT[team]:12} {m:16} bring effect {100 * mu:+5.1f} +- {196 * se:4.1f}  scorer brings {sum(x[2] for x in v)}/{len(v)}   lead-vs-back effect {100 * le[0]:+5.1f} +- {100 * le[1]:4.1f}  scorer leads {sum(x[3] for x in v)}/{len(v)}")
    Path(D / "analysis.json").write_text(json.dumps(res))


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 1800)
