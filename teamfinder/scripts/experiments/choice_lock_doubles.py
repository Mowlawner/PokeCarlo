"""Part 3 of benchmarks/preregistered/revenge_scorer_protocol.md: doubles choice_lock off vs on with the Choice holder forced in.

  choice_lock_doubles.py run       # 8 doubles teams x off/on, pkmn M-C pool 180 x 4, CRN 1
  choice_lock_doubles.py analyse

Run under `nice -n 19`; 2 concurrent battles.
"""
from __future__ import annotations

import json, math, sys, time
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
from choice_lock import DOUBLES                                                 # noqa: E402

OUT = Path("data/runs/choice_lock_doubles.json")
PILOT = "search-d1-allystay"
KW = dict(depth=1, ally_cost=True, ally_stay=True)
HOLDERS = ["Zoroark-Hisui", "Zoroark-Hisui", "Politoed", "Annihilape", "Flapple", "Garchomp", "Sinistcha-Masterpiece", "Annihilape"]


def _policy(lock, holder):
    def make(ctx, seed=None):
        p = ForcedSearch(ctx.dex, ctx.prior, seed=seed, choice_lock=lock, **KW)
        p.force_include = (holder,)
        return p
    return make


for _i, _h in enumerate(HOLDERS):
    battle.POLICIES[f"cld-{_i}-off"] = _policy(False, _h)
    battle.POLICIES[f"cld-{_i}-on"] = _policy(True, _h)


def run():
    showdown.ensure_server()
    spec = get_format("doubles-mc"); ctx = battle.policy_context(spec)
    opps = [t for _, _, t in pkmnteams.held_out("doubles-mc")]; assert len(opps) == 180
    tf = TeamFile.load("my_teams.txt")
    res = json.loads(OUT.read_text()) if OUT.exists() else {}
    cache = ResultCache(OUT.with_suffix(".sqlite"))
    for i, tn in enumerate(DOUBLES):
        for mode in ("off", "on"):
            key = f"{mode}|{tn}"
            if key in res:
                continue
            ev = Evaluator(spec, ctx, OpponentPool(opps, seed=0), policy=f"cld-{i}-{mode}", opponent_policy=PILOT,
                           games_per_opponent=4, concurrency=2, cache=cache, crn=1)
            import asyncio

            async def go():
                runner = await ev._get_runner()
                tr = runner.player_a.tracking
                before = set(tr.played)
                t0 = time.perf_counter()
                r = await ev.evaluate(tf.get(tn))
                new = [k for k in tr.played if k not in before]
                return r, Counter(" ".join(to_id(s) for s in tr.played[k]) for k in new), time.perf_counter() - t0
            r, lu, wall = asyncio.run(go())
            res[key] = {"opp": {m.opponent.name: [m.wins, m.games] for m in r.matchups}, "lineups": dict(lu), "wall": wall}
            print(f"{key[:90]:90} {rate(res[key]['opp'])[0]:5.1f}%  {wall:.0f}s", flush=True)
            OUT.write_text(json.dumps(res))


def paired(a, b, t=1.973):
    d = [100 * (b[o][0] / b[o][1] - a[o][0] / a[o][1]) for o in a]
    n = len(d); m = sum(d) / n; sd = math.sqrt(sum((x - m) ** 2 for x in d) / (n - 1))
    return m, m - t * sd / math.sqrt(n), m + t * sd / math.sqrt(n)


def fmt(c):
    return f"{c[0]:+5.1f} [{c[1]:+.1f}, {c[2]:+.1f}]"


def analyse():
    res = json.loads(OUT.read_text())
    out = ["DOUBLES choice_lock, Choice holder forced in: pkmn M-C pool 180 x 4, CRN 1; opponents search-d1-allystay (doubles default: model off).",
           "Wilson 95% CI; on - off paired by seed, clustered by opponent (t, df 179)."]
    rows = []
    for tn, h in zip(DOUBLES, HOLDERS):
        a, b = res[f"off|{tn}"], res[f"on|{tn}"]
        c = paired(a["opp"], b["opp"]); ra, rb = rate(a["opp"]), rate(b["opp"])
        lu = a["lineups"]; n = sum(lu.values()); hid = to_id(h)
        brought = sum(v for k, v in lu.items() if hid in k.split())
        lead = sum(v for k, v in lu.items() if hid in k.split()[:2])
        out.append(f"  {tn[:56]:56} ({h}) off {ra[0]:5.1f} [{ra[1]:.1f}, {ra[2]:.1f}]  on {rb[0]:5.1f} [{rb[1]:.1f}, {rb[2]:.1f}]  on-off {fmt(c)}"
                   f"  holder brought {brought}/{n}, in lead pair {lead}/{n}; lineups off==on {a['lineups'] == b['lineups']}")
        rows.append((tn, c))
    opps = list(res[f"off|{DOUBLES[0]}"]["opp"])
    pool = lambda m: {o: [sum(res[f"{m}|{t}"]["opp"][o][0] for t in DOUBLES), sum(res[f"{m}|{t}"]["opp"][o][1] for t in DOUBLES)] for o in opps}
    pc = paired(pool("off"), pool("on"))
    drops = [t for t, c in rows if c[2] < 0]
    ok = pc[1] > 0 and not drops
    out.append(f"  pooled (8 teams) on-off {fmt(pc)} -> {'pass' if pc[1] > 0 else 'FAIL'} (lower bound > 0); "
               f"significant drops: {drops or 'none'} -> {'pass' if not drops else 'FAIL'}")
    out.append(f"  => {'choice_lock becomes the doubles default' if ok else 'doubles default stays off'}")
    print("\n".join(out))
    Path("data/runs/choice_lock_doubles_analyse.txt").write_text("\n".join(out))
    Path("data/runs/choice_lock_doubles_decision.json").write_text(json.dumps({"pooled": pc, "drops": drops, "pass": ok}))


if __name__ == "__main__":
    {"run": run, "analyse": analyse}[sys.argv[1]]()
