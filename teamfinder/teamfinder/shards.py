"""Sharded, resumable benchmark runs for splitting long jobs across machines (or across sittings on one machine).

A benchmark is a grid of *cells*: (policy pair, team, opponent, game range). With common random numbers (`--crn`) game k of
a matchup gets battle and policy seeds derived from (crn seed, both teams, k) alone, so a cell gives the same wins on any
machine, in any order, at any concurrency. A shard is a deterministic slice of the grid:

    shard 2/3 --by cell       every third cell (default; balanced)
    shard 2/3 --by team|opponent|pair   the teams / opponents / policy pairs whose index is 2 mod 3
    shard 2/3 --by games      game range 2/3 of every cell (a seed range)

Each shard appends one JSON line per finished cell to its own file, after a header line that records what produced it (git
commit, whether the tree was dirty, config, the policy code hashes, team and opponent hashes). Re-running the same command
skips finished cells, so a killed run loses at most the cell in flight. `merge` refuses files from different commits or
configs, reports missing and duplicate shards and uncovered cells, and prints the same per-team table as `eval --pool`.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

from . import showdown
from .evaluate import Evaluator, OpponentPool, policy_version, team_hash, wilson

FORMAT_VERSION = 1
BY = ("cell", "team", "opponent", "pair", "games")
REPO = Path(__file__).resolve().parents[2]


class ShardError(RuntimeError):
    pass


def parse_shard(text: str) -> tuple[int, int]:
    """'2/3' -> (2, 3). Shards are 1-based."""
    try:
        i, n = (int(x) for x in text.split("/"))
    except ValueError:
        raise ShardError(f"--shard wants i/n (e.g. 2/3), got {text!r}") from None
    if not 1 <= i <= n:
        raise ShardError(f"shard {i}/{n}: need 1 <= i <= n")
    return i, n


def git_state(repo: Path = REPO) -> dict:
    def run(*args):
        return subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, encoding="utf-8").stdout.strip()
    # the Showdown checkout and caches are gitignored; only tracked files make the tree dirty
    return {"commit": run("rev-parse", "HEAD"), "dirty": bool(run("status", "--porcelain", "--untracked-files=no"))}


@dataclass(frozen=True)
class Cell:
    pair: int
    team: int
    opp: int
    lo: int
    hi: int

    def key(self) -> tuple[int, int, int, int, int]:
        return (self.pair, self.team, self.opp, self.lo, self.hi)


def grid(n_pairs: int, n_teams: int, n_opps: int, games: int) -> list[tuple[int, int, int]]:
    return [(p, t, o) for p in range(n_pairs) for t in range(n_teams) for o in range(n_opps)]


def shard_cells(n_pairs: int, n_teams: int, n_opps: int, games: int, shard: tuple[int, int], by: str) -> list[Cell]:
    """The cells of shard i/n, in the grid's deterministic order."""
    i, n = shard
    if by not in BY:
        raise ShardError(f"--by must be one of {BY}")
    out = []
    for flat, (p, t, o) in enumerate(grid(n_pairs, n_teams, n_opps, games)):
        if by == "games":
            lo, hi = (i - 1) * games // n, i * games // n
            if hi > lo:
                out.append(Cell(p, t, o, lo, hi))
            continue
        pick = {"cell": flat, "team": t, "opponent": o, "pair": p}[by]
        if pick % n == i - 1:
            out.append(Cell(p, t, o, 0, games))
    return out


def meta_for(*, spec_format: str, pairs: list[tuple[str, str]], teams, opponents, games: int, crn: int, sheets: str,
             shard: tuple[int, int], by: str, label: str = "") -> dict:
    names = sorted({p for pair in pairs for p in pair})
    return {
        "kind": "eval-shard", "version": FORMAT_VERSION, **git_state(),
        "config": {
            "format": spec_format, "games": games, "crn": crn, "sheets": sheets,
            "pairs": [list(p) for p in pairs], "by": by, "label": label,
            "policy_versions": {n: policy_version(n) for n in names},
            "teams": [[full_name(t), team_hash(t)] for t in teams],
            "opponents": [[o.name, team_hash(o)] for o in opponents],
        },
        "shard": list(shard),
    }


def full_name(team) -> str:
    return f"{team.folder}/{team.name}" if team.folder else team.name


def config_id(meta: dict) -> str:
    return hashlib.sha1(json.dumps(meta["config"], sort_keys=True).encode()).hexdigest()[:12]


# ------------------------------------------------------------------------------------------ running

def read_shard_file(path: Path) -> tuple[dict, list[dict]]:
    lines = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]
    if not lines or lines[0].get("kind") != "eval-shard":
        raise ShardError(f"{path}: not a shard file (no header line)")
    return lines[0], lines[1:]


def shard_path(out_dir: Path, meta: dict) -> Path:
    i, n = meta["shard"]
    label = meta["config"]["label"] or config_id(meta)
    return out_dir / f"shard-{label}-{i}of{n}.jsonl"


def run_shard(spec, ctx, teams, opponents, *, pairs: list[tuple[str, str]], games: int, crn: int, sheets: str,
              shard: tuple[int, int], by: str, out_dir: Path, concurrency: int = 10, label: str = "",
              budget_minutes: float | None = None, log=print) -> tuple[Path, int]:
    """Play this shard's cells, appending each to the shard file. Returns (path, cells still to do)."""
    meta = meta_for(spec_format=spec.sim_format, pairs=pairs, teams=teams, opponents=opponents, games=games, crn=crn,
                    sheets=sheets, shard=shard, by=by, label=label)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = shard_path(out_dir, meta)
    done: set[tuple] = set()
    if path.exists():
        old, rows = read_shard_file(path)
        if config_id(old) != config_id(meta) or old["commit"] != meta["commit"] or old["dirty"] != meta["dirty"]:
            raise ShardError(f"{path} was written by a different commit/config (or a changed working tree); "
                             "move it away or use another --out")
        done = {(r["pair"], r["team"], r["opp"], r["lo"], r["hi"]) for r in rows}
    else:
        path.write_text(json.dumps(meta) + "\n", encoding="utf-8")
    cells = shard_cells(len(pairs), len(teams), len(opponents), games, shard, by)
    todo = [c for c in cells if c.key() not in done]
    log(f"shard {shard[0]}/{shard[1]} by {by}: {len(cells)} cells, {len(cells) - len(todo)} already done, "
        f"{len(todo)} to play -> {path}")
    if not todo:
        return path, 0
    showdown.ensure_server()
    evs: dict[int, Evaluator] = {}

    async def go() -> int:
        t0 = time.perf_counter()
        left = len(todo)
        for k, c in enumerate(todo):
            if budget_minutes and (time.perf_counter() - t0) / 60 >= budget_minutes:
                log(f"time budget of {budget_minutes:g} min reached; stopping cleanly with {left} cells left")
                return left
            if c.pair not in evs:
                ours, theirs = pairs[c.pair]
                evs[c.pair] = Evaluator(spec, ctx, OpponentPool([], seed=0), policy=ours, opponent_policy=theirs,
                                        games_per_opponent=games, concurrency=concurrency, sheets=sheets, crn=crn)
            ev = evs[c.pair]
            runner = await ev._get_runner()
            team, opp = teams[c.team], opponents[c.opp]
            runner.check_teams(team)
            n = c.hi - c.lo
            m = await runner.play(team, opp, n, timeout=60 + ev.seconds_per_game * n, crn=crn, first_game=c.lo)
            row = {"pair": c.pair, "team": c.team, "opp": c.opp, "lo": c.lo, "hi": c.hi,
                   "w": m.wins_a, "l": m.wins_b, "t": m.ties, "seconds": round(time.perf_counter() - t0, 1)}
            with path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(row) + "\n")
            left -= 1
            if (k + 1) % 12 == 0 or left == 0:
                log(f"  {k + 1}/{len(todo)} cells ({time.perf_counter() - t0:.0f}s)")
        return left
    return path, asyncio.run(go())


# ------------------------------------------------------------------------------------------ merging

@dataclass
class Merged:
    meta: dict
    cells: dict[tuple[int, int, int], list[int]]      # (pair, team, opp) -> [wins, losses, ties]
    problems: list[str]
    notes: list[str]

    @property
    def ok(self) -> bool:
        return not self.problems


def merge_files(paths: list[Path], allow_dirty: bool = False) -> Merged:
    """Combine shard files. Different commits/configs raise ShardError; missing or duplicate shards, uncovered cells and
    overlapping game ranges are listed in `problems` (the merge result is then partial)."""
    if not paths:
        raise ShardError("no shard files given")
    loaded = [(p, *read_shard_file(p)) for p in paths]
    first = loaded[0][1]
    for p, meta, _ in loaded:
        if meta["commit"] != first["commit"]:
            raise ShardError(f"{p.name} was made at commit {meta['commit'][:10]}, {loaded[0][0].name} at {first['commit'][:10]}")
        if config_id(meta) != config_id(first):
            raise ShardError(f"{p.name} has a different config than {loaded[0][0].name} "
                             f"(games/crn/sheets/policies/teams/opponents must match)")
        if meta["shard"][1] != first["shard"][1] or meta["config"]["by"] != first["config"]["by"]:
            raise ShardError(f"{p.name} was split {meta['shard'][1]} ways by {meta['config']['by']}, "
                             f"expected {first['shard'][1]} ways by {first['config']['by']}")
    problems: list[str] = []
    notes: list[str] = []
    dirty = [p.name for p, m, _ in loaded if m["dirty"]]
    if dirty and not allow_dirty:
        raise ShardError(f"shard files from a modified working tree (can't be tied to the commit): {', '.join(dirty)}; "
                         "commit first or pass --allow-dirty")
    if dirty:
        notes.append(f"from a modified working tree (allowed): {', '.join(dirty)}")
    n = first["shard"][1]
    seen: dict[int, list[Path]] = {}
    for p, m, _ in loaded:
        seen.setdefault(m["shard"][0], []).append(p)
    missing = [i for i in range(1, n + 1) if i not in seen]
    if missing:
        problems.append(f"missing shard(s): {', '.join(f'{i}/{n}' for i in missing)}")
    cfg = first["config"]
    cells: dict[tuple[int, int, int], list[int]] = {}
    ranges: dict[tuple[int, int, int], list[tuple[int, int]]] = {}
    for i, files in sorted(seen.items()):
        if len(files) > 1:
            problems.append(f"duplicate shard {i}/{n}: {', '.join(f.name for f in files)} (using the first)")
        for p, m, rows in loaded:
            if p != files[0]:
                continue
            for r in rows:
                key = (r["pair"], r["team"], r["opp"])
                rg = (r["lo"], r["hi"])
                if rg in ranges.get(key, []):
                    problems.append(f"cell {key} {rg} appears twice (in {p.name})")
                    continue
                ranges.setdefault(key, []).append(rg)
                acc = cells.setdefault(key, [0, 0, 0])
                acc[0] += r["w"]; acc[1] += r["l"]; acc[2] += r["t"]
    games = cfg["games"]
    short = []
    for p in range(len(cfg["pairs"])):
        for t in range(len(cfg["teams"])):
            for o in range(len(cfg["opponents"])):
                rg = sorted(ranges.get((p, t, o), []))
                pos = 0
                ok = True
                for lo, hi in rg:
                    if lo != pos:
                        ok = False
                        break
                    pos = hi
                if not ok or pos != games:
                    short.append((p, t, o))
    if short:
        problems.append(f"{len(short)} of {len(cfg['pairs']) * len(cfg['teams']) * len(cfg['opponents'])} cells are incomplete "
                        f"(e.g. {_cell_name(cfg, short[0])}); those shards are unfinished or not all supplied")
    return Merged(first, cells, problems, notes)


def _cell_name(cfg: dict, key: tuple[int, int, int]) -> str:
    p, t, o = key
    return f"{cfg['teams'][t][0]} vs {cfg['opponents'][o][0]} [{cfg['pairs'][p][0]} v {cfg['pairs'][p][1]}]"


def summarize(m: Merged) -> dict:
    """Per pair and team: overall (mean over opponents, as eval --pool), pooled Wilson CI, per-opponent rates."""
    cfg = m.meta["config"]
    out: dict = {}
    for p, pair in enumerate(cfg["pairs"]):
        rows = {}
        for t, (tname, _) in enumerate(cfg["teams"]):
            by_opp = {}
            wins = games = 0.0
            for o, (oname, _) in enumerate(cfg["opponents"]):
                c = m.cells.get((p, t, o))
                if not c:
                    continue
                w, l, ti = c
                n = w + l + ti
                by_opp[oname] = round((w + 0.5 * ti) / n * 100, 1) if n else 0.0
                wins += w + 0.5 * ti
                games += n
            if by_opp:
                lo, hi = wilson(wins, int(games))
                rows[tname] = {"overall": sum(by_opp.values()) / len(by_opp), "ci": [lo, hi], "games": int(games),
                               "by_opponent": by_opp, "opponents": len(by_opp)}
        out[f"{pair[0]} vs {pair[1]}"] = rows
    return out


def robust(summary: dict, ours: str) -> dict[str, dict]:
    """Mean and min of the overall over the opponent policies, for pairs whose our-policy is `ours`."""
    pairs = [k for k in summary if k.split(" vs ")[0] == ours]
    teams = {t for k in pairs for t in summary[k]}
    out = {}
    for t in sorted(teams):
        vals = [summary[k][t]["overall"] for k in pairs if t in summary[k]]
        out[t] = {"mean": sum(vals) / len(vals), "min": min(vals), "cells": {k.split(" vs ")[1]: summary[k][t]["overall"]
                                                                          for k in pairs if t in summary[k]}}
    return out


def table_lines(m: Merged) -> list[str]:
    s = summarize(m)
    cfg = m.meta["config"]
    lines = [f"{m.meta['commit'][:10]} {cfg['format']}: {len(cfg['teams'])} team(s) x {len(cfg['opponents'])} opponents x "
             f"{cfg['games']} games, crn {cfg['crn']}, {cfg['sheets']} sheets, split {m.meta['shard'][1]} ways by {cfg['by']}"]
    for pair, rows in s.items():
        lines.append(f"\n{pair}")
        for t, r in sorted(rows.items(), key=lambda kv: -kv[1]["overall"]):
            lo, hi = r["ci"]
            lines.append(f"  {t}: overall {r['overall']:.1f}%  [{lo:.1%}, {hi:.1%}]  n={r['games']}"
                         + ("" if r["opponents"] == len(cfg["opponents"]) else f"  (only {r['opponents']} opponents)"))
    ours = sorted({p[0] for p in cfg["pairs"]})
    for o in ours:
        opp_policies = [p[1] for p in cfg["pairs"] if p[0] == o]
        if len(opp_policies) > 1:
            lines.append(f"\nrobust score ({o} as our pilot; mean and min over opponent policies {', '.join(opp_policies)})")
            for t, r in sorted(robust(s, o).items(), key=lambda kv: -kv[1]["mean"]):
                lines.append(f"  {t}: mean {r['mean']:.1f}  min {r['min']:.1f}")
    return lines
