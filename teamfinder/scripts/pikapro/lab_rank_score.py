"""Scores the lab-ranking check (rule: results/2027-01-01-pikapro-lab-ranking-prereg.md, amendment 2027-01-02: all 120 lab cells).

    lab_rank_score.py DIR [--quick]   (reads DIR/rank_ots.jsonl, rank_plain.jsonl, rank_bot.jsonl; prints the report, writes DIR/rank_report.json)

Team score = mean over the 12 opponents of the cell win rate (draws 0.5). A = Spearman between a pilot's team scores and the lab team rates (judged with >= 8 teams).
B = Pearson over the cells with a lab record: amended = all 120 cells; original = the 3 teams that had records before the amendment (36 cells). Also B over the 6
opponents with guessed sets and the 6 with same-roster sets. PASS for the lookahead: A >= 0.6 AND B(lookahead) > B(our bot) (point estimates).
CIs: "games" = games resampled within cells; "cluster" = games within cells AND teams AND opponents resampled with replacement (10 teams, 12 opponents),
the one to trust. The lab's own cell counts (100 games) are treated as fixed.
"""
import json, sys
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
BEN = ROOT / "benchmarks" / "lab_md"
PILOTS = [("ots", "lookahead (both sides)"), ("plain", "plain net (both sides)"), ("bot", "our bot (both sides)")]
NB = 2000 if "--quick" in sys.argv else 10000


def ranks(x):
    x = np.asarray(x, float); o = np.argsort(x, kind="stable"); r = np.empty(len(x)); r[o] = np.arange(len(x))
    for v in np.unique(x): m = x == v; r[m] = r[m].mean()
    return r


def corr(x, y):
    x = np.asarray(x, float); y = np.asarray(y, float)
    if len(x) < 3 or x.std() == 0 or y.std() == 0: return float("nan")
    return float(np.corrcoef(x, y)[0, 1])


def load_cells(path):
    cells = {}
    if not path.exists(): return cells
    for l in path.read_text().splitlines():
        if not l.strip(): continue
        r = json.loads(l)
        if "error" in r: continue
        k = (r["team"], r["opp"])
        if "win" in r: cells.setdefault(k, []).append(r["win"])
        else: cells.setdefault(k, []).extend([1.0] * r["wins"] + [0.5] * r["ties"] + [0.0] * (r["games"] - r["wins"] - r["ties"]))
    return {k: np.array(v) for k, v in cells.items()}


def ci(xs):
    xs = np.asarray(xs, float)
    return [float(np.nanpercentile(xs, 2.5)), float(np.nanpercentile(xs, 97.5))] if len(xs) and not np.all(np.isnan(xs)) else None


def main(d):
    d = Path(d); meta = json.loads((BEN / "lab_ranking_teams.json").read_text(encoding="utf8"))["teams"]; lab = json.loads((BEN / "battle_lab_md.json").read_text(encoding="utf8"))["teams"]
    lc = json.loads((BEN / "lab_cells.json").read_text(encoding="utf8")); nt, no = len(meta), len(lab)
    L = np.full((nt, no), np.nan)
    for ti, m in enumerate(meta):
        if m.get("cells"):
            for oi, o in enumerate(lab): c = lc[m["cells"]][str(o["number"])]; L[ti, oi] = c["wins"] / c["games"]     # draws count as non-wins, as in the lab's rates
    orig3 = np.array([bool(m.get("cells_original3")) for m in meta]); guessed = np.array([not o["how"].startswith("same-roster") for o in lab]); labrate = np.array([m["lab"] for m in meta])
    rng = np.random.default_rng(7); data = {p: load_cells(d / f"rank_{p}.jsonl") for p, _ in PILOTS}; rep = dict(pilots={}, lab_order=[meta[i]["label"] for i in np.argsort(-labrate)])

    def grid(cells, boot):
        V = np.full((nt, no), np.nan)
        for (t, o), v in cells.items(): V[t, o] = v[rng.integers(len(v), size=len(v))].mean() if boot else v.mean()
        return V

    def stats(V, ts, os_):
        """all statistics from the grid V over team slots ts and opponent slots os_ (with repeats when resampled)"""
        sub = V[np.ix_(ts, os_)]; lsub = L[np.ix_(ts, os_)]; score = sub.mean(1); labs = lsub.mean(1) if not np.isnan(lsub).any() else labrate[ts] / 100
        A = corr(ranks(score), ranks(labs)) if len(set(ts)) >= 8 else float("nan")
        m = ~np.isnan(lsub) & ~np.isnan(sub); g = guessed[os_][None, :] & m; r = ~guessed[os_][None, :] & m; o3 = orig3[ts][:, None] & m
        return dict(A=A, B=corr(sub[m], lsub[m]), B3=corr(sub[o3], lsub[o3]), Bg=corr(sub[g], lsub[g]), Br=corr(sub[r], lsub[r]))

    full_t, full_o = np.arange(nt), np.arange(no); res = {}
    for p, nm in PILOTS:
        c = data[p]
        if not c: continue
        V0 = grid(c, False); pt = stats(V0, full_t, full_o); score = np.nanmean(V0, 1); gb, cl = [], []
        for _ in range(NB):
            V = grid(c, True); gb.append(stats(V, full_t, full_o)); cl.append(stats(V, rng.integers(nt, size=nt), rng.integers(no, size=no)))
        res[p] = (pt, gb, cl)
        rep["pilots"][p] = dict(name=nm, order=[meta[i]["label"] for i in np.argsort(-score)], team_scores={meta[i]["label"]: round(float(score[i]) * 100, 1) for i in range(nt)}, games_per_team=int(np.mean([sum(len(v) for (t, o), v in c.items() if t == i) for i in range(nt)])),
                                cells_played=len(c), games_per_cell=float(np.mean([len(v) for v in c.values()])),
                                **{k: dict(point=pt[k], ci_games=ci([b[k] for b in gb]), ci_cluster=ci([b[k] for b in cl])) for k in pt})
    if "ots" in res and "bot" in res:
        rep["diff_ots_minus_bot"] = {k: dict(point=res["ots"][0][k] - res["bot"][0][k], ci_games=ci([a[k] - b[k] for a, b in zip(res["ots"][1], res["bot"][1])]), ci_cluster=ci([a[k] - b[k] for a, b in zip(res["ots"][2], res["bot"][2])])) for k in ("B", "B3", "Bg", "Br")}
    o = rep["pilots"].get("ots"); verdict = "not judged"
    if o:
        A = o["A"]["point"]; dB = rep["diff_ots_minus_bot"]["B"]["point"] if "diff_ots_minus_bot" in rep else float("nan"); verdict = "PASSED" if A >= 0.6 and dB > 0 else "NOT PASSED"
        rep["verdict"] = dict(A_ge_0_6=bool(A >= 0.6), B_ots_gt_bot=bool(dB > 0), verdict=verdict)
    (d / "rank_report.json").write_text(json.dumps(rep, indent=1, default=float)); print(json.dumps(rep, indent=1, default=float)); print("\nVERDICT:", verdict)


if __name__ == "__main__":
    main(sys.argv[1])
