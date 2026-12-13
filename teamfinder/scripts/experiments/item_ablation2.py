"""Step 3 of the item-activation diagnostic: is a flagged ("rarely mattered") item replaceable?

  item_ablation2.py resolve   # write benchmarks/preregistered/item_ablation_cases.json (the alternative item per flagged slot; commit before running)
  item_ablation2.py run       # base team vs the team with the alternative item, 12 opponents x 100 games, paired by opponent
Protocol: benchmarks/preregistered/item_ablation_protocol.md"""
import asyncio, json, math, sys
from dataclasses import replace
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from teamfinder import benchmark, showdown, singlespool
from teamfinder.battle import policy_context
from teamfinder.deadweight import _dead_item_for_set
from teamfinder.dex import to_id
from teamfinder.evaluate import Evaluator, OpponentPool, ResultCache
from teamfinder.formats import get_format
from teamfinder.teams import Team, TeamFile

FLAGS = Path("results/data/2026-12-12/item-matter-flags.json")
CASES = Path("benchmarks/preregistered/item_ablation_cases.json")
OUT = Path("data/runs/item_ablation2.json")
GAMES = 100
NEUTRAL = ["Sitrus Berry", "Leftovers"]


def alternative(ctx, team, idx):
    """First item by usage for the member's species that is not the current item, not on the team, not a Mega stone and not dead on this set;
    else the first neutral item (Sitrus Berry, Leftovers) not on the team."""
    s = team.sets[idx]
    on_team = {to_id(x.item) for x in team.sets}
    ranked = {}
    for c in ctx.prior.for_species(s.species):
        for it, p in c.items.items():
            if it:
                ranked[it] = ranked.get(it, 0.0) + p * max(c.usage, 1e-9)
    for it, p in sorted(ranked.items(), key=lambda kv: -kv[1]):
        i = to_id(it)
        if i == to_id(s.item) or i in on_team or ctx.dex.is_mega_stone(it):
            continue
        if _dead_item_for_set(s, i, ctx.dex):
            continue
        return it, f"most-used legal item of {s.species} in the usage prior ({p:.3g})"
    for it in NEUTRAL:
        if to_id(it) not in on_team and to_id(it) != to_id(s.item):
            return it, "no usage data: neutral item"
    raise SystemExit("no alternative")


def resolve():
    tf = TeamFile.load("my_teams.txt")
    ctxs = {}
    out = []
    for f in json.loads(FLAGS.read_text()):
        spec = get_format("doubles-md" if f["format"] == "doubles-md" else "singles-md")
        ctx = ctxs.setdefault(f["format"], policy_context(spec))
        team = tf.get(f["team"])
        idx = next(i for i, s in enumerate(team.sets) if s.species == f["species"])
        alt, why = alternative(ctx, team, idx)
        out.append({"format": f["format"], "team": f["team"], "species": f["species"], "item": f["item"], "alt": alt, "why": why, "matter_rate": f["rate"]})
        print(f"{f['team'].split('/', 1)[1][:30]:30} {f['species']:22} {f['item']:15} -> {alt:16} {why}")
    CASES.write_text(json.dumps(out, indent=1))


def tci(xs):
    n = len(xs); m = sum(xs) / n
    sd = (sum((x - m) ** 2 for x in xs) / (n - 1)) ** 0.5 if n > 1 else 0.0
    t = {11: 2.201, 15: 2.131}.get(n - 1, 1.96)
    return m, m - t * sd / n ** 0.5, m + t * sd / n ** 0.5


async def run():
    cases = json.loads(CASES.read_text())
    tf = TeamFile.load("my_teams.txt")
    res = json.loads(OUT.read_text()) if OUT.exists() else {}
    showdown.ensure_server()
    ctxs, opps = {}, {}
    cache = ResultCache(OUT.with_suffix(".sqlite"))
    raw = json.loads(singlespool.POOL_JSON.read_text())
    real = [e["name"] for e in raw["teams"] if e["kind"] == "real"][:12]
    sopps = sorted([t for t in singlespool.load() if t.name in set(real)], key=lambda t: real.index(t.name))
    for fmt in ("doubles-md", "singles-md"):
        spec = get_format(fmt); ctxs[fmt] = (spec, policy_context(spec))
        opps[fmt] = benchmark.load_pool()[0] if fmt == "doubles-md" else sopps
        assert len(opps[fmt]) == 12

    def play(fmt, team):
        spec, ctx = ctxs[fmt]
        ev = Evaluator(spec, ctx, OpponentPool(opps[fmt], seed=0), policy="search-d1-allystay", opponent_policy="greedy", games_per_opponent=GAMES,
                       concurrency=2, cache=cache, crn=1)
        ms = ev.evaluate_sync([team])[0].matchups
        return {m.opponent.name: [m.wins, m.games] for m in ms}

    for c in cases:
        team = tf.get(c["team"])
        for key, t in ((f"base|{c['team']}", team), (f"alt|{c['team']}|{c['species']}", None)):
            if key in res:
                continue
            if t is None:
                sets = tuple(replace(s, item=c["alt"]) if s.species == c["species"] else s for s in team.sets)
                t = Team(sets, name=f"{team.name} {c['species']} {c['alt']}", format=team.format, folder=team.folder)
            res[key] = play(c["format"], t)
            w = sum(x[0] for x in res[key].values()); n = sum(x[1] for x in res[key].values())
            print(f"{key[:70]:70} {100 * w / n:5.1f}%", flush=True)
            OUT.write_text(json.dumps(res))
    analyse(cases, res)


def analyse(cases, res):
    diffs = []
    print()
    for c in cases:
        b, a = res[f"base|{c['team']}"], res[f"alt|{c['team']}|{c['species']}"]
        d = [100 * (a[o][0] / a[o][1] - b[o][0] / b[o][1]) for o in b]
        m, lo, hi = tci(d)
        wb = sum(x[0] for x in b.values()) / sum(x[1] for x in b.values()); wa = sum(x[0] for x in a.values()) / sum(x[1] for x in a.values())
        verdict = "item matters (alt worse)" if hi < 0 else "alt better" if lo > 0 else "replaceable (alt not worse)"
        diffs.append(m)
        print(f"{c['team'].split('/', 1)[1][:28]:28} {c['species']:20} {c['item']:14} -> {c['alt']:14} base {100 * wb:5.1f}% alt {100 * wa:5.1f}%  diff {m:+5.1f} [{lo:+5.1f},{hi:+5.1f}]  {verdict}")
    m, lo, hi = tci(diffs)
    print(f"\npooled over {len(diffs)} cases: {m:+.2f} [{lo:+.2f}, {hi:+.2f}] (t interval over cases)")


if __name__ == "__main__":
    if sys.argv[1] == "resolve":
        resolve()
    else:
        asyncio.run(run())
