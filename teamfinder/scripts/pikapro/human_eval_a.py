"""Held-out human-game metrics of any Net2 checkpoint (stage a or b): match with the human choice (overall, on switches), switch rate vs the human rate, opponent-move accuracy, each
against the most-common-choice baselines computed on the training games. Same split as human_train_a.py (game hash % 20 == 0 is the test set).
  human_eval_a.py CHECKPOINT.pt DATA_DIR [DATA_DIR ...] [--out OUT.json]     (pikapro venv, repo root)"""
import json, sys
from pathlib import Path
import torch
sys.path.insert(0, str(Path(__file__).resolve().parent))
import human_train_a as H, dbl_net2 as N
args = [a for a in sys.argv[1:] if not a.startswith("--")]; ck, dirs = args[0], args[1:]
dev = torch.device("cuda" if torch.cuda.is_available() else "cpu")
D = H.load_data(dirs); tr, ho, va = H.split(D); freq, ofreq = H.freqs(D, tr); net = N.load_net2(ck, dev)
m = H.evaluate(net, D, ho, dev, H.preview_orders(), freq, ofreq); print(json.dumps(m, indent=1))
if "--out" in sys.argv: Path(sys.argv[sys.argv.index("--out") + 1]).write_text(json.dumps(m, indent=1))
