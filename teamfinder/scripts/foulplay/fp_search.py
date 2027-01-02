"""Reg M-D singles search, then a two-stage Foul Play pre-screen, as one resumable command
(protocol benchmarks/preregistered/singles_md_fpsafe_protocol.md; results note, Follow-up 4).

  fp_search.py plan                       # settings and expected hours
  fp_search.py run    [--quick] [--force] # start; the same command resumes after a stop
  fp_search.py status [--quick]
  fp_search.py stop   [--quick]

Sequence (every game on the TRAINING pool; the held-out teams, the 34 real pkmn teams and the 133 real_bss teams are never
played or read):
  1. 4 islands one after another with the settings of the 2026-12-25 M-D search (configs/singles_md_noprior.toml, our
     bot's singles blend). Island 1 starts from Takeout plus one-step mutations of it; islands 2-4 have no usage prior.
     No Foul Play games during the search.
  2. Pre-screen stage 1: the top PRE_PER_ISLAND of each island by search score (Takeout itself excluded) plus Takeout play
     STAGE1_OPPS training opponents x PRE_GAMES games, our bot on our team and Foul Play (300 ms) on the opponent ("OF"),
     seeds shared by all teams.
  3. Stage 2: the best STAGE2_TOP by combined score (teamfinder.search.shrunk_score) plus Takeout play the training
     opponents not used in stage 1 (STAGE2_OPPS of them; None = all) x PRE_GAMES games.
  4. Final ranking of all candidates by the combined score with the Foul Play games each actually played; keep the best
     FINALISTS that share at most 3 species with each other, at most one of them a Takeout variant. Written to
     DIR/finalists.txt for fp_recheck.py. The orders by our bot's score, by the Foul Play score and by the combined score
     are saved in DIR/prescreen.json.
"""
from __future__ import annotations

import os, sys

os.environ.setdefault("FP_VENV", ".venv-md2")
os.environ.setdefault("FP_GAME_TIMEOUT", "900")
os.environ.setdefault("FP_MEGA_MERGE", "1")

import hashlib, json, math, subprocess, time                                   # noqa: E402
from datetime import datetime                                                   # noqa: E402
from pathlib import Path                                                        # noqa: E402

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
REPO = ROOT.parent
for p in (str(ROOT), str(ROOT / "scripts" / "experiments"), str(HERE)):
    if p not in sys.path:
        sys.path.insert(0, p)

from fp_overnight import read_rows, log_event, stop as _stop                   # noqa: E402

PROTOCOL = ROOT / "benchmarks" / "preregistered" / "singles_md_fpsafe_protocol.md"
CONFIG = ROOT / "configs" / "singles_md_noprior.toml"
FREEZE_PATHS = ["teamfinder/scripts/foulplay", "teamfinder/teamfinder", "teamfinder/configs/singles_md_noprior.toml",
                "teamfinder/benchmarks/preregistered/singles_md_fpsafe_protocol.md"]

REAL = dict(dir="data/runs/fpsearch", islands=4, generations=50, population=32, offspring=32, immigrants=8,
            opponents_per_round=32, games=1, eta=2, seed=100,
            pre_per_island=5, stage1_opps=64, stage2_top=8, stage2_opps=None, pre_games=2, finalists=3)
QUICK = dict(REAL, dir="data/runs/fpsearch_quick", islands=2, generations=3, population=6, offspring=6, immigrants=2,
             opponents_per_round=4, pre_per_island=3, stage1_opps=3, stage2_top=3, stage2_opps=3, pre_games=1)
TRAIN_SIZE = 300
SEC_PER_GEN = 75.0          # assumed seconds per 4,480-game generation until measured (status measures it)
OF_RATE = 1100              # games/h, Foul Play on the opponent (2027-01-01 check: ~1,050-1,100; overnight part c: 1,286)


def stage2_n(s):
    return TRAIN_SIZE - s["stage1_opps"] if s["stage2_opps"] is None else s["stage2_opps"]


def expected_hours(s: dict, sec_per_gen: float = SEC_PER_GEN) -> dict:
    gpg = _games_per_gen(s)
    search = s["islands"] * s["generations"] * sec_per_gen * gpg / 4480 / 3600
    g1 = (s["islands"] * s["pre_per_island"] + 1) * s["stage1_opps"] * s["pre_games"]
    g2 = (s["stage2_top"] + 1) * stage2_n(s) * s["pre_games"]
    return {"search": search, "stage1": g1 / OF_RATE, "stage2": g2 / OF_RATE, "total": search + (g1 + g2) / OF_RATE,
            "stage1_games": g1, "stage2_games": g2, "search_games": s["islands"] * s["generations"] * gpg}


def _games_per_gen(s):
    n, tot = s["population"] + s["offspring"] + s["immigrants"], 0
    while True:
        tot += n * s["opponents_per_round"] * s["games"]
        if n <= s["population"]:
            return tot
        n = max(s["population"], math.ceil(n / s["eta"]))


# ------------------------------------------------------------------------------------------------------ teams
def takeout_copies():
    """Takeout, plus any other Reg M-D copy with the same name but different sets in my_teams.txt."""
    from md_inventory import five_teams
    from teamfinder.teams import TeamFile
    tk = five_teams()["Takeout"]
    out = [tk]
    for t in TeamFile.load(str(ROOT / "my_teams.txt")).teams:
        if t.name == tk.name and t.key() != tk.key() and "bssregmd" in (t.format or ""):
            out.append(t)
    return out


def species(t) -> set:
    from teamfinder.dex import to_id
    return {to_id(s.species) for s in t.sets}


def is_variant(a, b) -> bool:
    return len(species(a) & species(b)) >= 4


# ------------------------------------------------------------------------------------------------------ search
def search_setup(s: dict, island: int):
    """(cfg, sc) exactly as `teamfinder search` builds them from the 2026-12-25 command line, with this study's changes."""
    from dataclasses import replace
    import teamfinder.cli as cli
    got = []
    orig = cli.cmd_search
    cli.cmd_search = lambda a: got.append(a) or 0
    try:
        cli.main(["search", "--config", str(CONFIG), "--opponent-pool", "md-usage", "--policy", "search-d1-allystay",
                  "--lab-bring-share", "0.5", "--lab-bring-beta", "0", "--workers", "2",
                  "--population", str(s["population"]), "--offspring", str(s["offspring"]),
                  "--immigrants", str(s["immigrants"]), "--opponents-per-round", str(s["opponents_per_round"]),
                  "--games", str(s["games"]), "--eta", str(s["eta"]), "--generations", str(s["generations"]),
                  "--final-top", str(s["pre_per_island"]), "--heldout-games", "0", "--seed", str(s["seed"]),
                  "--baselines", "--ablate", "0", "--exploit-check", "0", "--robust-opponents", "0", "--log-games", "0"])
    finally:
        cli.cmd_search = orig
    a = got[0]
    cfg, sc = cli._run_config(a), cli._search_config(a)
    sc = replace(sc, seed=sc.seed + island, seed_mutants=(island == 1))
    return cfg, sc


def rec_row(name, r):
    return {"name": name, "team": r.team.to_showdown(), "wins": r.wins, "games": r.games, "origin": r.origin,
            "search_score": (r.wins + 1) / (r.games + 2)}


def run_island(s: dict, island: int, d: Path):
    from teamfinder.search import run_search
    idir = d / f"island{island}"
    top_file = idir / "top.json"
    if top_file.exists():
        print(f"island {island}: done, skipping", flush=True)
        return
    cfg, sc = search_setup(s, island)
    tks = takeout_copies()
    tk_keys = {t.key() for t in tks}
    seeds = tks if island == 1 else []
    print(f"=== island {island} of {s['islands']}: seed {sc.seed}, "
          f"{'Takeout + one-step mutations' if seeds else 'random start, no usage prior'}, {sc.generations} generations, "
          f"start {datetime.now():%H:%M:%S}", flush=True)
    log_event(d, event="island_start", island=island)
    idir.mkdir(parents=True, exist_ok=True)
    logf = open(d / f"island{island}.log", "a")

    def log(msg):
        print(msg, flush=True)
        logf.write(msg + "\n"); logf.flush()

    def gen_event(gen, population, records, log):        # progress for `status`; no Foul Play games in the search
        log_event(d, event="gen", island=island, gen=gen)
    res = run_search(cfg, sc, seeds=seeds, log=log, run_dir=idir, after_generation=gen_event)
    min_games = s["opponents_per_round"] * s["games"] * 2
    ranked = sorted((r for r in res.records.values() if r.games >= min_games and r.team.key() not in tk_keys),
                    key=lambda r: -r.score)
    out = {"top": [rec_row(f"I{island} {r.team.name}", r) for r in ranked[:s["pre_per_island"]]],
           "takeout": [rec_row("Takeout", res.records[k]) for k in tk_keys if k in res.records]}
    top_file.write_text(json.dumps(out, indent=1))
    log_event(d, event="island_end", island=island, search_games=res.search_games, seconds=round(res.seconds))
    log(f"island {island} done: {res.search_games:,} games, {res.seconds / 3600:.2f} h")
    logf.close()


# ------------------------------------------------------------------------------------------------------ pre-screen
def _gap(team_by_opp, base_by_opp, tq):
    """Paired difference vs Takeout over the opponents both played: mean and 95% t interval (share units)."""
    diffs = [team_by_opp[o][0] / team_by_opp[o][1] - base_by_opp[o][0] / base_by_opp[o][1]
             for o in team_by_opp if o in base_by_opp and team_by_opp[o][1] and base_by_opp[o][1]]
    if len(diffs) < 2:
        return None
    mu = sum(diffs) / len(diffs)
    se = math.sqrt(sum((x - mu) ** 2 for x in diffs) / (len(diffs) - 1) / len(diffs))
    q = tq(0.975, len(diffs) - 1)
    return [mu, mu - q * se, mu + q * se, len(diffs)]


def _merge(a, b):
    out = {k: list(v) for k, v in a.items()}
    for k, (w, g) in b.items():
        x = out.setdefault(k, [0.0, 0])
        x[0] += w; x[1] += g
    return out


def prescreen(s: dict, d: Path):
    from fp_safeguard import PRESCREEN_SEED, of_scores, offset_of
    from fp_overnight_report import t_quantile
    from teamfinder import mdusage
    from teamfinder.evaluate import team_hash
    from teamfinder.search import shrunk_score
    from teamfinder.teams import Team, format_team_file, parse_team
    import random
    tk_team = takeout_copies()[0]
    cands, tk = [], None
    for i in range(1, s["islands"] + 1):
        top = json.loads((d / f"island{i}" / "top.json").read_text())
        for e in top["top"]:
            t = parse_team(e["team"], name=e["name"].replace("|", "/"), format="gen9championsbssregmd", scale="sp")
            cands.append(dict(e, team=t, island=i))
        for e in top["takeout"]:
            if e["team"] == tk_team.to_showdown() or tk is None:
                tk = dict(e, team=tk_team, island=i)
    if tk is None:      # Takeout not in any island (cannot happen with island 1 seeded from it): no search score
        tk = {"name": "Takeout", "team": tk_team, "wins": 0.0, "games": 0, "search_score": None, "island": None}
    tk["name"] = "Takeout"
    pool = mdusage.load_pool("train")
    assert len(pool) == TRAIN_SIZE and all(o.name.startswith("md-train-") for o in pool)
    s1 = random.Random(PRESCREEN_SEED).sample(pool, s["stage1_opps"])
    s1_names = {o.name for o in s1}
    rest = sorted((o for o in pool if o.name not in s1_names), key=lambda o: o.name)
    s2 = rest if s["stage2_opps"] is None else random.Random(PRESCREEN_SEED + 1).sample(rest, s["stage2_opps"])
    rows = d / "prescreen.jsonl"

    def fold(entries, res, key):
        for c in entries:
            e = res[team_hash(c["team"])]
            c[key] = {"wins": e["wins"], "games": e["games"], "failed": e["failed"], "by_opp": e["by_opp"]}

    def score_all(entries):
        """Combined score with each entry's Foul Play games (stage 1, plus stage 2 if it played it); offset over the
        candidates (Takeout excluded, it is the reference)."""
        for c in entries:
            st = [c[k] for k in ("s1", "s2") if k in c]
            c["fp_wins"], c["fp_games"] = sum(x["wins"] for x in st), sum(x["games"] for x in st)
            c["fp_failed"] = sum(x["failed"] for x in st)
            c["by_opp_all"] = _merge(c["s1"]["by_opp"], c["s2"]["by_opp"]) if "s2" in c else c["s1"]["by_opp"]
        off = offset_of([(c["wins"], c["games"], c["fp_wins"], c["fp_games"]) for c in entries if c is not tk])
        for c in entries:
            c["combined"] = shrunk_score(c["wins"], c["games"], c["fp_wins"], c["fp_games"], off) if c["games"] else None
            c["w"] = 0.05 ** 2 / (0.05 ** 2 + 0.25 / max(1, c["fp_games"]) + 0.25 / (c["games"] + 2))
        return off

    # stage 1
    print(f"=== pre-screen stage 1: {len(cands)} candidates + Takeout x {len(s1)} training opponents x {s['pre_games']} "
          f"games, start {datetime.now():%H:%M:%S}", flush=True)
    log_event(d, event="stage1_start", candidates=len(cands))
    res1 = of_scores([c["team"] for c in cands] + [tk["team"]], s1, s["pre_games"], rows, tag="p", label="pre1",
                     salt="pre1|")
    fold(cands + [tk], res1, "s1")
    off1 = score_all(cands + [tk])
    best = sorted(cands, key=lambda c: -c["combined"])[:s["stage2_top"]]
    stage1_order = [c["name"] for c in sorted(cands, key=lambda c: -c["combined"])]
    log_event(d, event="stage1_end", offset=round(off1, 4), stage2=[c["name"] for c in best])
    # stage 2
    print(f"=== pre-screen stage 2: best {len(best)} + Takeout x {len(s2)} other training opponents x {s['pre_games']} "
          f"games, start {datetime.now():%H:%M:%S}", flush=True)
    log_event(d, event="stage2_start")
    res2 = of_scores([c["team"] for c in best] + [tk["team"]], s2, s["pre_games"], rows, tag="q", label="pre2",
                     salt="pre2|")
    fold(best + [tk], res2, "s2")
    off = score_all(cands + [tk])
    # finalists
    cands.sort(key=lambda c: -c["combined"])
    chosen, why = [], {}
    for c in cands:
        if len(chosen) >= s["finalists"]:
            break
        if any(is_variant(c["team"], x["team"]) for x in chosen):
            why[c["name"]] = "shares >= 4 species with a higher finalist"; continue
        if is_variant(c["team"], tk_team) and any(is_variant(x["team"], tk_team) for x in chosen):
            why[c["name"]] = "second Takeout variant"; continue
        chosen.append(c)
    fin = [Team(c["team"].sets, name=f"FP-safe Top {k + 1} ({c['name']})", format="gen9championsbssregmd",
                folder="Search FP-safe Singles") for k, c in enumerate(chosen)]
    # report
    for c in cands + [tk]:
        c["gap_s1"] = _gap(c["s1"]["by_opp"], tk["s1"]["by_opp"], t_quantile) if c is not tk else None
        c["gap_s2"] = _gap(c["s2"]["by_opp"], tk["s2"]["by_opp"], t_quantile) if "s2" in c and c is not tk else None
        c["gap_all"] = _gap(c["by_opp_all"], tk["by_opp_all"], t_quantile) if c is not tk else None
    allc = cands + [tk]
    orders = {"our_bot": [c["name"] for c in sorted((c for c in allc if c["games"]), key=lambda c: -c["search_score"])],
              "foul_play": [c["name"] for c in sorted(allc, key=lambda c: -c["fp_wins"] / max(1, c["fp_games"]))],
              "combined": [c["name"] for c in sorted((c for c in allc if c["combined"] is not None), key=lambda c: -c["combined"])]}
    pct = lambda x: f"{100 * x:.1f}"
    gap = lambda g: f"{100 * g[0]:+.1f} [{100 * g[1]:+.1f}, {100 * g[2]:+.1f}]" if g else "—"
    lines = [f"# Pre-screen (our bot on the team, Foul Play on the opponent, training opponents only)", "",
             f"Stage 1: {len(cands)} candidates + Takeout x {len(s1)} opponents x {s['pre_games']} games. Stage 2: best "
             f"{len(best)} + Takeout x {len(s2)} other opponents x {s['pre_games']} games.",
             f"Offset (mean search - Foul Play score over the candidates): stage 1 {pct(off1)}, final {pct(off)} points.", "",
             "| rank | team | island | our bot (search games) | Foul Play, all games (n) | weight w | combined | "
             "gap vs Takeout, stage 1 | stage 2 | all its opponents | Takeout variant | kept |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for k, c in enumerate(sorted(allc, key=lambda c: -(c["combined"] if c["combined"] is not None else -1))):
        kept = ("reference" if c is tk else f"**finalist {chosen.index(c) + 1}**" if c in chosen else why.get(c["name"], ""))
        lines.append(f"| {k + 1} | {c['name']} | {c['island']} | "
                     f"{pct(c['search_score']) if c['games'] else '—'} ({c['games']}) | "
                     f"{pct(c['fp_wins'] / max(1, c['fp_games']))} ({c['fp_games']}) | {c['w']:.2f} | "
                     f"{pct(c['combined']) if c['combined'] is not None else '—'} | {gap(c['gap_s1'])} | {gap(c['gap_s2'])} | "
                     f"{gap(c['gap_all'])} | {'yes' if c is not tk and is_variant(c['team'], tk_team) else ''} | {kept} |")
    failed = sum(c["fp_failed"] for c in allc)
    played = sum(c["fp_games"] for c in allc)
    lines += ["", f"Foul Play games: {played} valid, {failed} failed ({100 * failed / max(1, played + failed):.2f}%).", "",
              "Orders saved for the re-check (prescreen.json): " + "; ".join(f"{k}: {', '.join(v[:6])}..." for k, v in orders.items()),
              "", f"Finalists ({len(fin)}) written to `{d / 'finalists.txt'}`."]
    if len(fin) < s["finalists"]:
        lines.append(f"Only {len(fin)} meaningfully different finalists were available.")
    (d / "prescreen.md").write_text("\n".join(lines) + "\n")
    (d / "prescreen.json").write_text(json.dumps({
        "offset_stage1": off1, "offset": off, "stage1_order": stage1_order, "stage2": [c["name"] for c in best],
        "orders": orders, "finalists": [f.name for f in fin],
        "teams": [{k: v for k, v in c.items() if k not in ("team", "s1", "s2", "by_opp_all")}
                  | {"s1": {k: v for k, v in c["s1"].items() if k != "by_opp"},
                     "s2": {k: v for k, v in c["s2"].items() if k != "by_opp"} if "s2" in c else None,
                     "variant": c is not tk and is_variant(c["team"], tk_team)} for c in allc]},
        indent=1, default=str))
    (d / "finalists.txt").write_text(format_team_file(fin), encoding="utf-8")       # last: marks the pre-screen done
    log_event(d, event="prescreen_end", finalists=[f.name for f in fin])
    print("\n".join(lines), flush=True)


# ------------------------------------------------------------------------------------------------------ manifest
def manifest(s: dict):
    files = {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()[:16]
             for p in sorted(list(HERE.glob("*.py")) + list((ROOT / "teamfinder").rglob("*.py")))}
    venv = REPO / "vendor" / "fp" / os.environ["FP_VENV"]
    so = sorted(venv.glob("lib/python3*/site-packages/poke_engine/*.so"))
    return {"settings": s, "files": files, "config": hashlib.sha256(CONFIG.read_bytes()).hexdigest()[:16],
            "protocol": hashlib.sha256(PROTOCOL.read_bytes()).hexdigest()[:16] if PROTOCOL.exists() else None,
            "engine_so": hashlib.sha256(so[0].read_bytes()).hexdigest()[:16] if so else None,
            "venv": os.environ["FP_VENV"], "mega_merge": os.environ["FP_MEGA_MERGE"],
            "takeout": hashlib.sha256("".join(t.to_showdown() for t in takeout_copies()).encode()).hexdigest()[:16]}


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
        diff = {k: (old.get(k), m.get(k)) for k in set(old) | set(m) if old.get(k) != m.get(k)}
        if diff and not force:
            sys.exit(f"refusing to resume: differs from {mp}:\n{json.dumps(diff, indent=1)[:3000]}")
    else:
        mp.write_text(json.dumps(m, indent=1))


# ------------------------------------------------------------------------------------------------------ commands
def run(s: dict, d: Path, quick: bool, force: bool):
    d.mkdir(parents=True, exist_ok=True)
    try:
        os.setpgrp()
    except OSError:
        pass
    (d / "driver.pid").write_text(str(os.getpgrp()))
    check_freeze(d, manifest(s), quick, force)
    from teamfinder import showdown
    showdown.ensure_server()
    log_event(d, event="start", pid=os.getpid())
    for i in range(1, s["islands"] + 1):
        run_island(s, i, d)
    if not (d / "finalists.txt").exists():
        prescreen(s, d)
    log_event(d, event="end")
    print(f"done; finalists in {d / 'finalists.txt'}", flush=True)


def status(s: dict, d: Path):
    import datetime as _dt
    if not (d / "manifest.json").exists():
        sys.exit(f"no run in {d}")
    ev = read_rows(d / "events.jsonl")
    gens = {}
    for e in ev:
        if e.get("event") == "gen":
            gens[e["island"]] = max(gens.get(e["island"], 0), e["gen"])
    done_islands = [i for i in range(1, s["islands"] + 1) if (d / f"island{i}" / "top.json").exists()]
    ts = [(e["island"], e["gen"], _dt.datetime.fromisoformat(e["t"])) for e in ev if e.get("event") == "gen"]
    gaps = [(b[2] - a[2]).total_seconds() for a, b in zip(ts, ts[1:]) if a[0] == b[0] and b[1] == a[1] + 1]
    measured = len(gaps) >= 3
    spg = sorted(gaps)[len(gaps) // 2] * 4480 / _games_per_gen(s) if measured else SEC_PER_GEN
    tot_gens = s["islands"] * s["generations"]
    per_island = {i: s["generations"] if i in done_islands else gens.get(i, 0) for i in range(1, s["islands"] + 1)}
    done_gens = sum(per_island.values())
    e = expected_hours(s, spg)
    rows = read_rows(d / "prescreen.jsonl") if (d / "prescreen.jsonl").exists() else []
    n1 = sum(1 for r in rows if r.get("job", "").startswith("pre1|"))
    n2 = sum(1 for r in rows if r.get("job", "").startswith("pre2|"))
    left = (e["search"] * (1 - done_gens / tot_gens) + max(0, e["stage1_games"] - n1) / OF_RATE
            + max(0, e["stage2_games"] - n2) / OF_RATE)
    fin = (d / "finalists.txt").exists()
    print(f"search: generations {done_gens}/{tot_gens} ({', '.join(f'I{i} {g}' for i, g in per_island.items())}); "
          f"pre-screen stage 1 {n1}/{e['stage1_games']}, stage 2 {n2}/{e['stage2_games']} games; "
          f"finalists {'written' if fin else 'not yet'}")
    print(f"speed {spg:.0f} s per 4,480-game generation ({'measured' if measured else 'assumed'}), "
          f"Foul Play {OF_RATE} games/h; ~{0 if fin else left:.1f} h left")
    alive = False
    if (d / "driver.pid").exists():
        try:
            os.killpg(int((d / "driver.pid").read_text()), 0); alive = True
        except (ProcessLookupError, ValueError, PermissionError):
            pass
    print("running" if alive else "not running")


def plan(s: dict, sec_per_gen: float = SEC_PER_GEN):
    e = expected_hours(s, sec_per_gen)
    print(json.dumps(s, indent=1))
    print(f"search {e['search_games']:,} games ~{e['search']:.1f} h (at {sec_per_gen:.0f} s per 4,480-game generation); "
          f"stage 1 {e['stage1_games']:,} games ~{e['stage1']:.1f} h; stage 2 {e['stage2_games']:,} games "
          f"~{e['stage2']:.1f} h; total ~{e['total']:.1f} h")


if __name__ == "__main__":
    a = sys.argv[1:]
    quick = "--quick" in a
    s = QUICK if quick else REAL
    d = ROOT / s["dir"]
    cmd = a[0] if a else "plan"
    if cmd == "plan":
        plan(s, float(a[a.index("--sec-per-gen") + 1]) if "--sec-per-gen" in a else SEC_PER_GEN)
    elif cmd == "run":
        run(s, d, quick, "--force" in a)
    elif cmd == "stop":
        _stop(d)
    elif cmd == "status":
        status(s, d)
    else:
        sys.exit(__doc__)
