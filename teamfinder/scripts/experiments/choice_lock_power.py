"""Choice-lock model, powered test (Choice holder always brought). Protocol: benchmarks/preregistered/choice_lock_power_protocol.md

  choice_lock_power.py run       # 5 arms x off/on, singles M-D pool 34 x 50, CRN 1
  choice_lock_power.py analyse

Run under `nice -n 19`; 2 concurrent battles.
"""
from __future__ import annotations

import asyncio, json, math, sys, time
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

OUT = Path("data/runs/choice_lock_power.json")
PILOT = "search-d1-allystay"
KW = dict(depth=1, ally_cost=True, ally_stay=True, preview_speed="flat")
TAKEOUT = "Search Singles/Island 2 Top 4 (g6-42) (19-opp held-out 82%)"
ARMS = {   # name: (team, force lineup, force_include, holder)
    "Takeout (b)": (TAKEOUT, ("Quaquaval", "Charizard", "Mimikyu"), None, "quaquaval"),
    "I1T1": ("Search Singles/Island 1 Top 1 (g2-91) (19-opp held-out 66%)", None, ("Staraptor",), "staraptor"),
    "I1T5": ("Search Singles/Island 1 Top 5 (g6-92) (19-opp held-out 74%)", None, ("Garchomp",), "garchomp"),
    "I2T1": ("Search Singles/Island 2 Top 1 (g6-36) (19-opp held-out 79%)", None, ("Basculegion",), "basculegion"),
    "I2T3": ("Search Singles/Island 2 Top 3 (g6-39) (19-opp held-out 79%)", None, ("Basculegion",), "basculegion"),
}


def _policy(lock, force, include):
    def make(ctx, seed=None):
        p = ForcedSearch(ctx.dex, ctx.prior, seed=seed, choice_lock=lock, **KW)
        p.force, p.force_include = force, include
        return p
    return make


POL = {}
for _name, (_t, _f, _inc, _h) in ARMS.items():
    for _mode, _lock in (("off", False), ("on", True)):
        _key = f"clp-{_name.split()[0].lower()}-{_mode}"
        battle.POLICIES[_key] = _policy(_lock, _f, _inc)
        POL[(_name, _mode)] = _key


def run():
    showdown.ensure_server()
    spec = get_format("singles-md"); ctx = battle.policy_context(spec)
    opps = [t for _, _, t in pkmnteams.held_out("singles-md")]; assert len(opps) == 34
    tf = TeamFile.load("my_teams.txt")
    res = json.loads(OUT.read_text()) if OUT.exists() else {}
    cache = ResultCache(OUT.with_suffix(".sqlite"))

    async def go():
        for name, (tn, *_rest) in ARMS.items():
            for mode in ("off", "on"):
                key = f"{mode}|{name}"
                if key in res:
                    continue
                ev = Evaluator(spec, ctx, OpponentPool(opps, seed=0), policy=POL[(name, mode)], opponent_policy=PILOT,
                               games_per_opponent=50, concurrency=2, cache=cache, crn=1)
                runner = await ev._get_runner()
                tr = runner.player_a.tracking
                before = set(tr.played)
                t0 = time.perf_counter()
                r = await ev.evaluate(tf.get(tn))
                new = [k for k in tr.played if k not in before]
                res[key] = {"opp": {m.opponent.name: [m.wins, m.games] for m in r.matchups},
                            "lineups": dict(Counter(" ".join(to_id(s) for s in tr.played[k]) for k in new)),
                            "wall": time.perf_counter() - t0}
                print(f"{key:20} {rate(res[key]['opp'])[0]:5.1f}%  ({len(new)} games, {res[key]['wall']:.0f}s)", flush=True)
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
    print("Choice holder always brought; singles M-D pool 34 x 50, CRN 1; opponents search-d1-allystay (model off).")
    print("Wilson 95% CI; on - off paired by seed, CI clustered by opponent (t, df 33).")
    rows = []
    for name, (_t, _f, _inc, holder) in ARMS.items():
        a, b = res[f"off|{name}"], res[f"on|{name}"]
        c = paired(a["opp"], b["opp"]); ra, rb = rate(a["opp"]), rate(b["opp"])
        lu = a["lineups"]; n = sum(lu.values())
        brought = sum(v for k, v in lu.items() if holder in k.split())
        leads = sum(v for k, v in lu.items() if k.split()[0] == holder)
        same = a["lineups"] == b["lineups"]
        top = ", ".join(f"{k} {v}" for k, v in sorted(lu.items(), key=lambda x: -x[1])[:3])
        print(f"  {name:12} off {ra[0]:5.1f} [{ra[1]:.1f}, {ra[2]:.1f}]  on {rb[0]:5.1f} [{rb[1]:.1f}, {rb[2]:.1f}]  on-off {fmt(c)}"
              f"   holder brought {brought}/{n}, leads {leads}/{n}; lineups off==on: {same}; top: {top}")
        rows.append((name, c))
    pool = lambda m: {o: [sum(res[f"{m}|{nm}"]["opp"][o][0] for nm in ARMS), sum(res[f"{m}|{nm}"]["opp"][o][1] for nm in ARMS)]
                      for o in res[f"off|{next(iter(ARMS))}"]["opp"]}
    pc = paired(pool("off"), pool("on"))
    drops = [nm for nm, c in rows if c[2] < 0]
    ok = pc[1] > 0 and not drops
    print(f"  pooled (5 arms) on-off {fmt(pc)} -> {'pass' if pc[1] > 0 else 'FAIL'} (lower bound > 0)")
    print(f"  arms with a significant drop: {drops or 'none'} -> {'pass' if not drops else 'FAIL'}")
    print(f"  => {'choice_lock becomes the singles default' if ok else 'singles default stays off'}")
    Path("data/runs/choice_lock_power_decision.json").write_text(json.dumps({"pooled": pc, "drops": drops, "pass": ok}))


if __name__ == "__main__":
    {"run": run, "analyse": analyse}[sys.argv[1]]()
