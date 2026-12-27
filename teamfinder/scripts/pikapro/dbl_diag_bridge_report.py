"""Diagnosis 2026-12-27: compare the bridge run (dbl_diag_bridge.py) with the engine run of the same net, opponent and pairs.

  dbl_diag_bridge_report.py BRIDGE.json[,BRIDGE2.json] ENGINE.npz   (any python with numpy; run from the repo root)

ENGINE.npz: recheck_NN.npz from dbl_diag_recheck.py (wins[pair, 20]: 10 games of orientation 0 then 10 of orientation 1)."""
import json, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent))
import dbl_pairs as P

rows = [r for f in sys.argv[1].split(",") for r in json.loads(Path(f).read_text())]; eng = np.load(sys.argv[2])["hourly"]; n = eng.shape[0]
g = eng.shape[1] // 2
b = np.zeros((n, 2, 2)); bg = np.zeros((n, 2, 2))
for r in rows:
    d = 0 if r["dir"] == "net_challenges" else 1; b[r["pair"], r["orient"], d] += r["wins"]; bg[r["pair"], r["orient"], d] += r["games"]
br = b.sum((1, 2)) / bg.sum((1, 2)); er = eng.mean(1)
diff = br - er; m, lo, hi = P.pair_stats(diff)
print(f"pairs {n}: bridge {100 * br.mean():.1f}% ({int(bg.sum())} games) | engine {100 * er.mean():.1f}% ({eng.size} games)")
print(f"paired difference bridge - engine per pair: {100 * m:+.1f} points [{100 * lo:+.1f}, {100 * hi:+.1f}] (pair-resampled)")
for o in (0, 1):
    print(f"orientation {o}: bridge {100 * b[:, o].sum() / bg[:, o].sum():.1f}% | engine {100 * eng[:, o * g:(o + 1) * g].mean():.1f}%")
for d, name in ((0, "net challenges"), (1, "heuristics challenges")):
    print(f"{name}: bridge {100 * b[:, :, d].sum() / bg[:, :, d].sum():.1f}%")
print("problems:", {k: sum(r.get(k, 0) for r in rows) for k in ("invalid", "unavailable", "fallbacks", "unfinished")}, "failed jobs", sum("error" in r for r in rows))
turns = [t for r in rows for t in r.get("turns", [])]; print(f"mean game length through the bridge: {np.mean(turns):.1f} turns ({len(turns)} games)")
