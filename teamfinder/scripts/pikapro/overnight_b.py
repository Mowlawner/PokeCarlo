"""One resumable overnight run: (1) games against our bot (plain winner, then the open-sheet lookahead, paired on the same team pairs), then (2) the lab-ranking check
(lookahead on both sides, plain net on both sides, our bot on both sides). Run from the repo root with teamfinder\\.venv (it starts the engine stages with vendor\\pikapro\\venv).

    overnight_b.py start  [--work DIR] [--hours-max 9] [--quick]     start or RESUME (finished stages and finished games are kept)
    overnight_b.py estimate                                          what would run and how long it should take (no games)
    overnight_b.py status                                            progress of every stage
    overnight_b.py report                                            the paired bot comparison and the lab-ranking scores (prints, writes report.json / report.md)
    stop: create the file STOP in the work folder (no new games start; finished games are kept; start again to resume)

Rules (committed before the run): results/2027-01-01-pikapro-ots-prereg.md (bot comparison) and results/2027-01-01-pikapro-lab-ranking-prereg.md (ranking).
"""
import argparse, json, os, subprocess, sys, time
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]      # repo root
CK = ROOT / "vendor" / "pikapro" / "work" / "stage_b_ab" / "winner_best_val.pt"
ENGINE_PY = ROOT / "vendor" / "pikapro" / "venv" / "Scripts" / "python.exe"
TF_PY = ROOT / "teamfinder" / ".venv" / "Scripts" / "python.exe"
RATES = dict(bot_games_ots=1900, bot_games_plain=4000, rank_ots=1700, rank_plain=15000, rank_bot=30000)          # games/hour, measured 2027-01-01 (see the results note)
sys.path.insert(0, str(HERE))


def teams_runnable():
    """(runnable teams, runnable opponents, missing team labels), asked of the engine environment"""
    r = json.loads(subprocess.check_output([str(ENGINE_PY), "-X", "utf8", str(HERE / "lab_rank_b.py"), "count"], cwd=ROOT).decode("utf8").strip().splitlines()[-1]); return r["teams"], r["opps"], r["missing"]


def plan(a):
    """games per stage, cut (rank games first) until the estimate fits --hours-max"""
    nt = len(teams_runnable()[0]); nopp = len(teams_runnable()[1]); cells = max(1, nt * nopp)
    if a.quick: return dict(bot_pairs=2, bot_games=1, rank_ots=2, rank_plain=2, rank_bot=10, cells=cells)
    g = int(min(160, max(8, 9000 // cells))) // 2 * 2
    while True:
        p = dict(bot_pairs=100, bot_games=4, rank_ots=g, rank_plain=max(g, 100), rank_bot=max(((2 * g) // 10 + 1) * 10, 50), cells=cells)
        hrs = estimate(p)["total"]
        if hrs <= a.hours_max or g <= 8: p["hours"] = hrs; return p
        g = max(8, g - 4)


def estimate(p):
    e = dict(bot_plain=p["bot_pairs"] * p["bot_games"] * 4 / RATES["bot_games_plain"], bot_ots=p["bot_pairs"] * p["bot_games"] * 4 / RATES["bot_games_ots"],
             rank_ots=p["cells"] * p["rank_ots"] / RATES["rank_ots"], rank_plain=p["cells"] * p["rank_plain"] / RATES["rank_plain"], rank_bot=p["cells"] * p["rank_bot"] / RATES["rank_bot"])
    e["total"] = sum(e.values()) + 0.2; return e


def stages(work, p):
    stop = work / "STOP"; env = dict(os.environ, SEARCH_DEVICE="cuda", OMP_NUM_THREADS="1"); ev = lambda *x: [str(ENGINE_PY), "-X", "utf8", "-u", *map(str, x)]; tf = lambda *x: [str(TF_PY), "-u", *map(str, x)]
    rk = HERE / "lab_rank_b.py"; ev_common = ["--checkpoint", CK, "--pair-set", "hourly", "--pairs", p["bot_pairs"], "--games", p["bot_games"], "--jobs", 22]
    return [("bot_plain", tf(HERE / "dbl_eval.py", *ev_common, "--search", "plain", "--out", work / "bot_plain.json", "--stop-file", stop), env),
            ("bot_ots", tf(HERE / "dbl_eval.py", *ev_common, "--search", "ots", "--out", work / "bot_ots.json", "--stop-file", stop), env),
            ("rank_ots", ev(rk, "run", CK, work / "rank_ots.jsonl", "--mode", "ots", "--games", p["rank_ots"], "--workers", 22, "--stop-file", stop), env),
            ("rank_plain", ev(rk, "run", CK, work / "rank_plain.jsonl", "--mode", "plain", "--games", p["rank_plain"], "--workers", 22, "--stop-file", stop), env),
            ("rank_bot", tf(HERE / "lab_rank_bot.py", "run", work / "rank_bot.jsonl", "--games", p["rank_bot"], "--workers", 6, "--stop-file", stop), env)]


def cmd_start(a):
    work = Path(a.work); work.mkdir(parents=True, exist_ok=True); stop = work / "STOP"; st_path = work / "state.json"; state = json.loads(st_path.read_text()) if st_path.exists() else {}
    if stop.exists(): print("STOP file exists: delete it to start/resume:", stop); return
    if "plan" not in state: state["plan"] = plan(a); state["started"] = time.time(); state["quick"] = bool(a.quick)
    p = state["plan"]; print("plan:", json.dumps(p), flush=True); st_path.write_text(json.dumps(state, indent=1))
    sys.path.insert(0, str(ROOT / "teamfinder")); from teamfinder import showdown; showdown.ensure_server()            # needed by the bot stages
    for name, cmd, env in stages(work, p):
        if state.get(name, {}).get("done"): print(name, "already done", flush=True); continue
        print(f"== {name} {time.strftime('%H:%M:%S')}", flush=True); t0 = time.time(); log = work / f"{name}.log"
        with open(log, "a", encoding="utf8") as f: f.write(f"\n--- start {time.ctime()} ---\n"); rc = subprocess.call(cmd, cwd=ROOT, env=env, stdout=f, stderr=subprocess.STDOUT)
        tail = log.read_text(encoding="utf8", errors="replace")[-400:]; stopped = stop.exists() or "STOPPED" in tail or "stop file found" in tail
        state.setdefault(name, {})["seconds"] = state.get(name, {}).get("seconds", 0) + time.time() - t0; state[name]["rc"] = rc
        if rc == 0 and not stopped: state[name]["done"] = True
        st_path.write_text(json.dumps(state, indent=1))
        if stopped or rc != 0: print(f"{name}: {'stopped by STOP file' if stopped else 'exit code %d (see %s)' % (rc, log)}. Start again to resume.", flush=True); return
    print("ALL DONE. Run: overnight_b.py report", flush=True)


def cmd_estimate(a):
    p = plan(a); e = estimate(p); nt, no, allt = teams_runnable()
    print("teams runnable:", len(nt), "of 10:", nt); print("missing sheets (paste them into my_teams.txt, see the note):", allt); print("opponents runnable:", len(no), "of 12"); print("plan:", json.dumps(p))
    for k, v in e.items(): print(f"  {k:<11} {v:5.2f} h")


def jobs_progress(path):
    try: rows = json.loads(Path(path).read_text())
    except Exception: return 0, 0
    return len(rows), sum(r.get("games", 0) for r in rows)


def cmd_status(a):
    work = Path(a.work); st = json.loads((work / "state.json").read_text()) if (work / "state.json").exists() else {}
    if not st: print("not started"); return
    p = st["plan"]; print("plan", p, "| elapsed since first start: %.1f h" % ((time.time() - st["started"]) / 3600), "| STOP file:", (work / "STOP").exists())
    for n, total in (("bot_plain", p["bot_pairs"] * 4), ("bot_ots", p["bot_pairs"] * 4)):
        j, g = jobs_progress(work / f"{n}.json"); print(f"{n:<11} {'DONE' if st.get(n, {}).get('done') else 'open':<5} {j}/{total} jobs, {g} games")
    for n, key in (("rank_ots", "rank_ots"), ("rank_plain", "rank_plain"), ("rank_bot", "rank_bot")):
        f = work / f"{n}.jsonl"; k = 0
        if f.exists():
            for l in f.read_text().splitlines():
                if l.strip(): r = json.loads(l); k += r.get("games", 1)
        print(f"{n:<11} {'DONE' if st.get(n, {}).get('done') else 'open':<5} {k}/{p['cells'] * p[key]} games")


def cmd_report(a):
    work = Path(a.work); import dbl_pairs as P; out = {}; lines = []
    def per_pair(name):
        try: rows = json.loads((work / f"{name}.json").read_text())
        except Exception: return {}
        d = {}
        for r in rows:
            if r.get("games", 0) > 0 and "error" not in r: w, g = d.get(r["pair"], (0, 0)); d[r["pair"]] = (w + r["wins"], g + r["games"])
        return {k: w / g for k, (w, g) in d.items()}
    pl, ot = per_pair("bot_plain"), per_pair("bot_ots"); ks = sorted(set(pl) & set(ot))
    if ks:
        x = np.array([ot[k] for k in ks]); y = np.array([pl[k] for k in ks]); out["bot"] = dict(pairs=len(ks), lookahead=P.pair_stats(x), plain=P.pair_stats(y), paired=P.pair_stats(x - y))
        d = out["bot"]["paired"]; lines.append(f"Against our bot, {len(ks)} team pairs: lookahead {out['bot']['lookahead']}, plain {out['bot']['plain']}, paired gain {d}.")
        lines.append("Plain winner above 50% vs our bot: " + ("yes" if np.mean(y) > 0.5 and out["bot"]["plain"][1] > 0.5 else "no (point %.1f%%)" % (100 * np.mean(y))) + " (lower CI end %.1f%%)" % (100 * out["bot"]["plain"][1]))
    alive = []
    for f in sorted((work / "bot_ots_jobs").glob("*.json")) if (work / "bot_ots_jobs").exists() else []:
        try: d = json.loads(f.read_text())
        except Exception: continue
        def walk(o):
            if isinstance(o, dict):
                if "move_decisions" in o and "searched" in o: alive.append((o["searched"], o["move_decisions"])); return
                for v in o.values(): walk(v)
            elif isinstance(o, list):
                for v in o: walk(v)
        walk(d)
    if alive: s, m = sum(a_[0] for a_ in alive), sum(a_[1] for a_ in alive); out["belief_alive_share_vs_bot"] = s / max(m, 1); lines.append(f"Belief alive at {100 * s / max(m, 1):.1f}% of move decisions vs our bot ({s}/{m}); rule: >= 70%.")
    (work / "report.json").write_text(json.dumps(out, indent=1, default=float)); (work / "report.md").write_text("\n\n".join(lines) + "\n"); print("\n".join(lines))
    if "bot" in out:
        lo = out["bot"]["paired"][1]; pt = out["bot"]["paired"][0] * 100
        print(f"BOT RULE (+5.0 points, lower paired CI end > 0, belief alive >= 70%, invariance: see the note): gain {pt:+.1f}; lower end {100 * lo:+.1f}")
    print("\n--- lab ranking ---"); subprocess.call([str(ENGINE_PY), "-X", "utf8", str(HERE / "lab_rank_score.py"), str(work)], cwd=ROOT)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", choices=["start", "estimate", "status", "report"]); ap.add_argument("--work", default=str(ROOT / "vendor" / "pikapro" / "work" / "overnight"))
    ap.add_argument("--hours-max", type=float, default=9.0); ap.add_argument("--quick", action="store_true"); a = ap.parse_args(); {"start": cmd_start, "estimate": cmd_estimate, "status": cmd_status, "report": cmd_report}[a.cmd](a)


if __name__ == "__main__":
    main()
