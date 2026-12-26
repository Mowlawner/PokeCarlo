"""python scripts/experiments/log_games.py "<Folder/Team>" "<Battle Lab opponent>" N <opponent policy> out.txt  (pilot search-d1-allystay)"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from teamfinder.formats import get_format
from teamfinder.battle import policy_context
from teamfinder import showdown, benchmark
from teamfinder.exploitcheck import collect_logs
from teamfinder.teams import TeamFile
spec = get_format("doubles-md"); ctx = policy_context(spec); showdown.ensure_server()
team = TeamFile.load("my_teams.txt").get(sys.argv[1])
opp = next(o for o in benchmark.load_pool()[0] if o.name == sys.argv[2])
logs = collect_logs(spec, ctx, team, [opp] * int(sys.argv[3]), games=1, seed=5, policy="search-d1-allystay", opponent_policy=sys.argv[4])
with open(sys.argv[5], "w") as f:
    for i, g in enumerate(logs):
        f.write(f"##### game {i} {'WIN' if g.won else 'LOSS'}\n{g.text()}\n")
print(sum(g.won for g in logs), len(logs))
