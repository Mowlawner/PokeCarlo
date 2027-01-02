"""One resumable overnight run of the real-winner prediction test (rules: results/2027-01-02-pikapro-real-winner-prediction-prereg.md). Run from the repo root with teamfinder\\.venv.

    overnight_pred.py start [--work DIR] [--hours-max 9] [--quick] [--rebuild-sets]   start or RESUME (finished stages and finished games are kept)
    overnight_pred.py estimate                                                        sets found and the plan (no games)
    overnight_pred.py status                                                          progress of every stage
    overnight_pred.py report                                                          the analysis (prints, writes pred_report.json)
    stop: create the file STOP in the work folder (no new games start; start again to resume)

Stages: sets (regroup the downloaded games, filter, cap, fill sheets, engine check) -> baseline (roster model on the older games) -> plain (winner net, all sets) -> bot (our bot, all sets) -> ots
(open-sheet lookahead on as many sets as fit before the deadline, the same random order). The downloaded sets are read from vendor\\pikapro\\work\\human\\regmd_sets\\sets (human_download_regmd.py run)."""
import argparse, json, os, subprocess, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
CK = ROOT / "vendor" / "pikapro" / "work" / "stage_b_ab" / "winner_best_val.pt"
ENGINE_PY = ROOT / "vendor" / "pikapro" / "venv" / "Scripts" / "python.exe"
TF_PY = ROOT / "teamfinder" / ".venv" / "Scripts" / "python.exe"
SETS_DIR = ROOT / "vendor" / "pikapro" / "work" / "human" / "regmd_sets" / "sets"
OLD = ROOT / "vendor" / "pikapro" / "work" / "human" / "regmd_bo3" / "replays"
RATES = dict(plain=70000, bot=30000, ots=1200)          # games per hour (plain measured 2027-01-01; lookahead 1,200 = 1,700 slowed by the belief-recovery change (120 lab games 381 s vs 268 s); the bot rate is a conservative figure)


def plan_for(n, a):
    if a.quick: return dict(plain=4, bot=4, ots=2, ots_sets=6, sets=min(n, 40))
    G = dict(plain=60, bot=40, ots=12); sets = n; fast = sets * G["plain"] / RATES["plain"] + sets * G["bot"] / RATES["bot"]; rem = max(a.hours_max - 0.3 - fast, 0.0)
    G["ots_sets"] = int(min(sets, rem * RATES["ots"] / G["ots"])); G["sets"] = sets; G["hours_fast"] = fast; G["hours_ots"] = G["ots_sets"] * G["ots"] / RATES["ots"]; G["hours_total"] = 0.3 + fast + G["hours_ots"]; return G


def stages(work, p, a):
    stop = work / "STOP"; env = dict(os.environ, SEARCH_DEVICE="cuda", OMP_NUM_THREADS="1"); ev = lambda *x: [str(ENGINE_PY), "-X", "utf8", "-u", *map(str, x)]; tf = lambda *x: [str(TF_PY), "-u", *map(str, x)]
    sets = work / "sets.json"; deadline = p["started"] + a.hours_max * 3600 - 300
    cmd_sets = ev(HERE / "pred_sets.py", "build", "--sets-dir", SETS_DIR, "--out", sets, "--engine-check") if not a.quick_pipeline else ev(HERE / "pred_sets.py", "build", "--single-game-dir", OLD, "--limit", 600, "--out", sets, "--engine-check")
    return [("sets", cmd_sets, env), ("baseline", ev(HERE / "pred_baseline.py", "train", "--replays", OLD, "--out", work / "baseline_weights.json"), env),
            ("plain", ev(HERE / "pred_run.py", "run", CK, sets, work / "pred_plain.jsonl", "--mode", "plain", "--games", p["plain"], "--max-sets", p["sets"], "--workers", 22, "--stop-file", stop, "--deadline-ts", deadline), env),
            ("bot", tf(HERE / "pred_bot.py", "run", sets, work / "pred_bot.jsonl", "--games", p["bot"], "--max-sets", p["sets"], "--workers", 6, "--stop-file", stop), env),
            ("ots", ev(HERE / "pred_run.py", "run", CK, sets, work / "pred_ots.jsonl", "--mode", "ots", "--games", p["ots"], "--max-sets", p["ots_sets"], "--workers", 22, "--stop-file", stop, "--deadline-ts", deadline), env)]


def cmd_start(a):
    work = Path(a.work); work.mkdir(parents=True, exist_ok=True); stop = work / "STOP"; st_path = work / "state.json"; state = json.loads(st_path.read_text()) if st_path.exists() else {}
    if stop.exists(): print("STOP file exists: delete it to start/resume:", stop); return
    if a.rebuild_sets: state = {k: v for k, v in state.items() if k in ("started",)}; (work / "plan.json").unlink(missing_ok=True)
    state.setdefault("started", time.time()); st_path.write_text(json.dumps(state, indent=1))
    sys.path.insert(0, str(ROOT / "teamfinder")); from teamfinder import showdown
    if not (work / "plan.json").exists(): pass
    for name, cmd, env in stages(work, dict(started=state["started"], plain=0, bot=0, ots=0, ots_sets=0, sets=0), a)[:1]:
        if not state.get(name, {}).get("done"): _run(name, cmd, env, work, state, st_path, stop)
        if not state.get(name, {}).get("done"): return
    n = json.loads((work / "sets.json").read_text())["summary"]["kept"]
    if not (work / "plan.json").exists(): pl = plan_for(n, a); (work / "plan.json").write_text(json.dumps(dict(games=dict(plain=pl["plain"], bot=pl["bot"], ots=pl["ots"]), **pl)))
    pl = json.loads((work / "plan.json").read_text()); pl["started"] = state["started"]; print("plan:", json.dumps({k: v for k, v in pl.items() if k != "games"}), flush=True); showdown.ensure_server()
    for name, cmd, env in stages(work, pl, a)[1:]:
        if state.get(name, {}).get("done"): print(name, "already done", flush=True); continue
        if not _run(name, cmd, env, work, state, st_path, stop): return
    print("ALL DONE. Run: overnight_pred.py report", flush=True)


def _run(name, cmd, env, work, state, st_path, stop):
    print(f"== {name} {time.strftime('%H:%M:%S')}", flush=True); t0 = time.time(); log = work / f"{name}.log"
    size0 = log.stat().st_size if log.exists() else 0
    with open(log, "a", encoding="utf8") as f: f.write(f"\n--- start {time.ctime()} ---\n"); rc = subprocess.call(cmd, cwd=ROOT, env=env, stdout=f, stderr=subprocess.STDOUT)
    tail = log.read_bytes()[size0:].decode("utf8", errors="replace")[-600:]          # only what THIS run wrote
    stopped = stop.exists() or "stop file found" in tail
    state.setdefault(name, {})["seconds"] = state.get(name, {}).get("seconds", 0) + time.time() - t0; state[name]["rc"] = rc
    if rc == 0 and not stopped: state[name]["done"] = True
    elif rc == 0 and "deadline reached" in tail and not stop.exists(): state[name]["done"] = True; print(f"{name}: deadline reached, kept what finished", flush=True)
    st_path.write_text(json.dumps(state, indent=1))
    if not state[name].get("done"): print(f"{name}: {'stopped' if stopped else 'exit code %d (see %s)' % (rc, log)}. Start again to resume.", flush=True); return False
    return True


def cmd_estimate(a):
    n = None
    sets = Path(a.work) / "sets.json"
    if sets.exists(): n = json.loads(sets.read_text())["summary"]
    files = list(SETS_DIR.glob("*.json")) if SETS_DIR.exists() else []
    print(f"downloaded set files: {len(files)}; analysed sets file: {n}")
    for kept in (n["kept"] if n else 1500, 1000, 2000):
        pl = plan_for(kept, a); print(f"  if {kept} sets are kept:", json.dumps({k: (round(v, 2) if isinstance(v, float) else v) for k, v in pl.items()}))


def count(path, key):
    k = 0
    if Path(path).exists():
        for l in Path(path).read_text().splitlines():
            if l.strip(): r = json.loads(l); k += r.get("games", 1) if key == "bot" else 1
    return k


def cmd_status(a):
    work = Path(a.work); st = json.loads((work / "state.json").read_text()) if (work / "state.json").exists() else {}
    if not st: print("not started"); return
    pl = json.loads((work / "plan.json").read_text()) if (work / "plan.json").exists() else {}; print("elapsed since first start: %.1f h" % ((time.time() - st["started"]) / 3600), "| STOP file:", (work / "STOP").exists(), "| plan:", {k: v for k, v in pl.items() if k != "games"})
    for n in ("sets", "baseline", "plain", "bot", "ots"):
        tot = {"plain": pl.get("sets", 0) * pl.get("plain", 0), "bot": pl.get("sets", 0) * pl.get("bot", 0), "ots": pl.get("ots_sets", 0) * pl.get("ots", 0)}.get(n)
        have = count(work / f"pred_{n}.jsonl", n) if n in ("plain", "bot", "ots") else ""
        print(f"{n:<9} {'DONE' if st.get(n, {}).get('done') else 'open':<5} {have}{'/' + str(tot) + ' games' if tot else ''}")


def cmd_report(a):
    work = Path(a.work); subprocess.call([str(ENGINE_PY), "-X", "utf8", str(HERE / "pred_analyze.py"), str(work / "sets.json"), str(work)], cwd=ROOT)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", choices=["start", "estimate", "status", "report"]); ap.add_argument("--work", default=str(ROOT / "vendor" / "pikapro" / "work" / "pred_overnight"))
    ap.add_argument("--hours-max", type=float, default=9.0); ap.add_argument("--quick", action="store_true"); ap.add_argument("--quick-pipeline", action="store_true", help="test only: use old single-game replays as sets")
    ap.add_argument("--rebuild-sets", action="store_true"); a = ap.parse_args(); {"start": cmd_start, "estimate": cmd_estimate, "status": cmd_status, "report": cmd_report}[a.cmd](a)


if __name__ == "__main__":
    main()
