"""Choice-item audit (singles): log 204 games of Takeout arm (b) and flag Choice/Flip Turn turns for reading.
Protocol: benchmarks/preregistered/speed_scorer_protocol.md, part 2.

  choice_audit.py log [tag]    # 34 opponents x 6 games, CRN 1, logs to data/runs/choice_audit/<tag>.json
  choice_audit.py scan [tag]   # per-game flagged turns
"""
from __future__ import annotations

import asyncio, json, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2])); sys.path.insert(0, str(Path(__file__).resolve().parent))
import takeout_bring as tb                                                      # noqa: E402  (registers takeout-*)
from teamfinder import battle, pkmnteams, showdown                              # noqa: E402
from teamfinder.evaluate import Evaluator, OpponentPool, ResultCache            # noqa: E402
from teamfinder.formats import get_format                                       # noqa: E402
from teamfinder.teams import TeamFile                                           # noqa: E402

DIR = Path("data/runs/choice_audit")


def log(tag="prefix"):
    showdown.ensure_server()
    DIR.mkdir(parents=True, exist_ok=True)
    spec = get_format("singles-md"); ctx = battle.policy_context(spec)
    opps = [t for _, _, t in pkmnteams.held_out("singles-md")]
    team = TeamFile.load("my_teams.txt").get(tb.TAKEOUT)

    async def go():
        ev = Evaluator(spec, ctx, OpponentPool(opps, seed=0), policy="takeout-b", opponent_policy=tb.PILOT,
                       games_per_opponent=6, concurrency=2, cache=ResultCache(DIR / f"{tag}.sqlite"), crn=1)
        runner = await ev._get_runner()
        runner.player_a.tracking.log = {}
        t0 = time.perf_counter()
        r = await ev.evaluate(team)
        out = {"opp": {m.opponent.name: [m.wins, m.games] for m in r.matchups},
               "username": runner.player_a.username, "logs": runner.player_a.tracking.log}
        (DIR / f"{tag}.json").write_text(json.dumps(out))
        w = sum(v[0] for v in out["opp"].values()); n = sum(v[1] for v in out["opp"].values())
        print(f"{n} games, {100 * w / n:.1f}% won, {len(out['logs'])} logs, {time.perf_counter() - t0:.0f}s")
    asyncio.run(go())


if __name__ == "__main__":
    {"log": log}[sys.argv[1]](*sys.argv[2:])
