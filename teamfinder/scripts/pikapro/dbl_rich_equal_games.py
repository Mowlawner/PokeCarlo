"""Arm A, B and C at EQUAL TRAINING GAMES (any python with numpy; repo root). C trained on ~4.0 M games in its 2 hours, A ~10.0 M, B ~8.8 M.

Games at each check: the cumulative sum of (games/s x seconds between log lines) from each arm's train.log, scaled to the games total in its STOPPED.txt.
Each arm's pair-rate vector (100 unseen pairs) is linearly interpolated in games between its checks (never extrapolated). Same 100 pairs, paired bootstrap (seed 9001).
Also: C's trend over its last checks (slope per check with a paired CI)."""
import json, re
from pathlib import Path
import numpy as np

REPO = Path(__file__).resolve().parents[3]; MAIN = REPO.parent / "PokeCarlo"
DIRS = {"A": MAIN / "vendor/pikapro/work/short_A", "B": MAIN / "vendor/pikapro/work/short_B", "C": REPO / "vendor/pikapro/work/short_C_rich"}
rng = np.random.default_rng(9001); BS = rng.integers(0, 100, (10000, 100))
ci = lambda x: (float(x.mean()), float(np.percentile(x[BS].mean(1), 2.5)), float(np.percentile(x[BS].mean(1), 97.5)))
read = lambda p: p.read_text(encoding="utf-16") if p.read_bytes()[:2] in (b"\xff\xfe", b"\xfe\xff") else p.read_text(encoding="utf-8")


def curve(arm):
    d = DIRS[arm]; t = read(d / "train.log").splitlines()
    pts = []   # (update, seconds, games/s)
    for l in t:
        m = re.match(r"(\d\d):(\d\d):(\d\d) update +(\d+) .*?\| +(\d+) games/s", l)
        if m: pts.append((int(m.group(4)), int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3)), int(m.group(5))))
    cum = [0.0]; ups = [0]
    for (u0, s0, _), (u1, s1, g1) in zip(pts, pts[1:]):
        cum.append(cum[-1] + g1 * ((s1 - s0) % 86400)); ups.append(u1)
    total = int(re.search(r"games (\d+)", read(d / "STOPPED.txt")).group(1)); scale = total / cum[-1]
    games_at = lambda u: float(np.interp(u, ups, np.array(cum) * scale))
    ev = [json.loads(f.read_text()) for f in sorted((d / "evals").glob("eval_??.json"))]
    return dict(g=np.array([games_at(e["update"]) for e in ev]), u=[e["update"] for e in ev], unseen=np.array([e["vs_heuristics_hourly"]["pair_rates"] for e in ev]),
                train=np.array([e["vs_heuristics_train_pairs"]["pair_rates"] for e in ev]), total=total)


def at(c, g, key):
    if g < c["g"][0] or g > c["g"][-1]: return None
    i = np.searchsorted(c["g"], g); i = min(max(i, 1), len(c["g"]) - 1); w = (g - c["g"][i - 1]) / (c["g"][i] - c["g"][i - 1])
    return (1 - w) * c[key][i - 1] + w * c[key][i]


arms = {a: curve(a) for a in "ABC"}
print("training games: " + ", ".join(f"{a} {c['total'] / 1e6:.2f} M" for a, c in arms.items()))
for a, c in arms.items(): print(f"arm {a} checks at games (M): {np.round(c['g'] / 1e6, 2).tolist()}  unseen {np.round(100 * c['unseen'].mean(1), 1).tolist()}")
for ref in "AB":
    for k in (2, 3):   # C's last 2 and last 3 checks against the reference interpolated at the same games
        use = [(j, at(arms[ref], arms["C"]["g"][j], "unseen")) for j in range(len(arms["C"]["g"]) - k, len(arms["C"]["g"]))]
        use = [(j, r) for j, r in use if r is not None]
        if not use: continue
        c = np.mean([arms["C"]["unseen"][j] for j, _ in use], 0); r = np.mean([x for _, x in use], 0)
        m, lo, hi = ci(c - r); print(f"C - {ref} at equal games (C checks {[j + 1 for j, _ in use]}, games {[round(arms['C']['g'][j] / 1e6, 2) for j, _ in use]} M): {100 * m:+.1f} [{100 * lo:+.1f}, {100 * hi:+.1f}] points")
C = arms["C"]
for n in (3, 4):
    t = np.arange(n) - (n - 1) / 2; s = (t[:, None] * C["unseen"][-n:]).sum(0) / (t ** 2).sum(); m, lo, hi = ci(s)
    print(f"C unseen slope over its last {n} checks: {100 * m:+.2f} points per check [{100 * lo:+.2f}, {100 * hi:+.2f}]")
for a in "AB":
    c = arms[a]; t = np.arange(4) - 1.5; s = (t[:, None] * c["unseen"][-4:]).sum(0) / (t ** 2).sum(); m, lo, hi = ci(s); print(f"{a} unseen slope over its last 4 checks: {100 * m:+.2f} [{100 * lo:+.2f}, {100 * hi:+.2f}]")
