"""How often each hazard model lays hazards / removes them / switches, on the three validation teams that carry hazard moves.
Protocol: benchmarks/preregistered/singles_hazards_protocol.md (reported so a pass is not read as hazards doing more than they do)."""
import json, sys
from collections import Counter
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from teamfinder import battle, pkmnteams, showdown                              # noqa: E402
from teamfinder.exploitcheck import collect_logs                                # noqa: E402
from teamfinder.formats import get_format                                       # noqa: E402
from teamfinder.teams import TeamFile                                           # noqa: E402

TEAMS = ["Search Singles/Island 1 Top 2 (g6-70) (19-opp held-out 68%)", "Search Singles/Island 1 Top 3 (g6-1) (19-opp held-out 74%)", "Search Singles/Island 2 Top 2 (g4-22) (19-opp held-out 68%)"]
ARMS = {"none": "search-d1-allystay-hznone", "basic": "search-d1-allystay-hzbasic", "full": "search-d1-allystay-hzfull"}
SET = {"stealthrock", "spikes", "toxicspikes", "stickyweb"}; REM = {"rapidspin", "defog", "courtchange", "mortalspin", "tidyup"}
spec = get_format("singles-md"); ctx = battle.policy_context(spec); showdown.ensure_server()
opps = [t for _, _, t in pkmnteams.held_out("singles-md")]; tf = TeamFile.load("my_teams.txt"); out = {}
for tn in TEAMS:
    for arm, pol in ARMS.items():
        logs = collect_logs(spec, ctx, tf.get(tn), opps, games=4, seed=5, policy=pol, opponent_policy="search-d1-allystay-hzbasic")
        c = Counter()
        for g in logs:
            c["games"] += 1; c["wins"] += g.won
            for m in g.log:
                if len(m) > 3 and m[1] == "move" and m[2][:2] == g.role:
                    mid = m[3].lower().replace(" ", "")
                    c["set"] += mid in SET; c["remove"] += mid in REM; c["moves"] += 1
                elif len(m) > 3 and m[1] == "switch" and m[2][:2] == g.role:
                    c["switches"] += 1
        out[f"{tn}|{arm}"] = dict(c)
        print(f"{tn[:40]:40} {arm:5} games {c['games']} wins {100 * c['wins'] / c['games']:.1f}%  hazard moves/game {c['set'] / c['games']:.2f}  removal moves/game {c['remove'] / c['games']:.2f}  switches/game {c['switches'] / c['games']:.2f}", flush=True)
Path("data/runs/hazards_usage.json").write_text(json.dumps(out))
