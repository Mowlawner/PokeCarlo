"""How much does an unbrought Zoroark on the open sheet help a team, through the opposing bot's Illusion model?

`BattleView._find_illusion` makes the opposing greedy bot treat each of our active Pokemon as a hidden Zoroark with
weight ~1/3 for the whole game, even after it has seen all four brought Pokemon. This script re-scores teams on the
held-out pool (seed 9001, 150 x 2) with that model switched off for both sides (`--off`) or as is (default), with a
separate policy id so the result cache never mixes the two. With spawn-based worker processes this module is imported
in every worker, so the patch below applies there too.

    python benchmarks/illusion_gap.py --off --team data/runs/noprior-long/island1of6/finalists.txt "Top 4 (g26-25)"
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from teamfinder.bot import state as _state                       # noqa: E402

if os.environ.get("TF_ILLUSION_OFF") == "1":
    _state.BattleView._find_illusion = lambda self, opp_actives: None


def main() -> int:
    from teamfinder.battle import policy_context
    from teamfinder.battlepool import ProcessBattlePool
    from teamfinder.config import RunConfig
    from teamfinder.evaluate import ResultCache, policy_version
    from teamfinder.search import SearchConfig, batch_evaluate, heldout_for
    from teamfinder.teams import TeamFile

    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="configs/no_species_prior.toml")
    ap.add_argument("--team", nargs=2, action="append", required=True, metavar=("FILE", "NAME"))
    ap.add_argument("--off", action="store_true", help="switch the Illusion model off (both bots)")
    ap.add_argument("--workers", type=int, default=8)
    a = ap.parse_args()
    if a.off and os.environ.get("TF_ILLUSION_OFF") != "1":
        os.environ["TF_ILLUSION_OFF"] = "1"          # inherited by the spawned workers before they import this module
        _state.BattleView._find_illusion = lambda self, opp_actives: None
    cfg = RunConfig.load(a.config, TeamFile.load("my_teams.txt"))
    spec = cfg.spec
    ctx = policy_context(spec)
    sc = SearchConfig()
    heldout = heldout_for(ctx, sc, spec)
    pid = f"{policy_version(sc.policy)}/vs/{policy_version(sc.policy)}" + ("/illusion-off" if a.off else "")
    teams = [TeamFile.load(Path(f)).get(n) for f, n in a.team]
    with ProcessBattlePool(spec, workers=a.workers, policy=sc.policy, seed=11) as bp:
        res, new = batch_evaluate(bp, teams, heldout.teams, sc.heldout_games, spec.sim_format, pid, ResultCache())
    print(f"Illusion model {'OFF' if a.off else 'on'}; {new} new games")
    for r in res:
        print(f"  {r.team.name:40} {r.rate:6.1%}  [{r.ci[0]:.1%}, {r.ci[1]:.1%}]  n={r.games}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
