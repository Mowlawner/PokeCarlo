"""Singles entry-hazard model none vs basic vs full on the pkmn singles M-D pool, strong opponents, paired by seed.
Protocol: benchmarks/preregistered/singles_hazards_protocol.md

  hazards_validation.py run | analyse"""
import json, random, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2])); sys.path.insert(0, str(Path(__file__).resolve().parent))
from teamfinder import battle, pkmnteams, showdown                              # noqa: E402
from teamfinder.evaluate import Evaluator, OpponentPool, ResultCache            # noqa: E402
from teamfinder.formats import get_format                                       # noqa: E402
from teamfinder.teams import TeamFile                                           # noqa: E402
from frag_validation import wilson                                              # noqa: E402

OUT = Path("data/runs/hazards_validation.json")
TEAMS = [f"Search Singles/Island {i} Top {k}" for i in (1, 2) for k in (1, 2, 3, 4, 5)]
ARMS = {"none": "search-d1-allystay-hznone", "basic": "search-d1-allystay-hzbasic", "full": "search-d1-allystay-hzfull"}
OPP = "search-d1-allystay-hzbasic"  # the default pilot as it was when the validation ran (the default is now hazards="full")
CRNS, GAMES = (1, 2), 20


def team_names(tf):
    full = [f"{t.folder}/{t.name}" for t in tf.teams]
    return [n for p in TEAMS for n in full if n.startswith(p + " ") and "clean" not in n.lower() and "Clean" not in n]


def run():
    showdown.ensure_server()
    tf = TeamFile.load("my_teams.txt"); res = json.loads(OUT.read_text()) if OUT.exists() else {}
    spec = get_format("singles-md"); ctx = battle.policy_context(spec)
    opps = [t for _, _, t in pkmnteams.held_out("singles-md")]; assert len(opps) == 34
    cache = ResultCache(OUT.with_suffix(".sqlite"))
    names = team_names(tf); assert len(names) == 10, names
    for tn in names:
        for crn in CRNS:
            for arm, pol in ARMS.items():
                key = f"{tn}|{arm}|{crn}"
                if key in res:
                    continue
                t0 = time.perf_counter()
                ev = Evaluator(spec, ctx, OpponentPool(opps, seed=0), policy=pol, opponent_policy=OPP, games_per_opponent=GAMES, concurrency=2, cache=cache, crn=crn)
                ms = ev.evaluate_sync([tf.get(tn)])[0].matchups
                res[key] = {"opp": {m.opponent.name: [m.wins, m.games] for m in ms}, "wall": time.perf_counter() - t0}
                w = sum(m.wins for m in ms); n = sum(m.games for m in ms)
                print(f"{key[:80]:80} {100 * w / n:5.1f}%  {res[key]['wall']:.0f}s", flush=True)
                OUT.write_text(json.dumps(res))
    analyse(res)


def cells(res, tn, arm):
    """opponent -> win rate averaged over the seeds"""
    out = {}
    for crn in CRNS:
        for o, (w, n) in res[f"{tn}|{arm}|{crn}"]["opp"].items():
            a = out.setdefault(o, [0, 0]); a[0] += w; a[1] += n
    return {o: w / n for o, (w, n) in out.items()}


def boot(diffs_by_team, reps=10000, seed=0):
    """diffs_by_team: team -> {opp: diff}. Bootstrap over opponents (all teams share the resample)."""
    opps = sorted(next(iter(diffs_by_team.values())))
    rng = random.Random(seed); stats = {t: [] for t in diffs_by_team}; pooled = []
    for _ in range(reps):
        pick = [opps[rng.randrange(len(opps))] for _ in opps]
        tot = 0.0
        for t, d in diffs_by_team.items():
            m = sum(d[o] for o in pick) / len(pick); stats[t].append(m); tot += m
        pooled.append(tot / len(diffs_by_team))
    def ci(v):
        v = sorted(v); return 100 * v[int(0.025 * len(v))], 100 * v[int(0.975 * len(v))]
    return ci(pooled), {t: ci(v) for t, v in stats.items()}


def analyse(res=None):
    res = res or json.loads(OUT.read_text()); names = sorted({k.split("|")[0] for k in res})
    print(f"{'team':58} {'none':>6} {'basic':>6} {'full':>6}   full-none [CI]            full-basic [CI]")
    D = {}
    for a, b in (("full", "none"), ("full", "basic"), ("basic", "none")):
        D[(a, b)] = {tn: {o: cells(res, tn, a)[o] - cells(res, tn, b)[o] for o in cells(res, tn, a)} for tn in names}
    B = {k: boot(v) for k, v in D.items()}
    for tn in names:
        r = {}
        for arm in ARMS:
            w = sum(v[0] for crn in CRNS for v in res[f"{tn}|{arm}|{crn}"]["opp"].values()); n = sum(v[1] for crn in CRNS for v in res[f"{tn}|{arm}|{crn}"]["opp"].values())
            r[arm] = 100 * w / n
        d1, d2 = B[("full", "none")][1][tn], B[("full", "basic")][1][tn]
        m1 = 100 * sum(D[("full", "none")][tn].values()) / 34; m2 = 100 * sum(D[("full", "basic")][tn].values()) / 34
        print(f"{tn[:58]:58} {r['none']:6.1f} {r['basic']:6.1f} {r['full']:6.1f}   {m1:+5.2f} [{d1[0]:+.2f},{d1[1]:+.2f}]   {m2:+5.2f} [{d2[0]:+.2f},{d2[1]:+.2f}]")
    for (a, b), (pc, per) in B.items():
        mean = 100 * sum(sum(d.values()) / 34 for d in D[(a, b)].values()) / len(names)
        neg = [t for t, c in per.items() if c[1] < 0]; pos = [t for t, c in per.items() if c[0] > 0]
        print(f"\npooled {a} - {b}: {mean:+.2f} [{pc[0]:+.2f}, {pc[1]:+.2f}]; teams with CI above 0: {len(pos)}, below 0: {len(neg)} {neg}")
    pc = B[("full", "none")][0]; below = [t for t, c in B[("full", "none")][1].items() if c[1] < 0]
    print("\nPRIMARY (full vs none):", "PASS" if pc[0] > 0 and not below else "NOT PASSED")
    pc2 = B[("full", "basic")][0]; below2 = [t for t, c in B[("full", "basic")][1].items() if c[1] < 0]
    print("DEFAULT RULE (primary passes, full-vs-basic pooled CI not entirely below 0, no team's CI below 0):", "default -> full" if (pc[0] > 0 and not below and pc2[1] >= 0 and not below2) else "default stays basic")


if __name__ == "__main__":
    run() if sys.argv[1] == "run" else analyse()
