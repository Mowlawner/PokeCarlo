"""How often a voluntary switch was legal for the net, and how much probability its policy gave to switching (python with numpy; repo root).
  dbl_rich_switch_prob.py OUT.json LABEL=SWLOG_DIR [LABEL=SWLOG_DIR ...]

Input: the per-decision JSON lines written by dbl_bridge_net.py when DBL_SWITCH_LOG is set (one line per net decision in the Showdown games).
'forced' = no jointly legal choice uses a move (a replacement after a faint): such switches are not voluntary and are left out.
A voluntary-switch-legal decision has a jointly legal choice that switches one slot while the choice can also use a move (n_switch_with_move > 0).
p_switch = the net's probability mass (before argmax) on those choices. CIs: bootstrap over decisions (10,000 draws, seed 9001) - decisions of one game are correlated, so they are a little narrow."""
import json, sys
from pathlib import Path
import numpy as np

rng = np.random.default_rng(9001)
ci = lambda x: (float(x.mean()), *[float(v) for v in np.percentile(x[rng.integers(0, len(x), (4000, len(x)))].mean(1), [2.5, 97.5])])
res = {}
for spec in sys.argv[2:]:
    label, d = spec.split("=", 1)
    rows = [json.loads(l) for f in sorted(Path(d).glob("*.jsonl")) for l in f.read_text(encoding="utf-8").splitlines() if l.strip()]
    nf = [r for r in rows if not r["forced"]]
    legal = [r for r in nf if r["n_switch_with_move"] > 0]
    p = np.array([r["p_switch_nonforced_only"] for r in legal]); legal_flag = np.array([r["n_switch_with_move"] > 0 for r in nf], float)
    pick = np.array([r["picked_switch"] for r in legal], float)
    out = dict(decisions=len(rows), forced_replacements=len(rows) - len(nf), non_forced=len(nf), switch_legal=len(legal), share_switch_legal=ci(legal_flag),
               p_switch_when_legal_mean=ci(p), p_switch_when_legal_median=float(np.median(p)), p_switch_p90=float(np.percentile(p, 90)), p_switch_max=float(p.max()),
               share_p_above_1pct=float((p > .01).mean()), share_p_above_10pct=float((p > .10).mean()), share_p_above_50pct=float((p > .5).mean()), greedy_picked_switch=int(pick.sum()),
               legal_choices_that_switch_share=float(np.mean([r["n_switch_with_move"] / r["n_legal"] for r in legal])))
    res[label] = out
    print(label, json.dumps(out, indent=1))
Path(sys.argv[1]).write_text(json.dumps(res, indent=1))
