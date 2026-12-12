"""Probe the sim preview: one game in a few matchups, prints candidates and seconds per preview."""
import asyncio, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from teamfinder import battle, benchmark, showdown
from teamfinder.bot import simpreview
from teamfinder.bot.simpreview import SimPreview
from teamfinder.evaluate import Evaluator, OpponentPool
from teamfinder.formats import get_format
from teamfinder.teams import TeamFile

sims, sd = int(sys.argv[1]), int(sys.argv[2])
battle.POLICIES["search-d1-simprev"] = lambda ctx, seed=None: SimPreview(ctx.dex, ctx.prior, seed=seed, depth=1, ally_cost=True, ally_stay=True, sims=sims, sim_depth=sd)


async def main():
    spec = get_format("doubles-md"); ctx = battle.policy_context(spec); showdown.ensure_server()
    tf = TeamFile.load("my_teams.txt"); opps = benchmark.load_pool()[0]
    ev = Evaluator(spec, ctx, OpponentPool([], 0), policy="search-d1-simprev", opponent_policy="greedy", games_per_opponent=1, concurrency=1, sheets="open", crn=1)
    runner = await ev._get_runner(); pol = runner.player_a.policy
    pol.debug = True
    for tn in ("Search No Species Prior/Top 1 (g7-17) (91.0%)",):
        for o in opps[:3]:
            runner.check_teams(tf.get(tn))
            await runner.play(tf.get(tn), o, 1, timeout=600, crn=1)
            ls = pol.last_sim
            print(o.name, f"{pol.sim_seconds / max(pol.sim_previews, 1):.1f}s/preview", "pick", ls["pick"][:2], "theirs", ls["theirs"])
            print("   ", [(c[0], c[1], round(c[2], 2)) for c in ls["cands"]][:6])
asyncio.run(main())
