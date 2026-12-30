"""Does Net 2 see the same position the same way in the stage (b) self-play path and in the live-play path? (pikapro venv, repo root)

  dbl_stageb_parity.py CHECKPOINT.pt [--games 150] [--seed 11] [--out FILE.json] [--view real|human]

Self-play path: stage_b_rollout.Rollout (the training code: lock-step seats, incremental session feed, memory kept by the actor, last-move-result window kept by the seat), the net playing both seats,
no identity hiding (hiding is a training-time noise, off in play). Every decision's inputs (observation, legal mask, res, memory, previous action) and its action are recorded.
Live-play path, rebuilt independently for the SAME positions: the recorded choices are replayed on a fresh engine battle; at each decision a brand-new session is fed the player's whole log so far plus
the preview request and the current request (what a Showdown client holds when its turn comes: dbl_playout.Seat's warm path), the last-move-result window is cut from the log lines since the previous
decision, and the memory/previous-action inputs are rebuilt from those fresh observations and the recorded choices. Then Net 2's top choice is computed from both sets of inputs and compared.
(That Showdown's own text equals the engine's was checked earlier: 1,000 random games, winners and logs; the bot evaluation through the real server uses the same session code.)"""
import json, os, sys, time
from pathlib import Path
os.environ.setdefault("PIKAPRO_USAGE", str(Path(__file__).resolve().parents[3] / "vendor/pikapro/work/usage/doubles_md_usage.txt"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np, torch
import pikapro
from pikapro import Battle
import dbl_common as C, dbl_playout as DP, net2_runtime as R, stage_b_rollout as SB, human_convert as H

a = sys.argv; ck = a[1]; ngames = int(a[a.index("--games") + 1]) if "--games" in a else 150; seed = int(a[a.index("--seed") + 1]) if "--seed" in a else 11
outf = a[a.index("--out") + 1] if "--out" in a else None; view = a[a.index("--view") + 1] if "--view" in a else "real"
dev = torch.device("cuda" if torch.cuda.is_available() else "cpu"); net, _ = SB.load_b(ck, dev)
texts, _ = SB.team_variants_b(3000, seed)
ro = SB.Rollout(net, dev, texts, conc=96, view=view, seed=seed, shares=(1, 0, 0, 0), hide_ids=False, record=True); t0 = time.time()
while len(ro.records) < ngames: ro.run(1500)
recs = ro.records[:ngames]; print(f"self-play path: {len(recs)} games, {sum(len(g['ta']) + len(g['tb']) for g in recs)} decisions in {time.time() - t0:.0f} s")


def policy(x, ids, mem, prev, mask, res):
    T = lambda z, dt=None: torch.as_tensor(np.asarray(z), dtype=dt).to(dev); m = T(mask, torch.bool); m = m | ~m.any(-1, keepdim=True)
    kw = dict(res=T(res, torch.float32)) if getattr(net, "use_res", False) else {}
    with torch.no_grad(): d, v = net(T(x), T(ids, torch.long), T(mem), T(prev, torch.long), m, **kw)
    return d.probs.cpu().numpy(), v.cpu().numpy()


rows = []; skipped = 0
for gi, g in enumerate(recs):
    teams = g["teams"]; side_recs = {g["aside"]: g["ta"], 1 - g["aside"]: g["tb"]}
    bt = Battle(C.FORMAT, list(teams), g["seed"], log=True); idx = {0: 0, 1: 0}; last_ev = {0: 0, 1: 0}; mem = {s: [np.zeros(R.MEM, np.float32), np.zeros(R.MEM, np.float32), np.full(2, -1, np.int64)] for s in (0, 1)}; ok = True; got = []
    for _ in range(600):
        if bt.over or all(idx[s] >= len(side_recs[s]) for s in (0, 1)): break
        progressed = False
        for side in (0, 1):
            if bt.over or idx[side] >= len(side_recs[side]) or bt.request_kind(side) == "wait": continue
            d = side_recs[side][idx[side]]
            seat = DP.Seat(bt, side, "richer", teams[side], view=view)                          # a fresh session fed the whole log so far + the requests
            if not seat.s.needs_action: continue
            obs = np.array(seat.s.obs, np.float32); mask = np.array(seat.s.mask, bool); me = "p1" if side == 0 else "p2"
            res = H.window_results(bt.log(side, start=last_ev[side]), me); last_ev[side] = bt.event_count
            m1, m2, pa = mem[side]; x, ids = R.split_ids(obs[None])
            got.append(dict(obs_equal=bool(np.allclose(obs, d["obs"], atol=1e-2)), obs_cols=int((np.abs(obs - d["obs"]) > 1e-2).sum()), cols=np.flatnonzero(np.abs(obs - d["obs"]) > 1e-2).tolist(), mask_equal=bool((mask == d["mask"]).all()), res_equal=bool((res == d["res"]).all()), kind=d["kind"], turn=d["turn"],
                            fresh=(x[0], ids[0], np.concatenate([m1, m2]), pa.copy(), mask, res), rec=(d["xf"], d["idf"], d["memf"], d["prevf"], d["mask"], d["res"]), a_rec=d["act"]))
            try: bt.submit(side, bt.parse_choice(side, d["txt"]))
            except Exception: ok = False; break
            m2.__setitem__(slice(None), m1); m1[:] = R.mem_of(obs[None])[0]; s0, s1 = R.slots_of([d["act"]]); pa[0], pa[1] = s0[0], s1[0]
            idx[side] += 1; progressed = True
        if not ok or not progressed: break
    if not ok: skipped += 1; continue
    rows += got
n = len(rows); print(f"decisions rebuilt: {n} (games skipped: {skipped})")
fr = [np.stack([r["fresh"][i] for r in rows]) for i in range(6)]; rc = [np.stack([r["rec"][i] for r in rows]) for i in range(6)]
pf, vf = policy(*fr); pr, vr = policy(*rc); top = pf.argmax(1) == pr.argmax(1); kinds = np.array([r["kind"] for r in rows])
res = dict(checkpoint=ck, view=view, games=len(recs) - skipped, decisions=n, top1_agree=float(top.mean()), obs_equal=float(np.mean([r["obs_equal"] for r in rows])), mask_equal=float(np.mean([r["mask_equal"] for r in rows])),
           res_equal=float(np.mean([r["res_equal"] for r in rows])), policy_tv_mean=float((0.5 * np.abs(pf - pr).sum(1)).mean()), value_abs_diff=float(np.abs(vf - vr).mean()),
           top1_agree_by_kind={k: dict(n=int((kinds == k).sum()), agree=float(top[kinds == k].mean())) for k in sorted(set(kinds))},
           sampled_action_is_top_of_rebuilt=float(np.mean(pf.argmax(1) == np.array([r["a_rec"] for r in rows]))), obs_columns_differing_per_unequal=float(np.mean([r["obs_cols"] for r in rows if not r["obs_equal"]])) if not all(r["obs_equal"] for r in rows) else 0.0)
import collections
cc = collections.Counter(c for r in rows for c in r["cols"]); res["differing_columns_top"] = [(int(c), n_) for c, n_ in cc.most_common(8)]
print(json.dumps(res, indent=1))
if outf: Path(outf).write_text(json.dumps(res, indent=1))
