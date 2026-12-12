import json, collections
from teamfinder.formats import get_format
from teamfinder.battle import policy_context, make_policy, play_match
from teamfinder import showdown, benchmark
from teamfinder.teams import TeamFile
spec = get_format("doubles-md"); ctx = policy_context(spec); showdown.ensure_server()
team = TeamFile.load("my_teams.txt").get("Search No Species Prior/Top 1 (g7-17) (91.0%)")
opps, _ = benchmark.load_pool()
out = {}
for o in opps:
    r = play_match(team, o, spec.sim_format, 6, make_policy("search-d1-allystay", ctx, 1), make_policy("greedy", ctx, 2), concurrency=2)
    c = collections.Counter(s for g in r.games for s in g.brought_a)
    out[o.name] = {"wins": r.wins_a, "n": len(r.games), "brought": dict(c), "mega": [g.mega_a for g in r.games]}
    print(o.name, r.wins_a, len(r.games), dict(c), flush=True)
json.dump(out, open("data/runs/bring_check.json", "w"), indent=1)
