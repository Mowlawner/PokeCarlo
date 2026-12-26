"""Where do the real lab's brings rank among the 15 possible brings in our bring scorer? One preview per (team, opponent)
cell (36 cells, both sides): every bring the lab used (from benchmarks/lab_lineups_md.json) is ranked under the default
term weights and under the existing fitted weights (BRING_WEIGHTS_FIT). Rank 1 = our scorer's top pick.

    lineup_rank.py > out.txt
"""
import asyncio, itertools, json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(Path(__file__).resolve().parent))
from teamfinder import battle, showdown                     # noqa: E402
from teamfinder.bot.greedy import BRING_WEIGHTS_FIT         # noqa: E402
from teamfinder.bot.lablineup import _same                  # noqa: E402
from teamfinder.formats import get_format                   # noqa: E402
from teamfinder.teams import TeamFile                       # noqa: E402
import lab_md_check as C                                    # noqa: E402

TABLE = json.loads((ROOT / "benchmarks" / "lab_lineups_md.json").read_text())["entries"]


def lab_brings(report, opp, role):
    e = [x for x in TABLE if x["report"] == report and x["opponent"] == opp and x["role"] == role][0]
    return {frozenset(ld + bk) for s in e["solutions"] for ld, bk in s}, e["solutions"]


def ranks(lp, brings):
    names = lp["names"]
    subs = list(itertools.combinations(range(len(names)), 4))
    out = {}
    for mode in ("default", "fit"):
        def val(s):
            p = lp["parts"](s)
            return sum(v * (BRING_WEIGHTS_FIT.get(k, 1.0) if mode == "fit" else 1.0) for k, v in p.items())
        order = sorted(subs, key=lambda s: -val(s))
        rk = []
        for b in brings:
            for r, s in enumerate(order, 1):
                if all(any(_same(x, names[i]) for i in s) for x in b):
                    rk.append(r); break
        out[mode] = rk
    return out


def main():
    showdown.ensure_server()
    spec = get_format("doubles-md"); ctx = battle.policy_context(spec)
    tf = TeamFile.load(str(ROOT / "my_teams.txt")); pool = C.lab_pool()
    agg = {(side, mode): [] for side in ("ours", "opp") for mode in ("default", "fit")}
    for tk in C.TEAMS:
        for opp in pool:
            pa, pb = battle.make_policy("greedy-mt", ctx, 1), battle.make_policy("greedy-mt", ctx, 2)

            async def go():
                r = battle.MatchRunner(spec.sim_format, pa, pb, concurrency=1, validate=False)
                await r.play(tf.get(C.TEAMS[tk]), opp, 1, crn=11)
            asyncio.run(go())
            line = [f"{tk:10} vs {opp.name:26}"]
            for side, pol in (("ours", pa), ("opp", pb)):
                brings, _ = lab_brings(C.REPORT[tk], opp.name, side)
                rk = ranks(pol.last_preview, brings)
                for mode in rk:
                    agg[(side, mode)] += rk[mode]
                line.append(f"{side}: lab brings rank default {sorted(rk['default'])} fit {sorted(rk['fit'])}")
            print("  ".join(line), flush=True)
    print("\nsummary (rank of each lab bring among 15; 1 = our top pick):")
    for (side, mode), v in agg.items():
        top3 = sum(1 for r in v if r <= 3) / len(v)
        print(f"  {side:4} {mode:7}: mean rank {sum(v) / len(v):.1f}, median {sorted(v)[len(v) // 2]}, in our top 3: {100 * top3:.0f}% "
              f"(n = {len(v)} lab brings)")


if __name__ == "__main__":
    main()
