"""Lab 1b follow-up (descriptive): opposing attacks wasted on our Annihilape while it is semi-invulnerable (Phantom Force charge
turn), free bring, strong opponents, 10 games per lab opponent, CRN 1, nice 19, 2 battles."""
import asyncio, json, sys
from collections import Counter
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2])); sys.path.insert(0, str(Path(__file__).resolve().parent))
from teamfinder import battle, benchmark, showdown                              # noqa: E402
from teamfinder.formats import get_format                                       # noqa: E402
import lab_1b                                                                   # noqa: E402

async def main():
    showdown.ensure_server()
    spec = get_format("doubles-mc"); ctx = battle.policy_context(spec)
    r = battle.MatchRunner(spec.sim_format, battle.make_policy(lab_1b.PILOT, ctx, 5), battle.make_policy(lab_1b.PILOT, ctx, 6),
                           concurrency=2, validate=False)
    r.player_a.tracking.log = {}
    c = Counter()
    for o in benchmark.load_pool()[0]:
        res = await r.play(lab_1b.team(lab_1b.T1B), o, 10, timeout=300, crn=1)
        for g in res.games:
            me = r.player_a.battles[g.battle_tag].player_role
            vanished = False
            for p in r.player_a.tracking.log.get(g.battle_tag, []):
                if len(p) < 3:
                    continue
                k = p[1]
                if k == "turn":
                    c["turns"] += 1
                elif k == "-prepare" and p[2][:2] == me and "Annihilape" in p[2]:
                    c["phantom_charges"] += 1
                elif k == "move" and p[2][:2] != me:
                    c["opp_moves"] += 1
                    if len(p) > 4 and p[4][:2] == me and "Annihilape" in p[4]:
                        c["opp_moves_at_annihilape"] += 1
                elif k == "-miss" and len(p) > 3 and p[2][:2] != me and p[3][:2] == me and "Annihilape" in p[3]:
                    c["opp_misses_on_annihilape"] += 1
        c["games"] += len(res.games)
        print(o.name, dict(c), flush=True)
    Path("data/runs/lab_1b_phantom.json").write_text(json.dumps(c))

asyncio.run(main())
