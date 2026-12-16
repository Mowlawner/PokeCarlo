"""Part 3 of benchmarks/preregistered/singles_support_protocol.md: find the slow Off-meta Top 1 doubles game.

Replays the choice_lock_doubles off arm for Off-meta Top 1 (pkmn M-C pool 180 x 4, CRN 1) with protocol logs, then lists the games
with the most turns / messages and the wall time of the arm. Output: data/runs/stall_hunt.json.gz (turn counts; logs of the 5 longest).
"""
from __future__ import annotations

import asyncio, gzip, json, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2])); sys.path.insert(0, str(Path(__file__).resolve().parent))
from teamfinder import battle, pkmnteams, showdown                              # noqa: E402
from teamfinder.evaluate import Evaluator, OpponentPool, ResultCache            # noqa: E402
from teamfinder.formats import get_format                                       # noqa: E402
from teamfinder.teams import TeamFile                                           # noqa: E402
import choice_lock_doubles as cld                                               # noqa: E402,F401  (registers the policies)
from choice_lock import DOUBLES                                                 # noqa: E402

import os
IDX = int(os.environ.get("IDX", 6))
OUT = Path(f"data/runs/stall_hunt-{IDX}.json.gz")


def main(mode="off"):
    showdown.ensure_server()
    spec = get_format("doubles-mc"); ctx = battle.policy_context(spec)
    opps = [t for _, _, t in pkmnteams.held_out("doubles-mc")]
    tf = TeamFile.load("my_teams.txt")

    times = []
    orig = battle.MatchRunner.play

    async def timed(self, a, b, n, *args, **kw):
        t = time.perf_counter()
        try:
            return await orig(self, a, b, n, *args, **kw)
        finally:
            times.append((time.perf_counter() - t, b.name if hasattr(b, "name") else str(b), kw.get("first_game")))
    battle.MatchRunner.play = timed

    async def go():
        ev = Evaluator(spec, ctx, OpponentPool(opps, seed=0), policy=f"cld-{IDX}-{mode}", opponent_policy=cld.PILOT,
                       games_per_opponent=4, concurrency=2, cache=ResultCache(Path(f"data/runs/stall_hunt-{IDX}-{mode}.sqlite")), crn=1)
        runner = await ev._get_runner()
        runner.player_a.tracking.log = {}
        t0 = time.perf_counter()
        await ev.evaluate(tf.get(DOUBLES[IDX]))
        return runner.player_a.tracking.log, runner.player_a.username, time.perf_counter() - t0
    logs, user, wall = asyncio.run(go())
    turns = {t: max([int(m[2]) for m in lg if len(m) > 2 and m[1] == "turn"] or [0]) for t, lg in logs.items()}
    worst = sorted(turns, key=turns.get, reverse=True)[:5]
    print(f"wall {wall:.0f}s, {len(logs)} games, turns: max {max(turns.values())}, median {sorted(turns.values())[len(turns)//2]}")
    slow = sorted(times, reverse=True)[:6]
    print("slowest matchups (s, opponent):", [(round(x), n) for x, n, _ in slow], "median", round(sorted(x for x, _, _ in times)[len(times) // 2], 1))
    for t in worst:
        print(" ", t, turns[t], len(logs[t]), "messages")
    with gzip.open(OUT, "wt") as f:
        json.dump({"username": user, "wall": wall, "matchup_times": times, "turns": turns, "logs": {t: logs[t] for t in worst}}, f)


if __name__ == "__main__":
    main(*sys.argv[1:])
