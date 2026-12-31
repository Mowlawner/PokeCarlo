"""How the winner picks its four and its leads, next to our bot's choice (pikapro venv, repo root; validation pairs only).
  dbl_bring_compare.py WINNER.pt BOT_PREVIEW.json OUT.json
The net decides team preview in one forward pass: the policy head's mask at preview allows the 360 ordered picks of 4 of its 6 (joint index 2209 + rank; the first two of the four lead, the last two stay in the back), and the choice
is the argmax. Inputs at that moment: its own six (exact sets), the foe's six species (ids; sheet hidden), zeroed memory. Compared with the order our bot's preview gave for the same two teams."""
import json, os, sys, itertools
from pathlib import Path
os.environ.setdefault("PIKAPRO_USAGE", str(Path(__file__).resolve().parents[3] / "vendor/pikapro/work/usage/doubles_md_usage.txt"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np, torch, pikapro
import dbl_pairs as P, stage_b_rollout as SB, dbl_playout as D, dbl_probe_b as PB
W, _ = SB.load_b(sys.argv[1], "cpu"); bot = json.loads(Path(sys.argv[2]).read_text()); pool = {t["id"]: t["text"] for t in P.load_pool()}; perms = list(itertools.permutations(range(1, 7), 4)); rows = []
for key, order in bot.items():
    n, b = key.split("|"); bt = pikapro.Battle(D.FMT, [pool[n], pool[b]], 5, log=True); st = D.Seat(bt, 0, "richer", pool[n], view="real"); pil = PB.Pilot(W, 1, True, 0)
    pr, v = pil.peek(np.array([0]), st.s.obs[None], st.s.mask[None], st.res[None]); pr = pr[0]; m = st.s.mask
    legal = np.flatnonzero(m[2209:]); assert len(legal) == 360
    a = 2209 + int(np.argmax(np.where(m[2209:], pr[2209:], -1))); mine = perms[a - 2209]; theirs = tuple(int(c) for c in order.split()[-1]); sp = np.sort(pr[2209:])[::-1]
    rows.append(dict(key=key, net=list(mine), bot=list(theirs), same_four=set(mine) == set(theirs), same_leads=set(mine[:2]) == set(theirs[:2]), same_order=mine == theirs, p_top=float(sp[0]), entropy=float(-(pr[2209:][pr[2209:] > 0] * np.log(pr[2209:][pr[2209:] > 0])).sum())))
res = dict(n=len(rows), same_four=float(np.mean([r["same_four"] for r in rows])), same_leads=float(np.mean([r["same_leads"] for r in rows])), same_order=float(np.mean([r["same_order"] for r in rows])),
           overlap_mean=float(np.mean([len(set(r["net"]) & set(r["bot"])) for r in rows])), net_top_prob_mean=float(np.mean([r["p_top"] for r in rows])), net_entropy_mean=float(np.mean([r["entropy"] for r in rows])), rows=rows)
Path(sys.argv[3]).write_text(json.dumps(res, indent=1)); print({k: v for k, v in res.items() if k != "rows"})
