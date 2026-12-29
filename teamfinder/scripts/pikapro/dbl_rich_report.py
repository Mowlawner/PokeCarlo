"""Arm C (rich inputs + Arm B's shuffling and swaps) against Arm B, with the pass rule fixed BEFORE Arm C runs (any python with numpy; repo root).

  dbl_rich_report.py [--b <dir of Arm B, default vendor/pikapro/work/short_B>] [--c <dir of Arm C, default vendor/pikapro/work/short_C_rich>]

Both arms: 2 training hours, checks every 20 minutes, the same 100 unseen (hourly) pairs, net vs simple_heuristics, 20 games per orientation per pair.
Metric: the mean of the last 3 checks (training minutes 80, 100, 120), paired by pair (resample the 100 pairs, 10,000 times).

PASS RULE (pre-registered; all must hold):
  1. C - B >= +3.0 points AND the paired 95% CI of C - B has its lower end above 0.
     (3 not 4: B already contains the fix for layout memorising; C asks only whether the inputs add. Noise reference: 3-check averages of one
      10-hour run moved 0.0 [-2.3, +2.2]; arms A/B/C share the seed, so the pair draws are the same.)
  2. Order check (dbl_diag_perturb.py, perturb_final.json of C): on the train teams, exact minus members-reordered <= 5.0 points, and the same for moves-reordered.
  3. No training-health failure in train_stats.jsonl: mean entropy of the last 10 logged updates >= 0.5 nats, no non-finite loss, and the mean value loss of the last 10 updates
     below that of the first 10 logged updates of stage 2 (the value head learns).
  4. The preconditions held: the rich test suite passed (cargo test), the hidden-information test passed, and the parity run (obs_parity_rich.py) showed no mismatch in a NEW column
     beyond the rate of mismatches in the basic columns of the same games.
PROMISING (not a pass): 1's CI lower end > 0 but C - B < +3, or C's last-4-check unseen slope >= +1.0 point per check, with 2-4 holding: one longer run only.
FAIL otherwise. A result with C - B in [-2, +2] reads "the inputs add nothing measurable at 2 hours"; it does not show they never help.
Reported, not part of the rule: train-minus-unseen gap, vs our bot on the 100 unseen pairs (bot_final.json), entropy / value loss / KL curves."""
import argparse, json
from pathlib import Path
import numpy as np

REPO = Path(__file__).resolve().parents[3]
ap = argparse.ArgumentParser(); ap.add_argument("--b", default="vendor/pikapro/work/short_B"); ap.add_argument("--c", default="vendor/pikapro/work/short_C_rich"); a = ap.parse_args()
rng = np.random.default_rng(9001); BS = rng.integers(0, 100, (10000, 100))
ci = lambda x: (float(x.mean()), float(np.percentile(x[BS].mean(1), 2.5)), float(np.percentile(x[BS].mean(1), 97.5)))
pc = lambda x: f"{100 * x:5.1f}"


def load(d):
    d = REPO / d / "evals"; ev = [json.loads(f.read_text()) for f in sorted(d.glob("eval_??.json"))]
    return dict(unseen=np.array([e["vs_heuristics_hourly"]["pair_rates"] for e in ev]), train=np.array([e["vs_heuristics_train_pairs"]["pair_rates"] for e in ev]), mins=[round(e["train_min"]) for e in ev])


B, C = load(a.b), load(a.c)
for nm, v in (("B", B), ("C", C)):
    print(f"arm {nm}: checks at {v['mins']}")
    for k in range(len(v["mins"])): print(f"   min {v['mins'][k]:4}: unseen {pc(v['unseen'][k].mean())}  train {pc(v['train'][k].mean())}")
ok = {}
if len(B["mins"]) >= 6 and len(C["mins"]) >= 6:
    last = lambda v, key: v[key][-3:].mean(0)
    d = last(C, "unseen") - last(B, "unseen"); m, lo, hi = ci(d); print(f"\nC - B on unseen pairs vs simple_heuristics (last 3 checks): {100 * m:+.1f} points [{100 * lo:+.1f}, {100 * hi:+.1f}]")
    t = np.arange(4) - 1.5; sl = float((t[:, None] * C["unseen"][-4:]).sum(0).mean() / (t ** 2).sum()); print(f"C's slope over its last 4 checks: {100 * sl:+.2f} points per check")
    ok[1] = m >= 0.03 and lo > 0; prom = lo > 0 or sl >= 0.01
    for nm, v in (("B", B), ("C", C)): print(f"arm {nm}: gap train - unseen {pc(last(v, 'train').mean() - last(v, 'unseen').mean())} points")
else:
    print("\nneed both arms with 6 checks"); ok[1] = False; prom = False
pf = REPO / a.c / "perturb_final.json"
if pf.exists():
    r = json.loads(pf.read_text()); dm = r["train_exact"]["mean"] - r["train_member_order"]["mean"]; dv = r["train_exact"]["mean"] - r["train_move_order"]["mean"]
    print(f"order check (C): train exact {pc(r['train_exact']['mean'])}, members reordered {pc(r['train_member_order']['mean'])} (drop {100 * dm:+.1f}), moves reordered {pc(r['train_move_order']['mean'])} (drop {100 * dv:+.1f}); unseen exact {pc(r['unseen_exact']['mean'])} -> {pc(r['unseen_member_order']['mean'])}")
    ok[2] = dm <= 0.05 and dv <= 0.05
else: print("order check: perturb_final.json missing (run dbl_diag_perturb.py on C's final_ema.pt)"); ok[2] = False
sf = REPO / a.c / "train_stats.jsonl"
if sf.exists():
    rows = [json.loads(x) for x in sf.read_text().splitlines() if x.strip()]; s2 = [x for x in rows if x["stage"] == 2] or rows
    f10, l10 = s2[:10], rows[-10:]; mean = lambda xs, k: float(np.mean([x[k] for x in xs]))
    print(f"training health (C): entropy first10 {mean(f10, 'ent'):.2f} -> last10 {mean(l10, 'ent'):.2f}; value loss {mean(f10, 'vloss'):.3f} -> {mean(l10, 'vloss'):.3f}; KL last10 {mean(l10, 'kl'):+.4f}; clip fraction {mean(l10, 'clipfrac'):.3f}")
    ok[3] = mean(l10, "ent") >= 0.5 and mean(l10, "vloss") < mean(f10, "vloss") and all(np.isfinite([x[k] for x in rows for k in ("ent", "vloss", "kl")]))
else: print("train_stats.jsonl missing"); ok[3] = False
print("rule 4 (preconditions: cargo test, hidden-information test, parity) is checked by hand from the results note")
verdict = "PASS (if rule 4 holds)" if all(ok.get(i) for i in (1, 2, 3)) else "PROMISING (not a pass)" if prom and ok.get(2) and ok.get(3) else "FAIL"
print("rules:", {k: bool(v) for k, v in sorted(ok.items())}); print("VERDICT:", verdict)
bf = {n: REPO / d / "bot_final.json" for n, d in (("B", a.b), ("C", a.c))}
if all(p.exists() for p in bf.values()):
    res = {}
    for n, p in bf.items():
        w = np.zeros(100); g = np.zeros(100)
        for r in json.loads(p.read_text()): w[r["pair"]] += r["wins"]; g[r["pair"]] += r["games"]
        res[n] = w / np.maximum(g, 1); m, lo, hi = ci(res[n]); print(f"arm {n}: vs our bot on the unseen pairs {pc(m)} [{pc(lo)},{pc(hi)}] ({int(g.sum())} games)")
    m, lo, hi = ci(res["C"] - res["B"]); print(f"C - B vs our bot (secondary): {100 * m:+.1f} [{100 * lo:+.1f}, {100 * hi:+.1f}]")
