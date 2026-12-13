"""Cost/accuracy check of the sim preview (step 1): one game per (team, lab opponent) with 16 sims at depth D; the per-sim values let
us score any smaller sim count from the same draws (sims 1..16 use the first n shared random draws).
  simprev_check.py DEPTH   -> data/runs/simprev/check_d<DEPTH>.json   (per matchup: candidates, per-sim win probabilities, seconds)"""
import asyncio, json, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from teamfinder import battle, benchmark, showdown
from teamfinder.bot.simpreview import SimPreview
from teamfinder.evaluate import Evaluator, OpponentPool
from teamfinder.formats import get_format
from teamfinder.teams import TeamFile
from randchoice import TEAMS

D = int(sys.argv[1]); S = int(sys.argv[2]) if len(sys.argv) > 2 else 16; HALF = sys.argv[3] if len(sys.argv) > 3 else "all"; TAG = "full"
battle.POLICIES["search-d1-simprev"] = lambda ctx, seed=None: SimPreview(ctx.dex, ctx.prior, seed=seed, depth=1, ally_cost=True, ally_stay=True, sims=S, sim_depth=D, full_games=True)


async def main():
    spec = get_format("doubles-md"); ctx = battle.policy_context(spec); showdown.ensure_server()
    tf = TeamFile.load("my_teams.txt"); opps = benchmark.load_pool()[0]
    ev = Evaluator(spec, ctx, OpponentPool([], 0), policy="search-d1-simprev", opponent_policy="greedy", games_per_opponent=1, concurrency=1, sheets="open", crn=1)
    runner = await ev._get_runner(); pol = runner.player_a.policy
    out = {}
    for tn in TEAMS:
        for oi, o in enumerate(opps):
            if (HALF == "even" and oi % 2) or (HALF == "odd" and oi % 2 == 0): continue
            runner.check_teams(tf.get(tn))
            s0 = pol.sim_seconds
            await runner.play(tf.get(tn), o, 1, timeout=900, crn=1)
            ls = pol.last_sim
            out[f"{tn}||{o.name}"] = {"cands": [[list(c[0]), list(c[1])] for c in ls["cands"]], "per_sim": ls["per_sim"], "seconds": pol.sim_seconds - s0,
                                      "names": None}
            print(tn[:20], o.name, f"{out[f'{tn}||{o.name}']['seconds']:.1f}s", flush=True)
            Path(f"data/runs/simprev/check_full{D}{"" if HALF != "odd" else "_odd"}.json").write_text(json.dumps(out))
Path("data/runs/simprev").mkdir(parents=True, exist_ok=True)
asyncio.run(main())
