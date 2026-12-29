"""Engine side of the bridge check for a net (pikapro venv, repo root): 10 games per orientation on each of the 100 hourly pairs vs simple_heuristics, greedy.
  dbl_rich_bridge_engine.py CK.pt OUT.npz [seed]   -> OUT.npz['hourly'] = wins[100, 20] (orientation 0 games first), the layout dbl_diag_bridge_report.py reads."""
import sys
from pathlib import Path
import numpy as np, torch
sys.path.insert(0, str(Path(__file__).resolve().parent))
import dbl_common as C, dbl_pairs as P
dev = "cuda" if torch.cuda.is_available() else "cpu"
net = C.load_net(sys.argv[1], dev); print("net obs kind:", getattr(net, "obs_kind", "?"))
w, ties, err = C.eval_pairs_vs_heuristics(net, dev, P.pair_set("hourly")[:100], 10, int(sys.argv[3]) if len(sys.argv) > 3 else 777)
np.savez(sys.argv[2], hourly=w); print(f"engine: {100 * w.mean():.1f}% ({w.size} games), ties {ties}, env errors {err}")
