import sys, json, time, tempfile, os
from pathlib import Path
from teamfinder.formats import get_format
from teamfinder.battle import policy_context
from teamfinder import showdown, benchmark, mdpool
from teamfinder.evaluate import Evaluator, OpponentPool, ResultCache
from teamfinder.teams import TeamFile
tag = sys.argv[1]
spec = get_format("doubles-md"); ctx = policy_context(spec); showdown.ensure_server()
tf = TeamFile.load("C:/Users/elias/PycharmProjects/PokeCarlo-tech/teamfinder/my_teams.txt")
ours = [tf.get("Fixtures/Sand"), tf.get("Fixtures/Pest Control")]
lab, _ = benchmark.load_pool()
smoke = mdpool.load(spec.sim_format).teams
pools = {"heldout-9001 (150 usage-sampled)": (OpponentPool.sample(ctx, 150, 9001, spec.sim_format), 2),
         "resample-9002 (150)": (OpponentPool.sample(ctx, 150, 9002, spec.sim_format), 2),
         "resample-9003 (150)": (OpponentPool.sample(ctx, 150, 9003, spec.sim_format), 2),
         f"Battle Lab ({len(lab)})": (OpponentPool(lab, 0), 25),
         f"M-D smoke pool ({len(smoke)})": (OpponentPool(smoke, 0), 15)}
out = {}
for name, (pool, g) in pools.items():
    for gs in range(4):
        cache = ResultCache(Path(tempfile.mkdtemp()) / "r.sqlite")
        ev = Evaluator(spec, ctx, pool, policy="greedy", games_per_opponent=g, concurrency=8, sheets="open", cache=cache, seed=1000 + gs)
        res = ev.evaluate_sync(ours)
        for r in res:
            out.setdefault(name, {}).setdefault(r.team.name, []).append([r.wins, r.games])
        print(name, gs, [round(r.rate, 3) for r in res], flush=True)
json.dump(out, open(f"sand-pools-{tag}.json", "w"))
print("done")
