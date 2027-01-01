"""The open-sheet lookahead playing on a local Showdown server (pikapro venv). Same command line as dbl_bridge_net.py plus:

  --opp-team FILE     the opponent's team (its open sheet: stat points and nature are stripped before the search sees it)
  --mode-search ots|plain   ots = lookahead (default), plain = the net's own choice through the same code path
  --k 4 --worlds 8 --particles 64

The pilot sees what a player sees: the room's protocol lines, its own request, its own past choices and the opponent's sheet. The lookahead (dbl_ots_search_b) samples the opponent's hidden set-up by a particle filter over engine replays."""
import argparse, asyncio, json, logging, os, sys, time
from pathlib import Path
import numpy as np, torch
sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault("PIKAPRO_USAGE", str(Path(__file__).resolve().parents[3] / "vendor/pikapro/work/usage/doubles_md_usage.txt"))
import dbl_bridge_net as BN                                                            # noqa: E402
import dbl_ots_search_b as O                                                           # noqa: E402
import stage_b_rollout as SB, dbl_probe_b as PB                                        # noqa: E402
from pikapro.showdown import ShowdownClient                                           # noqa: E402

SLOT = 47


class OtsHandler(BN.CheckedHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, **kw); self.games = {}; self.cur_room = None

    def feed(self, room, lines):
        ok = super().feed(room, lines); g = self.games.setdefault(room.id, {}); g.setdefault("trk", O.Tracker()).add_lines([x for x in lines if not x.startswith("|request|")]); return ok

    def error(self, room, message):
        g = self.games.get(room.id)                                      # an invalid or unavailable choice is asked again: the rejected text is not one the game has seen
        if g and g.get("trk") is not None and g["trk"].ours: g["trk"].ours.pop(); g["errors"] = g.get("errors", 0) + 1

    async def choose(self, rooms):
        self.cur_room = rooms[0] if len(rooms) == 1 else None
        out = await super().choose(rooms)
        if self.cur_room is not None and out and out[0]: self.games.setdefault(self.cur_room.id, {}).setdefault("trk", O.Tracker()).add_ours(out[0].replace("/choose ", "", 1))
        return out


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--checkpoint", required=True); ap.add_argument("--team", required=True); ap.add_argument("--user", required=True); ap.add_argument("--mode", choices=["challenge", "accept"], required=True)
    ap.add_argument("--opponent", required=True); ap.add_argument("--games", type=int, default=10); ap.add_argument("--concurrent", type=int, default=1); ap.add_argument("--out", required=True)
    ap.add_argument("--opp-team", required=True); ap.add_argument("--mode-search", default="ots", choices=["ots", "plain"]); ap.add_argument("--k", type=int, default=4); ap.add_argument("--worlds", type=int, default=8)
    ap.add_argument("--particles", type=int, default=64); ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args(); torch.set_num_threads(1)
    dev = torch.device(os.environ.get("SEARCH_DEVICE", "cuda" if torch.cuda.is_available() else "cpu")); W, ck = SB.load_b(a.checkpoint, dev); BN.CheckedHandler.obs_size = int(ck["obs_size"])
    team = Path(a.team).read_text(encoding="utf-8"); opp_sheet = O.open_sheet(Path(a.opp_team).read_text(encoding="utf-8")); rng = np.random.default_rng(a.seed); stats = dict(searched=0, changed=0, dead=0, move_decisions=0, search_seconds=0.0, games_dead=0, belief_tries=0, belief_accepted=0)

    def policy(obs, mask):
        room = handler.cur_room; g = handler.games.setdefault(room.id, {}); mk = np.asarray(mask).astype(bool)[None]; ob = np.asarray(obs, np.float32)[None]; preview = not mk[0, :SLOT * SLOT].any()
        if preview or "pil" not in g:                                      # team preview: a new game state
            if "pil" in g and g.get("belief") is not None: stats["games_dead"] += int(not g["belief"].alive)
            g["pil"] = PB.Pilot(W, 1, True, a.seed); g["belief"] = None
        trk = g["trk"]
        if g["belief"] is None: g["belief"] = O.Belief(team, opp_sheet, int(rng.integers(1 << 30)), n=a.particles, me=(0 if room.side == "p1" else 1))
        res = np.asarray(handler.cur_res if handler.cur_res is not None else np.zeros(14), np.float32)[None]
        win = list(handler.win.get(room.id, [])); is_move = (not preview) and str(room.state.request_kind) == "move"; t0 = time.time()
        chosen, info = O.decide_core(ob, mk, res, win, is_move, g["belief"], trk, g["pil"], W, rng, a.k, a.worlds, plain=(a.mode_search == "plain"))
        if is_move: stats["move_decisions"] += 1
        if info.get("searched"): stats["searched"] += 1; stats["changed"] += int(info["changed"]); stats["search_seconds"] += time.time() - t0
        elif info.get("belief_alive") is False: stats["dead"] += 1
        g["pil"].commit(np.array([0]), ob, np.array([chosen])); return int(chosen)

    handler = OtsHandler(policy, observation="richer", masks="joint"); handler.debug = False; t0 = time.perf_counter()
    async with ShowdownClient(a.user, server="local", handler=handler, max_concurrent=a.concurrent, log_dir=str(Path(a.out).resolve().parent / "roomlogs")) as client:
        Path(a.out).with_suffix(".ready").write_text("1")
        if a.mode == "challenge": results = await client.challenge(a.opponent, BN.FORMAT, team, n=a.games)
        else: results = await client.accept_challenges(from_user=a.opponent, n=a.games, team=team, format=BN.FORMAT)
    for g in handler.games.values():
        b = g.get("belief")
        if b is not None: stats["belief_tries"] += b.stat["tries"]; stats["belief_accepted"] += b.stat["accepted"]; stats["games_dead"] += int(not b.alive) if False else 0
    dead_games = sum(1 for g in handler.games.values() if g.get("belief") is not None and not g["belief"].alive); stats["dead_at"] = [str(g["belief"].stat["dead_at"]) for g in handler.games.values() if g.get("belief") is not None and not g["belief"].alive]; stats["choice_errors"] = sum(g.get("errors", 0) for g in handler.games.values())
    rows = [{"room": r.room, "won": r.won, "tie": r.tie, "finished": r.finished, "turns": r.turns, "side": r.side, "invalid": r.invalid, "unavailable": r.unavailable, "fallbacks": r.fallbacks, "reason": r.reason} for r in results]
    stats["games_dead"] = dead_games; handler.diag["ots"] = stats
    Path(a.out).write_text(json.dumps({"games": rows, "diag": handler.diag, "seconds": time.perf_counter() - t0}), encoding="utf-8")
    print(f"net: {len(rows)} games, wins {sum(r['won'] is True for r in rows)}, searched {stats['searched']}/{stats['move_decisions']} dead {stats['dead']} games_dead {dead_games}", flush=True)


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING); asyncio.run(main())
