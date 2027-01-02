"""Power of the prediction test on the REAL component structure of a built set list (cluster-robust SE by connected component).
Usage: pred_power_real.py sets.json [n_prefix ...]. Outcomes are simulated from the real rating differences (b_r 0.58 per 100), z correlated 0.2 with them; z is drawn independently per set (optimistic for repeated teams)."""
import json, sys
import numpy as np
sys.path.insert(0, __file__.rsplit("/", 1)[0] if "/" in __file__ else ".")
from pred_analyze import components

def fit(X, y, it=25):
    b = np.zeros(X.shape[1])
    for _ in range(it):
        p = 1 / (1 + np.exp(-X @ b)); g = X.T @ (y - p); H = X.T @ (X * (p * (1 - p))[:, None]) + 1e-9 * np.eye(X.shape[1]); b = b + np.linalg.solve(H, g)
    return b

def power(R, comps, bz, reps=800, seed=1):
    rng = np.random.default_rng(seed); n = len(R); hit = 0; lab = np.zeros(n, int)
    for k, c in enumerate(comps): lab[c] = k
    for _ in range(reps):
        z = 0.2 * R / R.std() + np.sqrt(1 - 0.04) * rng.normal(0, 1, n); y = (rng.random(n) < 1 / (1 + np.exp(-(0.58 * R + bz * z)))).astype(float)
        X = np.c_[R, z]; b = fit(X, y); p = 1 / (1 + np.exp(-X @ b)); H = np.linalg.inv(X.T @ (X * (p * (1 - p))[:, None]))
        sc = np.zeros((len(comps), 2)); np.add.at(sc, lab, X * (y - p)[:, None]); M = sc.T @ sc * len(comps) / max(len(comps) - 1, 1); V = H @ M @ H
        hit += b[1] - 1.96 * np.sqrt(V[1, 1]) > 0
    return hit / reps

if __name__ == "__main__":
    sets = [s for s in json.load(open(sys.argv[1]))["sets"] if s["rx"] and s["ry"]]; sizes = [int(a) for a in sys.argv[2:]] or [len(sets)]
    for n in sizes:
        sub = sets[:n]; comps = components(sub); R = np.array([(s["rx"] - s["ry"]) / 100 for s in sub])
        print(f"{len(sub)} rated sets: {len(comps)} components, largest {max(len(c) for c in comps)} ({max(len(c) for c in comps) / len(sub):.1%}); power b_z=0.10: {power(R, comps, 0.10):.2f}, b_z=0.25: {power(R, comps, 0.25):.2f}")
