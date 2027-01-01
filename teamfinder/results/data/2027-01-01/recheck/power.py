"""Part 5: detectable gap vs Takeout with 80% power, from the re-check's actual per-opponent spread."""
import json, math, random, statistics as st, sys
from collections import defaultdict
sys.path.insert(0, "scripts/foulplay")
from fp_overnight_report import t_quantile
D = "data/runs/recheck/"
cell = defaultdict(lambda: [0.0, 0])      # (team, opp, pilot) -> wins, games
for f, pil in (("ff.jsonl", "FF"), ("of.jsonl", "OF")):
    for l in open(D + f):
        r = json.loads(l)
        t, o, k, p = r["job"].split("|")
        if pil == "FF":
            if r["outcome"] not in ("team_win", "opp_win"): continue
            w = r["outcome"] == "team_win"
        else:
            if r["outcome"] not in ("our_win", "fp_win"): continue
            w = r["outcome"] == "our_win"
        c = cell[(t, o, pil)]; c[0] += w; c[1] += 1
teams = sorted({k[0] for k in cell}); opps = sorted({k[1] for k in cell})
TK = [t for t in teams if t.startswith("Island 2 Top 4")][0]
real = lambda o: o.startswith(("pkmn-", "rbss-"))
def main(t, o):
    v = [cell[(t, o, p)][0] / cell[(t, o, p)][1] for p in ("FF", "OF") if cell[(t, o, p)][1]]
    return sum(v) / len(v)
N = 3; M = len(opps); MR = sum(map(real, opps))
tc = t_quantile(1 - 0.05 / N / 2, M - 1)
out = {}
sds = []
for t in teams:
    if t == TK: continue
    d = [100 * (main(t, o) - main(TK, o)) for o in opps]
    dr = [x for x, o in zip(d, opps) if real(o)]
    sd, sdr = st.stdev(d), st.stdev(dr)
    sds.append((sd, sdr))
    out[t] = (st.mean(d), sd, sdr)
    print(f"{t[:40]:40s} mean {st.mean(d):+.1f} sd_all {sd:.1f} sd_real {sdr:.1f} se {sd/math.sqrt(M):.2f}")
sd = math.sqrt(sum(a * a for a, _ in sds) / len(sds)); sdr = math.sqrt(sum(b * b for _, b in sds) / len(sds))
se, ser = sd / math.sqrt(M), sdr / math.sqrt(MR)
rho = math.sqrt(MR / M) * (sdr / sd) * 1.0          # cov(mean_all, mean_real) = var_real_part / (M*MR)... approx below
# exact-ish: mean_all = (MR*mean_real + MG*mean_gen)/M -> cov(all, real) = MR/M * ser^2
cov = MR / M * ser ** 2
def p_pass(delta, n=200000, rng=random.Random(1)):
    ok = 0
    for _ in range(n):
        zr = rng.gauss(0, 1)
        r_est = delta + ser * zr
        # all = MR/M * real + MG/M * gen, gen independent
        MG = M - MR
        seg = math.sqrt(max(1e-9, (se ** 2 - (MR / M) ** 2 * ser ** 2))) / (MG / M)
        g_est = delta + seg * rng.gauss(0, 1)
        a_est = (MR * r_est + MG * g_est) / M
        ok += (a_est - tc * se > 0) and (r_est >= 0)
    return ok / n
print(f"pooled sd_all {sd:.1f} sd_real {sdr:.1f}; se_all {se:.2f} se_real {ser:.2f}; t crit {tc:.3f}")
print(f"normal approx delta80 = {(tc + 0.8416) * se:.2f}")
lo, hi = 0.0, 15.0
for _ in range(30):
    mid = (lo + hi) / 2
    if p_pass(mid, 40000) < 0.8: lo = mid
    else: hi = mid
print(f"simulated delta80 (both conditions) = {hi:.2f}; P(pass) at +3 {p_pass(3):.2f}, +5 {p_pass(5):.2f}, +7 {p_pass(7):.2f}")
for n_fin in (1, 2, 3, 4, 5):
    t2 = t_quantile(1 - 0.05 / n_fin / 2, M - 1)
    print(f"N={n_fin}: delta80 ~ {(t2 + 0.8416) * se:.2f}")
