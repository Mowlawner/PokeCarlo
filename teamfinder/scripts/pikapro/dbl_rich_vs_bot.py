"""A, B, C and O (the 8-hour overnight rich run) against our bot: win rate with pair-resampled 95% CIs on the 100 unseen pairs (bot_final.json, 800 games each) and on the 100 training pairs (800 games each),
and paired differences (any python with numpy; repo root). Same teams, same orientations, same bot, for all three nets."""
import json, sys
from pathlib import Path
import numpy as np

REPO = Path(__file__).resolve().parents[3]; MAIN = REPO.parent / "PokeCarlo"
F = {("unseen", "A"): MAIN / "vendor/pikapro/work/short_A/bot_final.json", ("unseen", "B"): MAIN / "vendor/pikapro/work/short_B/bot_final.json", ("unseen", "C"): REPO / "vendor/pikapro/work/short_C_rich/bot_final.json",
     ("train", "A"): REPO / "vendor/pikapro/work/short_C_rich/bot/A_train.json", ("train", "B"): REPO / "vendor/pikapro/work/short_C_rich/bot/B_train.json", ("train", "C"): REPO / "vendor/pikapro/work/short_C_rich/bot/C_train.json",
     ("unseen", "O"): REPO / "vendor/pikapro/work/rich_overnight/bot/O_unseen.json", ("train", "O"): REPO / "vendor/pikapro/work/rich_overnight/bot/O_train.json"}
rng = np.random.default_rng(9001); B = rng.integers(0, 100, (10000, 100))
ci = lambda x: (float(x.mean()), float(np.percentile(x[B].mean(1), 2.5)), float(np.percentile(x[B].mean(1), 97.5)))
pc = lambda x: f"{100 * x:5.1f}"
out = {}
for split in ("unseen", "train"):
    r = {}
    for a in "ABCO":
        if not F[(split, a)].exists(): continue
        w = np.zeros(100); g = np.zeros(100)
        for x in json.loads(F[(split, a)].read_text()): w[x["pair"]] += x["wins"]; g[x["pair"]] += x["games"]
        r[a] = (w / np.maximum(g, 1), int(g.sum()))
    for a, (v, n) in r.items(): m, lo, hi = ci(v); print(f"{split:7} {a}: {pc(m)} [{pc(lo)}, {pc(hi)}]  ({n} games, wins {int(round(v.mean() * n))})"); out[f"{split}/{a}"] = [m, lo, hi, n]
    for x, y in (("O", "A"), ("O", "C"), ("O", "B"), ("C", "A"), ("C", "B"), ("A", "B")):
        if x in r and y in r: m, lo, hi = ci(r[x][0] - r[y][0]); print(f"{split:7} {x} - {y}: {100 * m:+.1f} [{100 * lo:+.1f}, {100 * hi:+.1f}] points (paired by pair)"); out[f"{split}/{x}-{y}"] = [m, lo, hi]
Path(sys.argv[1] if len(sys.argv) > 1 else "vs_bot.json").write_text(json.dumps(out, indent=1))
