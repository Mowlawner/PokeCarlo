"""Kangaskhan Silk Scarf vs Focus Sash, rerun with 200 games per opponent per arm (2,400 per arm), fresh CRN seed 2.
Protocol: benchmarks/preregistered/item_bias_protocol.md (part B)."""
import json, math, sys
from dataclasses import replace
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from teamfinder import showdown, singlespool
from teamfinder.battle import policy_context
from teamfinder.evaluate import Evaluator, OpponentPool, ResultCache
from teamfinder.formats import get_format
from teamfinder.teams import Team, TeamFile

TEAM = "Search Singles/Island 2 Top 1 (g6-36) (19-opp held-out 79%)"
OUT = Path("data/runs/kanga_rerun.json")
GAMES, CRN = 200, 2


def wilson(w, n, z=1.96):
    p = w / n; d = 1 + z * z / n; c = (p + z * z / 2 / n) / d; h = z * math.sqrt(p * (1 - p) / n + z * z / 4 / n / n) / d
    return 100 * (c - h), 100 * (c + h)


def tci(xs, t=2.201):
    n = len(xs); m = sum(xs) / n; sd = (sum((x - m) ** 2 for x in xs) / (n - 1)) ** 0.5
    return m, m - t * sd / n ** 0.5, m + t * sd / n ** 0.5


def main():
    spec = get_format("singles-md"); ctx = policy_context(spec); showdown.ensure_server()
    tf = TeamFile.load("my_teams.txt"); team = tf.get(TEAM)
    raw = json.loads(singlespool.POOL_JSON.read_text())
    real = [e["name"] for e in raw["teams"] if e["kind"] == "real"][:12]
    opps = sorted([t for t in singlespool.load() if t.name in set(real)], key=lambda t: real.index(t.name)); assert len(opps) == 12
    sash = Team(tuple(replace(s, item="Focus Sash") if s.species == "Kangaskhan" else s for s in team.sets), name=team.name + " Kangaskhan Focus Sash", format=team.format, folder=team.folder)
    res = json.loads(OUT.read_text()) if OUT.exists() else {}
    cache = ResultCache(OUT.with_suffix(".sqlite"))
    for key, t in (("scarf", team), ("sash", sash)):
        if key in res:
            continue
        ev = Evaluator(spec, ctx, OpponentPool(opps, seed=0), policy="search-d1-allystay", opponent_policy="greedy", games_per_opponent=GAMES, concurrency=2, cache=cache, crn=CRN)
        res[key] = {m.opponent.name: [m.wins, m.games] for m in ev.evaluate_sync([t])[0].matchups}
        OUT.write_text(json.dumps(res)); print(key, flush=True)
    sc, sa = res["scarf"], res["sash"]
    ws, ns = sum(v[0] for v in sc.values()), sum(v[1] for v in sc.values()); wa, na = sum(v[0] for v in sa.values()), sum(v[1] for v in sa.values())
    d = [100 * (sa[o][0] / sa[o][1] - sc[o][0] / sc[o][1]) for o in sc]
    m, lo, hi = tci(d)
    p1, p2 = ws / ns, wa / na; se = math.sqrt(p1 * (1 - p1) / ns + p2 * (1 - p2) / na)
    print(f"Silk Scarf {100 * p1:.1f}% {tuple(round(x, 1) for x in wilson(ws, ns))} ({ns} games)   Focus Sash {100 * p2:.1f}% {tuple(round(x, 1) for x in wilson(wa, na))} ({na} games)")
    print(f"paired per opponent (Sash minus Scarf): {m:+.2f} [{lo:+.2f},{hi:+.2f}] (n=12);  two-proportion: {100 * (p2 - p1):+.2f} +- {196 * se:.2f}")
    print("verdict:", "item matters (Scarf better)" if hi < 0 else "Sash better" if lo > 0 else "replaceable (no difference)")
    old = json.loads(Path("data/runs/item_ablation2.json").read_text())
    kb = next(k for k in old if k.startswith("base|") and TEAM in k); ka = next(k for k in old if k.startswith("alt|") and TEAM in k and k.endswith("Kangaskhan"))
    w1 = ws + sum(v[0] for v in old[kb].values()); n1 = ns + sum(v[1] for v in old[kb].values())
    w2 = wa + sum(v[0] for v in old[ka].values()); n2 = na + sum(v[1] for v in old[ka].values())
    print(f"pooled with the first run: Scarf {100 * w1 / n1:.1f}% ({n1}) vs Sash {100 * w2 / n2:.1f}% ({n2}): Sash minus Scarf {100 * (w2 / n2 - w1 / n1):+.2f}")


if __name__ == "__main__":
    main()
