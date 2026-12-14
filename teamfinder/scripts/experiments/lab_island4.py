"""Lab study of "Search No Prior Long/2 Island 4" (Mega Salamence / Snorlax / Sylveon): the 1b analysis repeated.

  lab_island4.py score     # lab copy + pkmn M-C pool, strong opponents (Evaluator, CRN 1)
  lab_island4.py logged    # 60 logged games per lab opponent: free bring vs uniformly random bring
  lab_island4.py analyse   # bring/lead rates vs the lab's, free vs random score, per matchup

Same design, pilot and seeds as lab_1b.py (benchmarks/preregistered/lab_1b_protocol.md). Run under `nice -n 19`; 2 concurrent battles.
"""
from __future__ import annotations

import asyncio, json, re, sys, time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2])); sys.path.insert(0, str(Path(__file__).resolve().parent))
import lab_1b as L1                                                             # noqa: E402  (registers the random-bring policy)
from teamfinder import battle, benchmark, pkmnteams, showdown                    # noqa: E402
from teamfinder.evaluate import Evaluator, OpponentPool, ResultCache            # noqa: E402
from teamfinder.formats import get_format                                       # noqa: E402

OUT = Path("data/runs/lab_island4.json")
LOGS = Path("data/runs/lab_island4_logs.json")
T4 = "Search No Prior Long/2 Island 4 Top 1 (g27-40) Mega Salamence Snorlax Sylveon (79.0%)"
REAL_4 = json.loads(Path("benchmarks/battle_lab_results.json").read_text())["Search No Prior Long/2 Island 4"]["by_opponent"]
REAL_OVERALL = 44.6


def score():
    showdown.ensure_server()
    res = json.loads(OUT.read_text()) if OUT.exists() else {}
    cache = ResultCache(OUT.with_suffix(".sqlite"))
    spec = get_format("doubles-mc"); ctx = battle.policy_context(spec)
    lab = benchmark.load_pool()[0]
    pk = [t for _, _, t in pkmnteams.held_out("doubles-mc")]
    for pool_name, opps, games in (("lab", lab, L1.N), ("pkmn-mc", pk, 4)):
        key = f"{pool_name}|strong"
        if key in res:
            continue
        ev = Evaluator(spec, ctx, OpponentPool(opps, seed=0), policy=L1.PILOT, opponent_policy=L1.PILOT,
                       games_per_opponent=games, concurrency=L1.CONC, cache=cache, crn=1)
        t0 = time.perf_counter()
        ms = ev.evaluate_sync([L1.team(T4)])[0].matchups
        res[key] = {"opp": {m.opponent.name: [m.wins, m.games] for m in ms}, "wall": time.perf_counter() - t0}
        print(f"{key:16} {L1.rate(res[key]['opp'])[0]:5.1f}%  {res[key]['wall']:.0f}s", flush=True)
        OUT.write_text(json.dumps(res))


def logged():
    showdown.ensure_server()
    res = json.loads(LOGS.read_text()) if LOGS.exists() else {}
    spec = get_format("doubles-mc"); ctx = battle.policy_context(spec)
    lab = benchmark.load_pool()[0]
    for arm, pol in (("free", L1.PILOT), ("random", "search-d1-allystay-randprev")):
        key = f"island4|{arm}"
        if key in res:
            continue
        res[key] = asyncio.run(L1._logged(spec, ctx, L1.team(T4), lab, pol, L1.PILOT))
        LOGS.write_text(json.dumps(res))


def analyse():
    names = list(REAL_4)
    res = json.loads(OUT.read_text())
    print("== 1. score (strong opponents, CRN 1)")
    for k in ("lab|strong", "pkmn-mc|strong"):
        r = L1.rate(res[k]["opp"]); print(f"  {k:16} {r[0]:5.1f} [{r[1]:.1f}, {r[2]:.1f}]")
    print(f"  real lab        {REAL_OVERALL}")
    labs = res["lab|strong"]["opp"]
    copy = [100 * labs[o][0] / labs[o][1] for o in names]; real = [REAL_4[o] for o in names]
    print("  per matchup: opponent | real | copy strong | copy - real")
    for o, c, r in zip(names, copy, real):
        print(f"  {o:20} {r:4} {c:6.1f} {c - r:+6.1f}")
    print(f"  MAE {sum(abs(c - r) for c, r in zip(copy, real)) / 12:.1f}  bias {sum(c - r for c, r in zip(copy, real)) / 12:+.1f}  "
          f"spearman {L1.spearman(copy, real):+.2f}")
    if not LOGS.exists():
        return
    L = json.loads(LOGS.read_text())
    games = [g for rows in L["island4|free"].values() for g in rows]
    n = len(games)
    br = Counter(s for g in games for s in g["brought"]); ld = Counter(s for g in games for s in g["leads"])
    print(f"\n== 2. our bot's bring (free arm, {n} games; 'brought' = entered the field, so a benched 4th can be missing)")
    for s in sorted(set(br) | set(ld), key=lambda s: -br[s]):
        print(f"  {s:12} brought {100 * br[s] / n:5.1f}%  led {100 * ld[s] / n:5.1f}%")
    print("  lab: Sylveon never brought (0%)")
    print("  per opponent, brought counts of each member (of 60):")
    mons = sorted(br, key=lambda s: -br[s])
    print("    " + " " * 20 + " ".join(f"{m[:9]:>9}" for m in mons))
    for o in names:
        c = Counter(s for g in L["island4|free"][o] for s in g["brought"])
        print(f"    {o:20} " + " ".join(f"{c[m]:9d}" for m in mons))
    kb = Counter(); ko = Counter()
    for g in games:
        kb.update(g["kos_by_us"]); ko.update(g["kos_on_us"])
    print("  KOs by our members: " + ", ".join(f"{k} {c}" for k, c in kb.most_common()))
    print("  KOs on us by foe species: " + ", ".join(f"{k} {c}" for k, c in ko.most_common(8)))

    print("\n== 3. random bring (lab copy, strong, CRN 1, 60 per opponent)")
    f = [100 * sum(g["won"] for g in L["island4|free"][o]) / len(L["island4|free"][o]) for o in names]
    r = [100 * sum(g["won"] for g in L["island4|random"][o]) / len(L["island4|random"][o]) for o in names]
    m, lo, hi = L1.paired(f, r)
    print(f"  free {sum(f) / 12:5.1f}  random {sum(r) / 12:5.1f}  free - random {m:+.1f} [{lo:+.1f}, {hi:+.1f}]")
    gap = sum(f) / 12 - REAL_OVERALL
    print(f"  gap (free copy - real) {gap:+.1f}; drop/gap {(m / gap) if gap else float('nan'):.0%}")
    print(f"  MAE vs real per matchup: free {sum(abs(a - b) for a, b in zip(f, real)) / 12:.1f}, "
          f"random {sum(abs(a - b) for a, b in zip(r, real)) / 12:.1f}; spearman free {L1.spearman(f, real):+.2f}, "
          f"random {L1.spearman(r, real):+.2f}")
    print("  per opponent (real | free | random):")
    for i, o in enumerate(names):
        print(f"    {o:20} {real[i]:4} {f[i]:6.1f} {r[i]:6.1f}")
    rg = [g for rows in L["island4|random"].values() for g in rows]
    idn = lambda x: re.sub(r"[^a-z0-9]", "", x.lower())
    for g in rg:
        g["chosen"] = [idn(c) for c in g["chosen"]] if g["chosen"] else None
    for mon in ("sylveon", "snorlax", "volcarona", "tyranitar", "salamence", "sneasler"):
        inb = [g for g in rg if g["chosen"] and any(c.startswith(mon) for c in g["chosen"])]
        out_ = [g for g in rg if g["chosen"] and not any(c.startswith(mon) for c in g["chosen"])]
        if inb and out_:
            print(f"  random arm, {mon:10}: brought {len(inb):3} won {100 * sum(g['won'] for g in inb) / len(inb):5.1f}%, "
                  f"not brought {len(out_):3} won {100 * sum(g['won'] for g in out_) / len(out_):5.1f}%")


if __name__ == "__main__":
    {"score": score, "logged": logged, "analyse": analyse}[sys.argv[1]]()
