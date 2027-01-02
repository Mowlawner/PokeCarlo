"""Real-winner prediction test: the simple baseline (no simulation). A ridge logistic regression on the difference of the two rosters' species indicators (no intercept; every game is used in both
orientations), trained ONLY on the 9,983 older Reg M-D games (regmd_bo3/replays), split by set hash (held-out ==0 of 20, validation ==1, train the rest; ridge strength chosen on validation log-loss).

    pred_baseline.py train --replays DIR --out weights.json"""
import argparse, hashlib, json, sys
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pred_sets as S


def games(d):
    out = []
    for f in sorted(Path(d).glob("*.json")):
        j = json.loads(f.read_text(encoding="utf-8"))
        if j.get("missing"): continue
        r = S.read_game(j["log"]); side = {n: p for p, (n, _) in r["players"].items()}
        if len(r["sheets"]) != 2 or len(r["players"]) != 2 or r["winner"] not in side or r["turn"] < 3: continue
        a, b = sorted(side)                                     # alphabetical, the model is antisymmetric anyway
        out.append((j.get("set") or j["id"], sorted(t["species"] for t in r["sheets"][side[a]]), sorted(t["species"] for t in r["sheets"][side[b]]), int(r["winner"] == a)))
    return out


def fit(X, y, lam, it=30):
    w = np.zeros(X.shape[1])
    for _ in range(it):
        p = 1 / (1 + np.exp(-X @ w)); g = X.T @ (y - p) - lam * w; H = X.T @ (X * (p * (1 - p))[:, None]) + lam * np.eye(len(w)); w = w + np.linalg.solve(H, g)
    return w


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", choices=["train"]); ap.add_argument("--replays", required=True); ap.add_argument("--out", required=True); a = ap.parse_args()
    g = games(a.replays); sp = sorted({s for _, x, y, _ in g for s in x + y}); ix = {s: i for i, s in enumerate(sp)}; h = lambda sid: int(hashlib.sha1(sid.encode()).hexdigest(), 16) % 20
    def mat(rows):
        X = np.zeros((len(rows), len(sp)))
        for i, (_, x, y, _) in enumerate(rows):
            for s in x: X[i, ix[s]] += 1
            for s in y: X[i, ix[s]] -= 1
        return X, np.array([r[3] for r in rows], float)
    tr = [r for r in g if h(r[0]) not in (0, 1)]; va = [r for r in g if h(r[0]) == 1]; te = [r for r in g if h(r[0]) == 0]; Xt, yt = mat(tr); Xv, yv = mat(va); Xe, ye = mat(te)
    Xt2, yt2 = np.r_[Xt, -Xt], np.r_[yt, 1 - yt]; best = None
    for lam in (1, 3, 10, 30, 100, 300, 1000):
        w = fit(Xt2, yt2, lam); p = 1 / (1 + np.exp(-Xv @ w)); ll = -np.mean(yv * np.log(p + 1e-12) + (1 - yv) * np.log(1 - p + 1e-12))
        if best is None or ll < best[0]: best = (ll, lam, w)
    ll, lam, w = best; p = 1 / (1 + np.exp(-Xe @ w)); lle = -np.mean(ye * np.log(p + 1e-12) + (1 - ye) * np.log(1 - p + 1e-12)); acc = float(np.mean((p > 0.5) == (ye == 1)))
    Path(a.out).write_text(json.dumps(dict(weights=dict(zip(sp, map(float, w))), lam=lam, n_train=len(tr), n_val=len(va), n_heldout=len(te), val_logloss=ll, heldout_logloss=lle, heldout_acc=acc, coin_logloss=float(np.log(2)))))
    print(f"games {len(g)} (train {len(tr)}, val {len(va)}, held-out {len(te)}), ridge {lam}, val log-loss {ll:.4f}, held-out log-loss {lle:.4f} (coin flip {np.log(2):.4f}), held-out accuracy {acc:.3f}")


if __name__ == "__main__":
    main()
