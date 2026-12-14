"""Re-score teams on the pkmn/teams pools (benchmarks/pkmn_teams/pools.json). Protocol: benchmarks/preregistered/pkmn_rescore_protocol.md

  pkmn_rescore.py run | analyse"""
import json, math, sys, time
from collections import defaultdict
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2])); sys.path.insert(0, str(Path(__file__).resolve().parent))
from teamfinder import battle, benchmark, pkmnteams, showdown                    # noqa: E402
from teamfinder.evaluate import Evaluator, OpponentPool, ResultCache            # noqa: E402
from teamfinder.formats import get_format                                       # noqa: E402
from teamfinder.teams import TeamFile, parse_team_file                          # noqa: E402
from frag_validation import wilson                                              # noqa: E402

OUT = Path("data/runs/pkmn_rescore.json")
NP = [f"Search No Species Prior/Top {i} ({r})" for i, r in ((1, "g7-17) (91.0%"), (2, "g8-79) (84.7%"), (3, "g8-4) (85.7%"), (4, "g6-8) (78.7%"), (5, "g7-2) (79.3%"))]
MONO = "Search Mono Grass/3 Top 4 (g5-9) (36.0%)"
LEGAL_MC = [NP[0], NP[1], NP[2], NP[3], "Fixtures/Sand", "Fixtures/Pest Control", "Search/Top 1", "Lead/Anti25 Top 2 Repaired", "Lead/Top 7 Glimmora"]
ILLEGAL_MC = [NP[4], MONO]                      # fail M-C rules (Terrakion; Decidueye's Choice Specs): played in doubles-md
REAL_LAB = {NP[0]: 66.9, "Search/Top 1": 30.9, "Lead/Anti25 Top 2 Repaired": 45.3, "Lead/Top 7 Glimmora": 61.0}
TAKEOUT = "Search Singles/Island 2 Top 4 (g6-42) (19-opp held-out 82%)"
GEN_POOL = Path("benchmarks/preregistered/mega_compare2_pool_20261216.txt")
PILOT = "search-d1-allystay"


def play(res, cache, key, spec, ctx, opps, team, games, crn, concurrency=2):
    if key in res:
        return
    ev = Evaluator(spec, ctx, OpponentPool(opps, seed=0), policy=PILOT, opponent_policy="greedy", games_per_opponent=games, concurrency=concurrency, cache=cache, crn=crn)
    t0 = time.perf_counter()
    ms = ev.evaluate_sync([team])[0].matchups
    res[key] = {"opp": {m.opponent.name: [m.wins, m.games] for m in ms}, "wall": time.perf_counter() - t0}
    w = sum(m.wins for m in ms); n = sum(m.games for m in ms)
    print(f"{key[:90]:90} {100 * w / n:5.1f}%  {res[key]['wall']:.0f}s", flush=True)
    OUT.write_text(json.dumps(res))


def run():
    showdown.ensure_server()
    tf = TeamFile.load("my_teams.txt"); res = json.loads(OUT.read_text()) if OUT.exists() else {}
    cache = ResultCache(OUT.with_suffix(".sqlite"))
    sp = {k: get_format(k) for k in ("doubles-md", "doubles-mc", "singles-md")}
    ctx = {k: battle.policy_context(v) for k, v in sp.items()}
    pk = {p: pkmnteams.held_out(p) for p in ("doubles-mc", "singles-md")}
    pkopp = {p: [t for _, _, t in v] for p, v in pk.items()}
    lab = benchmark.load_pool()[0]; gen = parse_team_file(GEN_POOL.read_text()); assert len(lab) == 12 and len(gen) == 180
    for tn in LEGAL_MC + ILLEGAL_MC:
        fmt = "doubles-mc" if tn in LEGAL_MC else "doubles-md"
        team = tf.get(tn)
        play(res, cache, f"pkmn-mc|{tn}", sp[fmt], ctx[fmt], pkopp["doubles-mc"], team, 4, 1)
        play(res, cache, f"lab|{tn}", sp[fmt], ctx[fmt], lab, team, 60, 1)
    # generated pool (doubles-md): teams already played in mega_validation2 (off arm, 2 seeds x 2 games) are reused
    old = json.loads(Path("data/runs/mega_validation2.json").read_text())
    for tn in LEGAL_MC + ILLEGAL_MC:
        k = f"gen|{tn}"
        if tn in NP or tn == MONO:
            a, b = old[f"{tn}|off|1"]["opp"], old[f"{tn}|off|2"]["opp"]
            res.setdefault(k, {"opp": {o: [a[o][0] + b[o][0], a[o][1] + b[o][1]] for o in a}, "wall": 0.0, "reused": "mega_validation2 off arm"})
        else:
            half = []
            for crn in (1, 2):
                play(res, cache, f"{k}|{crn}", sp["doubles-md"], ctx["doubles-md"], gen, tf.get(tn), 2, crn)
            res[k] = {"opp": {o: [sum(res[f"{k}|{c}"]["opp"][o][0] for c in (1, 2)), sum(res[f"{k}|{c}"]["opp"][o][1] for c in (1, 2))] for o in res[f"{k}|1"]["opp"]}, "wall": 0.0}
    OUT.write_text(json.dumps(res))
    play(res, cache, f"singles|{TAKEOUT}", sp["singles-md"], ctx["singles-md"], pkopp["singles-md"], tf.get(TAKEOUT), 100, 1)
    analyse(res)


def rate(d):
    w = sum(v[0] for v in d.values()); n = sum(v[1] for v in d.values()); lo, hi = wilson(w, n)
    return 100 * w / n, lo, hi, n


def spearman(a, b):
    def rk(x):
        o = sorted(range(len(x)), key=lambda i: x[i]); r = [0] * len(x)
        for i, j in enumerate(o): r[j] = i + 1
        return r
    ra, rb = rk(a), rk(b); n = len(a); m = (n + 1) / 2
    num = sum((x - m) * (y - m) for x, y in zip(ra, rb)); den = math.sqrt(sum((x - m) ** 2 for x in ra) * sum((y - m) ** 2 for y in rb))
    return num / den if den else float("nan")


def analyse(res=None):
    res = res or json.loads(OUT.read_text())
    src = {f"pkmn-{tid[:8]}": s for p in ("doubles-mc", "singles-md") for tid, s, _ in pkmnteams.held_out(p)}
    def split(d):
        by = defaultdict(lambda: [0, 0])
        for o, (w, n) in d.items():
            r = src[o].replace("gen9championsvgc2026reg", "").replace("gen9championsbssreg", "")
            by[r][0] += w; by[r][1] += n
        return by
    print("team                                   pkmn M-C pool [by source reg]                 generated pool   our lab copy   real lab")
    rows = {}
    for tn in LEGAL_MC + ILLEGAL_MC:
        a, g, l = rate(res[f"pkmn-mc|{tn}"]["opp"]), rate(res[f"gen|{tn}"]["opp"]), rate(res[f"lab|{tn}"]["opp"])
        rows[tn] = (a[0], g[0], l[0])
        sp = "  ".join(f"{r.upper()} {100 * w / n:.1f}" for r, (w, n) in sorted(split(res[f"pkmn-mc|{tn}"]["opp"]).items()))
        flag = " [M-C ILLEGAL: played in doubles-md]" if tn in ILLEGAL_MC else ""
        print(f"{tn[:36]:36} {a[0]:5.1f} [{a[1]:.1f},{a[2]:.1f}] ({sp})  gen {g[0]:5.1f} [{g[1]:.1f},{g[2]:.1f}]  lab-copy {l[0]:5.1f}  real {REAL_LAB.get(tn, '-')}{flag}")
    print("\ntracking the real lab (4 teams with a full real run): mean absolute error / signed bias (source minus real), Spearman")
    names = [t for t in REAL_LAB]
    real = [REAL_LAB[t] for t in names]
    for i, lab_ in ((0, "pkmn M-C pool"), (1, "generated pool"), (2, "our lab copy")):
        v = [rows[t][i] for t in names]
        print(f"  {lab_:16} MAE {sum(abs(x - y) for x, y in zip(v, real)) / 4:5.1f}  bias {sum(x - y for x, y in zip(v, real)) / 4:+5.1f}  spearman {spearman(v, real):+.2f}  values {[round(x, 1) for x in v]} real {real}")
    print("\nrank agreement with our lab copy over all legal-in-M-C teams (9):")
    for i, lab_ in ((0, "pkmn M-C pool"), (1, "generated pool")):
        print(f"  {lab_:16} spearman {spearman([rows[t][i] for t in LEGAL_MC], [rows[t][2] for t in LEGAL_MC]):+.2f}   mean abs diff {sum(abs(rows[t][i] - rows[t][2]) for t in LEGAL_MC) / 9:.1f}")
    k = f"singles|{TAKEOUT}"
    if k in res:
        r = rate(res[k]["opp"]); sp = "  ".join(f"{a.upper()} {100 * w / n:.1f} (n={n})" for a, (w, n) in sorted(split(res[k]["opp"]).items()))
        print(f"\nsingles Takeout (Island 2 Top 4) on the 34-team singles M-D pool: {r[0]:.1f}% [{r[1]:.1f},{r[2]:.1f}] n={r[3]}; by source reg: {sp}")


if __name__ == "__main__":
    run() if sys.argv[1] == "run" else analyse()
