"""Doubles pilot: the net vs our bot on team PAIRS through Showdown (teamfinder venv, run from the repo root, Showdown server on :8000).

  dbl_eval.py --checkpoint CK.pt --pair-set hourly|final|train [--pairs N] --games 1 --jobs 8 --out OUT.json

For every pair (A, B) of different teams: the net plays A against our bot playing B, then the net plays B against the bot playing A (teams swapped, so team
strength cancels); each orientation is played with the net as challenger and as the bot's guest (--games per direction). Our bot is --policy
(default search-d1-allystay, bring 4). Each job (pair x orientation x direction) runs in its own worker process (several bot pairs in one process deadlock
poke-env). Output rows: {pair, a, b, orient, dir, games, wins, invalid, ...}; dbl_stats.py turns them into pair-resampled CIs."""
from __future__ import annotations
import argparse, asyncio, json, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import bridge_run as br                         # noqa: E402
import dbl_pairs as P                           # noqa: E402


async def job(args, pair_i, a, b, orient, direction):
    net_team, bot_team = (a, b) if orient == 0 else (b, a)
    mode = "net_challenges" if direction == "net_challenges" else "bot_challenges"
    args.spec, args.fmt, args.team_dir, args.net_script = "doubles-md", "gen9championsvgc2026regmd", str(P.TEAM_DIR), ("dbl_bridge_ots.py" if args.search else "dbl_bridge_net.py")
    args.net_extra = ["--mode-search", args.search, "--k", str(args.k), "--worlds", str(args.worlds), "--particles", str(args.particles)] if args.search else None
    r = await br.run_direction(args, net_team, mode, args.games, "a" if mode == "net_challenges" else "b", bot_team_name=bot_team)
    g = r["net"]["games"]
    return {"pair": pair_i, "a": a, "b": b, "orient": orient, "dir": direction, "asked": args.games, "games": len(g), "wins": sum(x["won"] is True for x in g),
            "invalid": sum(x.get("invalid", 0) for x in g), "unavailable": sum(x.get("unavailable", 0) for x in g), "fallbacks": sum(x.get("fallbacks", 0) for x in g),
            "unfinished": sum(not x.get("finished", True) for x in g), "bot_errors": sum(len(x["errors"]) for x in r["bot_games"]), "net_rc": r["net_rc"],
            "diag": {k: r["net"].get("diag", {}).get(k, 0) for k in ("decisions", "obs_shape_bad", "obs_nonfinite", "mask_empty")},
            "rooms": [x["room"] for x in g], "seconds": r["seconds"],
            "error_samples": sorted({e[:160] for x in r["bot_games"] for e in x["errors"]})[:5]}


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--checkpoint", required=True); ap.add_argument("--pair-set", default="hourly"); ap.add_argument("--pairs", type=int, default=None)
    ap.add_argument("--games", type=int, default=1, help="per direction per orientation"); ap.add_argument("--jobs", type=int, default=8)
    ap.add_argument("--concurrent", type=int, default=1); ap.add_argument("--policy", default="search-d1-allystay"); ap.add_argument("--builtin", default=None)
    ap.add_argument("--seed", type=int, default=0); ap.add_argument("--out", required=True)
    ap.add_argument("--preview-file", default=None, help="JSON {'NETTEAM|BOTTEAM': '/team 3412'}: the net brings and leads as given (our bot's choice), instead of its own")
    ap.add_argument("--search", default=None, choices=["ots", "plain"], help="play with the open-sheet lookahead pilot (dbl_bridge_ots.py); plain = the same code path without search"); ap.add_argument("--k", type=int, default=4); ap.add_argument("--worlds", type=int, default=8); ap.add_argument("--particles", type=int, default=64)
    ap.add_argument("--stop-file", default=None, help="if this file exists, no new jobs are started (finished jobs are kept; rerun to resume)")
    ap.add_argument("--worker", default=None, help="internal: 'PAIR_INDEX,ORIENT,DIRECTION'")
    args = ap.parse_args()
    pairs = P.pair_set(args.pair_set); args.preview_map = json.loads(Path(args.preview_file).read_text(encoding="utf-8")) if args.preview_file else None
    if args.pairs: pairs = pairs[:args.pairs]
    if args.worker:
        i, o, d = args.worker.split(","); i, o = int(i), int(o)
        r = await job(args, i, pairs[i][0], pairs[i][1], o, d)
        Path(args.out).write_text(json.dumps(r), encoding="utf-8"); return
    out = Path(args.out); jobs_dir = out.with_name(out.stem + "_jobs"); jobs_dir.mkdir(parents=True, exist_ok=True)
    sem = asyncio.Semaphore(args.jobs); rows = []; t0 = time.perf_counter(); total = len(pairs) * 4
    base = [sys.executable, "-u", str(Path(__file__).resolve()), "--checkpoint", str(Path(args.checkpoint).resolve()), "--pair-set", args.pair_set, "--games", str(args.games),
            "--concurrent", str(args.concurrent), "--policy", args.policy, "--seed", str(args.seed)]
    if args.pairs: base += ["--pairs", str(args.pairs)]
    if args.preview_file: base += ["--preview-file", args.preview_file]
    if args.builtin: base += ["--builtin", args.builtin]
    if args.search: base += ["--search", args.search, "--k", str(args.k), "--worlds", str(args.worlds), "--particles", str(args.particles)]

    async def run(i, o, d):
        jf = jobs_dir / f"{i}.{o}.{d}.json"
        if jf.exists():                                         # resume: a finished job file is reused
            try:
                r0 = json.loads(jf.read_text(encoding="utf-8"))
                if r0.get("games", 0) > 0 and "error" not in r0: rows.append(r0); out.write_text(json.dumps(rows), encoding="utf-8"); return
            except Exception: pass
        async with sem:
            if args.stop_file and Path(args.stop_file).exists(): return     # stop requested: start no new jobs
            proc = await asyncio.create_subprocess_exec(*base, "--worker", f"{i},{o},{d}", "--out", str(jf), stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
            try:
                txt, _ = await asyncio.wait_for(proc.communicate(), 120 + 60 * args.games)
            except asyncio.TimeoutError:
                proc.kill(); txt = b"TIMEOUT"
        r = json.loads(jf.read_text(encoding="utf-8")) if jf.exists() else {"pair": i, "orient": o, "dir": d, "asked": args.games, "games": 0, "wins": 0,
                                                                              "error": f"rc={proc.returncode} " + txt.decode("utf-8", "replace")[-300:]}
        rows.append(r); out.write_text(json.dumps(rows), encoding="utf-8")
        if len(rows) % 40 == 0 or len(rows) == total:
            print(f"{len(rows)}/{total} jobs, {sum(x['wins'] for x in rows)}/{sum(x['games'] for x in rows)} wins, {time.perf_counter() - t0:.0f}s", flush=True)

    await asyncio.gather(*[run(i, o, d) for i in range(len(pairs)) for o in (0, 1) for d in ("net_challenges", "bot_challenges")])
    if args.stop_file and Path(args.stop_file).exists(): print(f"STOPPED with {len(rows)}/{total} jobs finished", flush=True); return
    w, g = sum(x["wins"] for x in rows), sum(x["games"] for x in rows)
    print(f"DONE pairs={len(pairs)} games={g} net wins={w} ({w / max(1, g):.3f}) in {time.perf_counter() - t0:.0f}s; jobs with problems: {sum('error' in x for x in rows)}", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
