"""Coverage check and power of the official CI on the REAL set list (prereg Amendment 2).

    pred_coverage.py coverage SETS.json [--sims 400] [--boot 400] [--workers 10]      fake winners, no pilot effect: does the official CI contain the true 0 (b_z, and the paired gain difference of two fake features)?
    pred_coverage.py power SETS.json [--sims 300] [--boot 400] [--subset all|ots:669]   true b_z 0.10 and 0.25: share of data sets whose official lower end is above 0

Fake outcomes: logit P(X wins) = 0.58 x rating difference/100 + u(roster X) - u(roster Y) + v(X) - v(Y) [+ b_z z], u, v ~ N(0, 0.3) per roster / per player. Fake feature z = standardized (0.2 x standardized rating
difference + a(roster X) - a(roster Y) + w(X) - w(Y) + set noise), a, w, noise ~ N(0, 1): as clustered as a real pilot, but independent of the outcome effects."""
import os
for _v in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"): os.environ.setdefault(_v, "1")          # one BLAS thread per worker
import argparse, json, sys, time
from multiprocessing import Pool
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pred_ci import clusters, dyadic_matrix, coef_cis, mean_cis
from pred_analyze import crossfit

G = {}


def init(sets, boot):
    R = np.array([(s["rx"] - s["ry"]) / 100 for s in sets]); rx = [tuple(s["roster_x"]) for s in sets]; ry = [tuple(s["roster_y"]) for s in sets]
    G.update(sets=sets, boot=boot, R=R, rx=rx, ry=ry, cl_p=clusters(sets, "p"), cl_r=clusters(sets, "r"), A=dyadic_matrix(sets))


def draw(rng):
    sets, R = G["sets"], G["R"]; eff = lambda keys, sd: {k: rng.normal(0, sd) for k in set(keys)}
    u, a = eff(G["rx"] + G["ry"], 0.3), eff(G["rx"] + G["ry"], 1.0); pl = [s["X"] for s in sets] + [s["Y"] for s in sets]; v, w = eff(pl, 0.3), eff(pl, 1.0)
    base = 0.58 * R + np.array([u[G["rx"][i]] - u[G["ry"][i]] + v[s["X"]] - v[s["Y"]] for i, s in enumerate(sets)])
    def feat():
        a2, w2 = eff(G["rx"] + G["ry"], 1.0), eff(pl, 1.0)
        z = 0.2 * R / R.std() + np.array([a2[G["rx"][i]] - a2[G["ry"][i]] + w2[s["X"]] - w2[s["Y"]] for i, s in enumerate(sets)]) + rng.normal(0, 1, len(sets)); return (z - z.mean()) / z.std()
    return base, feat


def sim_cov(seed):
    rng = np.random.default_rng(seed); base, feat = draw(rng); z1, z2 = feat(), feat(); y = (rng.random(len(base)) < 1 / (1 + np.exp(-base))).astype(float)
    _, c = coef_cis(G["R"], z1, y, G["cl_p"], G["cl_r"], G["A"], G["boot"], rng)
    g1, g2 = crossfit(G["R"], z1, y, G["cl_p"], np.random.default_rng(seed)), crossfit(G["R"], z2, y, G["cl_p"], np.random.default_rng(seed))
    _, d = mean_cis(g1 - g2, G["cl_p"], G["cl_r"], G["A"], G["boot"], rng)
    cov = lambda ci: ci[0] <= 0 <= ci[1]
    return {**{f"b_{k}": cov(c[k]) for k in c}, **{f"d_{k}": cov(d[k]) for k in d}}


def sim_pow(args):
    seed, bz = args; rng = np.random.default_rng(seed); base, feat = draw(rng); z = feat(); y = (rng.random(len(base)) < 1 / (1 + np.exp(-(base + bz * z)))).astype(float)
    _, c = coef_cis(G["R"], z, y, G["cl_p"], G["cl_r"], G["A"], G["boot"], rng)
    return {k: bool(c[k][0] > 0) for k in c}


def wilson(k, n, z=1.96):
    p = k / n; d = 1 + z * z / n; c = (p + z * z / (2 * n)) / d; h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d; return [round(float(c - h), 3), round(float(c + h), 3)]


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", choices=["coverage", "power"]); ap.add_argument("sets"); ap.add_argument("--sims", type=int, default=0); ap.add_argument("--boot", type=int, default=400)
    ap.add_argument("--workers", type=int, default=10); ap.add_argument("--subset", default="all"); ap.add_argument("--out"); a = ap.parse_args()
    allsets = json.loads(Path(a.sets).read_text())["sets"]
    if a.subset.startswith("ots:"): allsets = allsets[: int(a.subset[4:])]
    sets = [s for s in allsets if s["rx"] and s["ry"]]; t0 = time.time(); res = dict(n_sets=len(sets), subset=a.subset, boot=a.boot)
    with Pool(a.workers, initializer=init, initargs=(sets, a.boot)) as pool:
        if a.cmd == "coverage":
            n = a.sims or 400; rows = pool.map(sim_cov, range(1000, 1000 + n)); res["sims"] = n
            res["coverage"] = {k: dict(rate=round(sum(r[k] for r in rows) / n, 3), wilson=wilson(sum(r[k] for r in rows), n)) for k in rows[0]}
        else:
            n = a.sims or 300; res["sims"] = n; res["power"] = {}
            for bz in (0.10, 0.25):
                rows = pool.map(sim_pow, [(2000 + i, bz) for i in range(n)]); res["power"][str(bz)] = {k: dict(rate=round(sum(r[k] for r in rows) / n, 3), wilson=wilson(sum(r[k] for r in rows), n)) for k in rows[0]}
    res["seconds"] = round(time.time() - t0); print(json.dumps(res, indent=1))
    if a.out: Path(a.out).write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
