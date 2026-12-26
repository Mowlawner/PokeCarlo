"""Analysis for benchmarks/preregistered/lab_md_gap_protocol.md (items 2 and 3). Reads data/runs/lab_md_check.json.

    analyse.py      # prints the tables and writes data/runs/lab_md_analysis.json
"""
from __future__ import annotations

import json, math, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(Path(__file__).resolve().parent))
from teamfinder import labreport          # noqa: E402
import lab_md_check as C                  # noqa: E402

T95 = {11: 2.201, 149: 1.976}
Z = 1.96


def wilson(w, n):
    p = w / n
    d = 1 + Z * Z / n
    c = (p + Z * Z / (2 * n)) / d
    h = Z * math.sqrt(p * (1 - p) / n + Z * Z / (4 * n * n)) / d
    return 100 * p, 100 * (c - h), 100 * (c + h)


def real():
    out = {}
    for k, stem in C.REPORT.items():
        rep = labreport.parse_file(ROOT / "data" / "lab-md" / f"{stem}.md")
        out[k] = {o: [d["wins"], d["battles"]] for o, d in rep["opponents"].items()}
    return out


def cell_rates(res, arm, pool, team):
    return {o: 100 * c[0] / c[3] for o, c in res[f"{arm}|{pool}|{team}"]["cells"].items()}


def blend(res, pool, team):
    a, b = cell_rates(res, "own", pool, team), cell_rates(res, "labbring", pool, team)
    return {o: (a[o] + b[o]) / 2 for o in a}


def mean(x):
    return sum(x) / len(x)


def sd(x):
    m = mean(x)
    return math.sqrt(sum((v - m) ** 2 for v in x) / (len(x) - 1))


def paired(a: dict, b: dict):
    d = [a[o] - b[o] for o in a]
    m, se = mean(d), sd(d) / math.sqrt(len(d))
    t = T95.get(len(d) - 1, 1.96)
    return m, m - t * se, m + t * se, se


def pearson(x, y):
    mx, my = mean(x), mean(y)
    sxy = sum((a - mx) * (b - my) for a, b in zip(x, y))
    return sxy / math.sqrt(sum((a - mx) ** 2 for a in x) * sum((b - my) ** 2 for b in y))


def ranks(x):
    order = sorted(range(len(x)), key=lambda i: x[i])
    r = [0.0] * len(x)
    i = 0
    while i < len(x):
        j = i
        while j + 1 < len(x) and x[order[j + 1]] == x[order[i]]:
            j += 1
        for k in range(i, j + 1):
            r[order[k]] = (i + j) / 2
        i = j + 1
    return r


def main():
    res = json.loads((ROOT / "data" / "runs" / "lab_md_check.json").read_text())
    R = real()
    rep = {"teams": {}}
    names = {"dec11": "Dec 11", "cleanbreak": "Clean Break", "cryogonal": "Cryogonal"}
    print("== 2. Reproduce: team win rates (lab copy, 12 x 200 per arm; blend = (own + labbring)/2)")
    print(f"{'team':12} {'real':>18} {'own':>6} {'labbr':>6} {'blend':>6} {'forced':>6} {'fboth':>6}")
    tot = {}
    for k in C.TEAMS:
        w = sum(v[0] for v in R[k].values()); n = sum(v[1] for v in R[k].values())
        rr = wilson(w, n)
        arms = {a: mean(list(cell_rates(res, a, "lab", k).values())) for a in C.ARMS if f"{a}|lab|{k}" in res}
        bl = mean(list(blend(res, "lab", k).values()))
        tot[k] = (rr[0], bl)
        rep["teams"][k] = {"real": rr, "arms": arms, "blend": bl}
        print(f"{names[k]:12} {rr[0]:5.1f} [{rr[1]:.1f},{rr[2]:.1f}] {arms.get('own', float('nan')):6.1f} "
              f"{arms.get('labbring', float('nan')):6.1f} {bl:6.1f} {arms.get('forced', float('nan')):6.1f} "
              f"{arms.get('forcedboth', float('nan')):6.1f}")
    order_real = sorted(C.TEAMS, key=lambda k: -tot[k][0])
    order_sim = sorted(C.TEAMS, key=lambda k: -tot[k][1])
    print("real order", order_real, "| sim order", order_sim, "| order OK:", order_real == order_sim)
    gaps = []
    for a, b in (("dec11", "cleanbreak"), ("cleanbreak", "cryogonal"), ("dec11", "cryogonal")):
        g_r, g_s = tot[a][0] - tot[b][0], tot[a][1] - tot[b][1]
        # CI of the sim gap: the two teams' blends are independent cell sets; paired over opponents for robustness
        m, lo, hi, _ = paired(blend(res, "lab", a), blend(res, "lab", b))
        gaps.append({"pair": f"{a}-{b}", "real": g_r, "sim": g_s, "sim_ci": [lo, hi], "ok": abs(g_s - g_r) <= 10})
        print(f"  gap {names[a]} - {names[b]}: real {g_r:+.1f}, sim {g_s:+.1f} [{lo:+.1f}, {hi:+.1f}], within 10: {abs(g_s - g_r) <= 10}")
    passed = order_real == order_sim and all(g["ok"] for g in gaps)
    print("MAIN TEST:", "PASS" if passed else "FAIL")
    rep["order"] = {"real": order_real, "sim": order_sim}; rep["gaps"] = gaps; rep["main_test"] = passed

    sim, re_, cells = [], [], []
    for k in C.TEAMS:
        b = blend(res, "lab", k)
        for o, (w, n) in R[k].items():
            sim.append(b[o]); re_.append(100 * w / n); cells.append((k, o))
    err = [s - r for s, r in zip(sim, re_)]
    mae, bias = mean([abs(e) for e in err]), mean(err)
    pr, sr = pearson(sim, re_), pearson(ranks(sim), ranks(re_))
    print(f"\n36 cells (blend vs real): MAE {mae:.1f}, bias {bias:+.1f}, Pearson {pr:+.2f}, Spearman {sr:+.2f}")
    for arm in ("own", "labbring", "forced", "forcedboth"):
        if all(f"{arm}|lab|{k}" in res for k in C.TEAMS):
            s2 = [cell_rates(res, arm, "lab", k)[o] for k, o in cells]
            e2 = [a - b for a, b in zip(s2, re_)]
            print(f"   {arm:10} MAE {mean([abs(e) for e in e2]):.1f}, bias {mean(e2):+.1f}, Pearson {pearson(s2, re_):+.2f}, "
                  f"Spearman {pearson(ranks(s2), ranks(re_)):+.2f}")
    rep["cells"] = [{"team": k, "opp": o, "sim": s, "real": r, "err": s - r} for (k, o), s, r in zip(cells, sim, re_)]
    rep["cell_metrics"] = {"mae": mae, "bias": bias, "pearson": pr, "spearman": sr}
    print("\nper cell (blend - real), worst first:")
    for c in sorted(rep["cells"], key=lambda c: -abs(c["err"]))[:12]:
        print(f"   {names[c['team']]:12} {c['opp']:28} sim {c['sim']:5.1f} real {c['real']:5.1f}  {c['err']:+6.1f}")

    print("\n== 3. Split the miss (points; 95% CI)")
    rep["split"] = {}
    for k in ("cryogonal", "dec11"):
        if not all(f"{a}|{p}|{k}" in res for a, p in C.PLAN):
            continue
        ho = blend(res, "heldout", k)
        ho_m = mean(list(ho.values())); ho_se = sd(list(ho.values())) / math.sqrt(len(ho))
        lab_b = blend(res, "lab", k); lab_m = mean(list(lab_b.values()))
        lab_se_op = sd(list(lab_b.values())) / math.sqrt(12)
        f1 = cell_rates(res, "forced", "lab", k); f2 = cell_rates(res, "forcedboth", "lab", k)
        rl = tot[k][0]; rl_se = math.sqrt(rl * (100 - rl) / 1200)
        t1 = (ho_m - lab_m, ho_m - lab_m - Z * math.hypot(ho_se, lab_se_op), ho_m - lab_m + Z * math.hypot(ho_se, lab_se_op))
        t2 = paired(lab_b, f1)[:3]
        t3 = paired(f1, f2)[:3]
        f2m = mean(list(f2.values())); f2se = sd(list(f2.values())) / math.sqrt(12)
        t4 = (f2m - rl, f2m - rl - Z * math.hypot(f2se, rl_se), f2m - rl + Z * math.hypot(f2se, rl_se))
        miss = ho_m - rl
        rep["split"][k] = {"heldout_blend": ho_m, "heldout_ci": [ho_m - Z * ho_se, ho_m + Z * ho_se], "real": rl,
                           "miss": miss, "tougher_opponents": t1, "bring_ours": t2, "bring_opp": t3, "left": t4}
        print(f"{names[k]}: held-out blend {ho_m:.1f} [{ho_m - Z * ho_se:.1f}, {ho_m + Z * ho_se:.1f}] -> real {rl:.1f}: miss {miss:+.1f}")
        for lab, t in (("tougher opponents (held-out - lab copy)", t1), ("bring choice, ours (blend - forced)", t2),
                       ("bring choice, opponents' (forced - forced both)", t3), ("what's left (forced both - real)", t4)):
            print(f"   {lab:48} {t[0]:+6.1f} [{t[1]:+.1f}, {t[2]:+.1f}]")
    (ROOT / "data" / "runs" / "lab_md_analysis.json").write_text(json.dumps(rep, indent=1))


if __name__ == "__main__":
    main()
