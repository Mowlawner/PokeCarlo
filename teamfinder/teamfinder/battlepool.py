"""Run many (team, opponent, games) jobs concurrently.

`BattlePool` keeps several connected player pairs in one process and feeds them jobs, so
"many opponents x 1-2 games" workloads aren't serialised one matchup at a time.
`ProcessBattlePool` spreads jobs over worker processes (each with its own BattlePool),
since the Python side (poke-env parsing + the greedy policy) is CPU-bound.
"""

from __future__ import annotations

import asyncio
import logging
import multiprocessing as mp
import os
from collections import Counter
from dataclasses import dataclass, field

from .battle import MatchRunner, make_policy, policy_context
from .dex import to_id
from .formats import FormatSpec
from .teams import Team

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Job:
    team: Team
    opponent: Team
    games: int
    tag: object = None          # caller's identifier, returned untouched
    crn: int | None = None      # common random numbers: battle and policy seeds from (crn, both teams, game index)


@dataclass(frozen=True)
class JobResult:
    tag: object
    wins: int
    losses: int
    ties: int
    turns: float
    brought: dict = field(default_factory=dict)    # species id -> games our side brought it (bring rates)
    fired: dict = field(default_factory=dict)      # species id -> games its item did something (itemuse.py)

    @property
    def games(self) -> int:
        return self.wins + self.losses + self.ties


class BattlePool:
    PLAY_TIMEOUT = 300.0   # seconds per job at most; a stuck battle replaces the player pair instead of hanging
    PLAY_TIMEOUT_BASE, PLAY_TIMEOUT_PER_GAME = 60.0, 30.0   # 1-game jobs: 90 s (a game takes ~0.5 s, the slowest seen ~40 s)

    @classmethod
    def job_timeout(cls, games: int) -> float:
        return min(cls.PLAY_TIMEOUT, cls.PLAY_TIMEOUT_BASE + cls.PLAY_TIMEOUT_PER_GAME * games)

    def __init__(self, spec: FormatSpec, ctx=None, *, policy: str = "greedy", opponent_policy: str | None = None,
                 pairs: int = 6, concurrency: int = 4, seed: int = 0):
        self.spec = spec
        self.ctx = ctx or policy_context(spec)
        self.policy, self.opponent_policy = policy, opponent_policy or policy
        self.concurrency = concurrency
        self.seed = seed
        self._made = 0
        self.failed_jobs = 0
        self.runners = [self._new_runner() for _ in range(pairs)]

    def _new_runner(self) -> MatchRunner:
        i = self._made
        self._made += 1
        r = MatchRunner(self.spec.sim_format, make_policy(self.policy, self.ctx, self.seed + 2 * i),
                        make_policy(self.opponent_policy, self.ctx, self.seed + 2 * i + 1),
                        concurrency=self.concurrency, validate=False)
        r.keep_battles = False      # only JobResults leave the pool: don't keep every Battle object (memory)
        return r

    async def run(self, jobs: list[Job]) -> list[JobResult]:
        """Teams must already be legal (the generator and OpponentPool guarantee it). A job whose
        battles fail twice comes back with 0 games (callers skip it) rather than as a loss."""
        queue: asyncio.Queue = asyncio.Queue()
        for i, j in enumerate(jobs):
            queue.put_nowait((i, j))
        out: list[JobResult | None] = [None] * len(jobs)

        async def worker(slot: int):
            while True:
                try:
                    i, j = queue.get_nowait()
                except asyncio.QueueEmpty:
                    return
                for attempt in range(2):
                    try:
                        m = await self.runners[slot].play(j.team, j.opponent, j.games, timeout=self.job_timeout(j.games), crn=j.crn)
                        turns = sum(g.turns for g in m.games) / max(len(m.games), 1)
                        brought = Counter(to_id(sp) for g in m.games for sp in g.brought_a)
                        fired = Counter(sp for g in m.games for sp in g.fired_a)
                        out[i] = JobResult(j.tag, m.wins_a, m.wins_b, m.ties, turns, dict(brought), dict(fired))
                        break
                    except Exception as e:      # timeouts, dropped connections: fresh players, retry once
                        log.warning("battle job failed (attempt %d): %r; replacing player pair", attempt + 1, e)
                        old = self.runners[slot]
                        self.runners[slot] = self._new_runner()
                        for pl in (old.player_a, old.player_b):     # disconnect the stuck pair (best effort)
                            try:
                                await asyncio.wait_for(pl.ps_client.stop_listening(), 5)
                            except Exception:
                                pass
                else:
                    self.failed_jobs += 1
                    out[i] = JobResult(j.tag, 0, 0, 0, 0.0)

        await asyncio.gather(*(worker(k) for k in range(len(self.runners))))
        return out  # type: ignore[return-value]


# --- multi-process --------------------------------------------------------------------------

def _serve(spec_key: str, stats_override: tuple, policy: str, opponent_policy: str | None, pairs: int,
           seed: int, jobs: mp.Queue, results: mp.Queue, worker: int = 0) -> None:
    from . import battle, names
    battle.PROCESS_TOKEN = names.new_process_token()[0] + names.B36[worker % 36]   # random char + worker index
    from .formats import get_format
    spec = get_format(spec_key).with_stats(*stats_override)

    async def main():
        pool = BattlePool(spec, policy=policy, opponent_policy=opponent_policy, pairs=pairs, seed=seed)
        loop = asyncio.get_running_loop()
        while True:
            batch = await loop.run_in_executor(None, jobs.get)
            if batch is None:
                return
            batch_id, items = batch
            res = await pool.run(items)
            results.put((batch_id, res))
    asyncio.run(main())


class ProcessBattlePool:
    """Jobs split across `workers` processes; falls back to in-process when workers <= 1."""

    def __init__(self, spec: FormatSpec, *, workers: int | None = None, pairs: int = 6, policy: str = "greedy",
                 opponent_policy: str | None = None, seed: int = 0):
        self.spec = spec
        self.workers = workers if workers is not None else max(1, (os.cpu_count() or 2) // 2)
        self.policy, self.opponent_policy = policy, opponent_policy
        self._local: BattlePool | None = None
        self._procs: list[mp.Process] = []
        if self.workers <= 1:
            self._local = BattlePool(spec, policy=policy, opponent_policy=opponent_policy, pairs=pairs, seed=seed)
            return
        ctx = mp.get_context("spawn")
        self._jobs, self._results = ctx.Queue(), ctx.Queue()
        stats = (spec.stats.month, spec.stats.cutoff, spec.stats.format, spec.stats_source)
        for w in range(self.workers):
            p = ctx.Process(target=_serve, args=(spec.key, stats, policy, opponent_policy, pairs,
                                                 seed + 1000 * w, self._jobs, self._results, w), daemon=True)
            p.start()
            self._procs.append(p)

    def run(self, jobs: list[Job]) -> list[JobResult]:
        if self._local is not None:
            return asyncio.run(self._local.run(jobs))
        # small batches keep every worker busy until the end
        size = max(1, min(16, len(jobs) // (self.workers * 3) or 1))
        batches = [jobs[i:i + size] for i in range(0, len(jobs), size)]
        for b, items in enumerate(batches):
            self._jobs.put((b, items))
        out: dict[int, list[JobResult]] = {}
        import queue as _queue
        while len(out) < len(batches):
            try:
                b, res = self._results.get(timeout=5)
            except _queue.Empty:
                dead = [p for p in self._procs if not p.is_alive()]
                if dead:
                    raise RuntimeError(f"{len(dead)} battle worker process(es) died (exit codes "
                                       f"{[p.exitcode for p in dead]}); see stderr")
                continue
            out[b] = res
        return [r for b in range(len(batches)) for r in out[b]]

    def close(self) -> None:
        for _ in self._procs:
            self._jobs.put(None)
        for p in self._procs:
            p.join(timeout=10)
            if p.is_alive():
                p.terminate()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
