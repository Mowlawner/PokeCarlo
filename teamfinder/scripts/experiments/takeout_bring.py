"""Takeout forced brings on the singles M-D pool. Protocol: benchmarks/preregistered/takeout_bring_protocol.md

  takeout_bring.py run       # 4 arms x 34 opponents x 50 games, strong opponents, CRN 1 (+ scorer diagnostics from arm a)
  takeout_bring.py analyse

Run under `nice -n 19`; 2 concurrent battles.
"""
from __future__ import annotations

import asyncio, itertools, json, math, sys, time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2])); sys.path.insert(0, str(Path(__file__).resolve().parent))
from teamfinder import battle, pkmnteams, showdown                              # noqa: E402
from teamfinder.bot.forced import ForcedSearch                                  # noqa: E402
from teamfinder.dex import to_id                                                # noqa: E402
from teamfinder.evaluate import Evaluator, OpponentPool, ResultCache            # noqa: E402
from teamfinder.formats import get_format                                       # noqa: E402
from teamfinder.teams import TeamFile                                           # noqa: E402
from lab_1b import rate                                                         # noqa: E402

OUT = Path("data/runs/takeout_bring.json")
TAKEOUT = "Search Singles/Island 2 Top 4 (g6-42) (19-opp held-out 82%)"
PILOT = "search-d1-allystay"
GAMES = 50
CONC = 2
BRINGS = {"b": ("Quaquaval", "Charizard", "Mimikyu"), "c": ("Quaquaval", "Charizard", "Primarina"),
          "d": ("Charizard", "Mimikyu", "Sneasler")}
LABEL = {"a": "(a) own pick", "b": "(b) Quaq lead + Zard + Mimikyu", "c": "(c) Quaq lead + Zard + Primarina",
         "d": "(d) Zard + Mimikyu + Sneasler (own lead)"}
DIAG: dict[str, dict] = {}          # battle tag -> scorer diagnostics (arm a)


class Recording(ForcedSearch):
    """Plays exactly like search-d1-allystay (no force) and records the scorer's per-member values for each preview."""

    def _preview_choice(self, battle_, bring):
        order = super()._preview_choice(battle_, bring)
        lp = self.last_preview
        names = [to_id(n) for n in lp["names"]]
        m = len(lp["foes"]) or 1
        idx = {n: i for i, n in enumerate(names)}
        best = tuple(sorted(lp["best"]))
        subs = list(itertools.combinations(range(len(names)), 3))
        val = {s: sum(lp["parts"](s).values()) for s in subs}
        ranked = sorted(subs, key=lambda s: -val[s])

        def sub_info(s):
            s = tuple(sorted(s))
            return {"members": [names[i] for i in s], "value": val[s], "rank": ranked.index(s) + 1, "parts": lp["parts"](s)}
        brings = {"a": sub_info(best)}
        for k, b in BRINGS.items():
            brings[k] = sub_info([idx[to_id(x)] for x in b])
        DIAG[battle_.battle_tag] = {
            "foes": [to_id(f) for f in lp["foes"]],
            "members": {n: {"matchup": sum(lp["matchup"][i]) / m, "off": sum(lp["off"][i]) / m, "dfn": sum(lp["dfn"][i]) / m,
                            "mega": lp["mega_value"].get(i), "support": lp["support"][i], "lead": lp["lead_value"]((i,), best),
                            "per_foe": [[round(lp["off"][i][j], 3), round(lp["dfn"][i][j], 3)] for j in range(m)]}
                        for i, n in enumerate(names)},
            "brings": brings}
        return order


def _forced(force=None, force_bring=None):
    def make(ctx, seed=None):
        p = ForcedSearch(ctx.dex, ctx.prior, seed=seed, depth=1, ally_cost=True, ally_stay=True)
        p.force, p.force_bring = force, force_bring
        return p
    return make


battle.POLICIES["takeout-a"] = lambda ctx, seed=None: Recording(ctx.dex, ctx.prior, seed=seed, depth=1, ally_cost=True, ally_stay=True)
battle.POLICIES["takeout-b"] = _forced(force=BRINGS["b"])
battle.POLICIES["takeout-c"] = _forced(force=BRINGS["c"])
battle.POLICIES["takeout-d"] = _forced(force_bring=BRINGS["d"])


def run():
    showdown.ensure_server()
    spec = get_format("singles-md"); ctx = battle.policy_context(spec)
    opps = [t for _, _, t in pkmnteams.held_out("singles-md")]; assert len(opps) == 34
    team = TeamFile.load("my_teams.txt").get(TAKEOUT)
    res = json.loads(OUT.read_text()) if OUT.exists() else {}
    cache = ResultCache(OUT.with_suffix(".sqlite"))

    async def go():
        for arm in "abcd":
            if arm in res:
                continue
            ev = Evaluator(spec, ctx, OpponentPool(opps, seed=0), policy=f"takeout-{arm}", opponent_policy=PILOT,
                           games_per_opponent=GAMES, concurrency=CONC, cache=cache, crn=1)
            runner = await ev._get_runner()
            tr = runner.player_a.tracking
            before = set(tr.played)
            t0 = time.perf_counter()
            r = await ev.evaluate(team)
            new = [k for k in tr.played if k not in before]
            res[arm] = {"opp": {mm.opponent.name: [mm.wins, mm.games] for mm in r.matchups},
                        "lineups": dict(Counter(" ".join(to_id(s) for s in tr.played[k]) for k in new)),
                        "games_tracked": len(new), "wall": time.perf_counter() - t0}
            if arm == "a":      # the preview is deterministic per opponent sheet; analyse() maps sheets to opponents by species
                res["diag"] = {"by_tag": DIAG}
            print(f"{LABEL[arm]:42} {rate(res[arm]['opp'])[0]:5.1f}%  ({len(new)} games, {res[arm]['wall']:.0f}s)", flush=True)
            OUT.write_text(json.dumps(res))
    asyncio.run(go())


# ---------------------------------------------------------------------------------------------- analysis
def paired(a, b, t=2.035):
    d = [100 * (b[o][0] / b[o][1] - a[o][0] / a[o][1]) for o in a]
    n = len(d); m = sum(d) / n; sd = math.sqrt(sum((x - m) ** 2 for x in d) / (n - 1))
    return m, m - t * sd / math.sqrt(n), m + t * sd / math.sqrt(n), d


def analyse():
    res = json.loads(OUT.read_text())
    print(f"Takeout on the singles M-D pool (34 x {GAMES}), opponents {PILOT}, CRN 1 (paired by seed). Wilson 95% CI over games.")
    for arm in "abcd":
        r = rate(res[arm]["opp"])
        top = sorted(res[arm]["lineups"].items(), key=lambda x: -x[1])[:4]
        print(f"  {LABEL[arm]:42} {r[0]:5.1f} [{r[1]:.1f}, {r[2]:.1f}]  n={sum(v[1] for v in res[arm]["opp"].values())}  lineups (lead first): "
              + ", ".join(f"{k} {v}" for k, v in top))
    print("\ncontrasts: mean over opponents, opponent-clustered paired 95% CI (df 33)")
    opps = list(res["a"]["opp"])
    for x, y in (("a", "b"), ("a", "c"), ("a", "d"), ("d", "b")):
        m, lo, hi, d = paired(res[x]["opp"], res[y]["opp"])
        verdict = "better" if lo > 0 else "worse" if hi < 0 else "no detectable difference"
        print(f"  {y} - {x}: {m:+5.1f} [{lo:+.1f}, {hi:+.1f}]  -> {verdict}")
        big = sorted(range(len(opps)), key=lambda i: -abs(d[i]))[:5]
        print("     largest: " + "; ".join(f"{opps[i]} {y} {100 * res[y]['opp'][opps[i]][0] / GAMES:.0f} vs {x} "
                                         f"{100 * res[x]['opp'][opps[i]][0] / GAMES:.0f}" for i in big))
    diag(res)


def _mean_record(ds):
    """Mean over previews of the same opponent sheet; ranks are means; "own_picks" counts the own brings."""
    def avg(xs):
        xs = [x for x in xs if x is not None]
        return sum(xs) / len(xs) if xs else None
    mems = list(ds[0]["members"])
    m = len(ds[0]["foes"])
    out = {"foes": ds[0]["foes"], "n": len(ds), "members": {}, "brings": {},
           "own_picks": dict(Counter(" ".join(d["brings"]["a"]["members"]) for d in ds))}
    for n in mems:
        xs = [d["members"][n] for d in ds]
        out["members"][n] = {k: avg([x[k] for x in xs]) for k in ("matchup", "off", "dfn", "mega", "support", "lead")}
        out["members"][n]["per_foe"] = [[avg([x["per_foe"][j][0] for x in xs]), avg([x["per_foe"][j][1] for x in xs])] for j in range(m)]
    for k in ds[0]["brings"]:
        bs = [d["brings"][k] for d in ds]
        out["brings"][k] = {"members": bs[0]["members"] if k != "a" else max(out["own_picks"], key=out["own_picks"].get).split(),
                            "value": avg([b["value"] for b in bs]), "rank": avg([b["rank"] for b in bs]),
                            "parts": {p: avg([b["parts"][p] for b in bs]) for p in bs[0]["parts"]}}
    return out


def diag(res):
    dg = res.get("diag", {}).get("by_tag", {})
    if not dg:
        print("no diagnostics"); return
    # Deviation from the protocol: the preview is NOT deterministic per sheet (the opponents' sets are re-guessed each game,
    # state.py), so every record is a mean over that sheet's 50 previews
    groups = {}
    for tag, d in dg.items():
        groups.setdefault(tuple(d["foes"]), []).append(d)
    per_sheet = {k: _mean_record(v) for k, v in groups.items()}
    sheets = list(per_sheet.values())
    n_vary = sum(len({tuple(d["brings"]["a"]["members"]) for d in v}) > 1 for v in groups.values())
    print(f"\nscorer diagnostics: {len(sheets)} opponent sheets x {len(dg) // max(len(sheets), 1)} previews (means shown); "
          f"own bring varies between previews of the same sheet for {n_vary} of {len(sheets)} sheets")
    name_of = {tuple(sorted(to_id(x.species) for x in t.sets)): t.name for _, _, t in pkmnteams.held_out("singles-md")}
    by_name = {name_of.get(tuple(sorted(k))): v for k, v in per_sheet.items()}
    m, lo, hi, d = paired(res["a"]["opp"], res["b"]["opp"])
    opps = list(res["a"]["opp"])
    order = sorted(range(len(opps)), key=lambda i: d[i])
    for i in order[-3:][::-1] + order[:3]:
        o = opps[i]; s = by_name.get(o)
        if s is None:
            print(f"  {o}: no preview recorded"); continue
        print(f"\n  vs {o} [{', '.join(s['foes'])}]: (b) {100 * res['b']['opp'][o][0] / GAMES:.0f}% vs (a) {100 * res['a']['opp'][o][0] / GAMES:.0f}%;"
              f" own brings {s['own_picks']} value {s['brings']['a']['value']:.3f};"
              f" (b) mean rank {s['brings']['b']['rank']:.1f} value {s['brings']['b']['value']:.3f}; (c) mean rank {s['brings']['c']['rank']:.1f} value {s['brings']['c']['value']:.3f}")
        for n, x in s["members"].items():
            print(f"    {n:10} matchup {x['matchup']:+.3f} off {x['off']:.3f} dfn {x['dfn']:.3f} lead {x['lead']:+.3f} support {x['support']:.2f}"
                  f" mega {x['mega'] if x['mega'] is None else round(x['mega'], 3)}  per foe off/dfn: "
                  + " ".join(f"{f[:6]} {a:.2f}/{b:.2f}" for f, (a, b) in zip(s["foes"], x["per_foe"])))
    mems = list(sheets[0]["members"])
    print(f"  pool-wide means per member: {'member':12} {'matchup':>8} {'off':>6} {'dfn':>6} {'lead':>6} {'support':>8} {'mega':>6}")
    for n in mems:
        xs = [s["members"][n] for s in sheets]
        mg = [x["mega"] for x in xs if x["mega"] is not None]
        print(f"  {'':27}{n:12} {sum(x['matchup'] for x in xs) / len(xs):8.3f} {sum(x['off'] for x in xs) / len(xs):6.3f} "
              f"{sum(x['dfn'] for x in xs) / len(xs):6.3f} {sum(x['lead'] for x in xs) / len(xs):6.3f} "
              f"{sum(x['support'] for x in xs) / len(xs):8.3f} {(sum(mg) / len(mg)) if mg else float('nan'):6.3f}")
    print("  bring value and rank among 20 (mean over sheets), with mean parts:")
    for k in "abcd":
        bs = [s["brings"][k] for s in sheets]
        parts = {p: sum(b["parts"][p] for b in bs) / len(bs) for p in bs[0]["parts"]}
        print(f"    {LABEL[k][:34]:34} value {sum(b['value'] for b in bs) / len(bs):.3f}  rank {sum(b['rank'] for b in bs) / len(bs):5.1f} "
              f"(sheet means {min(b['rank'] for b in bs):.1f}-{max(b['rank'] for b in bs):.1f})  "
              + " ".join(f"{p}={v:.3f}" for p, v in parts.items()))


if __name__ == "__main__":
    {"run": run, "analyse": analyse}[sys.argv[1]]()
