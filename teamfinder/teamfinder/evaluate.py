"""Evaluate teams against an opponent pool sampled from usage stats.

* Opponents: `OpponentPool.sample` draws teams from the *unconstrained* usage pool (top
  Pokémon included), validated by Showdown. A held-out pool uses a different seed.
* Results: win rate with a Wilson 95% interval and a per-opponent breakdown.
* Cache: SQLite keyed by (format, policy version, team, opponent); the policy version
  hashes the bot + calc source, so changing the bot invalidates its results.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import math
import random
import sqlite3
import time
from dataclasses import dataclass, field
from pathlib import Path

from . import showdown
from .battle import MatchRunner, PolicyContext, make_policy
from .constraints import NO_CONSTRAINTS
from .formats import FormatSpec
from .generator import TeamSampler
from .teams import Team

PKG = Path(__file__).resolve().parent


def wilson(wins: float, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (0.0, 1.0)
    p = wins / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (max(0.0, centre - half), min(1.0, centre + half))


def team_hash(team: Team) -> str:
    return hashlib.sha1(json.dumps(team.key(), sort_keys=True).encode()).hexdigest()[:16]


def policy_version(name: str) -> str:
    """Name + hash of the code that decides moves, so cached results follow the bot."""
    h = hashlib.sha1(name.encode())
    if name != "random":
        for p in sorted((PKG / "bot").glob("*.py")) + [PKG / "calc.py"]:
            h.update(p.read_bytes())
    return f"{name}-{h.hexdigest()[:10]}"


# --- opponents ---------------------------------------------------------------------------

@dataclass
class OpponentPool:
    teams: list[Team]
    seed: int

    @classmethod
    def sample(cls, ctx: PolicyContext, n: int, seed: int, format_id: str, max_attempts: int = 10) -> "OpponentPool":
        sampler = TeamSampler(ctx.prior, NO_CONSTRAINTS)
        rng = random.Random(seed)
        teams: list[Team] = []
        attempts = 0
        while len(teams) < n and attempts < n * max_attempts:
            batch = [sampler.sample(rng, name=f"opp{seed}-{len(teams) + k}") for k in range(n - len(teams))]
            attempts += len(batch)
            for t, probs in zip(batch, showdown.validate_teams(format_id, [t.to_showdown() for t in batch])):
                if not probs and len(teams) < n:
                    teams.append(Team(t.sets, name=f"opp{seed}-{len(teams)}", format=format_id))
        if len(teams) < n:
            raise RuntimeError(f"only {len(teams)}/{n} legal opponent teams after {attempts} samples")
        return cls(teams, seed)


# --- cache -------------------------------------------------------------------------------

class ResultCache:
    def __init__(self, path: Path = showdown.CACHE_DIR / "results.sqlite"):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.execute("""CREATE TABLE IF NOT EXISTS results (
            format TEXT, policy TEXT, team TEXT, opponent TEXT,
            wins INTEGER, losses INTEGER, ties INTEGER, PRIMARY KEY (format, policy, team, opponent))""")

    def get(self, fmt: str, policy: str, team: str, opp: str) -> tuple[int, int, int]:
        row = self.db.execute("SELECT wins, losses, ties FROM results WHERE format=? AND policy=? AND team=? "
                              "AND opponent=?", (fmt, policy, team, opp)).fetchone()
        return tuple(row) if row else (0, 0, 0)

    def add(self, fmt: str, policy: str, team: str, opp: str, w: int, l: int, t: int) -> None:
        cw, cl, ct = self.get(fmt, policy, team, opp)
        self.db.execute("INSERT OR REPLACE INTO results VALUES (?,?,?,?,?,?,?)",
                        (fmt, policy, team, opp, cw + w, cl + l, ct + t))
        self.db.commit()


# --- evaluation --------------------------------------------------------------------------

@dataclass
class MatchupStat:
    opponent: Team
    wins: float         # ties count half
    games: int

    @property
    def rate(self) -> float:
        return self.wins / self.games if self.games else 0.0


SLOW_FLOOR = 20.0     # a matchup is "slow" above this many seconds ...
SLOW_FACTOR = 10.0    # ... and above this multiple of the median matchup time so far (needs SLOW_MIN_HISTORY earlier ones)
SLOW_MIN_HISTORY = 5


def is_slow_matchup(seconds: float, history: list[float]) -> bool:
    """True when a matchup took far longer than the others of the same arm (a stalled game, a hung player, a loaded machine)."""
    if seconds < SLOW_FLOOR or len(history) < SLOW_MIN_HISTORY:
        return False
    return seconds > SLOW_FACTOR * sorted(history)[len(history) // 2]


@dataclass
class EvalResult:
    team: Team
    matchups: list[MatchupStat] = field(default_factory=list)
    seconds: float = 0.0
    new_games: int = 0
    slow: list[tuple[str, float]] = field(default_factory=list)     # (opponent name, seconds) of matchups that is_slow_matchup flagged

    @property
    def wins(self) -> float:
        return sum(m.wins for m in self.matchups)

    @property
    def games(self) -> int:
        return sum(m.games for m in self.matchups)

    @property
    def rate(self) -> float:
        return self.wins / self.games if self.games else 0.0

    @property
    def ci(self) -> tuple[float, float]:
        return wilson(self.wins, self.games)

    def summary(self) -> str:
        lo, hi = self.ci
        return (f"{self.team.name or '?':24} {self.rate:6.1%}  [{lo:5.1%}, {hi:5.1%}]  "
                f"n={self.games}")

    def breakdown(self, k: int = 5) -> str:
        ms = sorted(self.matchups, key=lambda m: m.rate)
        def fmt(m: MatchupStat) -> str:
            return f"{m.rate:4.0%} vs {', '.join(s.species for s in m.opponent.sets)}"
        worst = "\n".join("      " + fmt(m) for m in ms[:k])
        best = "\n".join("      " + fmt(m) for m in ms[-k:][::-1])
        return f"    worst matchups:\n{worst}\n    best matchups:\n{best}"


class Evaluator:
    def __init__(self, spec: FormatSpec, ctx: PolicyContext, opponents: OpponentPool, *,
                 policy: str = "greedy", opponent_policy: str | None = None, games_per_opponent: int = 2,
                 concurrency: int = 10, cache: ResultCache | None = None, seed: int = 0,
                 sheets: str = "open", seconds_per_game: float = 5.0, crn: int | None = None,
                 announce=None, crn_shared: bool = False):
        self.crn_shared = crn_shared  # crn seeds from (crn, opponent, k) only: different teams of ours get the same seeds
        self.announce = announce     # callable(room id, our team, their team) for every battle as it starts
        self.crn = crn      # common random numbers: game k of a matchup gets the same dice under every policy
        self.sheets = sheets
        self.seconds_per_game = seconds_per_game      # slow policies (MCTS) need a longer per-matchup timeout
        self.spec = spec
        self.ctx = ctx
        self.opponents = opponents
        self.policy = policy
        self.opponent_policy = opponent_policy or policy
        self.games = games_per_opponent
        self.concurrency = concurrency
        self.cache = cache if cache is not None else ResultCache()
        self.seed = seed
        self.policy_id = f"{policy_version(self.policy)}/vs/{policy_version(self.opponent_policy)}"
        if sheets != "open":
            self.policy_id += f"/{sheets}"
        if crn is not None:
            self.policy_id += f"/crn{crn}" + ("s" if crn_shared else "")
        self._runner: MatchRunner | None = None

    async def _get_runner(self) -> MatchRunner:
        if self._runner is None:
            self._runner = MatchRunner(self.spec.sim_format,
                                       make_policy(self.policy, self.ctx, self.seed),
                                       make_policy(self.opponent_policy, self.ctx, self.seed + 1),
                                       concurrency=self.concurrency, sheets=self.sheets)
            self._runner.announce = self.announce
        return self._runner

    def usernames(self) -> dict:
        """Showdown username -> {"id", "policy", "members"} for every name the bots used."""
        return dict(self._runner.names) if self._runner is not None else {}

    async def evaluate(self, team: Team) -> EvalResult:
        runner = await self._get_runner()
        runner.check_teams(team)
        th = team_hash(team)
        res = EvalResult(team)
        t0 = time.perf_counter()
        times: list[float] = []
        for opp in self.opponents.teams:
            oh = team_hash(opp)
            w, l, t = self.cache.get(self.spec.sim_format, self.policy_id, th, oh)
            need = self.games - (w + l + t)
            if need > 0:
                t1 = time.perf_counter()
                m = await runner.play(team, opp, need, timeout=60 + self.seconds_per_game * need,
                                      crn=self.crn, first_game=w + l + t, crn_shared=self.crn_shared)
                self.cache.add(self.spec.sim_format, self.policy_id, th, oh, m.wins_a, m.wins_b, m.ties)
                res.new_games += len(m.games)
                dt = time.perf_counter() - t1
                if is_slow_matchup(dt, times):
                    res.slow.append((opp.name, dt))
                    import logging
                    logging.getLogger(__name__).warning("slow matchup: %s took %.0fs (median %.1fs); check the battle log", opp.name, dt, sorted(times)[len(times) // 2])
                times.append(dt)
                w, l, t = w + m.wins_a, l + m.wins_b, t + m.ties
            res.matchups.append(MatchupStat(opp, w + 0.5 * t, w + l + t))
        res.seconds = time.perf_counter() - t0
        return res

    def evaluate_sync(self, teams: list[Team]) -> list[EvalResult]:
        showdown.ensure_server()

        async def go():
            return [await self.evaluate(t) for t in teams]
        return asyncio.run(go())
