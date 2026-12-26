"""The net's side of the bridge (pikapro venv): plays a checkpoint on a local Showdown server through pikapro.showdown.

  bridge_net.py --checkpoint final.pt --team TEAM.txt --user NAME --mode challenge|accept --opponent BOT --games N --out result.json

mode `challenge`: this client challenges BOT (N games, one at a time); `accept`: it accepts BOT's challenges.
The handler checks every decision against the server: the observation has the training shape and is finite; and the set of actions the
mask allows is exactly the set of choices the room's latest request allows (moves not disabled, switches to healthy bench members, not
trapped). Mismatches, invalid choices, fallbacks, unfinished battles and the reasons are written to the result file.
"""
import argparse, asyncio, json, logging, sys, time
from pathlib import Path

import numpy as np
import torch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import agent_net                                                                  # noqa: E402
from pikapro.rl import ChannelSession                                            # noqa: E402
from pikapro.showdown import SessionHandler, ShowdownClient                      # noqa: E402
from pikapro.showdown.handlers import _deciding                                  # noqa: E402

FORMAT = "gen9championsbssregmd"
OBS, ACTIONS = 1688, 135


def legal_from_request(req: dict) -> set | None:
    """Singles request -> set of (kind, index) the server accepts; None for team preview / wait requests."""
    if not req or req.get("wait") or req.get("teamPreview"):
        return None
    side = req["side"]["pokemon"]
    out = set()
    if req.get("forceSwitch"):
        for k, p in enumerate(side, 1):
            if not p["active"] and not p["condition"].endswith(" fnt"):
                out.add(("switch", k))
        return out
    act = req["active"][0]
    for i, m in enumerate(act["moves"], 1):
        if not m.get("disabled") and m.get("pp", 1) != 0:
            out.add(("move", i))
    if act.get("trapped") is not True:
        for k, p in enumerate(side, 1):
            if not p["active"] and not p["condition"].endswith(" fnt"):
                out.add(("switch", k))
    if not out:
        out.add(("move", 1))            # Struggle
    return out


def parse_choice(text: str):
    t = text.split()
    if t[0] in ("move", "switch"):
        return (t[0], int(t[1]))
    return None


class CheckedHandler(SessionHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.diag = {"decisions": 0, "preview_decisions": 0, "obs_shape_bad": 0, "obs_nonfinite": 0, "mask_empty": 0,
                     "mask_vs_request_mismatch": 0, "examples": [], "illegal_mask_actions": 0}

    def feed(self, room, lines):
        ok = super().feed(room, lines)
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
        out = await super().choose(rooms)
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
            if obs.shape[-1] != OBS or mask.shape[-1] != ACTIONS:
                d["obs_shape_bad"] += 1
            if not np.isfinite(obs).all():
                d["obs_nonfinite"] += 1
            if not mask.any():
                d["mask_empty"] += 1
            req = legal_from_request(room.request)
            if req is None:
                d["preview_decisions"] += 1
                continue
            # `session.choice()` consumes the decision, so each mask action is translated on a fresh copy of the session
            allowed = set()
            options = dict(self.options)
            if "team" not in options and room.team is not None:
                options["team"] = room.team
            for a in np.flatnonzero(mask):
                try:
                    cp = ChannelSession(room.play_format, username=room.username, **options)
                    cp.feed_many(room.lines)
                    c = parse_choice(cp.choice(int(a)))
                except Exception:
                    c = None
                if c is not None:
                    allowed.add(c)
            if allowed != req:
                d["mask_vs_request_mismatch"] += 1
                if len(d["examples"]) < 10:
                    d["examples"].append({"room": room.id, "turn": room.turn, "mask_only": sorted(allowed - req), "request_only": sorted(req - allowed)})


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--checkpoint", required=True); ap.add_argument("--team", required=True); ap.add_argument("--user", required=True)
    ap.add_argument("--mode", choices=["challenge", "accept"], required=True); ap.add_argument("--opponent", required=True)
    ap.add_argument("--games", type=int, default=10); ap.add_argument("--concurrent", type=int, default=1)
    ap.add_argument("--out", required=True); ap.add_argument("--random", action="store_true", help="play the 'random' built-in instead of the net")
    ap.add_argument("--builtin", default=None, help="play a built-in policy by name instead of the net")
    a = ap.parse_args()
    torch.set_num_threads(1)
    net = agent_net.load(a.checkpoint) if not a.builtin else None

    def policy(obs, mask):
        with torch.no_grad():
            m = torch.as_tensor(np.asarray(mask)).bool()[None]
            dist, _ = net(torch.as_tensor(np.asarray(obs), dtype=torch.float32)[None], m | ~m.any(-1, keepdim=True))
            return int(dist.probs.argmax(-1))
    handler = CheckedHandler(a.builtin or policy, observation="basic", masks="joint")
    handler.debug = False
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
          f"mismatches {handler.diag['mask_vs_request_mismatch']}, invalid {sum(r['invalid'] for r in rows)}, "
          f"fallbacks {sum(r['fallbacks'] for r in rows)}, unfinished {sum(not r['finished'] for r in rows)}", flush=True)

if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING)
    asyncio.run(main())
