"""Net vs simple_heuristics on team pairs (engine only, pikapro venv): dbl_heur_eval.py CK.pt PAIR_SET GAMES_PER_ORIENTATION OUT.json [seed]"""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import dbl_common as C, dbl_pairs as P
ck, ps, g, out = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]; seed = int(sys.argv[5]) if len(sys.argv) > 5 else 4242
import torch
dev = "cuda" if torch.cuda.is_available() else "cpu"
net = C.load_net(ck, dev); pairs = P.pair_set(ps)
w, ties, err = C.eval_pairs_vs_heuristics(net, dev, pairs, g, seed)
Path(out).write_text(json.dumps({"pair_rates": [float(x) for x in w.mean(1)], "games": int(w.size), "ties": ties, "errors": err, "pair_set": ps}), encoding="utf-8")
m, lo, hi = P.pair_stats(w.mean(1)); print(f"{ps}: net vs simple_heuristics {100*m:.1f}% [{100*lo:.1f}, {100*hi:.1f}] ({len(pairs)} pairs, {w.size} games, ties {ties}, errors {err})")
