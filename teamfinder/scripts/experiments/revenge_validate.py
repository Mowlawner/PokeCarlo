"""Part 2 of benchmarks/preregistered/revenge_scorer_protocol.md: the revenge-kill bring term, validated on the 10 singles finalists.

  revenge_validate.py calibrate   # bring rates only (34 x 1 per finalist, off vs on): what the term changes; no outcomes kept
  revenge_validate.py run         # 10 finalists x off/on, singles M-D pool 34 x 50, CRN 1
  revenge_validate.py analyse

Off = search-d1-allystay-norevenge, on = search-d1-allystay-revenge (choice_lock on, flat scorer: the singles defaults).
Run under `nice -n 19`; 2 concurrent battles.
"""
from __future__ import annotations

import asyncio, json, math, sys, tempfile, time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2])); sys.path.insert(0, str(Path(__file__).resolve().parent))
from teamfinder import battle, pkmnteams, showdown                              # noqa: E402
from teamfinder.dex import to_id                                                # noqa: E402
from teamfinder.evaluate import Evaluator, OpponentPool, ResultCache            # noqa: E402
from teamfinder.formats import get_format                                       # noqa: E402
from teamfinder.teams import TeamFile                                           # noqa: E402
from lab_1b import rate                                                         # noqa: E402
from singles_bring import TEAMS, short                                          # noqa: E402

OUT = Path("data/runs/revenge_validate.json")
PILOT = "search-d1-allystay"
POL = {"off": "search-d1-allystay-norevenge", "on": "search-d1-allystay-revenge"}


def _play(spec, ctx, opps, team, pol, games, cache):
    async def go():
        ev = Evaluator(spec, ctx, OpponentPool(opps, seed=0), policy=pol, opponent_policy=PILOT,
                       games_per_opponent=games, concurrency=2, cache=cache, crn=1)
        runner = await ev._get_runner()
        tr = runner.player_a.tracking
        before = set(tr.played)
        t0 = time.perf_counter()
        r = await ev.evaluate(team)
        new = [k for k in tr.played if k not in before]
        return r, Counter(" ".join(to_id(s) for s in tr.played[k]) for k in new), time.perf_counter() - t0
    return asyncio.run(go())


def calibrate():
    """Bring rate per member, off vs on, over one preview per opponent. Only lineups are kept (no wins)."""
    showdown.ensure_server()
    spec = get_format("singles-md"); ctx = battle.policy_context(spec)
    opps = [t for _, _, t in pkmnteams.held_out("singles-md")]
    tf = TeamFile.load("my_teams.txt")
    lines = ["Bring rates (one preview per opponent, 34 per team), revenge term off -> on. Outcomes not recorded."]
    with tempfile.TemporaryDirectory() as td:
        cache = ResultCache(Path(td) / "c.sqlite")
        for tn in TEAMS:
            team = tf.get(tn)
            rates = {}
            for mode in ("off", "on"):
                _, lu, _ = _play(spec, ctx, opps, team, POL[mode], 1, cache)
                n = sum(lu.values())
                rates[mode] = {to_id(s.species): sum(v for k, v in lu.items() if to_id(s.species) in k.split()) / n for s in team.sets}
            lines.append(f"  {short(tn):16} " + "  ".join(f"{k} {100 * rates['off'][k]:.0f}->{100 * rates['on'][k]:.0f}" for k in rates["off"]))
    print("\n".join(lines))
    Path("data/runs/revenge_calibration.txt").write_text("\n".join(lines))


def run():
    showdown.ensure_server()
    spec = get_format("singles-md"); ctx = battle.policy_context(spec)
    opps = [t for _, _, t in pkmnteams.held_out("singles-md")]; assert len(opps) == 34
    tf = TeamFile.load("my_teams.txt")
    res = json.loads(OUT.read_text()) if OUT.exists() else {}
    cache = ResultCache(OUT.with_suffix(".sqlite"))
    for tn in TEAMS:
        for mode in ("off", "on"):
            key = f"{mode}|{tn}"
            if key in res:
                continue
            r, lu, wall = _play(spec, ctx, opps, tf.get(tn), POL[mode], 50, cache)
            res[key] = {"opp": {m.opponent.name: [m.wins, m.games] for m in r.matchups}, "lineups": dict(lu), "wall": wall}
            print(f"{mode:3} {short(tn):16} {rate(res[key]['opp'])[0]:5.1f}%  {wall:.0f}s", flush=True)
            OUT.write_text(json.dumps(res))


def paired(a, b, t=2.035):
    d = [100 * (b[o][0] / b[o][1] - a[o][0] / a[o][1]) for o in a]
    n = len(d); m = sum(d) / n; sd = math.sqrt(sum((x - m) ** 2 for x in d) / (n - 1))
    return m, m - t * sd / math.sqrt(n), m + t * sd / math.sqrt(n)


def fmt(c):
    return f"{c[0]:+5.1f} [{c[1]:+.1f}, {c[2]:+.1f}]"


def analyse():
    res = json.loads(OUT.read_text())
    tf = TeamFile.load("my_teams.txt")
    out = ["Revenge-kill bring term: 10 singles finalists, own pick, singles M-D pool 34 x 50, CRN 1; opponents search-d1-allystay.",
           "Wilson 95% CI; on - off paired by seed, CI clustered by opponent (t, df 33)."]
    rows = []
    for tn in TEAMS:
        a, b = res[f"off|{tn}"], res[f"on|{tn}"]
        c = paired(a["opp"], b["opp"]); ra, rb = rate(a["opp"]), rate(b["opp"])
        n = sum(a["lineups"].values())
        br = lambda lu, sp: 100 * sum(v for k, v in lu.items() if sp in k.split()) / n
        shift = [(to_id(s.species), br(a["lineups"], to_id(s.species)), br(b["lineups"], to_id(s.species))) for s in tf.get(tn).sets]
        moved = ", ".join(f"{sp} {x:.0f}->{y:.0f}" for sp, x, y in shift if abs(y - x) >= 10)
        out.append(f"  {short(tn):16} off {ra[0]:5.1f} [{ra[1]:.1f}, {ra[2]:.1f}]  on {rb[0]:5.1f} [{rb[1]:.1f}, {rb[2]:.1f}]  on-off {fmt(c)}"
                   f"   bring shifts >=10 pts: {moved or 'none'}")
        rows.append((short(tn), c))
    opps = list(res[f"off|{TEAMS[0]}"]["opp"])
    pool = lambda m: {o: [sum(res[f"{m}|{t}"]["opp"][o][0] for t in TEAMS), sum(res[f"{m}|{t}"]["opp"][o][1] for t in TEAMS)] for o in opps}
    pc = paired(pool("off"), pool("on"))
    drops = [nm for nm, c in rows if c[2] < 0]
    ok = pc[1] > 0 and not drops
    out.append(f"  pooled (10 finalists) on-off {fmt(pc)} -> {'pass' if pc[1] > 0 else 'FAIL'} (lower bound > 0)")
    out.append(f"  finalists with a significant drop: {drops or 'none'} -> {'pass' if not drops else 'FAIL'}")
    out.append(f"  => {'revenge term becomes the singles default' if ok else 'singles default unchanged'}")
    print("\n".join(out))
    Path("data/runs/revenge_validate_analyse.txt").write_text("\n".join(out))
    Path("data/runs/revenge_validate_decision.json").write_text(json.dumps({"pooled": pc, "drops": drops, "pass": ok}))


if __name__ == "__main__":
    {"calibrate": calibrate, "run": run, "analyse": analyse}[sys.argv[1]]()
