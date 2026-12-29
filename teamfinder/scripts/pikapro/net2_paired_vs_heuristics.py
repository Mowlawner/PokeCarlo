"""Two Net2 checkpoints vs simple_heuristics on the same unseen pairs and seeds: each one's rate and the PAIRED difference (pairs resampled).
  net2_paired_vs_heuristics.py A.pt B.pt [--games 8] [--pairs 100]      prints B - A     (pikapro venv, repo root)"""
import os, sys
from pathlib import Path
os.environ.setdefault("PIKAPRO_USAGE", str(Path(__file__).resolve().parents[3] / "vendor/pikapro/work/usage/doubles_md_usage.txt"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np, torch, dbl_net2 as N, net2_runtime as R, dbl_pairs as P
g = int(sys.argv[sys.argv.index("--games") + 1]) if "--games" in sys.argv else 8; npairs = int(sys.argv[sys.argv.index("--pairs") + 1]) if "--pairs" in sys.argv else 100
dev = torch.device("cuda" if torch.cuda.is_available() else "cpu"); res = []
for ck in sys.argv[1:3]:
    w, ties, err = R.eval_vs_heuristics(N.load_net2(ck, dev), dev, P.pair_set("hourly")[:npairs], g, 777); res.append(w.mean(1)); m, lo, hi = P.pair_stats(w.mean(1)); print(f"{ck}: {100*m:.1f}% [{100*lo:.1f}, {100*hi:.1f}] ties {ties} errors {err}")
d = res[1] - res[0]; m, lo, hi = P.pair_stats(d); print(f"paired difference (second - first): {100*m:+.1f} [{100*lo:+.1f}, {100*hi:+.1f}] points")
