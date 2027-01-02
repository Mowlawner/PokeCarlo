"""Foul Play safeguard for singles searches: score teams with Foul Play piloting TRAINING opponents (results note,
Follow-ups 3-4). Used by the pre-screen in fp_search.py (protocol benchmarks/preregistered/singles_md_fpsafe_protocol.md).

  fp_safeguard.py check [--opps 64] [--games 2] [--dir DIR]     # part 3: does the new score order the 4 re-checked
                                                                  # teams more like the re-check than our bot's score?

Pieces for the search driver:
  - of_scores(): our bot (search-d1-allystay, own bring) on our team vs Foul Play (300 ms, .venv-md2, fixes 6-7) on a
    TRAINING-pool opponent ("OF" in the re-check). Game k against opponent O uses seed sha256("fpsafe|O|k") for every
    team, so teams are compared on the same opponents and seeds. Rows go to a jsonl and resume by job id.
  - combined(): how the Foul Play score enters the search score (shrinkage, see the docstring).
Held-out teams (the 184 held-out opponents and the 133 real_bss teams) are never read here: opponents come from
mdusage.load_pool("train") only.
"""
from __future__ import annotations

import os, sys

os.environ.setdefault("FP_VENV", ".venv-md2")
os.environ.setdefault("FP_GAME_TIMEOUT", "900")
os.environ.setdefault("FP_MEGA_MERGE", "1")

import argparse, asyncio, hashlib, json, math, random                           # noqa: E402
from pathlib import Path                                                        # noqa: E402

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for p in (str(ROOT), str(ROOT / "scripts" / "experiments"), str(HERE)):
    if p not in sys.path:
        sys.path.insert(0, p)

MS = 300
OF_RATE = 1100              # games/h, our bot on the team vs Foul Play (2027-01-01 check ~1,100; overnight part c 1,286)
SD_B = 0.05                 # prior sd of a team's tuning to our bot, share units (5 points); see combined()
PRESCREEN_SEED = 20270102   # training-opponent sample for the final pre-screen
CHECK_SEED = 20270103       # training-opponent sample for the part-3 check (different from the pre-screen's)


# ------------------------------------------------------------------------------------------------- the score
def combined(wins: float, games: int, fp_wins: float, fp_games: int, offset: float, penalty: float = 0.0) -> float:
    """Search score with the Foul Play games folded in (share units).

    s_o = our bot's search score (Beta(1,1) posterior mean, as before), s_f = the team's win share with Foul Play on the
    opponent. Against Foul Play every team scores lower, by `offset` on average (the mean of s_o - s_f over the checked
    teams of the island, weighted by Foul Play games). What is left, b = s_o - s_f - offset, estimates how much more this
    team is tuned to our bot than the average checked team. It is noisy (Foul Play games are few), so it is shrunk toward
    0 with the usual normal-normal weight
        w = SD_B^2 / (SD_B^2 + 0.25/fp_games + 0.25/(games + 2))
    and the score is s_o - w * b  (= (1 - w) s_o + w (s_f + offset)). With 32 Foul Play games w = 0.24, with 128
    w = 0.55, with 256 w = 0.71; a team without Foul Play games keeps its search score (it is assumed average).
    SD_B = 5 points: the OO - main spread of the five re-scored teams is about 4 points sd before removing noise
    (overnight b/c); a search population is more mixed, so 5 is on the generous side.
    """
    from teamfinder.search import shrunk_score
    return shrunk_score(wins, games, fp_wins, fp_games, offset, SD_B) - penalty


def offset_of(items) -> float:
    """items: (wins, games, fp_wins, fp_games). Mean of s_o - s_f, weighted by Foul Play games."""
    num = den = 0.0
    for wins, games, fw, fg in items:
        if fg:
            num += fg * ((wins + 1) / (games + 2) - fw / fg)
            den += fg
    return num / den if den else 0.0


# ------------------------------------------------------------------------------------------------- games
def training_opponents(n: int, seed: int):
    from teamfinder import mdusage
    pool = mdusage.load_pool("train")
    return random.Random(seed).sample(pool, n)


def seed_of(opp_name: str, k: int, salt: str = "") -> int:
    return int(hashlib.sha256(f"fpsafe|{salt}{opp_name}|{k}".encode()).hexdigest()[:12], 16)


def of_scores(teams, opponents, games: int, out: Path, tag: str = "s", label: str = "", salt: str = "") -> dict:
    """Every team vs every opponent, `games` OF games each (resumable by job id). Returns
    {team_hash: {"wins", "games", "failed", "by_opp": {opp: [wins, games]}}} over the rows for these jobs."""
    from teamfinder.evaluate import team_hash
    from fp_match import run_jobs
    from fp_overnight import read_rows, repair
    out.parent.mkdir(parents=True, exist_ok=True)
    repair(out)
    jobs = []
    for t in teams:
        th = team_hash(t)
        for o in opponents:
            for k in range(games):
                jobs.append((f"{label}|{th}|{o.name}|{k}", o, t, seed_of(o.name, k, salt)))
    if jobs:
        asyncio.run(run_jobs(jobs, MS, out, tag))
    want = {j[0] for j in jobs}
    res = {team_hash(t): {"wins": 0.0, "games": 0, "failed": 0, "by_opp": {}} for t in teams}
    for r in read_rows(out):
        if r.get("job") not in want:
            continue
        _, th, opp, _ = r["job"].split("|")
        e = res[th]
        if r.get("outcome") not in ("our_win", "fp_win", "tie"):
            e["failed"] += 1
            continue
        w = 1.0 if r["outcome"] == "our_win" else 0.5 if r["outcome"] == "tie" else 0.0
        e["wins"] += w
        e["games"] += 1
        bo = e["by_opp"].setdefault(opp, [0.0, 0])
        bo[0] += w
        bo[1] += 1
    return res


def oo_scores(teams, opponents, games: int, workers: int = 2) -> dict:
    """Our bot on both sides, the search's pilots (ours: search-d1-allystay+lab50b0, opponent: search-d1-allystay)."""
    from teamfinder.battlepool import Job, ProcessBattlePool
    from teamfinder.evaluate import team_hash
    from teamfinder.formats import get_format
    spec = get_format("singles-md")
    res = {team_hash(t): {"wins": 0.0, "games": 0, "by_opp": {}} for t in teams}
    jobs = [Job(t, o, games, (team_hash(t), o.name)) for t in teams for o in opponents]
    with ProcessBattlePool(spec, workers=workers, pairs=6, policy="search-d1-allystay+lab50b0",
                           opponent_policy="search-d1-allystay", seed=0) as bp:
        for r in bp.run(jobs):
            th, on = r.tag
            w = r.wins + 0.5 * r.ties
            res[th]["wins"] += w
            res[th]["games"] += r.games
            res[th]["by_opp"][on] = [w, r.games]
    return res


# ------------------------------------------------------------------------------------------------- part 3
RECHECK_MAIN = {"Takeout": 0.0, "I1T2": -4.0, "I2T1": -7.5, "The Last in Line": -18.1}   # re-check gap vs Takeout, all opps


def kendall(a: list, b: list) -> float:
    n = len(a); s = 0
    for i in range(n):
        for j in range(i + 1, n):
            s += (1 if (a[i] - a[j]) * (b[i] - b[j]) > 0 else -1 if (a[i] - a[j]) * (b[i] - b[j]) < 0 else 0)
    return s / (n * (n - 1) / 2)


def cmd_check(n_opps: int, games: int, d: Path):
    from md_inventory import five_teams
    from teamfinder import showdown
    from teamfinder.evaluate import team_hash
    showdown.ensure_server()
    five = five_teams()
    names = ["Takeout", "I1T2", "I2T1", "The Last in Line"]
    teams = [five[n] for n in names]
    opps = training_opponents(n_opps, CHECK_SEED)
    d.mkdir(parents=True, exist_ok=True)
    oo_file = d / "oo.json"
    if oo_file.exists():
        oo = json.loads(oo_file.read_text())
    else:
        from teamfinder import mdusage
        oo = oo_scores(teams, mdusage.load_pool("train"), 4)        # all 300 training teams x 4 games (~1 min)
        oo_file.write_text(json.dumps(oo))
    of = of_scores(teams, opps, games, d / "of.jsonl", tag="c", label="check")
    rows, items = [], []
    for n, t in zip(names, teams):
        h = team_hash(t)
        o, f = oo[h], of[h]
        items.append((o["wins"], o["games"], f["wins"], f["games"]))
        rows.append((n, o, f))
    m = offset_of(items)
    tk = {}
    for (n, o, f), it in zip(rows, items):
        so = (o["wins"] + 1) / (o["games"] + 2)
        sf = f["wins"] / max(1, f["games"])
        tk[n] = {"oo": 100 * so, "of": 100 * sf, "combined": 100 * combined(*it, m), "of_games": f["games"],
                 "oo_games": o["games"], "failed": f["failed"]}
    # paired OF difference vs Takeout over the check opponents (95% t), for the table
    base = of[team_hash(teams[0])]["by_opp"]
    for n, t in zip(names, teams):
        bo = of[team_hash(t)]["by_opp"]
        diffs = [100 * (bo[k][0] / bo[k][1] - base[k][0] / base[k][1]) for k in bo if k in base and bo[k][1] and base[k][1]]
        if len(diffs) > 2 and n != "Takeout":
            mu = sum(diffs) / len(diffs); sd = math.sqrt(sum((x - mu) ** 2 for x in diffs) / (len(diffs) - 1))
            tk[n]["of_gap_ci"] = [round(mu - 1.97 * sd / math.sqrt(len(diffs)), 1), round(mu + 1.97 * sd / math.sqrt(len(diffs)), 1)]
    out = {"offset": m, "teams": tk, "opponents": n_opps, "games": games}
    lines = [f"# Part 3 check: {n_opps} training opponents x {games} OF games per team; our bot's score on all 300 training "
             f"opponents x 4 games", "",
             "| team | re-check main gap | our bot's score (gap) | Foul Play score (gap) [95%] | combined (gap) | OF games |",
             "|---|---|---|---|---|---|"]
    for n in names:
        e = tk[n]
        g = lambda key: e[key] - tk["Takeout"][key]
        ci = e.get("of_gap_ci")
        lines.append(f"| {n} | {RECHECK_MAIN[n]:+.1f} | {e['oo']:.1f} ({g('oo'):+.1f}) | {e['of']:.1f} ({g('of'):+.1f})"
                     f"{f' [{ci[0]:+.1f}, {ci[1]:+.1f}]' if ci else ''} | {e['combined']:.1f} ({g('combined'):+.1f}) | "
                     f"{e['of_games']} ({e['failed']} failed) |")
    ref = [RECHECK_MAIN[n] for n in names]
    for key in ("oo", "of", "combined"):
        gaps = [tk[n][key] - tk["Takeout"][key] for n in names]
        err = math.sqrt(sum((a - b) ** 2 for a, b in zip(gaps, ref)) / 3)
        out[f"tau_{key}"] = kendall(gaps, ref)
        out[f"rmse_{key}"] = err
        lines.append(f"\n- {key}: Kendall tau with the re-check order {kendall(gaps, ref):+.2f}; RMS error of the gaps vs "
                     f"Takeout {err:.1f} points")
    lines.append(f"- offset (mean our-bot minus Foul Play score): {100 * m:.1f} points")
    (d / "check.json").write_text(json.dumps(out, indent=2))
    (d / "check.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("--opps", type=int, default=64)
    c.add_argument("--games", type=int, default=2)
    c.add_argument("--dir", type=Path, default=ROOT / "data" / "runs" / "fpsafe_check")
    a = ap.parse_args()
    if a.cmd == "check":
        cmd_check(a.opps, a.games, a.dir)


if __name__ == "__main__":
    main()
