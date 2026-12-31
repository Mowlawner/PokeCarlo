"""Winner vs the overnight net against simple_heuristics on the 100 unseen hourly pairs, paired by pair (pikapro venv, repo root).
  stage_b_vs_overnight_heur.py WINNER.pt OUT.json
The winner plays through the text channel (the code that trained it; real stats, greedy), 40 games per pair and side (5 seeds x 8), the overnight net (stateless, rich observation) through the native environment, 40 games per pair and side."""
import json, os, sys
from pathlib import Path
os.environ.setdefault("PIKAPRO_USAGE", str(Path(__file__).resolve().parents[3] / "vendor/pikapro/work/usage/doubles_md_usage.txt"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np, torch
import dbl_pairs as P, dbl_common as C, stage_b_rollout as SB, dbl_seat_eval as DS
REPO = Path(__file__).resolve().parents[3]; dev = torch.device("cuda" if torch.cuda.is_available() else "cpu"); pairs = P.pair_set("hourly")[:100]
w, _ = SB.load_b(sys.argv[1], dev); per = []
for seed in range(777, 782): per.append(DS.play(w, dev, "real", pairs, 8, seed, conc=400, greedy=True, log=lambda *x: None)[0].mean(1))
pw = np.mean(per, 0)
o = C.load_net(str(REPO / "vendor/pikapro/work/rich_overnight/final_ema.pt"), dev); wo, ties, err = C.eval_pairs_vs_heuristics(o, dev, pairs, 40, 4711); po = wo.mean(1)
d = pw - po; m, lo, hi = P.pair_stats(d); mw, lw, hw = P.pair_stats(pw); mo, lo_, ho = P.pair_stats(po)
r = dict(winner=[mw, lw, hw], overnight=[mo, lo_, ho], paired=[m, lo, hi], overnight_ties=int(ties), overnight_errors=int(err)); Path(sys.argv[2]).write_text(json.dumps(r, indent=1))
print(f"vs simple_heuristics, 100 unseen pairs: winner {100*mw:.1f}% [{100*lw:.1f}, {100*hw:.1f}] (text path, 8,000 games), overnight {100*mo:.1f}% [{100*lo_:.1f}, {100*ho:.1f}] (native, 8,000 games), paired {100*m:+.1f} [{100*lo:+.1f}, {100*hi:+.1f}]")
