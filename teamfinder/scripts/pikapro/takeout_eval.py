"""Takeout pilot evaluation (teamfinder venv, run from the repo root, Showdown server on :8000).

  takeout_eval.py --mode net --checkpoint CK.pt --opp HC_000,HC_001,... | --opp-set hc|hold|real|hold+real --games 6 --jobs 8 --out OUT.json
  takeout_eval.py --mode bot ...                      (our bot's Takeout instead of the net: the baseline / paired control)

The pilot (net or bot) always plays Takeout; our bot (--policy, default search-d1-allystay, bring 3) plays each opponent team.
--games is per direction (the pilot challenges = p1; the opponent challenges), so 2*games per opponent team. Jobs (opponent x direction) run --jobs at a time.
Output: a list of rows {opp, dir, asked, games, wins, ...}; the net's room logs go to <out dir>/roomlogs."""
from __future__ import annotations

import argparse, asyncio, json, random, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import bridge_run as br                                                          # noqa: E402
from poke_env import AccountConfiguration, LocalhostServerConfiguration        # noqa: E402
from teamfinder import battle                                                    # noqa: E402
from teamfinder.battle import PolicyPlayer                                       # noqa: E402
from teamfinder.dex import Dex                                                   # noqa: E402
from teamfinder.formats import get_format                                        # noqa: E402
from teamfinder.teams import parse_team                                          # noqa: E402

PILOT_TEAM = "Takeout"


def opp_names(spec: str) -> list[str]:
    meta = json.loads((br.TEAM_DIR / "pilot_teams.json").read_text(encoding="utf-8"))
    groups = {"hc": "HC", "hold": "HOLD", "real": "REAL"}
    out = []
    for part in spec.split("+"):
        out += sorted(k for k, v in meta.items() if v == groups[part])
    return out


def make_bot(args, team_name: str, username: str, concurrent: int):
    team = parse_team((br.TEAM_DIR / f"{team_name}.txt").read_text(encoding="utf-8"))
    ctx = battle.policy_context(get_format("singles-md")); dex = Dex.load(br.FORMAT)
    policy = battle.make_policy(args.policy, ctx, args.seed)
    if hasattr(policy, "on_team"):
        policy.on_team(team)
    return PolicyPlayer(policy, bring=dex.format.picked_team_size, dex=dex, battle_format=br.FORMAT, server_configuration=LocalhostServerConfiguration,
                        account_configuration=AccountConfiguration(username, None), max_concurrent_battles=concurrent, team=team.to_showdown(),
                        accept_open_team_sheet=False, log_level=40)


async def bot_vs_bot(args, opp: str, direction: str, n: int) -> dict:
    """Our bot's Takeout vs our bot's `opp` team. direction 'pilot_challenges' | 'opp_challenges'."""
    sfx = f"{random.randrange(36**3):03x}"
    a = make_bot(args, PILOT_TEAM, f"tfta{sfx}", args.concurrent); b = make_bot(args, opp, f"tfop{sfx}", args.concurrent)
    for p in (a, b):
        p.tracking.log = {}
    t0 = time.perf_counter()
    chal, acc, acc_name, chal_name = (a, b, "tfop" + sfx, "tfta" + sfx) if direction == "pilot_challenges" else (b, a, "tfta" + sfx, "tfop" + sfx)
    try:
        async def go():
            acc_task = asyncio.ensure_future(acc.accept_challenges(chal_name, n))
            for _ in range(300):                 # the challenged player must be logged in first, or the challenge is lost and both sides wait forever
                if acc.ps_client.logged_in.is_set():
                    break
                await asyncio.sleep(0.1)
            await asyncio.sleep(1.0)
            await asyncio.gather(chal.send_challenges(acc_name, n), acc_task)
        await asyncio.wait_for(go(), 60 + 30 * n)
    except Exception as e:                       # noqa: BLE001
        print("bot-vs-bot problem", opp, direction, repr(e)[:200], flush=True)
    finished = [x for x in a.battles.values() if x.finished]
    wins = sum(bool(x.won) for x in finished)
    errs = sum(len(v) for v in a.tracking.errors.values()) + sum(len(v) for v in b.tracking.errors.values())
    return {"opp": opp, "dir": direction, "asked": n, "games": len(finished), "wins": wins, "errors": errs, "seconds": time.perf_counter() - t0}


async def net_vs_bot(args, opp: str, direction: str, n: int) -> dict:
    mode = "net_challenges" if direction == "pilot_challenges" else "bot_challenges"
    r = await br.run_direction(args, PILOT_TEAM, mode, n, "a" if mode == "net_challenges" else "b", bot_team_name=opp)
    g = r["net"]["games"]
    return {"opp": opp, "dir": direction, "asked": n, "games": len(g), "wins": sum(x["won"] is True for x in g),
            "invalid": sum(x.get("invalid", 0) for x in g), "unavailable": sum(x.get("unavailable", 0) for x in g),
            "fallbacks": sum(x.get("fallbacks", 0) for x in g), "unfinished": sum(not x.get("finished", True) for x in g),
            "bot_side_games": len(r["bot_games"]), "bot_errors": sum(len(x["errors"]) for x in r["bot_games"]), "net_rc": r["net_rc"],
            "rooms": [x["room"] for x in g], "won": [x["won"] for x in g], "seconds": r["seconds"]}


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["net", "bot"], required=True); ap.add_argument("--checkpoint")
    ap.add_argument("--opp", default=None); ap.add_argument("--opp-set", default=None)
    ap.add_argument("--games", type=int, default=6, help="per direction per opponent team")
    ap.add_argument("--jobs", type=int, default=8); ap.add_argument("--concurrent", type=int, default=2)
    ap.add_argument("--policy", default="search-d1-allystay"); ap.add_argument("--builtin", default=None)
    ap.add_argument("--seed", type=int, default=0); ap.add_argument("--out", required=True)
    ap.add_argument("--worker", default=None, help="internal: 'OPP,DIRECTION' = run that one job in this process")
    args = ap.parse_args()
    if args.mode == "net" and not args.checkpoint:
        ap.error("--checkpoint is required for --mode net")
    if args.worker:                              # one job per process: several bot pairs in one process deadlock poke-env's loop
        opp, direction = args.worker.split(",")
        fn = net_vs_bot if args.mode == "net" else bot_vs_bot
        r = await fn(args, opp, direction, args.games)
        Path(args.out).write_text(json.dumps(r), encoding="utf-8")
        return
    opps = args.opp.split(",") if args.opp else opp_names(args.opp_set)
    out = Path(args.out); jobs_dir = out.with_name(out.stem + "_jobs"); jobs_dir.mkdir(parents=True, exist_ok=True)
    sem = asyncio.Semaphore(args.jobs); rows = []; t0 = time.perf_counter()
    base = [sys.executable, "-u", str(Path(__file__).resolve()), "--mode", args.mode, "--games", str(args.games), "--concurrent", str(args.concurrent),
            "--policy", args.policy, "--seed", str(args.seed)]
    if args.checkpoint:
        base += ["--checkpoint", str(Path(args.checkpoint).resolve())]
    if args.builtin:
        base += ["--builtin", args.builtin]

    async def job(opp, direction):
        jf = jobs_dir / f"{opp}.{direction}.json"
        async with sem:
            proc = await asyncio.create_subprocess_exec(*base, "--worker", f"{opp},{direction}", "--out", str(jf), stdout=asyncio.subprocess.PIPE,
                                                        stderr=asyncio.subprocess.STDOUT)
            try:
                txt, _ = await asyncio.wait_for(proc.communicate(), 90 + 40 * args.games)
            except asyncio.TimeoutError:
                proc.kill(); txt = b"TIMEOUT"
        if jf.exists():
            r = json.loads(jf.read_text(encoding="utf-8"))
        else:
            r = {"opp": opp, "dir": direction, "asked": args.games, "games": 0, "wins": 0, "error": f"rc={proc.returncode} " + txt.decode("utf-8", "replace")[-300:]}
        rows.append(r)
        out.write_text(json.dumps(rows), encoding="utf-8")
        if len(rows) % 10 == 0 or len(rows) == 2 * len(opps):
            print(f"{len(rows)}/{2 * len(opps)} jobs, {sum(x['wins'] for x in rows)}/{sum(x['games'] for x in rows)} wins, {time.perf_counter() - t0:.0f}s", flush=True)

    await asyncio.gather(*[job(o, d) for o in opps for d in ("pilot_challenges", "opp_challenges")])
    w, g = sum(x["wins"] for x in rows), sum(x["games"] for x in rows)
    print(f"DONE mode={args.mode} opponents={len(opps)} games={g} pilot wins={w} ({w / max(1, g):.3f}) in {time.perf_counter() - t0:.0f}s; "
          f"jobs with problems: {sum('error' in x for x in rows)}", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
