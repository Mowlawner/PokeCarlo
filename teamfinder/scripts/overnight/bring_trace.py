from teamfinder.formats import get_format
from teamfinder.battle import policy_context, make_policy, play_match
from teamfinder import showdown, benchmark
from teamfinder.teams import TeamFile
spec = get_format("doubles-md"); ctx = policy_context(spec); showdown.ensure_server()
team = TeamFile.load("my_teams.txt").get("Search No Species Prior/Top 1 (g7-17) (91.0%)")
opps = {o.name: o for o in benchmark.load_pool()[0]}
for name in ["Sand", "Blastoise Salamence", "Snow"]:
    p = make_policy("search-d1-allystay", ctx, 1); p.trace = []
    r = play_match(team, opps[name], spec.sim_format, 1, p, make_policy("greedy", ctx, 2), concurrency=1)
    print("=====", name, [s.species for s in opps[name].sets]); print("\n".join(t for t in p.trace if t.startswith("preview")), flush=True)
