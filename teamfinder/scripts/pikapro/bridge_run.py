"""Our bot against a pikapro-trained net on a local Showdown server (teamfinder venv, poke-env 0.17).

  bridge_run.py --checkpoint CK.pt --team Takeout --games 100 --out OUT.json [--policy search-d1-allystay] [--builtin simple_heuristics]

Starts bridge_net.py in the pikapro venv as a subprocess; both sides play the same team (from data/runs/pikapro_bridge/teams/TEAM.txt).
`--games N` per direction: N games where the net challenges (and so takes the challenger's seat) and N where our bot challenges.
Run from the repo root. Needs a Showdown server on :8000.
"""
from __future__ import annotations

import argparse, asyncio, json, os, random, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "teamfinder")); sys.path.insert(0, str(ROOT / "teamfinder" / "scripts" / "experiments"))
from poke_env import AccountConfiguration, LocalhostServerConfiguration        # noqa: E402
from teamfinder import battle                                                    # noqa: E402
from teamfinder.battle import PolicyPlayer                                       # noqa: E402
from teamfinder.dex import Dex                                                   # noqa: E402
from teamfinder.formats import get_format                                        # noqa: E402
from teamfinder.teams import parse_team                                          # noqa: E402

FORMAT = "gen9championsbssregmd"
PY_NET = ROOT / "vendor" / "pikapro" / "venv" / "Scripts" / "python.exe"
TEAM_DIR = ROOT / "teamfinder" / "data" / "runs" / "pikapro_bridge" / "teams"
TRACKED = ("trick", "shedtail", "switcheroo")


def to_id(s: str) -> str:
    return "".join(c for c in s.lower() if c.isalnum())


def move_stats(log: list, our_side: str) -> dict:
    """{'ours'|'theirs': {move id: [uses, fails]}} for the tracked moves, from the bot's protocol log (a `-fail` right after the move)."""
    out = {"ours": {m: [0, 0] for m in TRACKED}, "theirs": {m: [0, 0] for m in TRACKED}}
    pending = None
    for m in log:
        if len(m) < 3:
            continue
        k = m[1]
        if k == "move":
            mid = to_id(m[3])
            who = "ours" if m[2].startswith(our_side) else "theirs"
            pending = None
            if mid in TRACKED:
                out[who][mid][0] += 1
                pending = (who, mid, m[2][:2])
        elif k in ("-fail", "-notarget") and pending and m[2].startswith(pending[2]):
            out[pending[0]][pending[1]][1] += 1
            pending = None
        elif k in ("turn", "switch", "faint", "-damage") and k != "-fail":
            pending = None if k in ("turn", "switch", "faint") else pending
    return out


async def run_direction(args, team_name: str, mode: str, n: int, tag: str, bot_team_name: str | None = None) -> dict:
    """mode = 'net_challenges' | 'bot_challenges'. team_name is the net's team; the bot plays bot_team_name (default: the same team)."""
    bot_team_name = bot_team_name or team_name
    team_dir = Path(getattr(args, "team_dir", None) or TEAM_DIR); fmt = getattr(args, "fmt", None) or FORMAT
    team_text = (team_dir / f"{bot_team_name}.txt").read_text(encoding="utf-8")
    team = parse_team(team_text) if not hasattr(team_text, "sets") else team_text
    spec = get_format(getattr(args, "spec", None) or "singles-md"); ctx = battle.policy_context(spec)
    dex = Dex.load(fmt)
    suffix = f"{random.randrange(36**3):03x}"
    bot_name, net_name = f"tfbot{tag}{suffix}", f"pknet{tag}{suffix}"
    policy = battle.make_policy(args.policy, ctx, args.seed)
    if hasattr(policy, "on_team"):
        policy.on_team(team)
    bot = PolicyPlayer(policy, bring=dex.format.picked_team_size, dex=dex, battle_format=fmt, server_configuration=LocalhostServerConfiguration,
                       account_configuration=AccountConfiguration(bot_name, None), max_concurrent_battles=args.concurrent, team=team.to_showdown(),
                       accept_open_team_sheet=False, log_level=40)
    bot.tracking.log = {}
    net_mode = "challenge" if mode == "net_challenges" else "accept"
    pair = team_name if bot_team_name == team_name else f"{team_name}-vs-{bot_team_name}"
    out_file = Path(args.out).resolve().with_suffix(f".{pair}.{mode}.net.json")
    out_file.with_suffix(".ready").unlink(missing_ok=True)
    cmd = [str(PY_NET), "-I", str(Path(__file__).with_name(getattr(args, "net_script", None) or "bridge_net.py")), "--checkpoint", str(Path(args.checkpoint).resolve()), "--team", str(team_dir / f"{team_name}.txt"),
           "--user", net_name, "--mode", net_mode, "--opponent", bot_name, "--games", str(n), "--concurrent", str(args.concurrent), "--out", str(out_file)]
    if args.builtin:
        cmd += ["--builtin", args.builtin]
    if getattr(args, "net_extra", None): cmd += list(args.net_extra) + ["--opp-team", str(team_dir / f"{bot_team_name}.txt")]      # the open-sheet lookahead pilot (dbl_bridge_ots.py) also gets the opponent's team: its open sheet
    pm = getattr(args, "preview_map", None)                 # stage (b) bring test: our bot's team preview for the net's team ("NETTEAM|BOTTEAM" -> "/team 3412")
    if pm and pm.get(f"{team_name}|{bot_team_name}"): cmd += ["--preview-order", pm[f"{team_name}|{bot_team_name}"]]
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONHOME", "PYTHONPATH", "VIRTUAL_ENV", "__PYVENV_LAUNCHER__")}
    env["PYTHONIOENCODING"] = "utf-8"
    t0 = time.perf_counter()
    proc = subprocess.Popen(cmd, env=env, cwd=str(ROOT / "vendor" / "pikapro"))
    ready = out_file.with_suffix(".ready")
    for _ in range(240):            # wait for the net to log in (imports torch: a few seconds)
        if ready.exists() or proc.poll() is not None:
            break
        await asyncio.sleep(0.5)
    await asyncio.sleep(1.0)
    bot_task = asyncio.ensure_future(bot.accept_challenges(net_name, n) if mode == "net_challenges" else bot.send_challenges(net_name, n))
    deadline = time.perf_counter() + 60 + 30 * n
    rc = None
    while not bot_task.done():
        rc = proc.poll()
        if rc is not None and rc != 0:
            print(f"NET PROCESS DIED rc={rc} ({team_name} {mode})", flush=True); bot_task.cancel(); break
        if time.perf_counter() > deadline:
            print(f"TIMEOUT {team_name} {mode}", flush=True); bot_task.cancel(); break
        await asyncio.sleep(0.5)
    try:
        await bot_task
    except (asyncio.CancelledError, Exception) as e:
        if not isinstance(e, asyncio.CancelledError):
            print("bot side error:", repr(e), flush=True)
    try:
        rc = proc.wait(timeout=120)
    except subprocess.TimeoutExpired:
        proc.kill(); rc = -9
    await asyncio.sleep(1)
    net = json.loads(out_file.read_text(encoding="utf-8")) if out_file.exists() else {"games": [], "diag": {}}
    games = []
    for tag_, b in bot.battles.items():
        side = b.player_role or "p1"
        lg = bot.tracking.log.get(tag_, [])
        games.append({"room": tag_, "bot_won": bool(b.won), "bot_lost": bool(b.lost), "turns": b.turn, "bot_side": side,
                      "moves": move_stats(lg, side), "errors": list(bot.tracking.errors.get(tag_, [])),
                      "brought": list(bot.tracking.brought.get(tag_, ()))})
    return {"team": team_name, "bot_team": bot_team_name, "mode": mode, "n_asked": n, "bot_games": games, "net": net, "net_rc": rc, "seconds": time.perf_counter() - t0}


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--checkpoint", required=True); ap.add_argument("--team", required=True, help="comma-separated team names")
    ap.add_argument("--games", type=int, default=100); ap.add_argument("--out", required=True)
    ap.add_argument("--policy", default="search-d1-allystay"); ap.add_argument("--builtin", default=None)
    ap.add_argument("--concurrent", type=int, default=1); ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args()
    results = []
    for team in args.team.split(","):
        for mode in ("net_challenges", "bot_challenges"):
            r = await run_direction(args, team, mode, args.games, "a" if mode == "net_challenges" else "b")
            results.append(r)
            net_w = sum(g["won"] is True for g in r["net"]["games"]); bot_w = sum(g["bot_won"] for g in r["bot_games"])
            print(f"{team:14} {mode:15} net games {len(r['net']['games'])} (net won {net_w}) | bot games {len(r['bot_games'])} (bot won {bot_w}) | {r['seconds']:.0f}s", flush=True)
            Path(args.out).write_text(json.dumps(results), encoding="utf-8")


if __name__ == "__main__":
    asyncio.run(main())
