"""Lab-like bring in singles: re-score the 10 singles finalists on the singles M-D pool with our bring vs a random bring.
Protocol: benchmarks/preregistered/singles_bring_protocol.md

  singles_bring.py check        # pipeline check on Fixtures/Sand (not a study team): 4 opponents x 4 games per arm, throughput
  singles_bring.py run          # 3 arms x 10 teams x 34 opponents x GAMES, strong opponents, CRN 1
  singles_bring.py analyse

Run under `nice -n 19`; 2 concurrent battles.
"""
from __future__ import annotations

import asyncio, json, math, sys, time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2])); sys.path.insert(0, str(Path(__file__).resolve().parent))
from teamfinder import battle, pkmnteams, showdown                              # noqa: E402
from teamfinder.dex import to_id                                                # noqa: E402
from teamfinder.evaluate import Evaluator, OpponentPool, ResultCache            # noqa: E402
from teamfinder.formats import get_format                                       # noqa: E402
from teamfinder.teams import TeamFile                                           # noqa: E402
from lab_1b import rate, spearman                                               # noqa: E402

OUT = Path("data/runs/singles_bring.json")
PILOT = "search-d1-allystay"
# own: our scorer's bring; random: uniform bring of 3 and lead (the primary lab-like stand-in, protocol rule 1);
# beta3: the doubles-fitted beta transferred as is (sensitivity only)
ARMS = {"own": PILOT, "random": PILOT + "+lab100b0", "beta3": PILOT + "+lab100b3"}
GAMES = 50
CONC = 2
TEAMS = [f"Search Singles/Island {i} Top {k} ({g}) (19-opp held-out {r}%)" for i, k, g, r in (
    (1, 1, "g2-91", 66), (1, 2, "g6-70", 68), (1, 3, "g6-1", 74), (1, 4, "g5-42", 53), (1, 5, "g6-92", 74),
    (2, 1, "g6-36", 79), (2, 2, "g4-22", 68), (2, 3, "g6-39", 79), (2, 4, "g6-42", 82), (2, 5, "g6-68", 84))]
TAKEOUT = TEAMS[8]
DEAD = 0.10


def short(tn: str) -> str:
    return tn.split("/")[1].split(" (")[0].replace("Island ", "I").replace(" Top ", "T") + (" (Takeout)" if tn == TAKEOUT else "")


async def _arm(spec, ctx, opps, games, arm, cache, res, teams, tf, prefix="", out=OUT):
    ev = Evaluator(spec, ctx, OpponentPool(opps, seed=0), policy=ARMS[arm], opponent_policy=PILOT,
                   games_per_opponent=games, concurrency=CONC, cache=cache, crn=1)
    runner = await ev._get_runner()
    tr = runner.player_a.tracking
    for tn in teams:
        key = f"{prefix}{arm}|{tn}"
        if key in res:
            continue
        before = set(tr.played)
        t0 = time.perf_counter()
        r = await ev.evaluate(tf.get(tn))
        new = [k for k in tr.played if k not in before]
        res[key] = {"opp": {m.opponent.name: [m.wins, m.games] for m in r.matchups},
                    "own": dict(Counter(to_id(s) for k in new for s in tr.brought[k])),
                    "played": dict(Counter(to_id(s) for k in new for s in tr.played[k])),
                    "led": dict(Counter(to_id(tr.played[k][0]) for k in new)),
                    "own_led": dict(Counter(to_id(tr.brought[k][0]) for k in new)),
                    "bring_games": len(new), "wall": time.perf_counter() - t0}
        n = sum(v[1] for v in res[key]["opp"].values())
        print(f"  {key[:70]:70} {rate(res[key]['opp'])[0]:5.1f}%  ({len(new)} new games of {n}, {res[key]['wall']:.0f}s)", flush=True)
        out.write_text(json.dumps(res))


def _setup():
    showdown.ensure_server()
    spec = get_format("singles-md")
    return spec, battle.policy_context(spec), [t for _, _, t in pkmnteams.held_out("singles-md")], TeamFile.load("my_teams.txt")


def check():
    spec, ctx, opps, tf = _setup()
    res = {}
    cache = ResultCache(Path("data/runs/singles_bring_check.sqlite"))
    t0 = time.perf_counter()

    async def go():
        for arm in ARMS:
            await _arm(spec, ctx, opps[:4], 4, arm, cache, res, ["Fixtures/Sand"], tf, prefix="check|", out=Path("data/runs/singles_bring_check.json"))
    asyncio.run(go())
    n = sum(sum(v[1] for v in e["opp"].values()) for e in res.values())
    dt = time.perf_counter() - t0
    total = len(ARMS) * len(TEAMS) * len(opps) * GAMES
    print(f"{n} games in {dt:.0f}s = {n / dt:.2f} games/s; full run {total} games ~ {total / (n / dt) / 60:.0f} min")
    for k, e in res.items():
        print(k, "played", e["played"], "led", e["led"], "own", e["own"])


def run():
    spec, ctx, opps, tf = _setup()
    assert len(opps) == 34
    res = json.loads(OUT.read_text()) if OUT.exists() else {}
    cache = ResultCache(OUT.with_suffix(".sqlite"))

    async def go():
        for arm in ARMS:
            await _arm(spec, ctx, opps, GAMES, arm, cache, res, TEAMS, tf)
    asyncio.run(go())


# ---------------------------------------------------------------------------------------------- analysis
def wilson(w, n, z=1.96):
    if not n:
        return float("nan"), float("nan")
    p = w / n; d = 1 + z * z / n; c = (p + z * z / (2 * n)) / d; h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return 100 * (c - h), 100 * (c + h)


def paired_clustered(a: dict, b: dict):
    """Mean over opponents of (b - a) in points with an opponent-clustered 95% CI (t, df = n - 1); same games per opponent."""
    d = [100 * (b[o][0] / b[o][1] - a[o][0] / a[o][1]) for o in a]
    n = len(d); m = sum(d) / n; sd = math.sqrt(sum((x - m) ** 2 for x in d) / (n - 1))
    t = 2.035 if n == 34 else 1.96
    return m, m - t * sd / math.sqrt(n), m + t * sd / math.sqrt(n)


def analyse():
    res = json.loads(OUT.read_text())
    tf = TeamFile.load("my_teams.txt")
    rows, report = {}, {"teams": {}}
    print(f"singles M-D pool (34 teams x {GAMES} games), opponents {PILOT}, CRN 1. Win %, Wilson 95% CI over games.")
    print(f"{'team':16} {'own [95% CI]':20} {'random':>7} {'blend':>6} {'blend-own [opp-clustered CI]':30} {'beta3':>6}  dead members (own < 10%)")
    for tn in TEAMS:
        e = {a: res[f"{a}|{tn}"] for a in ARMS}
        r = {a: rate(e[a]["opp"]) for a in ARMS}
        blend = 0.5 * r["own"][0] + 0.5 * r["random"][0]
        half = {o: [e["own"]["opp"][o][0] + e["random"]["opp"][o][0], e["own"]["opp"][o][1] + e["random"]["opp"][o][1]] for o in e["own"]["opp"]}
        d = paired_clustered(e["own"]["opp"], half)
        dr = paired_clustered(e["own"]["opp"], e["random"]["opp"])
        members = [to_id(s.species) for s in tf.get(tn).sets]
        n = e["own"]["bring_games"]
        bring = {m: e["own"]["own"].get(m, 0) / n for m in members}
        lead = {m: e["own"]["own_led"].get(m, 0) / n for m in members}
        dead = [m for m in members if bring[m] < DEAD]
        rnd_n = e["random"]["bring_games"]
        rows[tn] = (r["own"][0], blend, r["random"][0], r["beta3"][0])
        report["teams"][tn] = {"own": r["own"], "random": r["random"], "beta3": r["beta3"], "blend": blend, "blend_minus_own": d,
                               "random_minus_own": dr, "bring": bring, "lead": lead, "dead": dead,
                               "random_played": {m: e["random"]["played"].get(m, 0) / rnd_n for m in members},
                               "random_led": {m: e["random"]["led"].get(m, 0) / rnd_n for m in members},
                               "beta3_played": {m: e["beta3"]["played"].get(m, 0) / e["beta3"]["bring_games"] for m in members},
                               "beta3_led": {m: e["beta3"]["led"].get(m, 0) / e["beta3"]["bring_games"] for m in members}}
        print(f"{short(tn):16} {r['own'][0]:5.1f} [{r['own'][1]:.1f},{r['own'][2]:.1f}]   {r['random'][0]:7.1f} {blend:6.1f} "
              f"{d[0]:+6.1f} [{d[1]:+.1f},{d[2]:+.1f}]{'':12} {r['beta3'][0]:6.1f}  {', '.join(dead) or '-'}")
    print("\nper-member rates: our scorer's bring / lead (own arm); actual bring / lead under beta3 (doubles beta transferred)")
    for tn in TEAMS:
        t = report["teams"][tn]
        print(f"  {short(tn)}: " + "; ".join(f"{m} {100 * t['bring'][m]:.0f}/{100 * t['lead'][m]:.0f}"
                                             f" (b3 {100 * t['beta3_played'][m]:.0f}/{100 * t['beta3_led'][m]:.0f})" for m in t["bring"]))
    print("\nrandom arm sanity (uniform: 50% brought, 16.7% lead): mean |played-50| = "
          + f"{sum(abs(100 * v - 50) for t in report['teams'].values() for v in t['random_played'].values()) / 60:.1f} points")
    names = TEAMS
    order_own = sorted(names, key=lambda t: -rows[t][0]); order_blend = sorted(names, key=lambda t: -rows[t][1])
    rho = spearman([rows[t][0] for t in names], [rows[t][1] for t in names])
    print(f"\nrank by own:   " + " > ".join(short(t) for t in order_own))
    print(f"rank by blend: " + " > ".join(short(t) for t in order_blend))
    print(f"spearman(own, blend) over 10 teams: {rho:+.2f}; top team own: {short(order_own[0])}, blend: {short(order_blend[0])}")
    report.update({"spearman_own_blend": rho, "order_own": order_own, "order_blend": order_blend})
    Path("data/runs/singles_bring_report.json").write_text(json.dumps(report, indent=1))


if __name__ == "__main__":
    {"check": check, "run": run, "analyse": analyse}[sys.argv[1]]()
