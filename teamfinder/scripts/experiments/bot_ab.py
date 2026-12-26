"""New bot vs current bot, same teams and seeds on both sides (2026-12-26 bot fixes, protocol
benchmarks/preregistered/singles_bot_fixes_protocol.md).

Pairs (X, Y) of distinct teams are drawn from the 300-team training pool (benchmarks/singles_md_usage.json). Each pair
is played twice with the same battle and policy seeds (CRN): once NEW pilots X and OLD pilots Y, once OLD pilots X and
NEW pilots Y. X is player A in both runs, so the seeds are identical. Per pair the NEW bot's score is
(X won in run 1) + (Y won in run 2), out of 2; the estimate is the mean over pairs of score/2 - 0.5 (in points: the
new bot's win rate minus 50%) with a t CI over pairs.

  bot_ab.py run NAME NEW OLD PAIRS [SEED] [--doubles]   # resumable: finished chunks are kept in data/runs/bot_ab/NAME.json
  bot_ab.py report NAME [--subset kanga]

--doubles (2026-12-26 doubles calc check, benchmarks/preregistered/doubles_calc_check_protocol.md): Reg M-D doubles
(doubles-md) with a 300-team doubles training pool drawn from the usage prior, OpponentPool.sample(seed 20261226), the
same generator as the doubles search's training stream (never the held-out seed 9001). Saved to
data/runs/bot_ab/doubles_train_pool.json on first use so every run reads the same teams.

--beatup (2026-12-26 defaults audit, benchmarks/preregistered/defaults_audit_protocol.md): doubles, X = every team with
Beat Up plus a Justified partner (my_teams.txt and the pkmn M-C pool, played under M-D rules), Y = the doubles training
pool. All X x Y pairs (PAIRS is ignored), GAMES games per pair (different seeds per game index).

Workers 2, nice 19 (run the script under nice). Policies: battle.make_policy names, e.g.
  fix 1: NEW = search-d1-allystay, OLD = search-d1-allystay~oldcalc
"""
from __future__ import annotations

import json, math, random, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from teamfinder import mdusage, showdown                              # noqa: E402
from teamfinder.battlepool import Job, ProcessBattlePool              # noqa: E402
from teamfinder.dex import to_id                                      # noqa: E402
from teamfinder.formats import get_format                             # noqa: E402

DIR = Path("data/runs/bot_ab")
CHUNK = 1000             # pairs per saved chunk
CRN = 20261226


def pairs_for(n: int, seed: int) -> list[tuple[int, int]]:
    rng = random.Random(seed)
    out, seen = [], set()
    while len(out) < n:
        x, y = rng.sample(range(300), 2)
        if (x, y) not in seen:
            seen.add((x, y)); out.append((x, y))
    return out


DOUBLES_POOL = DIR / "doubles_train_pool.json"
DOUBLES_POOL_SEED = 20261226


def doubles_pool() -> list:
    """300 legal Reg M-D doubles teams from the usage prior (the doubles search's training-stream generator)."""
    from teamfinder.teams import parse_team
    spec = get_format("doubles-md")
    if not DOUBLES_POOL.exists():
        from teamfinder import battle
        from teamfinder.evaluate import OpponentPool
        ctx = battle.policy_context(spec)
        pool = OpponentPool.sample(ctx, 300, seed=DOUBLES_POOL_SEED, format_id=spec.sim_format)
        DIR.mkdir(parents=True, exist_ok=True)
        DOUBLES_POOL.write_text(json.dumps([{"name": t.name, "team": t.to_showdown()} for t in pool.teams]))
    return [parse_team(e["team"], name=e["name"], format=spec.sim_format, scale="sp")
            for e in json.loads(DOUBLES_POOL.read_text())]


def load_teams(doubles: bool) -> list:
    return doubles_pool() if doubles else mdusage.load_pool("train")


def has_beatup_combo(t) -> bool:
    bu = [s for s in t.sets if "beatup" in {to_id(m) for m in s.moves}]
    ju = [s for s in t.sets if to_id(s.ability or "") == "justified"]
    return any(j is not b for j in ju for b in bu)


def beatup_teams() -> list:
    """Every team with Beat Up and a Justified partner: my_teams.txt plus the pkmn M-C pool, as M-D teams."""
    from dataclasses import replace
    from teamfinder import pkmnteams
    from teamfinder.teams import TeamFile
    spec = get_format("doubles-md")
    out = [t for t in TeamFile.load("my_teams.txt").teams if has_beatup_combo(t)]
    out += [t for _, _, t in pkmnteams.held_out("doubles-mc") if has_beatup_combo(t)]
    return [replace(t, format=spec.sim_format) for t in out]


def teams_for(state: dict) -> list:
    if state.get("mode") == "beatup":
        return beatup_teams() + doubles_pool()
    return load_teams(state.get("doubles", False))


def beatup_pairs(n_x: int, n_y: int) -> list[tuple[int, int]]:
    return [(x, n_x + y) for x in range(n_x) for y in range(n_y)]


def run(name: str, new: str, old: str, n_pairs: int, seed: int = 0, doubles: bool = False, mode: str = "",
        games: int = 1):
    showdown.ensure_server(); DIR.mkdir(parents=True, exist_ok=True)
    out = DIR / f"{name}.json"
    doubles = doubles or mode == "beatup"
    state = json.loads(out.read_text()) if out.exists() else {"new": new, "old": old, "pairs": n_pairs, "seed": seed,
                                                                "doubles": doubles, "mode": mode, "games": games,
                                                                "results": {}}
    assert (state["new"], state["old"], state["pairs"], state["seed"], state.get("doubles", False),
            state.get("mode", ""), state.get("games", 1)) == (new, old, n_pairs, seed, doubles, mode, games), \
        "different run in this file"
    teams = teams_for(state)
    if mode == "beatup":
        n_x = len(beatup_teams())
        pairs = beatup_pairs(n_x, len(teams) - n_x)
        n_pairs = len(pairs)
        print(f"{name}: {n_x} Beat Up + Justified teams x {len(teams) - n_x} opponents = {n_pairs} pairs x {games} games",
              flush=True)
    else:
        pairs = pairs_for(n_pairs, seed)
    spec = get_format("doubles-md" if doubles else "singles-md")
    t0 = time.perf_counter()
    # one pool per orientation (2 worker processes at a time), all chunks through it; each chunk is saved
    for run_i, (pa, pb) in enumerate(((new, old), (old, new))):
        todo = [st for st in range(0, n_pairs, CHUNK) if f"{run_i}:{st}" not in state["results"]]
        if not todo:
            continue
        with ProcessBattlePool(spec, workers=2, pairs=6, policy=pa, opponent_policy=pb, seed=seed) as bp:
            for start in todo:
                chunk = pairs[start:start + CHUNK]
                jobs = [Job(teams[x], teams[y], games, tag=i, crn=CRN + seed) for i, (x, y) in enumerate(chunk)]
                r = bp.run(jobs)
                state["results"][f"{run_i}:{start}"] = [[x, y, [z.wins, z.losses, z.ties]] for (x, y), z in zip(chunk, r)]
                out.write_text(json.dumps(state))
                print(f"{name}: run {run_i + 1}/2, {start + len(chunk)}/{n_pairs} pairs ({time.perf_counter() - t0:.0f}s)",
                      flush=True)


def _rows(state: dict):
    """(x, y, result in run 1, result in run 2) for every pair present in both runs."""
    for key, rows in state["results"].items():
        run_i, start = key.split(":")
        if run_i != "0" or f"1:{start}" not in state["results"]:
            continue
        for (x, y, r1), (_, _, r2) in zip(rows, state["results"][f"1:{start}"]):
            yield x, y, r1, r2


def _t975(df: int) -> float:
    from statistics import NormalDist
    z = NormalDist().inv_cdf(0.975)
    g1 = (z ** 3 + z) / 4; g2 = (5 * z ** 5 + 16 * z ** 3 + 3 * z) / 96
    return z + g1 / df + g2 / df ** 2


def scores(state: dict, keep=None) -> list[float]:
    """Per complete pair: NEW's share of the two games (ties count half) minus 0.5, in points."""
    out = []
    for x, y, r1, r2 in _rows(state):
        if True:
            if sum(r1) == 0 or sum(r2) == 0:        # a failed job: drop the pair
                continue
            if keep is not None and not keep(x, y):
                continue
            s = (r1[0] + 0.5 * r1[2]) / sum(r1) + (r2[1] + 0.5 * r2[2]) / sum(r2)
            out.append(100 * (s / 2 - 0.5))
    return out


def summary(ds: list[float]) -> tuple[float, float, float, int]:
    n = len(ds)
    m = sum(ds) / n
    sd = math.sqrt(sum((d - m) ** 2 for d in ds) / (n - 1))
    h = _t975(n - 1) * sd / math.sqrt(n)
    return m, m - h, m + h, n


def report(name: str, subset: str | None = None):
    state = json.loads((DIR / f"{name}.json").read_text())
    teams = teams_for(state)
    keep = None
    if subset == "kanga":
        has = {i for i, t in enumerate(teams) if any(to_id(s.species) == "kangaskhan" and to_id(s.item or "") == "kangaskhanite"
                                                     for s in t.sets)}
        keep = lambda x, y: x in has or y in has            # noqa: E731
    m, lo, hi, n = summary(scores(state, keep))
    dropped = sum(1 for r in _rows(state) if sum(r[2]) == 0 or sum(r[3]) == 0)
    print(f"{name}{' [' + subset + ']' if subset else ''}: NEW {state['new']} vs OLD {state['old']}: "
          f"new win rate - 50% = {m:+.2f} [{lo:+.2f}, {hi:+.2f}] points over {n} pairs ({2 * n} games); "
          f"pairs dropped for a failed job: {dropped}")
    g = state.get("games", 1)
    if g > 1:
        print(f"  ({g} games per pair: {2 * n * g} games in all)")
    if state.get("mode") == "beatup":       # per Beat Up team: its win rate with the combo on minus off (= 2 x the share)
        for x in sorted({r[0] for r in _rows(state)}):
            d = [2 * v for v in scores(state, lambda xx, yy, x=x: xx == x)]
            mx, lx, hx, nx = summary(d)
            print(f"  {teams[x].name[:60]:60} on - off {mx:+.2f} [{lx:+.2f}, {hx:+.2f}] over {nx} opponents")
        mm, ll, hh, _ = summary([2 * v for v in scores(state)])
        print(f"  all Beat Up teams: on - off {mm:+.2f} [{ll:+.2f}, {hh:+.2f}]")
    return m, lo, hi, n


if __name__ == "__main__":
    if sys.argv[1] == "run":
        dbl = "--doubles" in sys.argv
        mode = "beatup" if "--beatup" in sys.argv else ""
        g = int(sys.argv[sys.argv.index("--games") + 1]) if "--games" in sys.argv else 1
        a = [x for i, x in enumerate(sys.argv) if x not in ("--doubles", "--beatup", "--games")
             and not (i > 0 and sys.argv[i - 1] == "--games")]
        run(a[2], a[3], a[4], int(a[5]), int(a[6]) if len(a) > 6 else 0, doubles=dbl, mode=mode, games=g)
    else:
        sub = sys.argv[sys.argv.index("--subset") + 1] if "--subset" in sys.argv else None
        report(sys.argv[2], sub)
