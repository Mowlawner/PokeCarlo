"""Lead regret with power: the picks of two scorers (current default vs fitted bring weights) and the best option of the
original measurement, each re-measured on 400 fresh games (160-560, CRN) per Battle Lab opponent."""
import json, sys, time, asyncio, math
from pathlib import Path
from teamfinder.formats import get_format
from teamfinder.battle import policy_context
from teamfinder import regret, showdown, benchmark
from teamfinder.evaluate import Evaluator, OpponentPool
from teamfinder.teams import TeamFile
R = Path("C:/Users/elias/PycharmProjects/PokeCarlo/teamfinder/data/runs")
OUT = R / "lead-power"; OUT.mkdir(exist_ok=True)
A, B = "search-d1-mt", "search-d1-mtbw"
LO, HI = 160, 560
spec = get_format("doubles-md"); ctx = policy_context(spec); showdown.ensure_server()
tf = TeamFile.load("C:/Users/elias/PycharmProjects/PokeCarlo-tech3/teamfinder/my_teams.txt")
opps = benchmark.load_pool()[0]
for tname in ("Top 7 Glimmora", "Anti25 Top 2 fixed"):
    team = tf.get(tname); slug = regret.slug(tname)
    pf = OUT / f"{slug}-picks.json"
    if pf.exists():
        picks = json.loads(pf.read_text())
    else:
        picks = {}
        for pol in (A, B):
            picks[pol] = {str(k): v for k, v in regret.policy_picks(spec, ctx, team, opps, policy=pol).items()}
        pf.write_text(json.dumps(picks, indent=1))
    old = regret.analyse(R / "regret2", tname.replace(" ", "-"), [o.name for o in opps]) if False else None
    best = json.loads((R / "lead-power" / f"{slug}-best.json").read_text()) if (OUT / f"{slug}-best.json").exists() else None
    if best is None:
        import importlib
        res = regret.analyse(R / "regret2", tname, [o.name for o in opps])
        best = {str(i): res["opponents"][o.name]["best"] for i, o in enumerate(opps)}
        (OUT / f"{slug}-best.json").write_text(json.dumps(best, indent=1))
    path = OUT / f"{slug}-cells.jsonl"
    done = {(r["opt"], r["opp"]) for r in map(json.loads, path.read_text().splitlines())} if path.exists() else set()
    todo = []
    for o in range(len(opps)):
        for key in {picks[A][str(o)], picks[B][str(o)], best[str(o)]}:
            if (key, o) not in done: todo.append((key, o))
    print(tname, len(todo), "cells to play", flush=True)
    async def go():
        ev = Evaluator(spec, ctx, OpponentPool([], seed=0), policy="search-d1-forced", opponent_policy=regret.OPP_POLICY,
                       games_per_opponent=HI - LO, concurrency=8, sheets="open", crn=1)
        runner = await ev._get_runner(); runner.check_teams(team)
        pol = runner.player_a.policy
        for k, (key, o) in enumerate(todo):
            pol.force = regret.parse_okey(key)[0] + regret.parse_okey(key)[1]
            m = await runner.play(team, opps[o], HI - LO, timeout=60 + ev.seconds_per_game * (HI - LO), crn=1, first_game=LO)
            with path.open("a") as fh: fh.write(json.dumps({"opt": key, "opp": o, "w": m.wins_a, "l": m.wins_b, "t": m.ties}) + "\n")
            if (k + 1) % 10 == 0: print(f"  {k+1}/{len(todo)}", flush=True)
    asyncio.run(go())
print("done")
