"""Official CI of the real-winner prediction test (results/2027-01-02-pikapro-real-winner-prediction-prereg.md, Amendment 2).

Three 95% CIs for a statistic of the analysed sets, the widest is official (lowest lower end, highest upper end):
  player    cluster bootstrap, clusters = components of sets linked by shared PLAYERS only
  roster    cluster bootstrap, clusters = components of sets linked by shared ROSTERS only
  dyadic    sandwich (Wald), two sets correlated only if they DIRECTLY share a player or a roster (no chaining), A projected to positive semi-definite
Sets are dicts with X, Y (players) and roster_x, roster_y (species lists). Stdlib + numpy."""
import numpy as np


def _keys(s, kind):
    k = []
    if "p" in kind: k += [("p", s["X"]), ("p", s["Y"])]
    if "r" in kind: k += [("r", tuple(s["roster_x"])), ("r", tuple(s["roster_y"]))]
    return k


def clusters(sets, kind):
    """connected components through shared keys of the given kind ('p' players, 'r' rosters); list of index arrays"""
    par = list(range(len(sets)))
    def find(i):
        while par[i] != i: par[i] = par[par[i]]; i = par[i]
        return i
    first = {}
    for i, s in enumerate(sets):
        for k in _keys(s, kind):
            if k in first: par[find(i)] = find(first[k])
            else: first[k] = i
    comp = {}
    for i in range(len(sets)): comp.setdefault(find(i), []).append(i)
    return [np.array(c) for c in comp.values()]


def dyadic_matrix(sets):
    """0/1 matrix A_ij = 1 when sets i and j directly share a player or a roster (A_ii = 1), projected to PSD"""
    n = len(sets); A = np.eye(n); by = {}
    for i, s in enumerate(sets):
        for k in set(_keys(s, "pr")): by.setdefault(k, []).append(i)
    for v in by.values():
        if len(v) > 1: ix = np.array(v); A[np.ix_(ix, ix)] = 1.0
    w, U = np.linalg.eigh(A); w = np.clip(w, 0, None)
    return (U * w) @ U.T


def fit(X, y, it=30, ridge=1e-6):
    b = np.zeros(X.shape[1])
    for _ in range(it):
        p = 1 / (1 + np.exp(-X @ b)); g = X.T @ (y - p) - ridge * b; H = X.T @ (X * (p * (1 - p))[:, None]) + ridge * np.eye(len(b)); step = np.linalg.solve(H, g); b = b + step
        if np.abs(step).max() < 1e-8: break
    return b


def _pct(v): v = np.asarray(v, float); return [float(np.nanpercentile(v, 2.5)), float(np.nanpercentile(v, 97.5))]


def _widest(cis): return [min(c[0] for c in cis.values()), max(c[1] for c in cis.values())]


def coef_cis(R, Z, y, cl_p, cl_r, A, nboot, rng, col=1):
    """three CIs and the official one for coefficient `col` of logit P = [R, Z] b; returns (b, dict)"""
    X = np.c_[R, Z]; b = fit(X, y); out = {}
    for name, cl in (("player", cl_p), ("roster", cl_r)):
        vals = []
        for _ in range(nboot):
            pick = np.concatenate([cl[i] for i in rng.integers(len(cl), size=len(cl))])
            try: vals.append(fit(X[pick], y[pick])[col])
            except np.linalg.LinAlgError: vals.append(np.nan)
        out[name] = _pct(vals)
    p = 1 / (1 + np.exp(-X @ b)); Hi = np.linalg.inv(X.T @ (X * (p * (1 - p))[:, None])); S = X * (y - p)[:, None]; V = Hi @ (S.T @ A @ S) @ Hi
    se = float(np.sqrt(max(V[col, col], 0.0))); out["dyadic"] = [float(b[col] - 1.96 * se), float(b[col] + 1.96 * se)]
    out["official"] = _widest({k: out[k] for k in ("player", "roster", "dyadic")})
    return b, out


def mean_cis(v, cl_p, cl_r, A, nboot, rng):
    """three CIs and the official one for the mean of per-set values v; returns (mean, dict)"""
    v = np.asarray(v, float); m = float(v.mean()); out = {}
    for name, cl in (("player", cl_p), ("roster", cl_r)):
        out[name] = _pct([v[np.concatenate([cl[i] for i in rng.integers(len(cl), size=len(cl))])].mean() for _ in range(nboot)])
    d = v - m; se = float(np.sqrt(max(d @ A @ d, 0.0)) / len(v)); out["dyadic"] = [m - 1.96 * se, m + 1.96 * se]
    out["official"] = _widest({k: out[k] for k in ("player", "roster", "dyadic")})
    return m, out
