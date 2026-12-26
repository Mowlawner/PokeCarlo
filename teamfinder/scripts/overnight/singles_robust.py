import sys, json, time
from teamfinder.formats import get_format
from teamfinder.battle import policy_context
from teamfinder import singlespool as sp, showdown
from teamfinder.evaluate import Evaluator, OpponentPool, wilson
from teamfinder.teams import TeamFile
spec = get_format("singles-md"); ctx = policy_context(spec)
showdown.ensure_server()
tf = TeamFile.load("C:/Users/elias/PycharmProjects/PokeCarlo-tech/teamfinder/my_teams.txt")
ours = [t for t in tf.teams if (t.folder or "").startswith("Search Singles")]
allt = sp.load(); held = {t.name for t in sp.load(sp.HELD_OUT)}
out = {}
for opp in ("greedy", "greedy-argmax", "greedy-switchy", "greedy-protective", "greedy-noprotect"):
    ev = Evaluator(spec, ctx, OpponentPool(allt, seed=0), policy="greedy", opponent_policy=opp,
                   games_per_opponent=4, concurrency=8, sheets="open", crn=1)
    t0 = time.perf_counter(); res = ev.evaluate_sync(ours)
    print(opp, round(time.perf_counter() - t0), "s", flush=True)
    for r in res:
        sel = [m for m in r.matchups if m.opponent.name not in held]; ho = [m for m in r.matchups if m.opponent.name in held]
        out.setdefault(r.team.name, {})[opp] = {
            "select": [sum(m.wins for m in sel), sum(m.games for m in sel)],
            "held": [sum(m.wins for m in ho), sum(m.games for m in ho)],
            "per_opp": {m.opponent.name: [m.wins, m.games] for m in r.matchups}}
json.dump(out, open("singles-robust.json", "w"))
print("done")
