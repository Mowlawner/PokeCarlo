"""Why does our bot (as the opponent) leave out the lab's key attackers vs the Cryogonal team? Score breakdown of the
opponent's best brings and of the lab's lineups, from GreedyPolicy.last_preview (one preview per cell, no games needed
beyond the preview itself)."""
import asyncio, itertools, sys
sys.path.insert(0, "."); sys.path.insert(0, "scripts/labmd")
from teamfinder import battle, showdown
from teamfinder.formats import get_format
from teamfinder.teams import TeamFile
import lab_md_check as C
showdown.ensure_server()
spec = get_format("doubles-md"); ctx = battle.policy_context(spec)
tf = TeamFile.load("my_teams.txt"); pool = {t.name: t for t in C.lab_pool()}
LAB = {"Camerupt Trick Room": [{"Primarina", "Rillaboom", "Camerupt", "Incineroar"}, {"Primarina", "Rillaboom", "Farigiraf", "Raichu"}],
       "Grimmsnarl Dual Weather": [{"Golisopod", "Archaludon", "Grimmsnarl", "Politoed"}, {"Golisopod", "Archaludon", "Charizard", "Garchomp"}],
       "Dondozo Psychic Terrain": [{"Primarina", "Indeedee-F", "Dondozo", "Tatsugiri"}]}
for opp in LAB:
    opp_pol = battle.make_policy("greedy-mt", ctx, 2)
    async def go():
        r = battle.MatchRunner(spec.sim_format, battle.make_policy("greedy-mt", ctx, 1), opp_pol, concurrency=1, validate=False)
        await r.play(tf.get(C.TEAMS["cryogonal"]), pool[opp], 1, crn=9)
    asyncio.run(go())
    lp = opp_pol.last_preview
    names = lp["names"]
    subs = list(itertools.combinations(range(len(names)), 4))
    rows = sorted(((sum(lp["parts"](s).values()), s) for s in subs), reverse=True)
    print(f"\n== {opp}: opponent (our bot) bring scores; parts of the top 3 and of the lab's lineups")
    show = rows[:3] + [r for r in rows if {names[i] for i in r[1]} in LAB[opp] or any({names[i] for i in r[1]} == {x.replace("Indeedee-F", "Indeedee-F") for x in L} for L in LAB[opp])]
    for rank_v, s in show:
        rk = [v for v, _ in rows].index(rank_v) + 1
        parts = lp["parts"](s)
        print(f"  #{rk:2d} {rank_v:6.3f} {[names[i] for i in s]}  " + " ".join(f"{k} {v:.3f}" for k, v in parts.items()))
