"""Showdown-path leak check: the only opponent information the bridge takes from `--opp-team` is O.open_sheet(text). For every lab team and lab opponent,
re-draw every stat spread and nature from the prior, shuffle the block order, and require the open sheet to be identical. Also prints what the sheet contains."""
import json, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent))
import dbl_ots_search_b as O
import lab_rank_b as R

teams, opps = R.load_all(); texts = [t["text"] for t in teams if t["text"]] + [o["text"] for o in opps if o["text"]]; rng = np.random.default_rng(3); pr = O.prior(); bad = 0; n = 0
for tx in texts:
    base = O.open_sheet(tx)
    for _ in range(20):
        blocks = O.split_blocks(tx); nb = []
        for b in blocks:
            sp = pr.get(O.species_key(b)); nb.append(O.with_spread(O.strip_block(b), sp[int(rng.integers(len(sp)))] if sp else ["EVs: 1 HP", "Bold Nature"]))
        rng.shuffle(nb); n += 1; bad += O.open_sheet("\n\n".join(nb)) != base
print(f"{len(texts)} teams, {n} re-drawn variants, {bad} with a different open sheet")
print("sheet lines kept for one block:", [l for l in base[0].split("\n")])
print("leaky lines present in any sheet:", sum(l.startswith(("EVs:", "IVs:")) or l.endswith(" Nature") for t in texts for b in O.open_sheet(t) for l in b.split("\n")))
