"""Does the activation rate predict an item's value? Remove one item (item -> none) and compare win rates on the 12 Battle Lab opponents.
Pilot search-d1-allystay vs greedy, CRN, same games for base and ablated team. Output: data/runs/item-ablation.json"""
import argparse, json, sys, math
from dataclasses import replace
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from teamfinder import benchmark, showdown
from teamfinder.battle import policy_context
from teamfinder.evaluate import Evaluator, OpponentPool, ResultCache
from teamfinder.formats import get_format
from teamfinder.teams import Team, TeamFile

CASES = [("Search No Species Prior/Top 1 (g7-17) (91.0%)", s) for s in ("Tyranitar", "Empoleon", "Mimikyu")] + \
        [("Fixtures/Sand", s) for s in ("Excadrill", "Sinistcha", "Milotic")] + \
        [("Search Mono Grass/3 Top 1 (g6-11) (39.7%)", s) for s in ("Meowscarada", "Rillaboom")] + \
        [("Fixtures/Pest Control", s) for s in ("Clefable", "Empoleon")]
ap = argparse.ArgumentParser()
ap.add_argument("--games", type=int, default=300)
ap.add_argument("--out", type=Path, required=True)
a = ap.parse_args()
spec = get_format("doubles-md"); ctx = policy_context(spec); showdown.ensure_server()
tf = TeamFile.load("my_teams.txt")
opps = benchmark.load_pool()[0]
cache = ResultCache(a.out.with_suffix(".sqlite"))
res = json.loads(a.out.read_text()) if a.out.exists() else {}


def play(team):
    ev = Evaluator(spec, ctx, OpponentPool(opps, seed=0), policy="search-d1-allystay", opponent_policy="greedy",
                   games_per_opponent=a.games, concurrency=8, cache=cache, crn=1)
    r = ev.evaluate_sync([team])[0]
    return sum(m.wins for m in r.matchups), sum(m.games for m in r.matchups)


for tname, species in CASES:
    key = f"{tname}|{species}"
    if key in res:
        continue
    team = tf.get(tname)
    base = play(team)
    sets = tuple(replace(s, item=None) if s.species.startswith(species) else s for s in team.sets)
    item = next(s.item for s in team.sets if s.species.startswith(species))
    abl = play(Team(sets, name=f"{team.name} no-{species}-item", format=team.format, folder=team.folder))
    p1, p2 = base[0] / base[1], abl[0] / abl[1]
    se = math.sqrt(p1 * (1 - p1) / base[1] + p2 * (1 - p2) / abl[1])
    res[key] = {"item": item, "base": p1, "ablated": p2, "delta": p1 - p2, "se": se, "games": base[1]}
    print(f"{tname[:40]:40} {species:12} {str(item):16} with {p1:6.1%} without {p2:6.1%}  item worth {100 * (p1 - p2):+5.1f} ± {196 * se:.1f}", flush=True)
    a.out.write_text(json.dumps(res, indent=1))
