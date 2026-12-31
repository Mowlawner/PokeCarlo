"""Overnight run (protocol addendum 2): one resumable command for parts a, b and c, in that order.

  fp_overnight.py run   [--quick N] [--dir DIR]   # start or resume; --quick plays N games per part into a test dir
  fp_overnight.py stop  [--dir DIR]               # stop a run started in the background (kills its process group)
  fp_overnight.py status [--dir DIR]              # games done per part and an ETA
  fp_overnight.py report [--dir DIR]              # the pre-registered analysis (writes DIR/report.md and report.json)

Parts (Foul Play at 300 ms, engine build vendor/fp/.venv-md2, runtime fix 6 on):
  a  Foul Play vs our bot: the 184 held-out pairs, seeds 1-4, both seatings (1,472 games).
  b  Foul Play pilots both sides: Takeout, The Last in Line, I2T1, I1T5, I1T2 vs the 184 held-out teams, seeds 1..B_GAMES;
     then our bot on both sides with the same seeds (minutes).
  c  Mixed pilots, seeds 1..C_GAMES: Foul Play on the team vs our bot on the opponent, and our bot on the team vs Foul
     Play on the opponent, same seeds as b.
Every part resumes by job id. A run in DIR refuses to resume if the frozen code differs from its manifest (--force skips
the check); the full run refuses to start with uncommitted changes under scripts/foulplay or the protocol.
"""
from __future__ import annotations

import os, sys

os.environ.setdefault("FP_VENV", ".venv-md2")
os.environ.setdefault("FP_GAME_TIMEOUT", "900")
os.environ.setdefault("FP_MEGA_MERGE", "1")

import asyncio, gzip, hashlib, json, math, signal, subprocess, time            # noqa: E402
from datetime import datetime                                                   # noqa: E402
from pathlib import Path                                                        # noqa: E402

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
REPO = ROOT.parent
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "scripts" / "experiments")); sys.path.insert(0, str(HERE))

MS = 300
A_SEEDS = (1, 4)            # seeds 1..4
B_GAMES = 6                 # seeds 1..6 (cut first if the total is over 9 h)
C_GAMES = 1                 # seeds 1..1
DEFAULT_DIR = ROOT / "data" / "runs" / "overnight"
FREEZE_PATHS = ["teamfinder/scripts/foulplay", "teamfinder/benchmarks/preregistered/foul_play_singles_protocol.md"]


def parts(d: Path):
    return [("a", d / "a_duel.jsonl"), ("b_fp", d / "b_fp.jsonl"), ("b_ours", d / "b_ours.jsonl"), ("c", d / "c_mixed.jsonl")]


# ----------------------------------------------------------------------------------------------------------- jobs
def jobs_a():
    import random
    from fp_match import heldout, seed_for
    teams = heldout()
    order = list(range(len(teams)))
    random.Random(20261231).shuffle(order)          # the same 184 pairs as stage A
    n = len(order)
    pairs = [(teams[order[i]], teams[order[(i + 1) % n]]) for i in range(n)]
    out = []
    for k in range(A_SEEDS[0], A_SEEDS[1] + 1):     # seed-major, so a stopped run is balanced over pairs
        for pi, (x, y) in enumerate(pairs):
            s = seed_for(f"{x.name}|{y.name}", k)
            out.append((f"p{pi}-s{k}-fpX", x, y, s))
            out.append((f"p{pi}-s{k}-fpY", y, x, s))
    return out


def jobs_c():
    from fp_match import heldout, seed_for
    from md_inventory import five_teams
    five = five_teams(); opps = heldout(); out = []
    for k in range(1, C_GAMES + 1):
        for short, t in five.items():
            for o in opps:
                s = seed_for(f"rescore|{t.name}|{o.name}", k)          # the same seed as game (t, o, k) in part b
                out.append((f"{short}|{o.name}|{k}|fpT", t, o, s))     # Foul Play pilots the team, our bot the opponent
                out.append((f"{short}|{o.name}|{k}|ourT", o, t, s))    # our bot pilots the team, Foul Play the opponent
    return out


def total_jobs():
    return {"a": 2 * 184 * (A_SEEDS[1] - A_SEEDS[0] + 1), "b_fp": 5 * 184 * B_GAMES, "b_ours": 5 * 184 * B_GAMES,
            "c": 2 * 5 * 184 * C_GAMES}


# ----------------------------------------------------------------------------------------------------- run files
def read_rows(path: Path) -> list[dict]:
    rows = []
    if path.exists():
        for line in path.read_text().splitlines():
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                pass
    return rows


def repair(path: Path):
    """A run killed mid-write can leave a partial last line (jsonl) or a truncated gzip member (logs). Rewrite both
    keeping every complete record, so the resume appends to clean files."""
    if path.exists():
        lines = path.read_text().splitlines()
        good = []
        for line in lines:
            try:
                json.loads(line); good.append(line)
            except json.JSONDecodeError:
                pass
        if len(good) != len(lines) or (lines and not path.read_text().endswith("\n")):
            path.write_text("".join(l + "\n" for l in good))
            print(f"repaired {path.name}: kept {len(good)} of {len(lines)} lines", flush=True)
    lp = Path(str(path) + ".logs.gz")
    if lp.exists():
        recs, broken = [], False
        try:
            with gzip.open(lp, "rt") as fh:
                for line in fh:
                    try:
                        json.loads(line); recs.append(line if line.endswith("\n") else line + "\n")
                    except json.JSONDecodeError:
                        broken = True
        except (EOFError, OSError, gzip.BadGzipFile):
            broken = True
        if broken:
            tmp = lp.with_suffix(".tmp")
            with gzip.open(tmp, "wt") as fh:
                fh.writelines(recs)
            tmp.replace(lp)
            print(f"repaired {lp.name}: kept {len(recs)} logs", flush=True)


# ------------------------------------------------------------------------------------------------------- freeze
def manifest() -> dict:
    files = {}
    for p in sorted(HERE.glob("*.py")) + [HERE / "engine_md_fixes.patch"]:
        if p.exists():
            files[p.name] = hashlib.sha256(p.read_bytes()).hexdigest()[:16]
    proto = ROOT / "benchmarks" / "preregistered" / "foul_play_singles_protocol.md"
    venv = REPO / "vendor" / "fp" / os.environ["FP_VENV"]
    so = sorted(venv.glob("lib/python3*/site-packages/poke_engine/*.so"))
    head = subprocess.run(["git", "-C", str(REPO), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    return {"git_head": head, "files": files, "protocol": hashlib.sha256(proto.read_bytes()).hexdigest()[:16],
            "engine_so": hashlib.sha256(so[0].read_bytes()).hexdigest()[:16] if so else None, "venv": os.environ["FP_VENV"],
            "mega_merge": os.environ["FP_MEGA_MERGE"], "ms": MS, "a_seeds": A_SEEDS, "b_games": B_GAMES, "c_games": C_GAMES}


def check_freeze(d: Path, quick: bool, force: bool):
    m = json.loads(json.dumps(manifest(), default=str))      # tuples -> lists, as read back from the file
    mp = d / "manifest.json"
    if not quick:
        dirty = subprocess.run(["git", "-C", str(REPO), "status", "--porcelain", "--", *FREEZE_PATHS],
                               capture_output=True, text=True).stdout.strip()
        if dirty and not force:
            sys.exit(f"refusing to start: uncommitted changes in the frozen code:\n{dirty}")
    if mp.exists():
        old = json.loads(mp.read_text())
        diff = {k: (old.get(k), m.get(k)) for k in set(old) | set(m) if k != "git_head" and old.get(k) != m.get(k)}
        if diff and not force:
            sys.exit(f"refusing to resume: the code differs from {mp}:\n{json.dumps(diff, indent=1, default=str)}")
    else:
        mp.write_text(json.dumps(m, indent=1, default=str))


# ---------------------------------------------------------------------------------------------------------- run
def log_event(d: Path, **kw):
    with (d / "events.jsonl").open("a") as fh:
        fh.write(json.dumps({"t": datetime.now().isoformat(timespec="seconds"), **kw}) + "\n")


def run(d: Path, quick: int | None, force: bool):
    d.mkdir(parents=True, exist_ok=True)
    try:
        os.setpgrp()                                   # own process group, so `stop` reaches the Foul Play workers too
    except OSError:
        pass
    (d / "driver.pid").write_text(str(os.getpgrp()))
    check_freeze(d, bool(quick), force)
    from teamfinder import showdown
    from fp_match import run_jobs
    import fp_rescore
    showdown.ensure_server()
    log_event(d, event="start", quick=quick, pid=os.getpid())
    for name, out in parts(d):
        repair(out)
        t0 = time.time(); before = len(read_rows(out))
        log_event(d, event="part_start", part=name, done=before)
        print(f"=== part {name} ({out.name}) start {datetime.now():%H:%M:%S}, {before} done", flush=True)
        lim = max(0, quick - before) if quick else None          # --quick N: N games per part in total
        if lim == 0:
            continue
        if name == "a":
            done = {r["job"] for r in read_rows(out)}
            todo = [j for j in jobs_a() if j[0] not in done]
            asyncio.run(run_jobs(todo[:lim] if quick else todo, MS, out, "a"))
        elif name == "b_fp":
            asyncio.run(fp_rescore.run("fp", MS, out, B_GAMES, 1, limit=lim))
        elif name == "b_ours":
            asyncio.run(fp_rescore.run("ours", 0, out, B_GAMES, 1, limit=lim))
        elif name == "c":
            done = {r["job"] for r in read_rows(out)}
            todo = [j for j in jobs_c() if j[0] not in done]
            asyncio.run(run_jobs(todo[:lim] if quick else todo, MS, out, "c"))
        after = len(read_rows(out))
        log_event(d, event="part_end", part=name, done=after, played=after - before, seconds=round(time.time() - t0))
        print(f"=== part {name} end {datetime.now():%H:%M:%S}: {after - before} games in {(time.time() - t0) / 60:.1f} min",
              flush=True)
    log_event(d, event="end")
    print("all parts done; next: fp_overnight.py report", flush=True)


def stop(d: Path):
    pf = d / "driver.pid"
    if not pf.exists():
        sys.exit(f"no {pf}: nothing to stop")
    pg = int(pf.read_text())
    try:
        os.killpg(pg, signal.SIGTERM)
    except ProcessLookupError:
        print("not running"); return
    for _ in range(20):
        time.sleep(0.5)
        try:
            os.killpg(pg, 0)
        except ProcessLookupError:
            print(f"stopped (process group {pg})"); log_event(d, event="stopped"); return
    os.killpg(pg, signal.SIGKILL)
    print(f"killed (process group {pg})"); log_event(d, event="killed")


RATE = {"a": 1200, "b_fp": 1000, "b_ours": 100000, "c": 1200}    # games/h on .venv-md2 (quick test + timing); status refines


def status(d: Path):
    tot = total_jobs(); left_h = 0.0
    ev = read_rows(d / "events.jsonl")
    for name, out in parts(d):
        n = len(read_rows(out))
        rate = RATE[name]
        ends = [e for e in ev if e.get("event") == "part_end" and e["part"] == name and e.get("seconds", 0) > 60]
        if ends and ends[-1]["played"] > 20:
            rate = 3600 * ends[-1]["played"] / ends[-1]["seconds"]
        left = max(0, tot[name] - n)
        left_h += left / rate
        print(f"{name:6s} {n:6d} / {tot[name]:6d}   ~{left / rate:.1f} h left at {rate:.0f} games/h")
    print(f"total left: ~{left_h:.1f} h")


if __name__ == "__main__":
    a = sys.argv[1:]
    d = Path(a[a.index("--dir") + 1]) if "--dir" in a else None
    quick = int(a[a.index("--quick") + 1]) if "--quick" in a else None
    if d is None:
        d = DEFAULT_DIR.with_name("overnight_quick") if quick else DEFAULT_DIR
    if a[0] == "run":
        run(d, quick, "--force" in a)
    elif a[0] == "stop":
        stop(d)
    elif a[0] == "status":
        status(d)
    elif a[0] == "report":
        from fp_overnight_report import report
        report(d)
