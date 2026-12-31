"""DOUBLES version of bridge_net.py (Reg M-D VGC, joint masks over 2,569 choices, bring 4). Plays a checkpoint on a local Showdown server.

  bridge_net.py --checkpoint final.pt --team TEAM.txt --user NAME --mode challenge|accept --opponent BOT --games N --out result.json

mode `challenge`: this client challenges BOT (N games, one at a time); `accept`: it accepts BOT's challenges.
The handler checks the observation shape and finiteness and that the mask is not empty; the server's own verdicts (invalid / unavailable
choices, fallbacks, unfinished battles) are written to the result file. (The singles version's mask-vs-request comparison is not ported.)
"""
import argparse, asyncio, json, logging, os, sys, time
from pathlib import Path

import numpy as np
import torch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import agent_net                                                                  # noqa: E402
from pikapro.rl import ChannelSession                                            # noqa: E402
from pikapro.showdown import SessionHandler, ShowdownClient                      # noqa: E402
from pikapro.showdown.handlers import _deciding                                  # noqa: E402

FORMAT = "gen9championsvgc2026regmd"
OBS, ACTIONS = 1688, 2569


class CheckedHandler(SessionHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.win = {}; self.cur_res = None
        self.diag = {"decisions": 0, "preview_decisions": 0, "obs_shape_bad": 0, "obs_nonfinite": 0, "mask_empty": 0,
                     "mask_vs_request_mismatch": 0, "examples": [], "illegal_mask_actions": 0}

    def feed(self, room, lines):
        ok = super().feed(room, lines)
        self.win.setdefault(room.id, []).extend(x for x in lines if not x.startswith("|request|"))      # the room's lines since the net's last decision (the last-move-result input)
        if getattr(self, "debug", False):
            try:
                st = room.state
                print("FEED", room.id[-6:], [l[:30] for l in lines][:3], "n", len(lines), "can_act", ok, "needs_action", st.needs_action,
                      "finished", st.finished, "turn", room.turn, "requests", room.requests, flush=True)
            except Exception as e:
                import traceback; open("teamfinder/data/runs/pikapro_bridge/feeddebug.txt", "a").write(traceback.format_exc())
        return ok

    async def choose(self, rooms):
        d = self.diag
        try:
            self._check(rooms)
        except Exception as e:                      # a bug in the check must not change play
            import traceback; traceback.print_exc()
            d["check_errors"] = d.get("check_errors", 0) + 1
        if len(rooms) == 1 and rooms[0].side:
            import human_convert as _H
            self.cur_res = _H.window_results(self.win.get(rooms[0].id, []), rooms[0].side)
        out = await super().choose(rooms)
        for r_ in rooms: self.win[r_.id] = []
        if getattr(self, "debug", False):
            print("CHOOSE", [r.id[-6:] for r in rooms], [_deciding(r) for r in rooms], "->", out, flush=True)
        return out

    def _check(self, rooms):
        d = self.diag
        for room in rooms:
            if not _deciding(room):
                continue
            s = room.state
            obs, mask = np.asarray(s.obs), np.asarray(s.mask)
            d["decisions"] += 1
            if obs.shape[-1] != getattr(self, "obs_size", OBS) or mask.shape[-1] != ACTIONS:
                d["obs_shape_bad"] += 1
            if not np.isfinite(obs).all():
                d["obs_nonfinite"] += 1
            if not mask.any():
                d["mask_empty"] += 1


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--checkpoint", required=True); ap.add_argument("--team", required=True); ap.add_argument("--user", required=True)
    ap.add_argument("--mode", choices=["challenge", "accept"], required=True); ap.add_argument("--opponent", required=True)
    ap.add_argument("--games", type=int, default=10); ap.add_argument("--concurrent", type=int, default=1)
    ap.add_argument("--out", required=True); ap.add_argument("--random", action="store_true", help="play the 'random' built-in instead of the net")
    ap.add_argument("--builtin", default=None, help="play a built-in policy by name instead of the net")
    ap.add_argument("--preview-order", default=None, help="'/team 3412': at team preview play this bring and lead order (our bot's choice) instead of the net's own; the net plays the rest")
    a = ap.parse_args()
    torch.set_num_threads(1)
    ck = torch.load(a.checkpoint, map_location="cpu", weights_only=False) if not a.builtin else None
    hidden = (ck.get("args") or {}).get("hidden", 256) if ck else 256
    net2 = bool(ck) and "obs_size" in ck                  # a Net2 checkpoint (stage a / b): richer observation, memory, identity embeddings
    if net2:
        import dbl_net2, net2_runtime
        net = dbl_net2.load_net2(a.checkpoint); obs_size, obs_kind = int(ck["obs_size"]), "richer"; actor = net2_runtime.Actor(net, 1, torch.device("cpu"))
        os.environ.setdefault("PIKAPRO_USAGE", str(Path(__file__).resolve().parents[3] / "vendor/pikapro/work/usage/doubles_md_usage.txt"))
    else:
        first = next(v for k, v in ck["model"].items() if v.ndim == 2) if ck else None   # the first layer's width says which observation the net was trained on
        obs_size = int(first.shape[-1]) if ck else OBS; obs_kind = "basic" if obs_size == OBS else (ck.get("args") or {}).get("obs", "rich")
        net = agent_net.load(a.checkpoint, obs_size, ACTIONS, hidden) if not a.builtin else None
    CheckedHandler.obs_size = obs_size

    sample = bool(os.environ.get("DBL_SAMPLE"))          # diagnosis only: sample from the policy instead of the argmax (default: greedy)

    swlog = os.environ.get("DBL_SWITCH_LOG")             # diagnosis only (opt-in): one JSON line per decision with the switch legality and the net's probability mass on switches
    swfile = open(f"{swlog}.{os.getpid()}.jsonl", "a", encoding="utf-8") if swlog else None
    SLOT, SW0, SW1 = 47, 40, 46                          # per-slot action space: 40 moves (4 x gimmick x 5 targets), 6 switches (40..45), pass (46); joint = slot0 * 47 + slot1 below 2209

    def log_switch(m, probs, pick):
        J = SLOT * SLOT; legal = torch.nonzero(m[:J]).flatten()
        if legal.numel() == 0: return                    # team preview
        a0, a1 = legal // SLOT, legal % SLOT
        has_move = ((a0 < SW0) | (a1 < SW0)); sw = (((a0 >= SW0) & (a0 < SW1)) | ((a1 >= SW0) & (a1 < SW1)))
        p = probs[legal]; pk = int(pick)
        swfile.write(json.dumps({"forced": not bool(has_move.any()), "n_legal": int(legal.numel()), "n_switch_legal": int(sw.sum()), "p_switch": float(p[sw].sum()),
                                 "p_switch_nonforced_only": float(p[sw & has_move].sum()), "n_switch_with_move": int((sw & has_move).sum()), "picked_switch": bool(pk < J and (pk // SLOT in range(SW0, SW1) or pk % SLOT in range(SW0, SW1)))}) + "\n"); swfile.flush()

    def policy(obs, mask):
        if net2:                                          # one game at a time per process: the memory restarts at team preview (no joint-move choice is legal there)
            mk = np.asarray(mask).astype(bool)[None]
            if not mk[0, :SLOT * SLOT].any(): actor.reset(np.array([0]))
            res_ = None if handler.cur_res is None else np.asarray(handler.cur_res, np.float32)[None]
            r = actor.act(np.array([0]), np.asarray(obs, np.float32)[None], mk, greedy=not sample, res=res_); pick = int(r["a"][0])
            if a.preview_order and not mk[0, :SLOT * SLOT].any():           # team preview: the order of the 4 own Pokemon (first two lead); index = 2209 + rank among the 360 ordered picks (lexicographic)
                import itertools
                digs = tuple(int(c) for c in a.preview_order.split()[-1]); idx = 2209 + list(itertools.permutations(range(1, 7), 4)).index(digs)
                if mk[0, idx]: pick = idx; handler.diag["preview_forced"] = handler.diag.get("preview_forced", 0) + 1
                else: handler.diag["preview_forced_illegal"] = handler.diag.get("preview_forced_illegal", 0) + 1
            return pick
        with torch.no_grad():
            m = torch.as_tensor(np.asarray(mask)).bool()[None]
            dist, _ = net(torch.as_tensor(np.asarray(obs), dtype=torch.float32)[None], m | ~m.any(-1, keepdim=True))
            pick = int(dist.sample()) if sample else int(dist.probs.argmax(-1))
            if swfile: log_switch(m[0], dist.probs[0], pick)
            return pick
    handler = CheckedHandler(a.builtin or policy, observation=obs_kind, masks="joint")
    handler.debug = False; handler.diag["sample_mode"] = sample
    team = Path(a.team).read_text(encoding="utf-8")
    t0 = time.perf_counter()
    async with ShowdownClient(a.user, server="local", handler=handler, max_concurrent=a.concurrent, log_dir=str(Path(a.out).resolve().parent / "roomlogs")) as client:
        Path(a.out).with_suffix(".ready").write_text("1")          # logged in: the bot may challenge now
        if a.mode == "challenge":
            results = await client.challenge(a.opponent, FORMAT, team, n=a.games)
        else:
            results = await client.accept_challenges(from_user=a.opponent, n=a.games, team=team, format=FORMAT)
    rows = [{"room": r.room, "won": r.won, "tie": r.tie, "finished": r.finished, "turns": r.turns, "side": r.side, "invalid": r.invalid,
             "unavailable": r.unavailable, "fallbacks": r.fallbacks, "reason": r.reason} for r in results]
    Path(a.out).write_text(json.dumps({"games": rows, "diag": handler.diag, "seconds": time.perf_counter() - t0}), encoding="utf-8")
    print(f"net: {len(rows)} games, wins {sum(r['won'] is True for r in rows)}, {handler.diag['decisions']} decisions, "
          f"mask-empty {handler.diag['mask_empty']}, invalid {sum(r['invalid'] for r in rows)}, "
          f"fallbacks {sum(r['fallbacks'] for r in rows)}, unfinished {sum(not r['finished'] for r in rows)}", flush=True)

if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING)
    asyncio.run(main())
