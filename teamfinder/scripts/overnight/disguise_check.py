import re, sys
from teamfinder.formats import get_format
from teamfinder.battle import policy_context
from teamfinder import showdown
from teamfinder.evaluate import OpponentPool
from teamfinder.exploitcheck import collect_logs
from teamfinder.teams import TeamFile

spec = get_format("doubles-md"); ctx = policy_context(spec); showdown.ensure_server()
tf = TeamFile.load("C:/Users/elias/PycharmProjects/PokeCarlo-tech/teamfinder/my_teams.txt")
team = tf.get("Search No Species Prior/Top 1 (g7-17) (91.0%)")
opps = OpponentPool.sample(ctx, 40, 9001, spec.sim_format).teams
logs = collect_logs(spec, ctx, team, opps, games=1, seed=5, policy="search-d1-allystay", opponent_policy="greedy")
parts = []
for g, o in zip(logs, opps):
    head = "##### vs " + ", ".join(x.species for x in o.sets) + (" - WIN" if g.won else " - LOSS")
    parts.append(head + "\n" + g.text() + "\n")
open("C:/Users/elias/PycharmProjects/PokeCarlo/teamfinder/data/runs/disguise-check-logs.txt", "w", encoding="utf-8").write("\n".join(parts))
print(len(logs), "games", sum(g.won for g in logs), "wins")
