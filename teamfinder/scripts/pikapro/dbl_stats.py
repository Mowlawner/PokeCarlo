"""Pair-resampled statistics for the doubles pilot (any python with numpy).
  dbl_stats.py bot OUT.json                  dbl_eval.py output: per-pair score = net wins / games over the pair's 4 jobs; mean over pairs; CI resamples PAIRS
  dbl_stats.py heur NPZ_or_JSON              engine output written by dbl_heur_eval.py (per-pair win rates)"""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import dbl_pairs as P
if sys.argv[1] == "bot":
    rows = json.load(open(sys.argv[2], encoding="utf-8")); per = {}
    for r in rows: a = per.setdefault(r["pair"], [0, 0]); a[0] += r["wins"]; a[1] += r["games"]
    rates = [w / g for w, g in per.values() if g]; m, lo, hi = P.pair_stats(rates)
    bad = {k: sum(r.get(k, 0) for r in rows) for k in ("invalid", "unavailable", "fallbacks", "unfinished", "bot_errors")}; bad["failed_jobs"] = sum("error" in r for r in rows)
    print(f"net vs our bot: {100*m:.1f}% [{100*lo:.1f}, {100*hi:.1f}] over {len(rates)} pairs, {sum(g for _, g in per.values())} games | problems {bad} | PASS(CI above 50%): {lo > 0.5}")
else:
    d = json.load(open(sys.argv[2], encoding="utf-8")); rates = d["pair_rates"]; m, lo, hi = P.pair_stats(rates)
    print(f"net vs simple_heuristics: {100*m:.1f}% [{100*lo:.1f}, {100*hi:.1f}] over {len(rates)} pairs, {d['games']} games, ties {d['ties']}, errors {d['errors']}")
