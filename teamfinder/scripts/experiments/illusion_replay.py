"""Replay games of a team twice with the same seeds and report the first divergence (Illusion nondeterminism hunt).

  illusion_replay.py <team> <opp-id-prefix>[,<opp2>...] [games] [concurrency] [policy]

Each replay uses a fresh result cache, so every game is really played. Logs go to data/runs/illusion_replay/.
"""
from __future__ import annotations

import asyncio, json, re, sys, tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from teamfinder import battle, pkmnteams, showdown                              # noqa: E402
from teamfinder.evaluate import Evaluator, OpponentPool, ResultCache            # noqa: E402
from teamfinder.formats import get_format                                       # noqa: E402
from teamfinder.teams import TeamFile                                           # noqa: E402

DIR = Path("data/runs/illusion_replay")
PILOT = "search-d1-allystay"


def play(team, opps, games, conc, policy):
    spec = get_format("singles-md"); ctx = battle.policy_context(spec)

    async def go():
        with tempfile.TemporaryDirectory() as td:
            ev = Evaluator(spec, ctx, OpponentPool(opps, seed=0), policy=policy, opponent_policy=PILOT,
                           games_per_opponent=games, concurrency=conc, cache=ResultCache(Path(td) / "c.sqlite"), crn=1)
            runner = await ev._get_runner()
            runner.player_a.tracking.log = {}
            r = await ev.evaluate(team)
            return ({m.opponent.name: [m.wins, m.games] for m in r.matchups}, runner.player_a.tracking.log)
    return asyncio.run(go())


def by_game(log):
    """(foe team, k-th game against it) -> the protocol lines that matter (no timestamps, no names)."""
    out = {}
    for tag, lg in sorted(log.items(), key=lambda kv: int(re.search(r"(\d+)$", kv[0]).group(1))):
        foes = tuple(sorted(m[3].split(",")[0] for m in lg if len(m) > 3 and m[1] == "poke" and m[2] == "p2"))
        k = sum(1 for key in out if key[0] == foes)
        out[(foes, k)] = ["|".join(m[1:]) for m in lg if len(m) > 1 and m[1] not in ("t:", "j", "l", "title", "player", "c", "raw", "inactive", "inactiveoff", "")]
    return out


def main(team_name, opp_ids, games="50", conc="2", policy=PILOT):
    showdown.ensure_server(); DIR.mkdir(parents=True, exist_ok=True)
    team = TeamFile.load("my_teams.txt").get(team_name)
    pool = {tid: t for tid, _, t in pkmnteams.held_out("singles-md")}
    opps = [t for p in opp_ids.split(",") for tid, t in pool.items() if tid.startswith(p.removeprefix("pkmn-"))]
    runs = []
    for i in range(2):
        res, log = play(team, opps, int(games), int(conc), policy)
        (DIR / f"run{i}.json").write_text(json.dumps({"res": res, "log": log}))
        runs.append((res, by_game(log)))
        print(f"run {i}: {res}", flush=True)
    a, b = runs[0][1], runs[1][1]
    diffs = 0
    for key in a:
        la, lb = a[key], b.get(key, [])
        if la != lb:
            diffs += 1
            i = next(i for i, (x, y) in enumerate(zip(la + [""], lb + [""])) if x != y)
            print(f"\n=== game {key[1]} vs {', '.join(key[0])}: first difference at line {i}")
            for x in la[max(0, i - 12):i]:
                print("   ", x)
            print("  run0:", la[i:i + 4]); print("  run1:", lb[i:i + 4])
    print(f"\n{len(a)} games, {diffs} differ")


if __name__ == "__main__":
    main(*sys.argv[1:])
