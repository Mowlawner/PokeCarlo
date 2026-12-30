"""A Net2 checkpoint (greedy, with memory) vs the built-in simple_heuristics on the unseen (hourly) team pairs: pair-resampled win rate.
  net2_vs_heuristics.py CHECKPOINT.pt [--games 10] [--pairs 100]      (pikapro venv, repo root)"""
import os, sys
from pathlib import Path
os.environ.setdefault("PIKAPRO_USAGE", str(Path(__file__).resolve().parents[3] / "vendor/pikapro/work/usage/doubles_md_usage.txt"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import torch, dbl_net2 as N, net2_runtime as R, dbl_pairs as P
g = int(sys.argv[sys.argv.index("--games") + 1]) if "--games" in sys.argv else 10; npairs = int(sys.argv[sys.argv.index("--pairs") + 1]) if "--pairs" in sys.argv else 100
dev = torch.device("cuda" if torch.cuda.is_available() else "cpu"); net = N.load_net2(sys.argv[1], dev)
sample = "--sample" in sys.argv
w, ties, err = R.eval_vs_heuristics(net, dev, P.pair_set("hourly")[:npairs], g, 777, greedy=not sample); m, lo, hi = P.pair_stats(w.mean(1))
print("sampling" if sample else "greedy", f"vs simple_heuristics on {npairs} unseen pairs, {w.size} games: {100*m:.1f}% [{100*lo:.1f}, {100*hi:.1f}] ties {ties} errors {err}")
if "--out" in sys.argv:
    import json; from pathlib import Path; Path(sys.argv[sys.argv.index("--out") + 1]).write_text(json.dumps(dict(checkpoint=sys.argv[1], games=int(w.size), win_rate=m, ci95=[lo, hi], per_pair=[float(x) for x in w.mean(1)], ties=ties, errors=err)))
