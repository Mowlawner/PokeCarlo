"""Re-run after the bring scorer speed fix and the pivot fix. Protocol: benchmarks/preregistered/speed_scorer_protocol.md, part 3.

  speed_rerun.py run       # Takeout: own-flat, own-ko, (b), (c), (d, ko lead); other 9 singles finalists: own-flat, own-ko
  speed_rerun.py analyse   # win rates, Quaquaval gap under old/new bot and scorer, decision rule

Same seeds as the 2026-12-15 run (singles M-D pool, 34 x 50, CRN 1). Run under `nice -n 19`; 2 concurrent battles.
"""
from __future__ import annotations

import asyncio, gzip, json, math, sys, time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2])); sys.path.insert(0, str(Path(__file__).resolve().parent))
import takeout_bring as tb                                                      # noqa: E402
from teamfinder import battle, pkmnteams, showdown                              # noqa: E402
from teamfinder.bot.forced import ForcedSearch                                  # noqa: E402
from teamfinder.dex import to_id                                                # noqa: E402
from teamfinder.evaluate import Evaluator, OpponentPool, ResultCache            # noqa: E402
from teamfinder.formats import get_format                                       # noqa: E402
from teamfinder.teams import TeamFile                                           # noqa: E402
from lab_1b import rate                                                         # noqa: E402
from singles_bring import TEAMS, short                                          # noqa: E402

OUT = Path("data/runs/speed_rerun.json")
OLD = Path("results/data/2026-12-15/takeout-bring.json.gz")
GAMES = 50
KW = dict(depth=1, ally_cost=True, ally_stay=True)


def _rec(mode):
    return lambda ctx, seed=None: tb.Recording(ctx.dex, ctx.prior, seed=seed, preview_speed=mode, **KW)


def _forced(mode, force=None, force_bring=None):
    def make(ctx, seed=None):
        p = ForcedSearch(ctx.dex, ctx.prior, seed=seed, preview_speed=mode, **KW)
        p.force, p.force_bring = force, force_bring
        return p
    return make


battle.POLICIES.update({
    "tk2-own-flat": _rec("flat"), "tk2-own-ko": _rec("ko"),
    "tk2-b": _forced("flat", force=tb.BRINGS["b"]), "tk2-c": _forced("flat", force=tb.BRINGS["c"]),
    "tk2-d": _forced("ko", force_bring=tb.BRINGS["d"])})
TAKEOUT_ARMS = {"own-flat": "tk2-own-flat", "own-ko": "tk2-own-ko", "b": "tk2-b", "c": "tk2-c", "d": "tk2-d"}
OTHER_ARMS = {"own-flat": "search-d1-allystay-flat", "own-ko": "search-d1-allystay-ko"}


def run():
    showdown.ensure_server()
    spec = get_format("singles-md"); ctx = battle.policy_context(spec)
    opps = [t for _, _, t in pkmnteams.held_out("singles-md")]; assert len(opps) == 34
    tf = TeamFile.load("my_teams.txt")
    res = json.loads(OUT.read_text()) if OUT.exists() else {}
    cache = ResultCache(OUT.with_suffix(".sqlite"))
    jobs = [(tb.TAKEOUT, a, p) for a, p in TAKEOUT_ARMS.items()] + [(t, a, p) for t in TEAMS if t != tb.TAKEOUT for a, p in OTHER_ARMS.items()]

    async def go():
        for tn, arm, pol in jobs:
            key = f"{arm}|{tn}"
            if key in res:
                continue
            ev = Evaluator(spec, ctx, OpponentPool(opps, seed=0), policy=pol, opponent_policy=tb.PILOT,
                           games_per_opponent=GAMES, concurrency=2, cache=cache, crn=1)
            runner = await ev._get_runner()
            tr = runner.player_a.tracking
            before = set(tr.played)
            tb.DIAG.clear()
            t0 = time.perf_counter()
            r = await ev.evaluate(tf.get(tn))
            new = [k for k in tr.played if k not in before]
            res[key] = {"opp": {m.opponent.name: [m.wins, m.games] for m in r.matchups},
                        "lineups": dict(Counter(" ".join(to_id(s) for s in tr.played[k]) for k in new)),
                        "games_tracked": len(new), "wall": time.perf_counter() - t0}
            if tb.DIAG:     # member means over all previews (Takeout own arms)
                mems = list(next(iter(tb.DIAG.values()))["members"])
                res[key]["members"] = {n: {f: sum(d["members"][n][f] for d in tb.DIAG.values()) / len(tb.DIAG)
                                           for f in ("matchup", "off", "dfn", "lead", "support")} for n in mems}
            print(f"{key[:72]:72} {rate(res[key]['opp'])[0]:5.1f}%  ({len(new)} games, {res[key]['wall']:.0f}s)", flush=True)
            OUT.write_text(json.dumps(res))
    asyncio.run(go())


def paired(a, b, t=2.035):
    d = [100 * (b[o][0] / b[o][1] - a[o][0] / a[o][1]) for o in a]
    n = len(d); m = sum(d) / n; sd = math.sqrt(sum((x - m) ** 2 for x in d) / (n - 1))
    return m, m - t * sd / math.sqrt(n), m + t * sd / math.sqrt(n)


def fmt(c):
    return f"{c[0]:+5.1f} [{c[1]:+.1f}, {c[2]:+.1f}]"


def analyse():
    res = json.loads(OUT.read_text())
    old = json.loads(gzip.open(OLD).read())
    T = tb.TAKEOUT
    print(f"Takeout, singles M-D pool 34 x {GAMES}, CRN 1 (same seeds as 2026-12-15), final bot (pivot fix). Wilson 95% CI.")
    for arm in TAKEOUT_ARMS:
        e = res[f"{arm}|{T}"]; r = rate(e["opp"])
        top = sorted(e["lineups"].items(), key=lambda x: -x[1])[:4]
        print(f"  {arm:9} {r[0]:5.1f} [{r[1]:.1f}, {r[2]:.1f}]  lineups: " + ", ".join(f"{k} {v}" for k, v in top))
    for arm in "abcd":
        r = rate(old[arm]["opp"]); print(f"  old bot {arm}: {r[0]:5.1f} [{r[1]:.1f}, {r[2]:.1f}]")
    print("\nQuaquaval gap (own - forced), opponent-clustered paired 95% CI:")
    g = lambda a, b: paired(b["opp"], a["opp"])
    rows = (("(i) old bot, old scorer (2026-12-15)", old["a"], old["b"], old["c"], old["d"]),
            ("(ii) final bot, old scorer", res[f"own-flat|{T}"], res[f"b|{T}"], res[f"c|{T}"], res[f"d|{T}"]),
            ("(iii) final bot, new scorer", res[f"own-ko|{T}"], res[f"b|{T}"], res[f"c|{T}"], res[f"d|{T}"]))
    for name, own, b, c, d in rows:
        print(f"  {name:38} own-(b) {fmt(g(own, b))}   own-(c) {fmt(g(own, c))}   (d)-own {fmt(paired(own['opp'], d['opp']))}")
    print("  forced arms, final bot minus old bot (same seeds): " + "  ".join(
        f"{k} {fmt(paired(old[k]['opp'], res[f'{k}|{T}']['opp']))}" for k in "bcd"))
    lu = res[f"own-ko|{T}"]["lineups"]; n = sum(lu.values())
    for m in ("quaquaval", "primarina"):
        print(f"  own-ko brings {m} in {sum(v for k, v in lu.items() if m in k.split())}/{n} games, leads it in "
              f"{sum(v for k, v in lu.items() if k.split()[0] == m)}")
    for arm in ("own-flat", "own-ko"):
        mm = res[f"{arm}|{T}"].get("members", {})
        print(f"  {arm} member means: " + "; ".join(f"{k} m {v['matchup']:.3f} off {v['off']:.3f} dfn {v['dfn']:.3f} sup {v['support']:.2f}" for k, v in mm.items()))
    print("\nDECISION RULE: own-ko - own-flat over the 10 singles finalists (pooled: per opponent mean over teams; CI clustered by opponent)")
    per_team = {}
    for tn in TEAMS:
        a, b = res[f"own-flat|{tn}"]["opp"], res[f"own-ko|{tn}"]["opp"]
        per_team[tn] = paired(a, b)
        ra, rb = rate(a), rate(b)
        print(f"  {short(tn):16} flat {ra[0]:5.1f} [{ra[1]:.1f}, {ra[2]:.1f}]  ko {rb[0]:5.1f} [{rb[1]:.1f}, {rb[2]:.1f}]  ko-flat {fmt(per_team[tn])}")
    opps = list(res[f"own-flat|{T}"]["opp"])
    pooled_a = {o: [sum(res[f"own-flat|{tn}"]["opp"][o][0] for tn in TEAMS), sum(res[f"own-flat|{tn}"]["opp"][o][1] for tn in TEAMS)] for o in opps}
    pooled_b = {o: [sum(res[f"own-ko|{tn}"]["opp"][o][0] for tn in TEAMS), sum(res[f"own-ko|{tn}"]["opp"][o][1] for tn in TEAMS)] for o in opps}
    pc, tc = paired(pooled_a, pooled_b), per_team[T]
    ok1, ok2 = pc[2] >= 0, tc[2] >= 0
    print(f"  pooled ko-flat {fmt(pc)} -> {'pass' if ok1 else 'FAIL'} (upper bound >= 0)")
    print(f"  Takeout ko-flat {fmt(tc)} -> {'pass' if ok2 else 'FAIL'}")
    print(f"  => {'new scorer becomes the singles default' if ok1 and ok2 else 'singles default stays flat'}")
    Path("data/runs/speed_rerun_decision.json").write_text(json.dumps({"pooled": pc, "takeout": tc, "pass": ok1 and ok2}))


if __name__ == "__main__":
    {"run": run, "analyse": analyse}[sys.argv[1]]()
