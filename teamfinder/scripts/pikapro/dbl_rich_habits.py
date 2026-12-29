"""Habits of nets A, B, C and O (8-hour overnight rich run; O - C is the comparison that matters) in their 800 games each against our bot on the 100 unseen pairs (any python with numpy; repo root). Mechanical counts from the net client's room logs
(definitions in dbl_diag_logs.py). CIs: bootstrap over games (10,000 draws, seed 9001) - the games of different arms are not paired, so differences use independent resamples."""
import json, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent))
import dbl_diag_logs as L

REPO = Path(__file__).resolve().parents[3]; MAIN = REPO.parent / "PokeCarlo"
DIRS = {"A": MAIN / "vendor/pikapro/work/short_A/bot_final_jobs/roomlogs", "B": MAIN / "vendor/pikapro/work/short_B/bot_final_jobs/roomlogs", "C": REPO / "vendor/pikapro/work/short_C_rich/bot_final_jobs/roomlogs",
        "O": REPO / "vendor/pikapro/work/rich_overnight/bot/O_unseen_jobs/roomlogs"}
rng = np.random.default_rng(9001)
G = {}
for a, d in DIRS.items():
    gs = [g for f in sorted(d.glob("*.log")) for g in [L.parse(f)] if g and g["net_won"] is not None]; G[a] = gs
M = {
    "voluntary switches per game": lambda g: g["sides"]["net"]["vol_switch"],
    "games with a voluntary switch": lambda g: float(g["sides"]["net"]["vol_switch"] > 0),
    "moves into an immune target per game": lambda g: g["sides"]["net"]["immune"],
    "moves into immune target per 100 moves": None,
    "Protect uses per game": lambda g: g["sides"]["net"]["protect"],
    "failed Protects per game": lambda g: g["sides"]["net"]["protect_fail"],
    "Protects that blocked nothing per game": lambda g: g["sides"]["net"]["protect_blocked_nothing"],
    "moves into a Protected target per game": lambda g: g["sides"]["net"]["into_protect"],
    "damage to own ally (targeted) per game": lambda g: g["sides"]["net"]["ally_damage_targeted"],
    "Mega Evolved (share of games)": lambda g: float(bool(g["sides"]["net"]["mega"])),
    "brings exactly slots 0-3 (share)": lambda g: float(set(g["sides"]["net"]["brought"][:4]) == {0, 1, 2, 3}),
    "leads with slots 0 and 1 (share)": lambda g: float(set(g["sides"]["net"]["brought"][:2]) == {0, 1}),
}
M["moves into an immune target per 100 moves"] = None
ci = lambda x: (x.mean(), *np.percentile(x[rng.integers(0, len(x), (10000, len(x)))].mean(1), [2.5, 97.5]))
res = {}
print(f"{'':44}" + "".join(f"{a:>26}" for a in "ABCO") + f"{'O - C':>26}")
for name, f in M.items():
    if f is None: continue
    xs = {a: np.array([f(g) for g in G[a]], float) for a in "ABCO"}; cells = {a: ci(xs[a]) for a in "ABCO"}
    bs = {a: xs[a][rng.integers(0, len(xs[a]), (10000, len(xs[a])))].mean(1) for a in "OC"}; d = bs["O"] - bs["C"]
    res[name] = {a: [float(v) for v in cells[a]] for a in "ABCO"} | {"O-C": [float(xs["O"].mean() - xs["C"].mean()), float(np.percentile(d, 2.5)), float(np.percentile(d, 97.5))]}
    print(f"{name:44}" + "".join(f"{cells[a][0]:8.3f} [{cells[a][1]:5.3f},{cells[a][2]:5.3f}]  " for a in "ABCO") + f"{xs['O'].mean() - xs['C'].mean():+8.3f} [{np.percentile(d, 2.5):+.3f},{np.percentile(d, 97.5):+.3f}]")
mv = {a: sum(g["sides"]["net"]["moves"] for g in G[a]) for a in "ABCO"}; im = {a: sum(g["sides"]["net"]["immune"] for g in G[a]) for a in "ABCO"}
print("immune moves per 100 moves: " + ", ".join(f"{a} {100 * im[a] / mv[a]:.2f}" for a in "ABCO"))
print("brought slot frequency (slot 0..5; teams list members alphabetically, so a flat profile is what position-free choice looks like):")
for a in "ABCO":
    sf = [sum(i in g["sides"]["net"]["brought"] for g in G[a]) / len(G[a]) for i in range(6)]; res.setdefault("slot_freq", {})[a] = sf
    print(f"  {a}: " + " ".join(f"{x:.2f}" for x in sf) + f"   (max - min {max(sf) - min(sf):.2f}; games {len(G[a])})")
Path(sys.argv[1] if len(sys.argv) > 1 else "habits.json").write_text(json.dumps(res, indent=1))
