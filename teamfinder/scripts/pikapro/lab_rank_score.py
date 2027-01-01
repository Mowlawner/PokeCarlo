"""Scores the lab-ranking check (rule: results/2027-01-01-pikapro-lab-ranking-prereg.md).

    lab_rank_score.py DIR   (reads DIR/rank_ots.jsonl, rank_plain.jsonl, rank_bot.jsonl if present; prints the report, writes DIR/rank_report.json)

A = Spearman between a pilot's team scores (mean over the 12 opponents of the cell win rate, draws 0.5) and the lab team rates; judged only
with >= 8 of the 10 teams runnable. B = Pearson over the cells that have a lab record (also reported separately for the 6 lab opponents with guessed sets and the 6 with same-roster sets; descriptive, not part of the rule). Bootstrap: games resampled within cells, 10,000 times.
PASS for the lookahead: A >= 0.6 and B(lookahead) > B(our bot) (point estimates; the CI of the difference is printed).
"""
import json, sys
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
BEN = ROOT / "benchmarks" / "lab_md"
PILOTS = [("ots", "lookahead (both sides)"), ("plain", "plain net (both sides)"), ("bot", "our bot (both sides)")]


def ranks(x):
    x = np.asarray(x, float); o = np.argsort(x, kind="stable"); r = np.empty(len(x)); r[o] = np.arange(len(x))
    for v in np.unique(x): m = x == v; r[m] = r[m].mean()
    return r


def corr(x, y):
    x = np.asarray(x, float); y = np.asarray(y, float)
    if len(x) < 3 or x.std() == 0 or y.std() == 0: return float("nan")
    return float(np.corrcoef(x, y)[0, 1])


def load_cells(path):
    """(team, opp) -> np.array of per-game outcomes (1, 0.5, 0)"""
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


def main(d):
    d = Path(d); meta = json.loads((BEN / "lab_ranking_teams.json").read_text(encoding="utf8"))["teams"]; lab = json.loads((BEN / "battle_lab_md.json").read_text(encoding="utf8"))["teams"]
    lc = json.loads((BEN / "lab_cells.json").read_text(encoding="utf8")); nopp = len(lab); labrate = np.array([m["lab"] for m in meta])
    labcell = {(ti, oi): lc[m["cells"]][str(o["number"])]["wins"] / lc[m["cells"]][str(o["number"])]["games"] for ti, m in enumerate(meta) if m.get("cells") for oi, o in enumerate(lab)}
    guessed = {oi for oi, o in enumerate(lab) if not o["how"].startswith("same-roster")}; matched = set(range(nopp)) - guessed
    rng = np.random.default_rng(7); rep = dict(pilots={}); data = {p: load_cells(d / f"rank_{p}.jsonl") for p, _ in PILOTS}
    def stats(cells, boot):
        """team scores (teams with all 12 cells), A, B for one (re)sample; boot=True resamples games within cells"""
        val = {k: (v[rng.integers(len(v), size=len(v))].mean() if boot else v.mean()) for k, v in cells.items()}
        teams = [t for t in range(len(meta)) if all((t, o) in val for o in range(nopp))]; score = {t: float(np.mean([val[(t, o)] for o in range(nopp)])) for t in teams}
        A = corr(ranks([score[t] for t in teams]), ranks([labrate[t] for t in teams])) if len(teams) >= 8 else float("nan")
        ks = [k for k in labcell if k in val]; B = corr([val[k] for k in ks], [labcell[k] for k in ks]) if ks else float("nan")
        Bg = corr(*zip(*[(val[k], labcell[k]) for k in ks if k[1] in guessed])) if any(k[1] in guessed for k in ks) else float("nan")
        Bm = corr(*zip(*[(val[k], labcell[k]) for k in ks if k[1] in matched])) if any(k[1] in matched for k in ks) else float("nan")
        return score, A, B, Bg, Bm
    boots = {}
    for p, nm in PILOTS:
        c = data[p]
        if not c: continue
        score, A, B, Bg, Bm = stats(c, False); bs = [stats(c, True) for _ in range(2000 if "--quick" in sys.argv else 10000)] if "--nobootstrap" not in sys.argv else []
        ci = lambda xs: [float(np.nanpercentile(xs, 2.5)), float(np.nanpercentile(xs, 97.5))] if len(xs) and not np.all(np.isnan(xs)) else None
        n = {t: int(sum(len(v) for (tt, o), v in c.items() if tt == t)) for t in score}
        rep["pilots"][p] = dict(name=nm, teams_scored=len(score), team_scores={meta[t]["label"]: round(s * 100, 1) for t, s in score.items()}, games_per_team=n, A=A, A_ci=ci([b[1] for b in bs]), B=B, B_ci=ci([b[2] for b in bs]), B_guessed_opps=Bg, B_guessed_ci=ci([b[3] for b in bs]), B_matched_opps=Bm, B_matched_ci=ci([b[4] for b in bs]), B_cells=len([k for k in labcell if k in c]), guessed_opps=sorted(o["name"] for oi, o in enumerate(lab) if oi in guessed), matched_opps=sorted(o["name"] for oi, o in enumerate(lab) if oi in matched))
        boots[p] = bs
    if "ots" in boots and "bot" in boots and boots["ots"]:
        dB = np.array([a[2] - b[2] for a, b in zip(boots["ots"], boots["bot"])]); rep["B_diff_ots_minus_bot"] = dict(point=rep["pilots"]["ots"]["B"] - rep["pilots"]["bot"]["B"], ci=[float(np.nanpercentile(dB, 2.5)), float(np.nanpercentile(dB, 97.5))])
        for key, j in (("guessed", 3), ("matched", 4)):
            dx = np.array([a[j] - b[j] for a, b in zip(boots["ots"], boots["bot"])]); rep[f"B_{key}_diff_ots_minus_bot"] = dict(point=rep["pilots"]["ots"][f"B_{key}_opps"] - rep["pilots"]["bot"][f"B_{key}_opps"], ci=[float(np.nanpercentile(dx, 2.5)), float(np.nanpercentile(dx, 97.5))])
    o = rep["pilots"].get("ots"); verdict = "not judged"
    if o:
        aj = o["teams_scored"] >= 8; a_ok = (o["A"] >= 0.6) if aj else None; b_ok = (rep["B_diff_ots_minus_bot"]["point"] > 0) if "B_diff_ots_minus_bot" in rep else None
        verdict = "NOT JUDGED (fewer than 8 of 10 teams runnable: A cannot be judged; B reported)" if not aj else ("PASS" if a_ok and b_ok else "FAIL")
        rep["A_judged"], rep["verdict"] = aj, verdict
    (d / "rank_report.json").write_text(json.dumps(rep, indent=1, default=float)); print(json.dumps(rep, indent=1, default=float))
    print("\nLab rates:", {m["label"]: m["lab"] for m in meta}); print("VERDICT:", verdict)


if __name__ == "__main__":
    main(sys.argv[1])
