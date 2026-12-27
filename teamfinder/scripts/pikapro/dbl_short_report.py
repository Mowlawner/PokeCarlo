"""Short test report with the pre-registered pass rule (any python with numpy; run from the repo root).

  dbl_short_report.py                         # reads vendor/pikapro/work/short_A and short_B (and short_C / short_A2 if present)

PASS RULE (fixed before the run; see teamfinder/results/2026-12-27-pikapro-doubles-diagnosis.md):
  unseen pairs = the 100 hourly pairs; metric = net vs simple_heuristics, mean of the last 3 checks (minutes 80, 100, 120 of training).
  PASS if B - A >= +4.0 points AND the 95% CI of B - A (paired, resampling the 100 pairs) has its lower end above 0.
     (Why 4: over the 10-hour run the unseen rate between 3-check averages moved 0.0 [-2.3, +2.2]; 4 points is outside that noise.)
  PROMISING (not a pass) if the CI lower end is above 0 but B - A < +4, or B's unseen rate over its last 4 checks rises >= 1.0 point per check: worth one longer B run only.
  INCONCLUSIVE if A2 was run and |A2 - A| >= 3.0 points (run-to-run noise too large to read the effect).
  Otherwise FAIL (the fix does not help within 2 hours).
Reported, not part of the rule: train-minus-unseen gap per arm; vs our bot on the 100 unseen pairs (bot_final.json per arm, if run); layout test (perturb_final.json)."""
import json, sys
from pathlib import Path
import numpy as np

REPO = Path(__file__).resolve().parents[3]; W = REPO / "vendor/pikapro/work"
rng = np.random.default_rng(9001); B = rng.integers(0, 100, (10000, 100))
ci = lambda x: (float(x.mean()), float(np.percentile(x[B].mean(1), 2.5)), float(np.percentile(x[B].mean(1), 97.5)))
pc = lambda x: f"{100 * x:5.1f}"


def load(arm):
    d = W / f"short_{arm}" / "evals"
    if not d.exists(): return None
    fs = sorted(d.glob("eval_??.json")); ev = [json.loads(f.read_text()) for f in fs]
    return dict(unseen=np.array([e["vs_heuristics_hourly"]["pair_rates"] for e in ev]), train=np.array([e["vs_heuristics_train_pairs"]["pair_rates"] for e in ev]), mins=[round(e["train_min"]) for e in ev])


arms = {a: load(a) for a in ("A", "B", "C", "A2")}; arms = {a: v for a, v in arms.items() if v is not None}
for a, v in arms.items():
    print(f"arm {a}: checks at training minutes {v['mins']}")
    for k in range(len(v["mins"])):
        print(f"   min {v['mins'][k]:4}: unseen {pc(v['unseen'][k].mean())}  train {pc(v['train'][k].mean())}")
if "A" in arms and "B" in arms and len(arms["A"]["mins"]) >= 6 and len(arms["B"]["mins"]) >= 6:
    last = lambda a, key: arms[a][key][-3:].mean(0)
    for a in arms: print(f"arm {a}: last-3-check mean: unseen {pc(last(a, 'unseen').mean())}  train {pc(last(a, 'train').mean())}  gap {pc(last(a, 'train').mean() - last(a, 'unseen').mean())}")
    d = last("B", "unseen") - last("A", "unseen"); m, lo, hi = ci(d)
    print(f"\nB - A on unseen pairs vs simple_heuristics (last 3 checks): {100 * m:+.1f} points [{100 * lo:+.1f}, {100 * hi:+.1f}]")
    t = np.arange(4) - 1.5; sl = float((t[:, None] * arms["B"]["unseen"][-4:]).sum(0).mean() / (t ** 2).sum())
    verdict = "PASS" if (m >= 0.04 and lo > 0) else "PROMISING (not a pass)" if (lo > 0 or sl >= 0.01) else "FAIL"
    print(f"B's unseen slope over its last 4 checks: {100 * sl:+.2f} points per check")
    if "A2" in arms and len(arms["A2"]["mins"]) >= 6:
        n = last("A2", "unseen").mean() - last("A", "unseen").mean(); print(f"run-to-run noise: A2 - A = {100 * n:+.1f} points")
        if abs(n) >= 0.03 and verdict != 'FAIL': verdict = "INCONCLUSIVE (run-to-run noise >= 3 points)"
    print("VERDICT:", verdict)
    if "C" in arms and len(arms["C"]["mins"]) >= 6:
        dc = last("C", "unseen") - last("A", "unseen"); m, lo, hi = ci(dc); print(f"(optional) C - A (shuffle only): {100 * m:+.1f} [{100 * lo:+.1f}, {100 * hi:+.1f}]")
else:
    print("\nneed both arms with 6 checks for the verdict")
for a in arms:                                              # secondary: vs our bot, if run
    bf = W / f"short_{a}" / "bot_final.json"
    if bf.exists():
        w = np.zeros(100); g = np.zeros(100)
        for r in json.loads(bf.read_text()): w[r["pair"]] += r["wins"]; g[r["pair"]] += r["games"]
        arms[a]["bot"] = w / np.maximum(g, 1); m, lo, hi = ci(arms[a]["bot"]); print(f"arm {a}: vs our bot on unseen pairs {pc(m)} [{pc(lo)},{pc(hi)}] ({int(g.sum())} games)")
if "A" in arms and "B" in arms and "bot" in arms["A"] and "bot" in arms["B"]:
    m, lo, hi = ci(arms["B"]["bot"] - arms["A"]["bot"]); print(f"B - A vs our bot (secondary): {100 * m:+.1f} [{100 * lo:+.1f}, {100 * hi:+.1f}]")
for a in arms:
    pf = W / f"short_{a}" / "perturb_final.json"
    if pf.exists():
        r = json.loads(pf.read_text()); print(f"arm {a} layout test: train exact {pc(r['train_exact']['mean'])} -> members reordered {pc(r['train_member_order']['mean'])}, moves reordered {pc(r['train_move_order']['mean'])}, "
                                              f"swap1 {pc(r['train_swap1']['mean'])}, swap2 {pc(r['train_swap2']['mean'])}; unseen exact {pc(r['unseen_exact']['mean'])} -> reordered {pc(r['unseen_member_order']['mean'])}")
