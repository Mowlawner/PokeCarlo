"""RICH-observation parity (doubles): the same check as obs_parity_doubles.py, for the observation named by the 2nd argument (default "rich"),
plus the NAMES of the columns that differ and whether they are in the basic block or the new one. Usage: obs_parity_rich.py N_EPISODES [rich|basic]
(Original doc:) DOUBLES version of obs_parity.py (Reg M-D VGC). Does the net see, through a ChannelSession on a server's text, what it saw in training (VecEnv)?
(pikapro venv; run from the repo root:  obs_parity_doubles.py N_EPISODES)

For random pairs of proven teams it plays random games in a `VecEnv(..., record=True)` with the training options (observation basic,
joint masks), stores every decision's observation and mask for both players, then replays the recorded choices through
`pikapro.Battle`, feeds each side's Showdown channel text (`Battle.log(side)`) to a `ChannelSession`, and compares observation and mask at every decision.
"""
import json, sys
from pathlib import Path

import numpy as np
import pikapro
import pikapro.rl as rl

import random
FORMAT = "championsvgc"; PLAY = "gen9championsvgc2026regmd"
pool = json.loads(Path("teamfinder/data/runs/pikapro_doubles/pool.json").read_text(encoding="utf-8"))
total = int(sys.argv[1]) if len(sys.argv) > 1 else 150
rr = random.Random(77); names = [f"pair{i}" for i in range(total)]; episodes = 1
rows = []
DEBUG = len(sys.argv) > 4
KIND = sys.argv[2] if len(sys.argv) > 2 else "rich"
col_miss = {}; COLS = None
# optional 3rd argument: a checkpoint. Then every compared decision also gets the net's greedy action from the training-env observation and from the Showdown-path one.
CK = sys.argv[3] if len(sys.argv) > 3 else None
NET = None
if CK:
    sys.path.insert(0, str(Path(__file__).resolve().parent)); import torch, dbl_common as C; NET = C.load_net(CK, "cpu")
act_stats = {"compared": 0, "action_differs": 0, "action_differs_on_equal_obs": 0}
def greedy(o, m):
    with torch.no_grad():
        mm = torch.as_tensor(np.asarray(m)).bool()[None]; d, _ = NET(torch.as_tensor(np.asarray(o), dtype=torch.float32)[None], mm | ~mm.any(-1, keepdim=True)); return int(d.probs.argmax(-1))
for nm in names:
    ta, tb = rr.sample(pool, 2)
    env = rl.VecEnv(FORMAT, n=1, threads=1, seed=11, teams=[(ta["text"], tb["text"])], opponent="external", observation=KIND, masks="joint",
                    reward="ko", max_turns=100, record=True)
    rng = np.random.default_rng(3)
    COLS = list(env.observation["columns"])
    stats = {"team": nm, "episodes": 0, "decisions": 0, "obs_mismatch": 0, "mask_mismatch": 0, "max_abs_diff": 0.0, "unknown_lines": 0, "replay_failed": 0}
    for ep in range(episodes):
        step = env.reset(seed=100 + ep)
        trail = {0: [], 1: []}
        done = False
        while not done:
            for p in (0, 1):
                if step.needs_action[0, p]:
                    trail[p].append((step.obs[0, p].copy(), step.masks[0, p].copy()))
            step = env.step(env.sample_actions(rng, players=[0, 1])[:, :, 0])
            done = bool(step.terminated[0] or step.truncated[0])
        rec = env.record(0)
        stats["episodes"] += 1
        try:
            b = pikapro.Battle(FORMAT, [rec["teams"][0], rec["teams"][1]], seed=rec["seed"])
        except Exception as e:
            stats["replay_failed"] += 1; continue
        queues = {0: [c for s, c in rec["choices"] if s == 0], 1: [c for s, c in rec["choices"] if s == 1]}
        sess = [rl.ChannelSession(PLAY, username=f"P{s}", observation=KIND, masks="joint", team=rec["teams"][s]) for s in (0, 1)]
        seen = [0, 0]; k = [0, 0]; fed_req = [False, False]
        def feed_new():
            for s in (0, 1):
                if not b.over and b.request_kind(s) != "wait" and not fed_req[s]:
                    sess[s].feed("|request|" + b.request_json(s)); fed_req[s] = True; newreq = True
                else:
                    newreq = False
                lines = b.log("p1" if s == 0 else "p2")
                for ln in lines[seen[s]:]:
                    sess[s].feed(ln)
                seen[s] = len(lines)
                if newreq and not sess[s].needs_action and DEBUG: print('SKIP side', s, 'kind', b.request_kind(s), 'sesskind', sess[s].request_kind, flush=True)
                if newreq and sess[s].needs_action and k[s] < len(trail[s]):
                    o, m = trail[s][k[s]]
                    so, sm = np.asarray(sess[s].obs), np.asarray(sess[s].mask)
                    stats["decisions"] += 1
                    if so.shape != o.shape or not np.allclose(so, o, atol=1e-6):
                        stats["obs_mismatch"] += 1
                        if so.shape == o.shape:
                            for ci in np.nonzero(~np.isclose(so, o, atol=1e-6))[0]: col_miss[COLS[ci]] = col_miss.get(COLS[ci], 0) + 1
                        if DEBUG and stats["obs_mismatch"] <= 6:
                            print("OBS", ep, "side", s, "decision", k[s], "kind", b.request_kind(s), "idx", np.nonzero(~np.isclose(so, o, atol=1e-6))[0][:12].tolist(), flush=True)
                        if so.shape == o.shape:
                            stats["max_abs_diff"] = max(stats["max_abs_diff"], float(np.abs(so - o).max()))
                    if NET is not None and so.shape == o.shape:
                        act_stats["compared"] += 1; same_obs = bool(np.allclose(so, o, atol=1e-6)); differs = greedy(so, sm) != greedy(o, m)
                        act_stats["action_differs"] += int(differs); act_stats["action_differs_on_equal_obs"] += int(differs and same_obs)
                    if not np.array_equal(sm, m):
                        stats["mask_mismatch"] += 1
                        if DEBUG and stats["mask_mismatch"] <= 6:
                            print("BATTLE legal", b.legal_actions(s), "turn", b.turn, "req", b.request_json(s)[:0]); print("MASK", ep, "side", s, "decision", k[s], "kind", b.request_kind(s), "sess", np.nonzero(sm)[0].tolist(), "env", np.nonzero(m)[0].tolist(), flush=True)
                    k[s] += 1
        feed_new()
        guard = 0
        while not b.over and guard < 500:
            guard += 1
            for s in (0, 1):
                if b.legal_actions(s) and queues[s]:
                    b.submit(s, queues[s].pop(0)); fed_req[s] = False
                    feed_new()
        if DEBUG: print("EP", ep, "agent_side", rec["agent_side"], "teams_eq", rec["teams"][0]==rec["teams"][1], "leftover", len(queues[0]), len(queues[1]), "over", b.over, "turn", b.turn, "trail", len(trail[0]), len(trail[1]), "used", k, "recturn?", len(rec["choices"]), flush=True)
        stats["unknown_lines"] += sum(int(x.unknown_count) for x in sess)
    rows.append(stats)
    if rows[-1]["decisions"] and (len(rows) % 25 == 0): print(len(rows), "pairs", flush=True)
tot = {k: sum(r[k] for r in rows) for k in ("episodes", "decisions", "obs_mismatch", "mask_mismatch", "unknown_lines", "replay_failed")}
tot["max_abs_diff"] = max(r["max_abs_diff"] for r in rows); tot["kind"] = KIND; tot["actions"] = act_stats
tot["columns_that_differ"] = dict(sorted(col_miss.items(), key=lambda kv: -kv[1])[:40]); print("TOTAL", tot, flush=True)
Path("teamfinder/data/runs/pikapro_doubles/obs_parity_%s%s.json" % (KIND, "_actions" if CK else "") + "").write_text(json.dumps(tot))
