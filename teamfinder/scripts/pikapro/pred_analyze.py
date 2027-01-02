"""Real-winner prediction test, step 3: the analysis of results/2027-01-02-pikapro-real-winner-prediction-prereg.md.

    pred_analyze.py SETS.json DIR [--quick] [--pipeline]     reads DIR/pred_plain.jsonl, pred_bot.jsonl, pred_ots.jsonl, baseline_weights.json; writes DIR/pred_report.json and prints it

For each pilot: its own sample (sets with all its games; rating known for both players), the feature z = standardized logit of the pilot's win rate for X (baseline: the roster model's logit), the model
P(X wins) = sigmoid(b_r * rating_diff/100 + b_z * z) without intercept, b_z with a 95% percentile CI from a cluster bootstrap (components of sets that share a player or a roster, 5000 replicates), the
5-fold cross-fitted (by component) log-loss gain over rating alone, pilot minus baseline with a paired cluster-bootstrap CI, AUC/accuracy. PASS = lower CI end of b_z > 0 AND gain >= the baseline's gain (same sets)."""
import json, sys
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))


def fit(X, y, it=30, ridge=1e-6):
    b = np.zeros(X.shape[1])
    for _ in range(it):
        p = 1 / (1 + np.exp(-X @ b)); g = X.T @ (y - p) - ridge * b; H = X.T @ (X * (p * (1 - p))[:, None]) + ridge * np.eye(len(b)); step = np.linalg.solve(H, g); b = b + step
        if np.abs(step).max() < 1e-8: break
    return b


def logloss(p, y): p = np.clip(p, 1e-9, 1 - 1e-9); return -(y * np.log(p) + (1 - y) * np.log(1 - p))
def auc(score, y):
    pos, neg = score[y == 1], score[y == 0]
    if len(pos) == 0 or len(neg) == 0: return float("nan")
    return float(((pos[:, None] > neg[None, :]).sum() + 0.5 * (pos[:, None] == neg[None, :]).sum()) / (len(pos) * len(neg)))


def components(sets):
    par = list(range(len(sets)))
    def find(i):
        while par[i] != i: par[i] = par[par[i]]; i = par[i]
        return i
    first = {}
    for i, s in enumerate(sets):
        for key in (("p", s["X"]), ("p", s["Y"]), ("r", tuple(s["roster_x"])), ("r", tuple(s["roster_y"]))):
            if key in first: par[find(i)] = find(first[key])
            else: first[key] = i
    comp = {}
    for i in range(len(sets)): comp.setdefault(find(i), []).append(i)
    return list(comp.values())


def crossfit(R, Z, y, comps, rng, folds=5):
    """per-set held-out log-loss gain of [r, z] over [r]"""
    f = np.empty(len(y), int); order = rng.permutation(len(comps))
    for k, ci in enumerate(order):
        for i in comps[ci]: f[i] = k % folds
    gain = np.zeros(len(y))
    for k in range(folds):
        tr, te = f != k, f == k
        if te.sum() == 0: continue
        b0 = fit(R[tr][:, None], y[tr]); b1 = fit(np.c_[R[tr], Z[tr]], y[tr])
        gain[te] = logloss(1 / (1 + np.exp(-R[te] * b0[0])), y[te]) - logloss(1 / (1 + np.exp(-(np.c_[R[te], Z[te]] @ b1))), y[te])
    return gain


def analyse(sets, feats, nboot, seed=3):
    """feats: name -> array of raw logits aligned with sets (all rated). Returns a dict per feature."""
    rng = np.random.default_rng(seed); y = np.array([s["x_won"] for s in sets], float); R = np.array([(s["rx"] - s["ry"]) / 100 for s in sets]); comps = components(sets); n = len(sets)
    idx_of = [np.array(c) for c in comps]; out = {"n_sets": n, "n_components": len(comps), "largest_component": max(len(c) for c in comps), "rating_only_auc": auc(R, y), "rating_only_acc": float(np.mean((R > 0) == (y == 1)))}
    Zs = {k: (v - v.mean()) / (v.std() if v.std() > 0 else 1.0) for k, v in feats.items()}   # centred: no intercept in the model, orientation is random
    gains = {k: crossfit(R, Z, y, comps, np.random.default_rng(seed), 5) for k, Z in Zs.items()}
    boots = {k: [] for k in Zs}; gb = {k: [] for k in Zs}
    for _ in range(nboot):
        pick = np.concatenate([idx_of[i] for i in rng.integers(len(comps), size=len(comps))])
        for k, Z in Zs.items():
            try: boots[k].append(fit(np.c_[R[pick], Z[pick]], y[pick])[1])
            except np.linalg.LinAlgError: boots[k].append(np.nan)
            gb[k].append(gains[k][pick].mean())
    ci = lambda v: [float(np.nanpercentile(v, 2.5)), float(np.nanpercentile(v, 97.5))]
    for k, Z in Zs.items():
        b = fit(np.c_[R, Z], y); out[k] = dict(b_r=float(b[0]), b_z=float(b[1]), b_z_ci=ci(boots[k]), crossfit_gain=float(gains[k].mean()), crossfit_gain_ci=ci(gb[k]), auc=auc(Z, y), acc=float(np.mean((Z > 0) == (y == 1))),
                                                auc_with_rating=auc(np.c_[R, Z] @ b, y), acc_with_rating=float(np.mean((np.c_[R, Z] @ b > 0) == (y == 1))))
    if "baseline" in out:
        for k in Zs:
            if k == "baseline": continue
            diff = []; rng2 = np.random.default_rng(seed + 1)
            for _ in range(nboot): pick = np.concatenate([idx_of[i] for i in rng2.integers(len(comps), size=len(comps))]); diff.append((gains[k][pick] - gains["baseline"][pick]).mean())
            out[k]["gain_minus_baseline"] = dict(point=float(gains[k].mean() - gains["baseline"].mean()), ci=ci(diff))
            out[k]["PASS"] = bool(out[k]["b_z_ci"][0] > 0 and gains[k].mean() >= gains["baseline"].mean())
    return out


def logit(p): return np.log(p / (1 - p))


def main(sets_f, d, quick=False):
    d = Path(d); allsets = json.loads(Path(sets_f).read_text())["sets"]; w = json.loads((d / "baseline_weights.json").read_text())["weights"]; nboot = 1000 if quick else 5000
    def base(s): return sum(w.get(x, 0.0) for x in s["roster_x"]) - sum(w.get(x, 0.0) for x in s["roster_y"])
    rows = {}
    for nm, fn in (("plain", "pred_plain.jsonl"), ("ots", "pred_ots.jsonl")):
        f = d / fn; c = {}
        if f.exists():
            for l in f.read_text().splitlines():
                if l.strip():
                    r = json.loads(l)
                    if "error" not in r: c.setdefault(r["set"], {})[r["g"]] = r["win"]
        rows[nm] = c
    c = {}
    if (d / "pred_bot.jsonl").exists():
        for l in (d / "pred_bot.jsonl").read_text().splitlines():
            if l.strip(): r = json.loads(l); c.setdefault(r["set"], {})[r["dir"]] = (r["x_wins"] + 0.5 * r["ties"], r["games"])
    rows["bot"] = c
    games = json.loads((d / "plan.json").read_text())["games"] if (d / "plan.json").exists() else {}
    rep = dict(pilots={}, sets_total=len(allsets), rated_both=sum(bool(s["rx"] and s["ry"]) for s in allsets))
    for nm in ("plain", "bot", "ots"):
        G = games.get(nm)
        if not rows[nm] or not G: continue
        idx, z = [], []
        for si, s in enumerate(allsets):
            if not (s["rx"] and s["ry"]): continue
            if nm == "bot":
                r = rows[nm].get(si)
                if not r or set(r) != {"xy", "yx"} or sum(v[1] for v in r.values()) < G: continue
                wins, n = sum(v[0] for v in r.values()), sum(v[1] for v in r.values())
            else:
                r = rows[nm].get(si)
                if not r or len(r) < G: continue
                wins, n = sum(r.values()), len(r)
            idx.append(si); z.append(logit((wins + 0.5) / (n + 1)))
        sets = [allsets[i] for i in idx]
        if len(sets) < 40: rep["pilots"][nm] = dict(n_sets=len(sets), note="too few sets"); continue
        feats = {nm: np.array(z), "baseline": np.array([base(s) for s in sets])}; res = analyse(sets, feats, nboot)
        res["games_per_set"] = G; res["new_window_sets"] = sum(s["window"] == "new" for s in sets)
        newm = [i for i, s in enumerate(sets) if s["window"] == "new"]
        if len(newm) >= 100: res["new_window_only"] = analyse([sets[i] for i in newm], {nm: feats[nm][newm], "baseline": feats["baseline"][newm]}, max(nboot // 2, 500))
        rep["pilots"][nm] = res
    (d / "pred_report.json").write_text(json.dumps(rep, indent=1, default=float)); print(json.dumps(rep, indent=1, default=float))
    for nm, r in rep["pilots"].items():
        if "PASS" in r.get(nm, {}): print(f"{nm}: {'PASS' if r[nm]['PASS'] else 'NOT PASSED'} (b_z {r[nm]['b_z']:.3f} CI {r[nm]['b_z_ci']}, gain {r[nm]['crossfit_gain']:.5f} vs baseline {r['baseline']['crossfit_gain']:.5f})")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], "--quick" in sys.argv)
