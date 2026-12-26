"""Dump the current scorer's per-matchup feature tables (15 brings, 90 bring+lead options) for the random-choice study.

One game per (team, lab opponent) against greedy; the preview is deterministic with open sheets, so this is the table every game of
that matchup sees. Writes data/runs/randchoice/features.json."""
import asyncio, itertools, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from teamfinder import battle, benchmark, showdown                              # noqa: E402
from teamfinder.bot.search import SearchPolicy                                  # noqa: E402
from teamfinder.evaluate import Evaluator, OpponentPool                         # noqa: E402
from teamfinder.formats import get_format                                       # noqa: E402
from teamfinder.teams import TeamFile                                           # noqa: E402
from randchoice import TEAMS                                                    # noqa: E402

TABLES = {}
FLOOR = 0.5


class Dump(SearchPolicy):
    def _preview_choice(self, battle_, bring):
        order = super()._preview_choice(battle_, bring)
        lp = self.last_preview
        n = len(lp["names"]); m = len(lp["foes"])
        mat, dfn, off = lp["matchup"], lp["dfn"], lp["off"]
        mem_avg = [sum(mat[i]) / m for i in range(n)]
        mem_frag = [sum(max(0.0, dfn[i][j] - FLOOR) for j in range(m)) / m for i in range(n)]
        subs, leads = {}, {}
        for S in itertools.combinations(range(n), 4):
            f = dict(lp["parts"](S))
            f["frag"] = sum(mem_frag[i] for i in S)
            f["minmem"] = min(mem_avg[i] for i in S)
            f["sumoff"] = sum(sum(off[i]) / m for i in S)
            subs[",".join(map(str, S))] = f
            for pr in itertools.combinations(S, 2):
                leads[",".join(map(str, S)) + "|" + ",".join(map(str, pr))] = {
                    "lead_value": lp["lead_value"](pr, S), "pair_avg": sum(mem_avg[i] for i in pr) / 2,
                    "pair_frag": sum(mem_frag[i] for i in pr), "pair_cover": sum(max(mat[pr[0]][j], mat[pr[1]][j]) for j in range(m)) / m}
        TABLES[(self.team_name, self.opp_name)] = {"names": lp["names"], "foes": lp["foes"], "subsets": subs, "leads": leads,
                                                   "pick": [i - 1 for i in order]}
        return order


async def main():
    battle.POLICIES["search-d1-dump"] = lambda ctx, seed=None: Dump(ctx.dex, ctx.prior, seed=seed, depth=1, ally_cost=True, ally_stay=True)
    spec = get_format("doubles-md"); ctx = battle.policy_context(spec)
    tf = TeamFile.load("my_teams.txt"); opps = benchmark.load_pool()[0]
    showdown.ensure_server()
    ev = Evaluator(spec, ctx, OpponentPool([], 0), policy="search-d1-dump", opponent_policy="greedy", games_per_opponent=1,
                   concurrency=1, sheets="open", crn=1)
    runner = await ev._get_runner()
    pol = runner.player_a.policy
    for tn in TEAMS:
        for o in opps:
            pol.team_name, pol.opp_name = tn, o.name
            runner.check_teams(tf.get(tn))
            await runner.play(tf.get(tn), o, 1, timeout=120, crn=1)
    out = {f"{k[0]}||{k[1]}": v for k, v in TABLES.items()}
    Path("data/runs/randchoice/features.json").write_text(json.dumps(out))
    print(len(out), "tables")

asyncio.run(main())
