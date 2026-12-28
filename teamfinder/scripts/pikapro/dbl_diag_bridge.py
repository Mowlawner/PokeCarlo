"""Diagnosis 2026-12-27: does the net play the same through the Showdown bridge as inside pikapro? (pikapro venv python, run from the repo root,
Showdown server on :8000.)

  dbl_diag_bridge.py CK.pt OUT.json [--pairs 100] [--games 2] [--jobs 8] [--opponent simple_heuristics] [--pair-set hourly]

Same opponent, same teams: the net (team A) plays pikapro's own simple_heuristics (team B) through Showdown, then the teams swap; each orientation as
challenger and as the challenged side. Both clients are dbl_bridge_net.py (the heuristics one with --builtin). Output rows match the engine's per-pair
layout so dbl_diag_bridge_report.py can compare with dbl_common.eval_pairs_vs_heuristics (same pair set, same orientations)."""
import argparse, asyncio, json, os, random, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import dbl_pairs as P

REPO = Path(__file__).resolve().parents[3]
PY = REPO / "vendor/pikapro/venv/Scripts/python.exe"; NET = Path(__file__).with_name("dbl_bridge_net.py")
ENV = {k: v for k, v in os.environ.items() if k not in ("PYTHONHOME", "PYTHONPATH", "VIRTUAL_ENV", "__PYVENV_LAUNCHER__")}; ENV["PYTHONIOENCODING"] = "utf-8"


async def spawn(*cmd):
    return await asyncio.create_subprocess_exec(*cmd, env=ENV, cwd=str(REPO / "vendor/pikapro"), stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)


async def job(args, work, i, a, b, orient, direction):
    net_team, opp_team = (a, b) if orient == 0 else (b, a)
    sfx = f"{random.randrange(36**3):03x}"; nname, oname = f"dn{sfx}", f"do{sfx}"
    nout, oout = work / f"{i}.{orient}.{direction}.net.json", work / f"{i}.{orient}.{direction}.opp.json"
    for f in (nout, oout, nout.with_suffix(".ready"), oout.with_suffix(".ready")): f.unlink(missing_ok=True)
    base = lambda who, ck, team, out, mode, opp: [str(PY), "-I", str(NET), "--checkpoint", ck, "--team", str(P.TEAM_DIR / f"{team}.txt"), "--user", who, "--mode", mode,
                                                   "--opponent", opp, "--games", str(args.games), "--out", str(out)]
    ck = str(Path(args.checkpoint).resolve())
    net_mode, opp_mode = ("challenge", "accept") if direction == "net_challenges" else ("accept", "challenge")
    ncmd = base(nname, ck, net_team, nout, net_mode, oname); ocmd = base(oname, ck, opp_team, oout, opp_mode, nname) + ["--builtin", args.opponent]
    # the accepting side starts first and must be logged in before the challenger starts
    (c1, f1), (c2, _) = ((ncmd, nout), (ocmd, oout)) if net_mode == "accept" else ((ocmd, oout), (ncmd, nout))
    p1 = await spawn(*c1)
    for _ in range(240):
        if f1.with_suffix(".ready").exists() or p1.returncode is not None: break
        await asyncio.sleep(0.5)
    await asyncio.sleep(0.5)
    p2 = await spawn(*c2)
    try:
        await asyncio.wait_for(asyncio.gather(p1.wait(), p2.wait()), 60 + 40 * args.games)
    except asyncio.TimeoutError:
        for p in (p1, p2):
            try: p.kill()
            except ProcessLookupError: pass
    if not nout.exists(): return {"pair": i, "orient": orient, "dir": direction, "games": 0, "wins": 0, "error": "no output"}
    r = json.loads(nout.read_text(encoding="utf-8")); g = r["games"]
    return {"pair": i, "orient": orient, "dir": direction, "games": len(g), "wins": sum(x["won"] is True for x in g), "invalid": sum(x["invalid"] for x in g),
            "unavailable": sum(x["unavailable"] for x in g), "fallbacks": sum(x["fallbacks"] for x in g), "unfinished": sum(not x["finished"] for x in g),
            "turns": [x["turns"] for x in g]}


async def main():
    ap = argparse.ArgumentParser(); ap.add_argument("checkpoint"); ap.add_argument("out")
    ap.add_argument("--pairs", type=int, default=100); ap.add_argument("--games", type=int, default=2); ap.add_argument("--jobs", type=int, default=8)
    ap.add_argument("--opponent", default="simple_heuristics"); ap.add_argument("--pair-set", default="hourly")
    args = ap.parse_args(); pairs = P.pair_set(args.pair_set)[:args.pairs]
    out = Path(args.out).resolve(); work = out.with_name(out.stem + "_jobs"); work.mkdir(parents=True, exist_ok=True)
    sem = asyncio.Semaphore(args.jobs); rows = []; t0 = time.perf_counter(); total = len(pairs) * 4

    async def run(*a):
        async with sem:
            r = await job(args, work, *a)
        rows.append(r); out.write_text(json.dumps(rows))
        if len(rows) % 40 == 0 or len(rows) == total:
            print(f"{len(rows)}/{total} jobs, {sum(x['wins'] for x in rows)}/{sum(x['games'] for x in rows)} wins, {time.perf_counter() - t0:.0f}s", flush=True)

    await asyncio.gather(*[run(i, a, b, o, d) for i, (a, b) in enumerate(pairs) for o in (0, 1) for d in ("net_challenges", "opp_challenges")])
    w, g = sum(x["wins"] for x in rows), sum(x["games"] for x in rows)
    print(f"DONE {g} games, net wins {w} ({w / max(1, g):.3f}), {time.perf_counter() - t0:.0f}s; jobs with errors {sum('error' in x for x in rows)}", flush=True)


asyncio.run(main())
