"""Mega audit (4): does Foul Play's team preview undervalue Mega Stone holders because its search is too short?

  vendor/fp/.venv-md2/bin/python teamfinder/scripts/foulplay/preview_horizon.py DECISION_DIR OUT.json [N] [LONG_MS]

Takes the engine states Foul Play searched at team preview (decision log, kind "preview", 2 sampled states each) and
re-runs the preview search on the same states at 300 ms and at LONG_MS (default 3000). For each, the pooled policy
over the 60 bring options gives each team member's bring probability. Reported: the mean bring probability of Mega
Stone holders vs the other members, at both times, paired by preview. If longer search brings holders more, the 300 ms
preview undervalues them (the evaluation scores HP, status and items only, so a holder's Mega counts only when the
search reaches a turn where it evolves).
"""
from __future__ import annotations

import json, random, statistics, sys
from pathlib import Path

from poke_engine import State, monte_carlo_tree_search


def bring_probs(states, ms):
    pol = {}
    for s in states:
        res = monte_carlo_tree_search(State.from_string(s), ms)
        for o in res.side_one:
            pol[o.move_choice] = pol.get(o.move_choice, 0.0) + o.visits / res.total_visits / len(states)
    probs = {}
    for choice, share in pol.items():
        for name in choice.split(","):
            probs[name] = probs.get(name, 0.0) + share
    return probs


def main(dec_dir, out, n=40, long_ms=3000):
    recs = []
    for f in sorted(Path(dec_dir).glob("*.jsonl")):
        for line in f.read_text().splitlines():
            r = json.loads(line)
            if r["kind"] == "preview" and r.get("preview_states"):
                recs.append(r)
    random.Random(7).shuffle(recs)
    rows = []
    for r in recs[:n]:
        team = [r["active"]] + r["reserve"] if r.get("active") and r["active"]["name"] != "pikachu" else r["team"]
        holders = {p["name"] for p in r["team"] if p["item"] and p["item"].endswith(("ite", "itex", "itey", "itez")) and p["item"] != "eviolite"}
        if not holders or len(holders) == 6:
            continue
        row = {"tag": r["tag"], "holders": sorted(holders)}
        for ms in (300, long_ms):
            pr = bring_probs(r["preview_states"], ms)
            names = [p["name"] for p in r["team"]]
            h = [pr.get(x, 0) for x in names if x in holders]; o = [pr.get(x, 0) for x in names if x not in holders]
            row[f"holder_{ms}"] = statistics.mean(h); row[f"other_{ms}"] = statistics.mean(o)
        rows.append(row)
        print(f"{r['tag']}: holders {row['holders']}  300ms {row['holder_300']:.2f} vs {row['other_300']:.2f}   "
              f"{long_ms}ms {row[f'holder_{long_ms}']:.2f} vs {row[f'other_{long_ms}']:.2f}", flush=True)
    Path(out).write_text(json.dumps(rows, indent=1))
    k = len(rows)
    d300 = [x["holder_300"] - x["other_300"] for x in rows]
    dl = [x[f"holder_{long_ms}"] - x[f"other_{long_ms}"] for x in rows]
    dd = [b - a for a, b in zip(d300, dl)]
    se = lambda xs: statistics.stdev(xs) / len(xs) ** 0.5 if len(xs) > 1 else float("nan")
    print(f"{k} previews. holder minus other bring probability: 300 ms {statistics.mean(d300):+.3f} (se {se(d300):.3f}); "
          f"{long_ms} ms {statistics.mean(dl):+.3f} (se {se(dl):.3f}); change {statistics.mean(dd):+.3f} (se {se(dd):.3f})")
    print(f"holder bring probability: 300 ms {statistics.mean(x['holder_300'] for x in rows):.3f}, "
          f"{long_ms} ms {statistics.mean(x[f'holder_{long_ms}'] for x in rows):.3f} (3 of 6 brought: uniform = 0.5)")


if __name__ == "__main__":
    a = sys.argv[1:]
    main(a[0], a[1], int(a[2]) if len(a) > 2 else 40, int(a[3]) if len(a) > 3 else 3000)
