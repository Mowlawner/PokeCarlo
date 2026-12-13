"""Step 2 of the item-activation diagnostic: per member, in how many games its item mattered (rules: docs/item-activation.md).

  item_matter.py --games 40 --out results/data/2026-12-12/item-matter.json [--teams-limit N --opps-limit N]
Doubles: top 5 of the latest doubles search vs the 12 Battle Lab teams. Singles: top 5 of the latest singles search vs the first 12 real teams of the singles pool.
Pilot search-d1-allystay (greedy in singles) vs greedy, open sheets."""
import argparse, asyncio, json, math, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from teamfinder import benchmark, showdown, singlespool
from teamfinder.battle import policy_context
from teamfinder.dex import to_id
from teamfinder.evaluate import Evaluator, OpponentPool
from teamfinder.formats import get_format
from teamfinder.teams import TeamFile, Team

DOUBLES = [f"Search Mono Grass/Off-meta Top {i}" for i in range(1, 6)]
SINGLES = [f"Search Singles/Island 2 Top {i}" for i in range(1, 6)]


def wilson(k, n, z=1.96):
    if n == 0:
        return (0.0, 0.0)
    p = k / n; d = 1 + z * z / n
    c = (p + z * z / 2 / n) / d; h = z * math.sqrt(p * (1 - p) / n + z * z / 4 / n / n) / d
    return (c - h, c + h)


async def run_format(fmt, team_names, opps, games, tf, out, label, teams_limit, opps_limit):
    spec = get_format(fmt); ctx = policy_context(spec)
    ev = Evaluator(spec, ctx, OpponentPool([], 0), policy="search-d1-allystay", opponent_policy="greedy", games_per_opponent=1, concurrency=1, sheets="open", crn=1)
    runner = await ev._get_runner()
    runner.player_a.tracking.matter_teams = (None, None)
    for tn in team_names[:teams_limit]:
        team = tf.get(tn)
        rows = {}
        n_games = wins = 0
        for oi, o in enumerate(opps[:opps_limit]):
            runner.check_teams(team, o)
            m = await runner.play(team, o, games, timeout=900, crn=1)
            for g in m.games:
                n_games += 1; wins += g.winner == "a"
                brought = {to_id(ctx.dex.base_species(sp)) for sp in g.brought_a}
                for spid, p, rule in g.matter_a:
                    r = rows.setdefault(spid, {"brought": 0, "p_sum": 0.0, "any": 0, "rule": rule})
                    if spid in brought:
                        r["brought"] += 1
                        if p is not None:
                            r["p_sum"] += p; r["any"] += p >= 0.5
        members = []
        for s in team.sets:
            spid = to_id(ctx.dex.base_species(s.species))
            r = rows.get(spid, {"brought": 0, "p_sum": 0.0, "any": 0, "rule": None})
            observable = r["rule"] not in (None, "mega")
            members.append({"species": s.species, "item": s.item, "rule": r["rule"], "brought": r["brought"],
                            "rate": round(r["p_sum"] / r["brought"], 4) if observable and r["brought"] else None,
                            "ci": [round(x, 4) for x in wilson(round(r["p_sum"]), r["brought"])] if observable and r["brought"] else None})
        out[f"{fmt}|{tn}"] = {"format": fmt, "team": tn, "games": n_games, "win": round(wins / max(n_games, 1), 3), "members": members}
        print(f"\n{tn}  ({n_games} games, win {wins / max(n_games, 1):.1%})", flush=True)
        for m in members:
            tail = "unobservable" if m["rule"] is None else "Mega stone (designated Mega)" if m["rule"] == "mega" else \
                f"mattered in {m['rate']:5.1%} of {m['brought']} games [{m['ci'][0]:.1%}, {m['ci'][1]:.1%}]" if m["rate"] is not None else "never brought"
            print(f"  {m['species']:18} {str(m['item']):18} {str(m['rule']):10} {tail}", flush=True)
        yield


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--games", type=int, default=40)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--teams-limit", type=int, default=5)
    ap.add_argument("--opps-limit", type=int, default=12)
    ap.add_argument("--names", nargs="*", default=None, help="override the team names (smoke tests)")
    ap.add_argument("--formats", nargs="*", default=["doubles-md", "singles-md"])
    a = ap.parse_args()
    showdown.ensure_server()
    tf = TeamFile.load("my_teams.txt")
    out = json.loads(a.out.read_text()) if a.out.exists() else {}
    all_names = [f"{t.folder}/{t.name}" for t in tf.teams]
    for fmt in a.formats:
        prefixes = DOUBLES if fmt == "doubles-md" else SINGLES
        names = []
        for pre in (a.names if a.names and fmt == "doubles-md" else [] if a.names else prefixes):
            hits = [n for n in all_names if n.startswith(pre) and "clean" not in n.lower()]
            assert len(hits) == 1, (pre, hits)
            names.append(hits[0])
        if fmt == "doubles-md":
            opps = benchmark.load_pool()[0]
        else:
            raw = json.loads(singlespool.POOL_JSON.read_text())
            real = [e["name"] for e in raw["teams"] if e["kind"] == "real"][:12]
            opps = [t for t in singlespool.load() if t.name in set(real)]
            opps.sort(key=lambda t: real.index(t.name))
        assert len(opps) >= min(a.opps_limit, 12), len(opps)
        todo = [n for n in names if f"{fmt}|{n}" not in out]
        async for _ in run_format(fmt, todo, opps, a.games, tf, out, fmt, a.teams_limit, a.opps_limit):
            a.out.parent.mkdir(parents=True, exist_ok=True)
            a.out.write_text(json.dumps(out, indent=1))


asyncio.run(main())
