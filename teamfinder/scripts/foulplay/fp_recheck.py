"""Re-check the finalists of a singles search against Foul Play (protocol benchmarks/preregistered/singles_recheck_protocol.md).

  fp_recheck.py plan  [--finalists N] [--hours H] [--opps M]        # games per opponent that fit, and the power
  fp_recheck.py run   (--finalists FILE | --names "A;B") [--games G] [--dir DIR] [--quick N] [--force]
  fp_recheck.py status [--dir DIR]
  fp_recheck.py stop   [--dir DIR]
  fp_recheck.py report [--dir DIR]                                   # writes DIR/report.md and report.json

Design (pre-registered):
  - Foul Play (300 ms, .venv-md2, fix 6) always pilots the opponent.
  - Each team T (the finalists plus Takeout, always) plays every opponent O in G games with Foul Play on T (FF) and G
    games with our bot (search-d1-allystay) on T (OF). Game k against O uses the seed sha256("recheck|O|k") for every
    team and both pilots, so the teams are compared on the same opponents and seeds.
  - Main score of T against O = (mean of the FF games + mean of the OF games) / 2.
  - Opponents: the 184 held-out teams (150 generated + the 34 real pkmn/teams teams) plus the extra real held-out pool
    benchmarks/real_bss/teams.json (complete teams only) if it exists. "Real" = the 34 plus that pool.
  - Work is done in opponent blocks in a fixed shuffled order (FF jobs, then OF jobs per block), so a stopped run
    covers a random, balanced subset of opponents. Every job resumes by id; a run refuses to resume if the code,
    teams, opponents or settings differ from its manifest (--force skips the check).
"""
from __future__ import annotations

import os, sys

os.environ.setdefault("FP_VENV", ".venv-md2")
os.environ.setdefault("FP_GAME_TIMEOUT", "900")
os.environ.setdefault("FP_MEGA_MERGE", "1")

import asyncio, gzip, hashlib, json, math, random, subprocess, time, traceback   # noqa: E402
from datetime import datetime                                                   # noqa: E402
from pathlib import Path                                                        # noqa: E402

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
REPO = ROOT.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts" / "experiments"), str(HERE)]

from fp_overnight import read_rows, repair, stop as _stop, log_event              # noqa: E402

MS = 300
DEFAULT_GAMES = 3                # 3 finalists + Takeout vs 317 opponents (with the real pool): about 6.7 h
BLOCK = 23                       # opponents per block (184 / 8)
DEFAULT_DIR = ROOT / "data" / "runs" / "recheck"
REAL_POOL = ROOT / "benchmarks" / "real_bss" / "teams.json"
PROTOCOL = ROOT / "benchmarks" / "preregistered" / "singles_recheck_protocol.md"
FREEZE_PATHS = ["teamfinder/scripts/foulplay", "teamfinder/benchmarks/preregistered/singles_recheck_protocol.md",
                "teamfinder/benchmarks/real_bss"]
RATE = {"FF": 1029, "OF": 1286}  # games/h measured overnight (2027-01-01): part b Foul Play both sides, part c mixed
# Variance components (pct^2) of per-opponent paired team differences, overnight part b (results note):
MATCHUP_VAR = {"all": 472, "real": 286}
GAME_VAR = 2139                  # per game, one team


# ------------------------------------------------------------------------------------------------------ teams
def takeout():
    from md_inventory import five_teams
    return five_teams()["Takeout"]


def load_teams(finalists: str | None, names: str | None):
    from teamfinder.teams import TeamFile
    if finalists:
        teams = list(TeamFile.load(str(finalists)).teams)
    else:
        tf = TeamFile.load(str(ROOT / "my_teams.txt"))
        teams = [tf.get(n.strip()) for n in names.split(";") if n.strip()]
    tk = takeout()
    out = [tk] + [t for t in teams if t.key() != tk.key() and t.name != tk.name]
    for t in out:
        assert "|" not in t.name, t.name
    return out


def real_pool():
    if not REAL_POOL.exists():
        return []
    sys.path.insert(0, str(ROOT / "scripts"))
    from import_real_bss import load_real_bss
    return load_real_bss(include_filled=False)


def opponents():
    from fp_match import heldout
    return list(heldout()) + real_pool()


def is_real(name: str) -> bool:
    return name.startswith(("pkmn-", "rbss-"))


def seed_of(opp: str, k: int) -> int:
    return int(hashlib.sha256(f"recheck|{opp}|{k}".encode()).hexdigest()[:12], 16)


def blocks(opps):
    order = sorted(opps, key=lambda o: o.name)
    random.Random(20270101).shuffle(order)
    return [order[i:i + BLOCK] for i in range(0, len(order), BLOCK)]


def jobs_for(block, teams, games):
    ff, of = [], []
    for o in block:
        for k in range(1, games + 1):
            s = seed_of(o.name, k)
            for t in teams:
                ff.append((f"{t.name}|{o.name}|{k}|FF", t, o, s))
                of.append((f"{t.name}|{o.name}|{k}|OF", o, t, s))     # run_jobs: (job, fp_team, our_team, seed)
    return ff, of


# ---------------------------------------------------------------------------------------------------- manifest
def manifest(teams, opps, games):
    files = {p.name: hashlib.sha256(p.read_bytes()).hexdigest()[:16]
             for p in sorted(HERE.glob("*.py")) + [HERE / "engine_md_fixes.patch"] if p.exists()}
    venv = REPO / "vendor" / "fp" / os.environ["FP_VENV"]
    so = sorted(venv.glob("lib/python3*/site-packages/poke_engine/*.so"))
    head = subprocess.run(["git", "-C", str(REPO), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    h = lambda xs: hashlib.sha256("\n".join(xs).encode()).hexdigest()[:16]
    return {"git_head": head, "files": files, "protocol": hashlib.sha256(PROTOCOL.read_bytes()).hexdigest()[:16],
            "engine_so": hashlib.sha256(so[0].read_bytes()).hexdigest()[:16] if so else None,
            "venv": os.environ["FP_VENV"], "mega_merge": os.environ["FP_MEGA_MERGE"], "ms": MS, "games": games,
            "teams": [t.name for t in teams], "teams_hash": h([t.to_showdown() for t in teams]),
            "opponents": len(opps), "real": sum(is_real(o.name) for o in opps),
            "opponents_hash": h([o.name + "\n" + o.to_showdown() for o in opps])}


def check_freeze(d: Path, m: dict, quick: bool, force: bool):
    m = json.loads(json.dumps(m))
    mp = d / "manifest.json"
    if not quick and not force:
        dirty = subprocess.run(["git", "-C", str(REPO), "status", "--porcelain", "--", *FREEZE_PATHS],
                               capture_output=True, text=True).stdout.strip()
        if dirty:
            sys.exit(f"refusing to start: uncommitted changes in the frozen code:\n{dirty}")
    if mp.exists():
        old = json.loads(mp.read_text())
        diff = {k: (old.get(k), m.get(k)) for k in set(old) | set(m) if k != "git_head" and old.get(k) != m.get(k)}
        if diff and not force:
            sys.exit(f"refusing to resume: differs from {mp}:\n{json.dumps(diff, indent=1)}")
    else:
        mp.write_text(json.dumps(m, indent=1))


# -------------------------------------------------------------------------------------------------------- play
async def run_ff(jobs, out: Path):
    """Foul Play on both sides (team side = A, challenges and reseeds). jobs: (job, team, opp, seed)."""
    from fp_rescore import FPPair
    if not jobs:
        return
    slots = [FPPair(i, MS) for i in range(2)]
    for s in slots:
        await s.start()
    q = list(jobs); n = 0; t0 = time.perf_counter()

    async def worker(slot):
        nonlocal n
        while q:
            jid, team, opp, seed = q.pop(0)
            try:
                row, log = await slot.play(team, opp, seed)
            except Exception:                                           # noqa: BLE001
                row, log = {"outcome": "harness_error", "error": traceback.format_exc()[-800:]}, None
            row.update(job=jid, team=team.name, opp=opp.name, ms=MS, pilot="FF")
            with out.open("a") as fh:
                fh.write(json.dumps(row) + "\n")
            if log is not None:
                with gzip.open(str(out) + ".logs.gz", "at") as fh:
                    fh.write(json.dumps({"job": jid, "log": log}) + "\n")
            n += 1
            if n % 25 == 0 or n == len(jobs):
                el = time.perf_counter() - t0
                print(f"  FF {n}/{len(jobs)}  {el / 60:.1f} min  {3600 * n / el:.0f} games/h", flush=True)
    await asyncio.gather(*(worker(s) for s in slots))
    for s in slots:
        await s.stop()


def run(d: Path, teams, games: int, quick: int | None, force: bool):
    d.mkdir(parents=True, exist_ok=True)
    try:
        os.setpgrp()
    except OSError:
        pass
    (d / "driver.pid").write_text(str(os.getpgrp()))
    opps = opponents()
    check_freeze(d, manifest(teams, opps, games), bool(quick), force)
    from teamfinder import showdown
    from fp_match import run_jobs
    showdown.ensure_server()
    ff_out, of_out = d / "ff.jsonl", d / "of.jsonl"
    repair(ff_out); repair(of_out)
    log_event(d, event="start", quick=quick, pid=os.getpid(), teams=len(teams), opponents=len(opps), games=games)
    played = 0
    for bi, block in enumerate(blocks(opps)):
        ff, of = jobs_for(block, teams, games)
        done_ff = {r["job"] for r in read_rows(ff_out)}; done_of = {r["job"] for r in read_rows(of_out)}
        ff = [j for j in ff if j[0] not in done_ff]; of = [j for j in of if j[0] not in done_of]
        if quick is not None:
            left = max(0, quick - played)
            ff = ff[:left // 2 + left % 2]; of = of[:left // 2]
        if not ff and not of:
            continue
        t0 = time.time()
        print(f"=== block {bi} ({len(block)} opponents): {len(ff)} FF + {len(of)} OF games, start {datetime.now():%H:%M:%S}",
              flush=True)
        log_event(d, event="block_start", block=bi, ff=len(ff), of=len(of))
        asyncio.run(run_ff(ff, ff_out))
        if of:
            asyncio.run(run_jobs(of, MS, of_out, "r"))
        played += len(ff) + len(of)
        log_event(d, event="block_end", block=bi, ff=len(ff), of=len(of), seconds=round(time.time() - t0))
        if quick is not None and played >= quick:
            break
    log_event(d, event="end")
    print("done; next: fp_recheck.py report", flush=True)


def total(d: Path):
    m = json.loads((d / "manifest.json").read_text())
    return len(m["teams"]) * m["opponents"] * m["games"]


def status(d: Path):
    if not (d / "manifest.json").exists():
        sys.exit(f"no run in {d}")
    tot = total(d)
    nf, no = len(read_rows(d / "ff.jsonl")), len(read_rows(d / "of.jsonl"))
    rate = dict(RATE)
    ev = [e for e in read_rows(d / "events.jsonl") if e.get("event") == "block_end" and e.get("seconds", 0) > 120]
    if ev:   # measured: both kinds together
        g = sum(e["ff"] + e["of"] for e in ev); s = sum(e["seconds"] for e in ev)
        per = s / 3600 / max(1, g); left = (2 * tot - nf - no) * per
    else:
        left = (tot - nf) / rate["FF"] + (tot - no) / rate["OF"]
    print(f"FF {nf} / {tot}   OF {no} / {tot}   ~{left:.1f} h left")


# -------------------------------------------------------------------------------------------------------- plan
def plan_table(n_final: int, hours: float, m: int, m_real: int):
    per = 1 / RATE["FF"] + 1 / RATE["OF"]                 # hours per (team, opponent, game k): one FF + one OF
    from statistics import NormalDist
    z = lambda p: NormalDist().inv_cdf(p)
    lines = []
    for nf in range(1, n_final + 1):
        g = int(hours / (per * (nf + 1) * m))
        if g < 1:
            lines.append((nf, 0, None, None, None)); continue
        h = per * (nf + 1) * m * g
        se = math.sqrt((MATCHUP_VAR["all"] + GAME_VAR / g) / m)
        se_r = math.sqrt((MATCHUP_VAR["real"] + GAME_VAR / g) / m_real) if m_real else float("nan")
        zz = z(1 - 0.025 / nf) + z(0.8)
        lines.append((nf, g, h, zz * se, zz * se_r))
    return lines


def plan(n_final: int, hours: float, m: int | None):
    opps = opponents() if m is None else None
    m = m or len(opps); m_real = sum(is_real(o.name) for o in opps) if opps else 34
    print(f"{m} opponents ({m_real} real), {hours} h, rates FF {RATE['FF']}/h, OF {RATE['OF']}/h")
    print("| finalists (+Takeout) | games per pilot per opponent | hours | gap detectable, all opponents (80% power, corrected) | same, real only |")
    print("|---|---|---|---|---|")
    for nf, g, h, mde, mde_r in plan_table(n_final, hours, m, m_real):
        if not g:
            print(f"| {nf} | 0 | — | — | — |"); continue
        print(f"| {nf} | {g} | {h:.1f} | {mde:.1f} pts | {mde_r:.1f} pts |")


if __name__ == "__main__":
    a = sys.argv[1:]
    opt = lambda k, d=None: a[a.index(k) + 1] if k in a else d
    d = Path(opt("--dir")) if opt("--dir") else None
    quick = int(opt("--quick")) if opt("--quick") else None
    if d is None:
        d = DEFAULT_DIR.with_name("recheck_quick") if quick else DEFAULT_DIR
    cmd = a[0]
    if cmd == "plan":
        plan(int(opt("--finalists", 5)), float(opt("--hours", 8.5)), int(opt("--opps")) if opt("--opps") else None)
    elif cmd == "run":
        teams = load_teams(opt("--finalists"), opt("--names"))
        if len(teams) < 2:
            sys.exit("no finalists given")
        run(d, teams, int(opt("--games", DEFAULT_GAMES)), quick, "--force" in a)
    elif cmd == "stop":
        _stop(d)
    elif cmd == "status":
        status(d)
    elif cmd == "report":
        from fp_recheck_report import report
        report(d)
