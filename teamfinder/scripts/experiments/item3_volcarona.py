"""Does the real lab's fixed Volcarona Glimmora lineup explain 30-0? Our pilot vs a search-d1 opponent whose preview is forced to the
lab's lineups (benchmarks/lab_lineups.json, entries with Volcarona) or free. Also prints the free opponent's leads."""
import json, re, sys, collections
from pathlib import Path
from types import SimpleNamespace
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "benchmarks")]
from force_preview import register                                               # noqa: E402
from teamfinder import benchmark, showdown                                       # noqa: E402
from teamfinder.battle import policy_context                                     # noqa: E402
from teamfinder.evaluate import Evaluator, OpponentPool, ResultCache             # noqa: E402
from teamfinder.exploitcheck import collect_logs                                 # noqa: E402
from teamfinder.formats import get_format                                        # noqa: E402
from teamfinder.teams import TeamFile                                            # noqa: E402

spec = get_format("doubles-md"); ctx = policy_context(spec)
team = TeamFile.load("my_teams.txt").get("Search No Species Prior/Top 1 (g7-17) (91.0%)")
opp = next(t for t in benchmark.load_pool()[0] if t.name == "Volcarona Glimmora")
showdown.ensure_server()
SC = {"free": None,
      "lab A: Salamence+Volcarona lead": {"lead": ["salamence", "volcarona"], "bring": ["basculegion", "glimmora"], "mega": "salamence"},
      "lab B: Volcarona+Rillaboom lead": {"lead": ["volcarona", "rillaboom"], "bring": ["basculegion", "glimmora"], "mega": "salamence"},
      "lab C: Basculegion+Rillaboom lead, Volcarona back": {"lead": ["basculegion", "rillaboom"], "bring": ["kingambit", "volcarona"], "mega": "salamence"},
      "no Volcarona": {"lead": ["salamence", "glimmora"], "bring": ["kingambit", "rillaboom"], "mega": "salamence"}}
cache = ResultCache(ROOT / "data/runs/item3_volc.sqlite")
out = {}
for label, force in SC.items():
    pol = "search-d1" if force is None else f"force:volc:{label}"
    if force is not None:
        register(pol, force)
    ev = Evaluator(spec, ctx, OpponentPool([opp], seed=0), policy="search-d1-allystay", opponent_policy=pol,
                   games_per_opponent=300, concurrency=8, cache=cache, crn=1)
    m = ev.evaluate_sync([team])[0].matchups[0]
    out[label] = m.wins / m.games
    print(f"{label:50} {100 * m.wins / m.games:5.1f}%  ({m.wins:.0f}/{m.games})", flush=True)
logs = collect_logs(spec, ctx, team, [opp] * 40, games=1, seed=5, policy="search-d1-allystay", opponent_policy="search-d1")
leads = collections.Counter(); brought = collections.Counter()
for g in logs:
    sends = [s for w, s in re.findall(r"^  (US|OPP) +sends (\S+)", g.text(), re.M) if w == "OPP"]
    leads[tuple(sorted(sends[:2]))] += 1
    brought.update(set(sends))
print("free opponent (search-d1) leads, 40 games:", leads.most_common(6))
print("entered the field:", dict(brought))
