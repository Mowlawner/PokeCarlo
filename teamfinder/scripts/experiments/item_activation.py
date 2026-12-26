"""Per team, per member: how often the item does something (itemuse.py), given the member was brought.
python scripts/experiments/item_activation.py --games 40 --out results/data/2026-12-11/item-activation.json"""
import argparse, asyncio, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from teamfinder import benchmark, showdown
from teamfinder.battle import policy_context
from teamfinder.battlepool import BattlePool, Job
from teamfinder.dex import to_id
from teamfinder.formats import get_format
from teamfinder.itemuse import observable
from teamfinder.teams import TeamFile

TEAMS = ["Search No Species Prior/Top 1 (g7-17) (91.0%)", "Search No Species Prior/Top 2 (g8-79) (84.7%)",
         "Search No Species Prior/Top 3 (g8-4) (85.7%)", "Fixtures/Sand", "Fixtures/Pest Control",
         "Search Mono Grass/3 Top 1 (g6-11) (39.7%)", "Search Mono Grass/Off-meta Top 1 (g8-18) (41.0%)"]
ap = argparse.ArgumentParser()
ap.add_argument("--games", type=int, default=40)
ap.add_argument("--teams", nargs="*", default=TEAMS)
ap.add_argument("--out", type=Path, required=True)
a = ap.parse_args()
spec = get_format("doubles-md"); ctx = policy_context(spec); showdown.ensure_server()
tf = TeamFile.load("my_teams.txt")
opps = benchmark.load_pool()[0]
out = {}
for name in a.teams:
    team = tf.get(name)
    pool = BattlePool(spec, ctx, policy="search-d1-allystay", opponent_policy="greedy", pairs=4, concurrency=4, seed=11)
    res = asyncio.run(pool.run([Job(team, o, a.games, o.name) for o in opps]))
    n = sum(r.games for r in res); wins = sum(r.wins for r in res)
    brought, fired = {}, {}
    for r in res:
        for k, v in r.brought.items(): brought[k] = brought.get(k, 0) + v
        for k, v in r.fired.items(): fired[k] = fired.get(k, 0) + v
    rows = []
    for s in team.sets:
        sid = to_id(s.species); b = brought.get(sid, 0)
        obs = observable(s.item, ctx.dex) and to_id(s.ability) != "illusion"
        rows.append({"species": s.species, "item": s.item, "observable": obs, "games": n, "brought": b,
                     "fired": fired.get(sid, 0) if obs else None, "rate": round(fired.get(sid, 0) / b, 3) if obs and b else None})
    out[name] = {"games": n, "win": round(wins / n, 3), "members": rows}
    print(f"\n{name}  ({n} games, win {wins / n:.1%})")
    for r in rows:
        print(f"  {r['species']:16} {str(r['item']):18} brought {r['brought'] / n:5.0%}  " +
              (f"fired in {r['rate']:5.1%} of those" if r["rate"] is not None else "unobservable" if not r["observable"] else "never brought"))
    args = a.out.write_text(json.dumps(out, indent=1))
