"""benchmarks/preregistered/learned_bring_protocol.md: a learned singles bring.

  learned_bring.py grid [i ...]   # Part 1: 20 brings x 34 opponents x 8 games, CRN 3, per team (resumable per team)
  learned_bring.py tables         # Part 2: leave-one-team-out model -> per-team table of learned / fixed brings (no games)
  learned_bring.py check          # harness check: empty table (always the scorer) on I1T1 must equal the recorded current arm
  learned_bring.py run            # Part 3: learned and best-fixed arms, 50 games per opponent, CRN 1 (resumable)
  learned_bring.py analyse

Idle priority; 2 concurrent battles.
"""
from __future__ import annotations

import asyncio, gzip, json, math, sys, time
from collections import Counter
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2])); sys.path.insert(0, str(Path(__file__).resolve().parent))
from teamfinder import battle, pkmnteams, showdown                              # noqa: E402
from teamfinder.bot import learned                                              # noqa: E402
from teamfinder.bot.learned import LearnedBring                                 # noqa: E402
from teamfinder.dex import to_id                                                # noqa: E402
from teamfinder.evaluate import Evaluator, OpponentPool, ResultCache            # noqa: E402
from teamfinder.formats import get_format                                       # noqa: E402
from teamfinder.teams import TeamFile                                           # noqa: E402
from lab_1b import rate, wilson                                                 # noqa: E402
from singles_bring import TEAMS, short                                          # noqa: E402

DIR = Path("data/runs/learned_bring")
KW = dict(depth=1, ally_cost=True, ally_stay=True)
PILOT = "search-d1-allystay"
CS = learned.combos()
GRID_GAMES, GRID_CRN, VAL_GAMES, VAL_CRN = 8, 3, 50, 1
CURRENT = Path("results/data/2026-12-16/support-validate.json.gz")
TABLES: dict[int, dict] = {}        # team index -> {foe key: bring species tuple | None}, filled before the run arms
STATS: dict[str, Counter] = {}


def _factory(i, names, mode):
    def make(ctx, seed=None):
        p = LearnedBring(ctx.dex, ctx.prior, seed=seed, **KW)
        if mode == "learned":
            p.table = TABLES[i]; p.bring_stats = STATS.setdefault(f"{i}", Counter())
        elif mode == "empty":
            p.table = {}; p.bring_stats = STATS.setdefault(f"{i}-empty", Counter())
        else:                                  # a fixed bring c
            p.fixed = tuple(names[m] for m in CS[int(mode)])
        return p
    return make


def _setup():
    tf = TeamFile.load("my_teams.txt")
    teams = [tf.get(tn) for tn in TEAMS]
    for i, t in enumerate(teams):
        names = [s.species for s in t.sets]
        battle.POLICIES[f"lb-{i}-learned"] = _factory(i, names, "learned")
        battle.POLICIES[f"lb-{i}-empty"] = _factory(i, names, "empty")
        for c in range(20):
            battle.POLICIES[f"lb-{i}-{c}"] = _factory(i, names, str(c))
    opps = [(t.name, t) for _, _, t in pkmnteams.held_out("singles-md")]
    assert len(opps) == 34
    return teams, opps


def _eval(spec, ctx, opp_teams, team, pol, games, crn, db):
    async def go():
        ev = Evaluator(spec, ctx, OpponentPool(opp_teams, seed=0), policy=pol, opponent_policy=PILOT, games_per_opponent=games,
                       concurrency=2, cache=ResultCache(db), crn=crn)
        runner = await ev._get_runner()
        tr = runner.player_a.tracking
        before = set(tr.played)
        r = await ev.evaluate(team)
        new = [k for k in tr.played if k not in before]
        return r, Counter(" ".join(to_id(s) for s in tr.played[k]) for k in new)
    return asyncio.run(go())


def grid(which):
    showdown.ensure_server(); DIR.mkdir(parents=True, exist_ok=True)
    spec = get_format("singles-md"); ctx = battle.policy_context(spec)
    teams, opps = _setup()
    for i in which:
        out = DIR / f"grid-{i}.json"
        if out.exists():
            continue
        t0 = time.perf_counter(); cell = {}
        for c in range(20):
            r, _ = _eval(spec, ctx, [t for _, t in opps], teams[i], f"lb-{i}-{c}", GRID_GAMES, GRID_CRN, DIR / f"grid-{i}.sqlite")
            cell[str(c)] = {m.opponent.name: [m.wins, m.games] for m in r.matchups}
        out.write_text(json.dumps(cell))
        print(f"grid {short(TEAMS[i]):16} {time.perf_counter() - t0:.0f}s", flush=True)


def tables():
    spec = get_format("singles-md"); ctx = battle.policy_context(spec); dex = ctx.dex
    teams, opps = _setup()
    names = [n for n, _ in opps]
    res = {}
    for i, t in enumerate(teams):
        g = json.loads((DIR / f"grid-{i}.json").read_text())
        Y = np.array([[g[str(c)][n][0] / g[str(c)][n][1] for n in names] for c in range(20)])        # (20, 34)
        X = np.array([learned.features(dex, t.sets, [s.species for s in o.sets]) for _, o in opps])  # (34, 6, 3)
        keys = [tuple(sorted(to_id(s.species) for s in o.sets)) for _, o in opps]
        assert len(set(keys)) == 34
        rows = {}
        for o in range(34):
            tr = [k for k in range(34) if k != o]
            pred = learned.fit_predict(CS, X[tr], Y[:, tr], X[o])
            ch = learned.choose(pred)
            fixed = int(np.argmax(Y[:, tr].mean(axis=1)))
            rows[names[o]] = {"key": list(keys[o]), "learned": ch, "pred": pred.tolist(), "fixed": fixed,
                              "ceiling": int(np.argmax(Y[:, o])), "grid_o": Y[:, o].tolist()}
        res[str(i)] = rows
        used = sum(r["learned"] is not None for r in rows.values())
        print(f"{short(TEAMS[i]):16} model used on {used}/34; fixed brings {sorted(set(r['fixed'] for r in rows.values()))}")
    (DIR / "tables.json").write_text(json.dumps(res))


def _load_tables(teams):
    res = json.loads((DIR / "tables.json").read_text())
    for i, t in enumerate(teams):
        sp = [s.species for s in t.sets]
        TABLES[i] = {tuple(r["key"]): (tuple(sp[m] for m in CS[r["learned"]]) if r["learned"] is not None else None) for r in res[str(i)].values()}
    return res


def check():
    showdown.ensure_server()
    spec = get_format("singles-md"); ctx = battle.policy_context(spec)
    teams, opps = _setup()
    r, _ = _eval(spec, ctx, [t for _, t in opps], teams[0], "lb-0-empty", VAL_GAMES, VAL_CRN, DIR / "check.sqlite")
    mine = {m.opponent.name: [m.wins, m.games] for m in r.matchups}
    cur = json.load(gzip.open(CURRENT, "rt"))[f"off|{TEAMS[0]}"]["opp"]
    print("empty-table arm equals the recorded current arm:", mine == cur, f"({rate(mine)[0]:.1f}% vs {rate(cur)[0]:.1f}%)")


def run():
    showdown.ensure_server()
    spec = get_format("singles-md"); ctx = battle.policy_context(spec)
    teams, opps = _setup(); res_t = _load_tables(teams)
    out = DIR / "validate.json"
    res = json.loads(out.read_text()) if out.exists() else {}
    byname = dict(opps)
    for i, t in enumerate(teams):
        key = f"learned|{i}"
        if key not in res:
            r, lu = _eval(spec, ctx, [x for _, x in opps], t, f"lb-{i}-learned", VAL_GAMES, VAL_CRN, DIR / "validate.sqlite")
            res[key] = {"opp": {m.opponent.name: [m.wins, m.games] for m in r.matchups}, "lineups": dict(lu), "stats": dict(STATS.get(str(i), {}))}
            out.write_text(json.dumps(res)); print("learned", short(TEAMS[i]), f"{rate(res[key]['opp'])[0]:.1f}%", dict(STATS.get(str(i), {})), flush=True)
        for c in sorted({r["fixed"] for r in res_t[str(i)].values()}):
            key = f"fixed{c}|{i}"
            if key in res:
                continue
            r, _ = _eval(spec, ctx, [x for _, x in opps], t, f"lb-{i}-{c}", VAL_GAMES, VAL_CRN, DIR / "validate.sqlite")
            res[key] = {"opp": {m.opponent.name: [m.wins, m.games] for m in r.matchups}}
            out.write_text(json.dumps(res)); print(f"fixed{c}", short(TEAMS[i]), f"{rate(res[key]['opp'])[0]:.1f}%", flush=True)


def paired(a, b, t=2.035):
    d = [100 * (b[o][0] / b[o][1] - a[o][0] / a[o][1]) for o in a]
    n = len(d); m = sum(d) / n; sd = math.sqrt(sum((x - m) ** 2 for x in d) / (n - 1))
    return m, m - t * sd / math.sqrt(n), m + t * sd / math.sqrt(n)


def fmt(c):
    return f"{c[0]:+5.1f} [{c[1]:+.1f}, {c[2]:+.1f}]"


def analyse():
    res = json.loads((DIR / "validate.json").read_text()); tabs = json.loads((DIR / "tables.json").read_text())
    cur = json.load(gzip.open(CURRENT, "rt"))
    teams, opps = _setup(); names = [n for n, _ in opps]
    out = ["Learned singles bring: 10 finalists, singles M-D pool 34 x 50 held out (leave-one-team-out), CRN 1, strong opponents.",
           "current = recorded 2026-12-16 off arm; learned - current paired by seed, CI clustered by opponent (t, df 33).",
           "best fixed = per held-out opponent, the bring best on the other 33 opponents' training games (arm result of that bring vs this opponent)."]
    rows, learned_all, cur_all, fix_all = [], {}, {}, {}
    for i, tn in enumerate(TEAMS):
        a = cur[f"off|{tn}"]["opp"]; l = res[f"learned|{i}"]["opp"]
        fx = {o: res[f"fixed{tabs[str(i)][o]['fixed']}|{i}"]["opp"][o] for o in names}
        used = sum(tabs[str(i)][o]["learned"] is not None for o in names)
        c = paired(a, l); cf = paired(a, fx)
        ra, rl, rf = rate(a), rate(l), rate(fx)
        ceil = 100 * np.mean([tabs[str(i)][o]["grid_o"][tabs[str(i)][o]["ceiling"]] for o in names])
        out.append(f"  {short(tn):16} current {ra[0]:5.1f} [{ra[1]:.1f}, {ra[2]:.1f}]  learned {rl[0]:5.1f} [{rl[1]:.1f}, {rl[2]:.1f}]  "
                   f"best fixed {rf[0]:5.1f} [{rf[1]:.1f}, {rf[2]:.1f}]   learned-current {fmt(c)}  fixed-current {fmt(cf)}  "
                   f"model used {used}/34  (in-sample per-opponent best, 8-game cells: {ceil:.0f}%)")
        rows.append((short(tn), c))
        for o in names:
            for d, src in ((learned_all, l), (cur_all, a), (fix_all, fx)):
                w = d.setdefault(o, [0, 0]); w[0] += src[o][0]; w[1] += src[o][1]
    pc = paired(cur_all, learned_all); pf = paired(cur_all, fix_all)
    drops = [n for n, c in rows if c[2] < 0]
    ok = pc[1] > 0 and not drops
    out.append(f"  pooled learned-current {fmt(pc)} -> {'pass' if pc[1] > 0 else 'FAIL'} (lower bound > 0);  pooled best fixed-current {fmt(pf)} (report only)")
    out.append(f"  teams with a significant drop: {drops or 'none'} -> {'pass' if not drops else 'FAIL'}")
    out.append(f"  => {'learned bring passes' if ok else 'nothing changes'}")
    print("\n".join(out))
    (DIR / "analyse.txt").write_text("\n".join(out))


if __name__ == "__main__":
    cmd = sys.argv[1]
    {"grid": lambda: grid([int(x) for x in sys.argv[2:]] or range(10)), "tables": tables, "check": lambda: (_setup(), check()),
     "run": run, "analyse": analyse}[cmd]()
