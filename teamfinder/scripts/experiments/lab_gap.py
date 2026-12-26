"""Why does our lab copy overestimate the real Battle Lab by ~24 points? One paired experiment per factor.
Protocol: benchmarks/preregistered/lab_gap_protocol.md

  lab_gap.py run | analyse"""
import json, math, sys, time
from dataclasses import replace
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from teamfinder import battle, benchmark, showdown                              # noqa: E402
from teamfinder.evaluate import Evaluator, OpponentPool, ResultCache            # noqa: E402
from teamfinder.formats import get_format                                       # noqa: E402
from teamfinder.teams import Team, TeamFile, STATS                               # noqa: E402

OUT = Path("data/runs/lab_gap.json")
BASE = Path("data/runs/pkmn_rescore.json")
TEAMS = ["Search No Species Prior/Top 1 (g7-17) (91.0%)", "Search/Top 1", "Lead/Anti25 Top 2 Repaired", "Lead/Top 7 Glimmora"]
LINEUP_TEAMS = ["Lead/Anti25 Top 2 Repaired", "Lead/Top 7 Glimmora"]
REAL = json.loads(Path("benchmarks/battle_lab_results.json").read_text())
REAL_OVERALL = {TEAMS[0]: 66.9, **{t: REAL[t]["overall"] for t in TEAMS[1:]}}
REAL_CELLS = {TEAMS[0]: {"Sand": 100 * 5 / 30, "Blastoise Salamence": 100 * 13 / 30, "Volcarona Glimmora": 100.0, "Sun TR": 100 * 26 / 30, "Golisopod Raichu": 100 * 25 / 30},
              **{t: {k: float(v) for k, v in REAL[t]["by_opponent"].items()} for t in TEAMS[1:]}}
GAMES = 60
# arm -> (ours, opponent policy, standard spreads?, teams)
ARMS = {
    "F1": ("search-d1-allystay", "search-d1-allystay", False, TEAMS),
    "F1b": ("greedy", "greedy", False, TEAMS),
    "F2": ("search-d1-allystay", "greedy", True, TEAMS),
    "F3a": ("search-d1-allystay", "greedy-labopp", False, LINEUP_TEAMS),
    "F3b": ("search-d1-allystay-labours", "greedy", False, LINEUP_TEAMS),
    "F3": ("search-d1-allystay-labours", "greedy-labopp", False, LINEUP_TEAMS),
    "ALL": (None, None, True, TEAMS),            # per team: lineup teams use the lab-lineup variants
}


def standard_spread(s, dex):
    """The pre-registered standard spread for one set (see the protocol)."""
    phys = spec = 0
    for m in s.moves:
        d = dex.moves.get(m.lower().replace(" ", "").replace("-", "").replace("'", ""))
        if d and d.get("basePower", 0) > 0:
            phys += d["category"] == "Physical"; spec += d["category"] == "Special"
    ids = {m.lower().replace(" ", "") for m in s.moves}
    nat = dex.natures.get(s.nature.lower(), {})
    slow = "trickroom" in ids or nat.get("minus") == "spe"
    main = "atk" if phys >= spec else "spa"
    ev = dict.fromkeys(STATS, 0)
    if phys + spec <= 1:
        ev.update(hp=32, **{"def": 17}, spd=17)
    elif slow:
        ev.update(hp=32, **{main: 32}, **{"def": 2})
    else:
        ev.update(**{main: 32}, spe=32, hp=2)
    assert sum(ev.values()) == 66
    return replace(s, evs=tuple(ev[k] for k in STATS))


def lab_with_standard_spreads(teams, raw, dex):
    out, changed = [], 0
    for t, rt in zip(teams, raw["teams"]):
        sets = []
        for s, prov in zip(t.sets, rt["sets"]):
            if prov["spread"]["status"] == "guessed":
                n = standard_spread(s, dex); changed += n.evs != s.evs; s = n
            sets.append(s)
        out.append(Team(tuple(sets), name=t.name, format=t.format, folder=t.folder))
    return out, changed


def run():
    showdown.ensure_server()
    spec = get_format("doubles-mc"); ctx = battle.policy_context(spec)
    tf = TeamFile.load("my_teams.txt"); lab, raw = benchmark.load_pool(); assert len(lab) == 12
    std, changed = lab_with_standard_spreads(lab, raw, ctx.dex)
    print("sets with a changed spread:", changed, "of", sum(1 for t in raw["teams"] for s in t["sets"] if s["spread"]["status"] == "guessed"), flush=True)
    res = json.loads(OUT.read_text()) if OUT.exists() else {}
    cache = ResultCache(OUT.with_suffix(".sqlite"))
    for arm, (ours, opp, spreads, teams) in ARMS.items():
        for tn in teams:
            key = f"{arm}|{tn}"
            if key in res:
                continue
            o, p = ours, opp
            if arm == "ALL":
                lined = tn in LINEUP_TEAMS
                o = "search-d1-allystay-labours" if lined else "search-d1-allystay"; p = "search-d1-allystay-labopp" if lined else "search-d1-allystay"
            ev = Evaluator(spec, ctx, OpponentPool(std if spreads else lab, seed=0), policy=o, opponent_policy=p, games_per_opponent=GAMES, concurrency=2, cache=cache, crn=1)
            t0 = time.perf_counter()
            ms = ev.evaluate_sync([tf.get(tn)])[0].matchups
            res[key] = {"opp": {m.opponent.name: [m.wins, m.games] for m in ms}, "wall": time.perf_counter() - t0, "ours": o, "theirs": p}
            w = sum(m.wins for m in ms); n = sum(m.games for m in ms)
            print(f"{key[:80]:80} {100 * w / n:5.1f}%  {res[key]['wall']:.0f}s", flush=True)
            OUT.write_text(json.dumps(res))
    analyse(res)


def cells(d):
    return {o: 100 * w / n for o, (w, n) in d.items()}


def mean(xs):
    xs = list(xs); return sum(xs) / len(xs)


def ci(xs):
    n = len(xs); m = mean(xs); sd = (sum((x - m) ** 2 for x in xs) / (n - 1)) ** 0.5
    return m, m - 1.96 * sd / n ** 0.5, m + 1.96 * sd / n ** 0.5


def analyse(res=None):
    res = res or json.loads(OUT.read_text())
    base = {t: cells(json.loads(BASE.read_text())[f"lab|{t}"]["opp"]) for t in TEAMS}
    base_rate = {t: mean(base[t].values()) for t in TEAMS}
    print("baseline copy vs real:", {t[:14]: (round(base_rate[t], 1), REAL_OVERALL[t]) for t in TEAMS}, " mean gap %.1f" % mean(base_rate[t] - REAL_OVERALL[t] for t in TEAMS))
    summary = {}
    for arm, (_, _, _, teams) in ARMS.items():
        if not all(f"{arm}|{t}" in res for t in teams):
            continue
        a = {t: cells(res[f"{arm}|{t}"]["opp"]) for t in teams}
        gap0 = mean(base_rate[t] - REAL_OVERALL[t] for t in teams)
        diffs = [a[t][o] - base[t][o] for t in teams for o in a[t]]
        m, lo, hi = ci(diffs)
        arm_rate = {t: mean(a[t].values()) for t in teams}
        closed = -m
        frac = closed / gap0
        verdict = "CLEARLY closes" if frac >= 0.5 and hi < 0 else "partly closes" if frac >= 0.25 and hi < 0 else "does not explain"
        summary[arm] = dict(closed=closed, lo=-hi, hi=-lo, gap0=gap0, verdict=verdict)
        per = ", ".join(f"{t.split('/')[-1][:12]} {base_rate[t]:.1f}->{arm_rate[t]:.1f}" for t in teams)
        print(f"{arm:4} closes {closed:+5.1f} [{-hi:+5.1f},{-lo:+5.1f}] of {gap0:4.1f} ({100 * frac:3.0f}%)  {verdict:17} remaining gap {mean(arm_rate[t] - REAL_OVERALL[t] for t in teams):5.1f}   {per}")
    print("\nper-cell residual (copy minus real), baseline and after ALL; furthest 12 cells")
    rows = []
    for t in TEAMS:
        for o, real in REAL_CELLS[t].items():
            r0 = base[t][o] - real
            r1 = cells(res[f"ALL|{t}"]["opp"])[o] - real if f"ALL|{t}" in res else float("nan")
            moves = {arm: cells(res[f"{arm}|{t}"]["opp"])[o] - base[t][o] for arm in ("F1", "F1b", "F2", "F3a", "F3b") if f"{arm}|{t}" in res}
            rows.append((abs(r0), t, o, real, base[t][o], r0, r1, moves))
    for _, t, o, real, b, r0, r1, mv in sorted(rows, reverse=True)[:12]:
        big = max(mv, key=lambda k: abs(mv[k])) if mv else "-"
        print(f"  {t.split('/')[-1][:20]:20} {o:20} real {real:5.1f} copy {b:5.1f} gap {r0:+6.1f}  after ALL {r1:+6.1f}  biggest mover {big} {mv.get(big, 0):+5.1f}")
    print("\nfurthest after ALL:")
    for _, t, o, real, b, r0, r1, mv in sorted(rows, key=lambda r: -abs(r[6]) if r[6] == r[6] else 0)[:8]:
        print(f"  {t.split('/')[-1][:20]:20} {o:20} real {real:5.1f}  after ALL gap {r1:+6.1f} (baseline {r0:+6.1f})")
    json.dump(summary, open("data/runs/lab_gap_summary.json", "w"))


if __name__ == "__main__":
    run() if sys.argv[1] == "run" else analyse()
