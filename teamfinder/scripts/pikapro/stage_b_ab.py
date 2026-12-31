"""Stage (b) pull test: two 2-hour arms from Net 2, then a decision, then the winner continues (pikapro venv, repo root). One command, resumable at any point. Started by the user, never by the assistant.

  vendor\\pikapro\\venv\\Scripts\\python.exe -X utf8 -u teamfinder\\scripts\\pikapro\\stage_b_ab.py --root vendor\\pikapro\\work\\stage_b_ab

Why: the first stage (b) run (pull beta 20 -> 2) stopped at the 2-hour check with no gain over Net 2 (hourly +0.5 [-1.5, +2.5]); its KL to Net 2 followed 1/beta all the way (results/2026-12-30-pikapro-stage-b-pull-test.md), which says
the pull was binding. The test: arm A = weak pull 0.2 from the first update of the main phase, held; arm B = no pull (0). Both start from Net 2 with the same seed, teams, opponents, shares and value-first phase (phase V: 60 updates with the
policy frozen); nothing else differs. Each trains 2 training hours with a check every hour (validation teams 4,800 games, hourly teams 4,800 games, 400 games against our bot, habits). The learning-rate decay has an 8-hour horizon
in both arms, so that the winner's continuation to 8 hours follows the same schedule.
Decision (no human needed): an arm PASSES if, on the hourly teams at its 2-hour check, the lower end of the 95% CI of the paired difference from Net 2 (same games, pairs resampled) is above 0.
  one passes -> that arm continues to 8 training hours with the usual plateau rule (3 checks without a new best by 0.5 points on validation teams); both pass -> the one with the higher validation win rate at 2 hours continues;
  none passes -> stop, both results are saved (report.md). An arm that crashes is logged and the other arm still runs. Every hourly checkpoint is kept (arm_X/eval_NN.pt) next to arm_X/best_val.pt.
Files in --root: ab_state.json (progress), arm_A/, arm_B/ (trainer folders), arm_A.log, arm_B.log, decision.json, report.md/report.json, winner_best_val.pt (copy of the continued arm's best_val.pt, for stage_b_final_eval.py), STOP (you create it).
Stop: create <root>\\STOP. The same command resumes. Ctrl+C also stops (resumable). --force-pass / --test-crash are for tests only."""
from __future__ import annotations
import argparse, json, os, shlex, shutil, subprocess, sys, time
from pathlib import Path
import numpy as np

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import dbl_pairs as P

TRAINER = REPO / "teamfinder/scripts/pikapro/train_doubles_b.py"
HUMAN = REPO / "teamfinder/results/data/2026-12-30-parity/human_rates_b.json"


def parse(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--root", default="vendor/pikapro/work/stage_b_ab"); p.add_argument("--init", default="vendor/pikapro/work/net2/stage_a.pt")
    p.add_argument("--arm-hours", type=float, default=2.0); p.add_argument("--arm-minutes", type=float, default=None); p.add_argument("--total-hours", type=float, default=8.0); p.add_argument("--total-minutes", type=float, default=None)
    p.add_argument("--beta-a", type=float, default=0.2); p.add_argument("--beta-b", type=float, default=0.0); p.add_argument("--check-every-minutes", type=float, default=60.0)
    p.add_argument("--val-games", type=int, default=24); p.add_argument("--hourly-games", type=int, default=24)
    p.add_argument("--extra", default="", help="more trainer arguments for both arms (tests: '--warmup-updates 10 --no-bot --pool-every 50')")
    p.add_argument("--force-pass", default=None, choices=["none", "A", "B", "AB"], help="TEST ONLY: override who passes"); p.add_argument("--test-crash", default=None, choices=["A", "B"], help="TEST ONLY: make that arm crash at start")
    return p.parse_args(argv)


# ------------------------------------------------------------------ pure pieces (tested)
def arm_passes(res):
    """res: an arm result (see arm_result). Passes if the lower CI end of the paired difference from Net 2 on the hourly teams is above 0."""
    return res is not None and res.get("status") == "done" and res["hourly_vs_net2_ci"][0] > 0


def decide(results, force=None):
    """results {'A': res|crashed, 'B': ...} -> (winner or None, passed list). Both pass: higher validation win rate at 2 hours (a tie goes to A)."""
    passed = ([] if force == "none" else list(force)) if force else [a for a in "AB" if arm_passes(results.get(a))]
    if not passed: return None, passed
    if len(passed) == 1: return passed[0], passed
    return max(passed, key=lambda a: (results[a]["val_mean"], a == "A")), passed


def arm_result(d, target_min):
    """The arm's result from its last eval json (must be the check at the end of the arm)."""
    fs = sorted((d / "evals").glob("eval_[0-9][0-9].json"))
    if not fs: return {"status": "crashed", "why": "no check was made"}
    r = json.loads(fs[-1].read_text(encoding="utf-8"))
    if r["train_min"] < 0.98 * target_min: return {"status": "crashed", "why": f"last check at {r['train_min']:.1f} min, before the end of the arm ({target_min:.1f} min)"}
    return {"status": "done", "check": r["check"], "train_min": r["train_min"], "update": r["update"], "hourly_mean": r["hourly"]["mean"], "hourly_vs_net2": r["hourly"]["vs_net2"]["mean"], "hourly_vs_net2_ci": r["hourly"]["vs_net2"]["ci"],
            "val_mean": r["validation"]["mean"], "val_vs_net2": r["validation"]["vs_net2"]["mean"], "val_vs_net2_ci": r["validation"]["vs_net2"]["ci"], "bot": r.get("vs_bot", {}).get("mean")}


def paired(x, y):
    """Paired difference of two per-pair lists (same pairs), mean and 95% CI resampling pairs."""
    m, lo, hi = P.pair_stats(np.array(x) - np.array(y)); return dict(mean=m, ci=[lo, hi])


def checks_of(d):
    return [json.loads(f.read_text(encoding="utf-8")) for f in sorted((d / "evals").glob("eval_[0-9][0-9].json"))]


def pct(x): return f"{100 * x:.1f}"
def ci_s(d): return f"{100 * d['mean']:+.1f} [{100 * d['ci'][0]:+.1f}, {100 * d['ci'][1]:+.1f}]"


def report(root, state):
    """report.md / report.json: per arm and check: paired difference from Net 2, win rate against our bot, klHuman, agree, habits with the human rates; arm A against arm B."""
    hr = json.loads(HUMAN.read_text(encoding="utf-8")) if HUMAN.exists() else {}
    L = ["# Pull test report (arms A: beta 0.2 held, B: beta 0), written by stage_b_ab.py", ""]; data = {}
    L += ["Human rates (Reg M-D games): voluntary switches/game %.2f, repeated Protect %s%%, partner single-target %s%% of moves. Net 2 against our bot (earlier measurement): 11.8%% [9.0, 14.8]; overnight net 25.8%% [22.0, 29.5].\n" % (hr.get("vol_switches_per_game", float("nan")), pct(hr.get("repeated_protect", float("nan"))), f"{100 * hr.get('partner_single', float('nan')):.2f}")]
    for a in "AB":
        d = root / f"arm_{a}"; cs = checks_of(d) if d.exists() else []; st = state.get(a, {})
        L += [f"## Arm {a} (beta {state['beta'][a]}): {st.get('status', 'pending')}" + (f" ({st.get('why')})" if st.get("why") else ""), "",
              "| check | train min | update | vs heuristics, hourly (paired vs Net 2) | validation (paired vs Net 2) | vs our bot | klHuman | agree | switches/game | repeated Protect | partner single / spread |", "|---|---|---|---|---|---|---|---|---|---|---|"]
        for r in cs:
            h, v, b, t = r["hourly"], r["validation"], r.get("vs_bot", {}), r.get("train", {})
            L.append(f"| {r['check']} | {r['train_min']:.0f} | {r['update']} | {pct(h['mean'])}% ({ci_s(h['vs_net2'])}) | {pct(v['mean'])}% ({ci_s(v['vs_net2'])}) | " + (f"{pct(b['mean'])}% [{pct(b['ci'][0])}, {pct(b['ci'][1])}]" if "mean" in b else "n/a") +
                     f" | {t.get('kl_human', float('nan')):.4f} | {t.get('agree_human', float('nan')):.3f} | {h['vol_switches_per_game']:.2f} | {pct(h['repeated_protect'])}% | {100 * h['partner_single']:.2f}% / {100 * h['partner_spread']:.2f}% |")
        data[a] = cs; L.append("")
    if data.get("A") and data.get("B"):
        L += ["## Arm A against arm B (paired by team pair; A minus B)", "", "| check | hourly, vs heuristics | validation | vs our bot (pairs both have) |", "|---|---|---|---|"]
        for ra, rb in zip(data["A"], data["B"]):
            if ra["check"] != rb["check"]: continue
            row = f"| {ra['check']} | {ci_s(paired(ra['hourly']['per_pair'], rb['hourly']['per_pair']))} | {ci_s(paired(ra['validation']['per_pair'], rb['validation']['per_pair']))} | "
            ba, bb = ra.get("vs_bot", {}).get("per_pair"), rb.get("vs_bot", {}).get("per_pair")
            if ba and bb:
                ks = sorted(set(ba) & set(bb), key=int); row += ci_s(paired([ba[k] for k in ks], [bb[k] for k in ks])) + f" ({len(ks)} pairs, 4 games each: noisy)"
            L.append(row + " |")
        L.append("")
    dec = state.get("decision")
    if dec: L += ["## Decision", "", f"Passed: {dec['passed'] or 'none'}; continued: {dec['winner'] or 'nobody'}" + (f" ({dec.get('note')})" if dec.get("note") else ""), ""]
    L += ["The final stage (b) pass rule is unchanged: `stage_b_final_eval.py winner_best_val.pt` must beat the overnight net's 25.8% by at least 5.0 points with the lower end of the paired CI above 0."]
    (root / "report.md").write_text("\n".join(L) + "\n", encoding="utf-8"); (root / "report.json").write_text(json.dumps(dict(state=state), indent=1), encoding="utf-8"); return "\n".join(L)


# ------------------------------------------------------------------ running the trainer
def run_trainer(args, root, arm, minutes, log, say):
    """Runs (or resumes) the trainer on arm_X. Returns 'complete' (training cap), 'plateau', 'stopped' (STOP file / Ctrl+C: resumable) or 'crashed'."""
    d = root / f"arm_{arm}"; beta = args.beta_a if arm == "A" else args.beta_b; total_h = (args.total_minutes / 60) if args.total_minutes else args.total_hours
    cmd = [sys.executable, "-X", "utf8", "-u", str(TRAINER), "--init", args.init, "--out", str(d), "--minutes", str(minutes), "--lr-hours", str(total_h), "--kl-beta0", str(beta), "--kl-beta-min", str(beta), "--kl-beta-end", str(beta),
           "--no-stop-check", "--plateau-after-fade2-checks", "0", "--check-every-minutes", str(args.check_every_minutes), "--val-games", str(args.val_games), "--hourly-games", str(args.hourly_games), "--stop-file", str(root / "STOP")] + shlex.split(args.extra)
    if args.test_crash == arm and not (d / "state.pt").exists(): cmd.append("--no-such-argument")
    say(f"launching trainer for arm {arm} (target {minutes:.1f} training minutes): beta {beta}")
    with open(log, "a", encoding="utf-8") as lf:
        lf.write(f"\n===== {time.strftime('%Y-%m-%d %H:%M:%S')} launch: {' '.join(cmd)}\n"); lf.flush()
        proc = subprocess.Popen(cmd, cwd=REPO, stdout=lf, stderr=subprocess.STDOUT)
        try: rc = proc.wait()
        except KeyboardInterrupt:
            say("Ctrl+C: waiting for the trainer to stop (it saves its state)");
            try: proc.wait(timeout=600)
            except Exception: proc.kill()
            raise
    sf = d / "STOPPED.txt"; why = sf.read_text(encoding="utf-8").splitlines()[0] if sf.exists() else ""
    if rc == 0 and why.startswith(("STOP", "Ctrl+C")): return "stopped", why
    if rc == 0 and why.startswith("training cap"): return "complete", why
    if rc == 0 and why.startswith("plateau"): return "plateau", why
    return "crashed", f"exit code {rc}; STOPPED.txt: {why or '(missing)'}"


def main(argv=None):
    args = parse(argv); root = (REPO / args.root).resolve(); root.mkdir(parents=True, exist_ok=True); sp = root / "ab_state.json"
    say = lambda *a: print(time.strftime("%H:%M:%S"), *a, flush=True)
    state = json.loads(sp.read_text(encoding="utf-8")) if sp.exists() else {}
    state.setdefault("beta", {"A": args.beta_a, "B": args.beta_b}); save = lambda: sp.write_text(json.dumps(state, indent=1), encoding="utf-8")
    arm_min = args.arm_minutes if args.arm_minutes else args.arm_hours * 60; total_min = args.total_minutes if args.total_minutes else args.total_hours * 60
    (root / "STOP").unlink(missing_ok=True); save()                                           # starting (or resuming) deletes an old STOP
    stop = lambda: (root / "STOP").exists()
    say(f"pull test in {root}: arm A beta {args.beta_a}, arm B beta {args.beta_b}, {arm_min:.1f} training minutes each, then the winner to {total_min:.1f}; state: " + ", ".join(f"{k}={state[k].get('status')}" for k in ("A", "B") if k in state))
    try:
        for arm in "AB":
            if state.get(arm, {}).get("status") in ("done", "crashed"): continue
            if stop(): say("STOP file found: not starting arm", arm); return 0
            state[arm] = {**state.get(arm, {}), "status": "running"}; save()
            out, why = run_trainer(args, root, arm, arm_min, root / f"arm_{arm}.log", say)
            if out == "stopped": say(f"stopped inside arm {arm} ({why}); the same command resumes"); save(); return 0
            res = arm_result(root / f"arm_{arm}", arm_min) if out == "complete" else {"status": "crashed", "why": why}
            if out == "plateau": res = {"status": "crashed", "why": "stopped early: " + why}
            state[arm] = res; save()
            if res["status"] == "done": say(f"arm {arm} done: hourly {pct(res['hourly_mean'])}% paired vs Net 2 {100 * res['hourly_vs_net2']:+.1f} [{100 * res['hourly_vs_net2_ci'][0]:+.1f}, {100 * res['hourly_vs_net2_ci'][1]:+.1f}], validation {pct(res['val_mean'])}%")
            else: say(f"arm {arm} CRASHED or ended early: {res['why']} (logged in {root / ('arm_' + arm + '.log')}); the other arm still runs")
        if "decision" not in state:
            winner, passed = decide({a: state.get(a) for a in "AB"}, args.force_pass)
            note = "TEST: pass flags forced to " + args.force_pass if args.force_pass else None
            state["decision"] = dict(winner=winner, passed=passed, note=note, at=time.strftime("%Y-%m-%d %H:%M:%S")); save(); report(root, state)
            say(f"DECISION: passed {passed or 'none'}; " + (f"arm {winner} continues to {total_min:.1f} training minutes" if winner else "neither arm passed: stop, both results saved in report.md"))
        winner = state["decision"]["winner"]
        if winner:
            st = state.setdefault("cont", {"arm": winner, "status": "pending"})
            if st["status"] not in ("done", "crashed"):
                if stop(): say("STOP file found: not continuing"); return 0
                st["status"] = "running"; save()
                out, why = run_trainer(args, root, winner, total_min, root / f"arm_{winner}.log", say)
                if out == "stopped": say(f"stopped inside the continuation of arm {winner} ({why}); the same command resumes"); save(); return 0
                st["status"] = "done" if out in ("complete", "plateau") else "crashed"; st["why"] = why; save(); say(f"continuation of arm {winner}: {out} ({why})")
            if (root / f"arm_{winner}" / "best_val.pt").exists(): shutil.copyfile(root / f"arm_{winner}" / "best_val.pt", root / "winner_best_val.pt")
        save(); print(report(root, state)); say("finished; report in", root / "report.md")
        if winner: say("final evaluation: stage_b_final_eval.py", root / "winner_best_val.pt")
    except KeyboardInterrupt:
        say("Ctrl+C: stopped (the same command resumes)"); save(); return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
