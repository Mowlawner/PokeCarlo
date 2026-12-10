"""Does MCTS miss the Tsareena switch because its rollouts / opponent model are greedy?

Varies one thing at a time on benchmarks/positions/pest_fakeout_lead.json and reports, over several seeds, where the
best "switch to Tsareena" line ranks among MCTS's root lines (1 = top), how often it is the top line, and its win
rate against the top line's.

    python benchmarks/mcts_ablation.py [--seeds 5] [--iterations 600] [--position pest_fakeout_lead] [name ...]
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

VARIATIONS = {
    "baseline": {},
    "a_search_rollouts": {"rollout": "search"},
    "b_depth8": {"rollout_depth": 8},
    "b_to_end": {"rollout_depth": 40},
    "c_opp_search": {"opp_model": "search"},
    "c_fakeout_threat": {"fakeout_threat": True},
}


def run_one(name: str, seeds: int, iterations: int, position: str) -> dict:
    from teamfinder import position as pos
    from teamfinder.battle import policy_context
    from teamfinder.bot.mcts import MCTSPolicy
    from teamfinder.formats import get_format
    ctx = policy_context(get_format("doubles-mc"))
    st, _ = pos.load_position(HERE / "positions" / f"{position}.json", ctx)
    kw = VARIATIONS[name] if name in VARIATIONS else json.loads(name)
    out = []
    for seed in range(seeds):
        p = MCTSPolicy(ctx.dex, ctx.prior, seed=seed, iterations=iterations, temperature=0, **kw)
        res = pos.analyse(st, p, 60)
        rows = res["rows"]
        sw = [(k + 1, r) for k, r in enumerate(rows) if "switch to Tsareena" in r["line"]]
        best = sw[0] if sw else None
        exact = next((k + 1 for k, r in enumerate(rows) if r["line"] == "switch to Tsareena + flashcannon -> foe 2"), None)
        out.append({"seed": seed, "rank": best[0] if best else None, "rank_exact": exact, "switch": best[1]["estimate"] if best else None,
                    "switch_visits": best[1]["visits"] if best else None, "top": rows[0]["estimate"],
                    "top_line": rows[0]["line"], "seconds": res["seconds"], "lines": len(rows)})
    return {"name": name, "kw": kw, "seeds": out}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("names", nargs="*")
    ap.add_argument("--seeds", type=int, default=5)
    ap.add_argument("--iterations", type=int, default=600)
    ap.add_argument("--position", default="pest_fakeout_lead")
    ap.add_argument("--one", help="(worker) run a single variation and print JSON")
    a = ap.parse_args()
    if a.one:
        print("RESULT " + json.dumps(run_one(a.one, a.seeds, a.iterations, a.position)))
        return
    names = a.names or list(VARIATIONS)
    procs = {n: subprocess.Popen([sys.executable, __file__, "--one", n, "--seeds", str(a.seeds), "--iterations",
                                  str(a.iterations), "--position", a.position], stdout=subprocess.PIPE, text=True)
             for n in names}
    results = {}
    for n, pr in procs.items():
        text = pr.communicate()[0]
        line = next((x for x in text.splitlines() if x.startswith("RESULT ")), None)
        if line is None:
            print(f"{n}: failed\n{text[-500:]}")
            continue
        results[n] = json.loads(line[7:])
    print(f"{'variation':20} {'rank of the best Tsareena switch line':38} {'top':>4} {'rank of the exact line':24} "
          f"{'switch':>7} {'top line':>9} {'s/dec':>6}")
    for n, r in results.items():
        s = r["seeds"]
        ranks = [x["rank"] for x in s]
        n_top = sum(1 for x in ranks if x == 1)
        sw = [x["switch"] for x in s if x["switch"] is not None]
        print(f"{n:20} {str(ranks):38} {n_top}/{len(s):<2} {str([x['rank_exact'] for x in s]):24} "
              f"{sum(sw) / max(len(sw), 1):>7.0%} {sum(x['top'] for x in s) / len(s):>9.0%} "
              f"{sum(x['seconds'] for x in s) / len(s):>6.1f}")
    out = HERE / "calibration" / f"mcts_ablation_{a.position}.json"
    out.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"\nsaved {out}")


if __name__ == "__main__":
    main()
