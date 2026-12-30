"""Paired difference of two evaluations on the same team pairs (stdlib + numpy): the per-pair win rates of A and B (JSON files with `per_pair`), resampling PAIRS.
  dbl_paired_report.py A.json B.json [C.json ...]      prints B - A (and C - A, ...)"""
import json, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent))
import dbl_pairs as P
A = json.loads(Path(sys.argv[1]).read_text()); a = np.array(A["per_pair"])
print(f"A = {sys.argv[1]}: {100 * a.mean():.1f}%")
for f in sys.argv[2:]:
    B = json.loads(Path(f).read_text()); b = np.array(B["per_pair"]); m, lo, hi = P.pair_stats(b - a)
    print(f"{f}: {100 * b.mean():.1f}%  paired difference from A: {100 * m:+.1f} [{100 * lo:+.1f}, {100 * hi:+.1f}] points")
