"""Choice-lock model test. Protocol: benchmarks/preregistered/choice_lock_protocol.md

  choice_lock.py singles     # 12 arms (10 singles finalists own pick, Takeout (b), (d)) x model off/on, singles M-D pool 34 x 50, CRN 1
  choice_lock.py doubles     # 8 doubles Choice teams x off/on, pkmn M-C pool 180 x 4, CRN 1
  choice_lock.py log         # Takeout (b), 34 x 6 games off and on, logged (for reading turns where the choice differs)
  choice_lock.py analyse

Run under `nice -n 19`; 2 concurrent battles.
"""
from __future__ import annotations

import asyncio, json, math, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2])); sys.path.insert(0, str(Path(__file__).resolve().parent))
import takeout_bring as tb                                                      # noqa: E402
from teamfinder import battle, pkmnteams, showdown                              # noqa: E402
from teamfinder.bot.forced import ForcedSearch                                  # noqa: E402
from teamfinder.evaluate import Evaluator, OpponentPool, ResultCache            # noqa: E402
from teamfinder.formats import get_format                                       # noqa: E402
from teamfinder.teams import TeamFile                                           # noqa: E402
from lab_1b import rate                                                         # noqa: E402
from singles_bring import TEAMS, short                                          # noqa: E402

OUT = Path("data/runs/choice_lock.json")
LOGDIR = Path("data/runs/choice_lock_logs")
OLD = Path("data/runs/speed_rerun.json")          # own-flat arms of the previous run: the off arms must reproduce them
PILOT = "search-d1-allystay"                      # opponents: model off (CHOICE_LOCK_DEFAULT) in every arm
KW = dict(depth=1, ally_cost=True, ally_stay=True, preview_speed="flat")
DOUBLES = [
    "Search No Species Prior/Top 1 (g7-17) (91.0%)",
    "Search Normal-NoTop10-2Megas/Normal 2 - Mega Staraptor + Mega Pyroar, Scarf Zoroark-H (held-out 59.3%)",
    "Search MD Screen/Top 1 (g8-82)",
    "Search MD Anti25/Top 1 (g8-46)",
    "Search MD Diverse/Top 9 (g7-34)",
    "Search MD Diverse/Top 7 (g8-44)",
    "Search Mono Grass/Off-meta Top 1 (g8-18) (41.0%)",
    "Search No Prior Long/1b Island 2 Top 1 with Serperior for Cryogonal (81.3%, +2.0 paired, CI includes 0)",
]


def _forced(lock, force=None, force_bring=None):
    def make(ctx, seed=None):
        p = ForcedSearch(ctx.dex, ctx.prior, seed=seed, choice_lock=lock, **KW)
        p.force, p.force_bring = force, force_bring
        return p
    return make


battle.POLICIES.update({
    "cl-b-off": _forced(False, force=tb.BRINGS["b"]), "cl-b-on": _forced(True, force=tb.BRINGS["b"]),
    "cl-d-off": _forced(False, force_bring=tb.BRINGS["d"]), "cl-d-on": _forced(True, force_bring=tb.BRINGS["d"])})
OWN = {"off": "search-d1-allystay-nochoice", "on": "search-d1-allystay-choice"}
# (d) first and a no-Choice finalist second: the sanity check (identical games off vs on) comes early
ARMS = [("d", tb.TAKEOUT, {"off": "cl-d-off", "on": "cl-d-on"}),
        ("own", TEAMS[1], OWN)] + [("own", t, OWN) for t in TEAMS if t != TEAMS[1]] + \
       [("b", tb.TAKEOUT, {"off": "cl-b-off", "on": "cl-b-on"})]


def arm_key(kind, tn):
    return f"{kind}|{tn}"


def _play(res, cache, key, spec, ctx, opps, team, pol, games):
    if key in res:
        return
    ev = Evaluator(spec, ctx, OpponentPool(opps, seed=0), policy=pol, opponent_policy=PILOT,
                   games_per_opponent=games, concurrency=2, cache=cache, crn=1)
    t0 = time.perf_counter()
    ms = ev.evaluate_sync([team])[0].matchups
    res[key] = {"opp": {m.opponent.name: [m.wins, m.games] for m in ms}, "wall": time.perf_counter() - t0}
    print(f"{key[:96]:96} {rate(res[key]['opp'])[0]:5.1f}%  {res[key]['wall']:.0f}s", flush=True)
    OUT.write_text(json.dumps(res))


def _load():
    return json.loads(OUT.read_text()) if OUT.exists() else {}


def singles():
    showdown.ensure_server()
    spec = get_format("singles-md"); ctx = battle.policy_context(spec)
    opps = [t for _, _, t in pkmnteams.held_out("singles-md")]; assert len(opps) == 34
    tf = TeamFile.load("my_teams.txt"); res = _load(); cache = ResultCache(OUT.with_suffix(".sqlite"))
    for i, (kind, tn, pols) in enumerate(ARMS):
        for mode in ("off", "on"):
            _play(res, cache, f"singles|{mode}|{arm_key(kind, tn)}", spec, ctx, opps, tf.get(tn), pols[mode], 50)
        if i < 2:   # sanity: no Choice holder on the field -> identical games
            a, b = (res[f"singles|{m}|{arm_key(kind, tn)}"]["opp"] for m in ("off", "on"))
            if a != b:
                sys.exit(f"SANITY FAIL: {kind} {tn} differs off vs on without a Choice holder")
            print(f"  sanity ok: {kind} {short(tn)} identical off/on", flush=True)


def doubles():
    showdown.ensure_server()
    spec = get_format("doubles-mc"); ctx = battle.policy_context(spec)
    opps = [t for _, _, t in pkmnteams.held_out("doubles-mc")]; assert len(opps) == 180
    tf = TeamFile.load("my_teams.txt"); res = _load(); cache = ResultCache(OUT.with_suffix(".sqlite"))
    for tn in DOUBLES:
        for mode in ("off", "on"):
            _play(res, cache, f"doubles|{mode}|{tn}", spec, ctx, opps, tf.get(tn), OWN[mode], 4)


def log():
    showdown.ensure_server()
    LOGDIR.mkdir(parents=True, exist_ok=True)
    spec = get_format("singles-md"); ctx = battle.policy_context(spec)
    opps = [t for _, _, t in pkmnteams.held_out("singles-md")]
    team = TeamFile.load("my_teams.txt").get(tb.TAKEOUT)
    for mode in ("off", "on"):
        if (LOGDIR / f"{mode}.json").exists():
            continue

        async def go():
            ev = Evaluator(spec, ctx, OpponentPool(opps, seed=0), policy=f"cl-b-{mode}", opponent_policy=PILOT,
                           games_per_opponent=6, concurrency=2, cache=ResultCache(LOGDIR / f"{mode}.sqlite"), crn=1)
            runner = await ev._get_runner()
            runner.player_a.tracking.log = {}
            r = await ev.evaluate(team)
            out = {"opp": {m.opponent.name: [m.wins, m.games] for m in r.matchups},
                   "username": runner.player_a.username, "logs": runner.player_a.tracking.log}
            (LOGDIR / f"{mode}.json").write_text(json.dumps(out))
            print(mode, f"{rate(out['opp'])[0]:.1f}%", len(out["logs"]), "logs", flush=True)
        asyncio.run(go())


def paired(a, b, t):
    d = [100 * (b[o][0] / b[o][1] - a[o][0] / a[o][1]) for o in a]
    n = len(d); m = sum(d) / n; sd = math.sqrt(sum((x - m) ** 2 for x in d) / (n - 1))
    return m, m - t * sd / math.sqrt(n), m + t * sd / math.sqrt(n)


def pool(dicts):
    opps = list(dicts[0])
    return {o: [sum(d[o][0] for d in dicts), sum(d[o][1] for d in dicts)] for o in opps}


def fmt(c):
    return f"{c[0]:+5.1f} [{c[1]:+.1f}, {c[2]:+.1f}]"


def analyse():
    res = _load()
    T33, T179 = 2.035, 1.973
    out = {}
    print("SINGLES: singles M-D pool 34 x 50, CRN 1; opponents search-d1-allystay (model off). Wilson 95% CI; on-off paired, clustered by opponent.")
    old = json.loads(OLD.read_text()) if OLD.exists() else {}
    rows, choice_arms = [], []
    for kind, tn, _ in ARMS:
        k = arm_key(kind, tn)
        a, b = res[f"singles|off|{k}"]["opp"], res[f"singles|on|{k}"]["opp"]
        c = paired(a, b, T33); ra, rb = rate(a), rate(b)
        same = a == b
        if not same:
            choice_arms.append((a, b))
        ref = old.get(f"own-flat|{tn}") if kind == "own" else old.get(f"{kind}|{tn}") if kind == "b" else None
        repro = "" if ref is None else ("  (off = same arm in speed_rerun: yes)" if ref["opp"] == a else f"  (off vs speed_rerun: {rate(ref['opp'])[0]:.1f})")
        name = {"own": short(tn), "b": "Takeout (b)", "d": "Takeout (d)"}[kind]
        print(f"  {name:16} off {ra[0]:5.1f} [{ra[1]:.1f}, {ra[2]:.1f}]  on {rb[0]:5.1f} [{rb[1]:.1f}, {rb[2]:.1f}]  on-off {fmt(c)}"
              f"{'  identical' if same else ''}{repro}")
        rows.append((name, c))
    pc = paired(pool([res[f"singles|off|{arm_key(k, t)}"]["opp"] for k, t, _ in ARMS]),
                pool([res[f"singles|on|{arm_key(k, t)}"]["opp"] for k, t, _ in ARMS]), T33)
    ok1 = pc[1] > 0
    drops = [n for n, c in rows if c[2] < 0]
    print(f"  pooled (12 arms) on-off {fmt(pc)} -> {'pass' if ok1 else 'FAIL'} (lower bound > 0)")
    print(f"  arms with a significant drop: {drops or 'none'} -> {'pass' if not drops else 'FAIL'}")
    if choice_arms:
        sc = paired(pool([a for a, _ in choice_arms]), pool([b for _, b in choice_arms]), T33)
        print(f"  secondary: pooled over the {len(choice_arms)} arms that differ: {fmt(sc)}")
    verdict = ok1 and not drops
    print(f"  => {'choice_lock becomes the singles default' if verdict else 'singles default stays off'}")
    out["singles"] = {"pooled": pc, "drops": drops, "pass": verdict}
    if all(f"doubles|{m}|{tn}" in res for tn in DOUBLES for m in ("off", "on")):
        print("\nDOUBLES CHECK: pkmn M-C pool 180 x 4, CRN 1; pilot search-d1-allystay (own bring); opponents model off.")
        drows = []
        for tn in DOUBLES:
            a, b = res[f"doubles|off|{tn}"]["opp"], res[f"doubles|on|{tn}"]["opp"]
            c = paired(a, b, T179); ra, rb = rate(a), rate(b)
            print(f"  {tn[:58]:58} off {ra[0]:5.1f} [{ra[1]:.1f}, {ra[2]:.1f}]  on {rb[0]:5.1f} [{rb[1]:.1f}, {rb[2]:.1f}]  on-off {fmt(c)}")
            drows.append((tn, c))
        dc = paired(pool([res[f"doubles|off|{t}"]["opp"] for t in DOUBLES]), pool([res[f"doubles|on|{t}"]["opp"] for t in DOUBLES]), T179)
        ddrops = [n for n, c in drows if c[2] < 0]
        dpass = dc[1] > 0 and not ddrops
        print(f"  pooled (8 teams) on-off {fmt(dc)}; significant drops: {ddrops or 'none'} -> doubles default {'turns on' if dpass else 'stays off'}")
        out["doubles"] = {"pooled": dc, "drops": ddrops, "pass": dpass}
    Path("data/runs/choice_lock_decision.json").write_text(json.dumps(out))


if __name__ == "__main__":
    {"singles": singles, "doubles": doubles, "log": log, "analyse": analyse}[sys.argv[1]]()
