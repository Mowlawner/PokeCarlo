"""Run many (team, opponent, games) jobs concurrently.

`BattlePool` keeps several connected player pairs in one process and feeds them jobs, so
"many opponents x 1-2 games" workloads aren't serialised one matchup at a time.
`ProcessBattlePool` spreads jobs over worker processes (each with its own BattlePool),
since the Python side (poke-env parsing + the greedy policy) is CPU-bound.
"""

from __future__ import annotations

import asyncio
import multiprocessing as mp
import os
from dataclasses import dataclass

from .battle import MatchRunner, make_policy, policy_context
from .formats import FormatSpec
from .teams import Team


@dataclass(frozen=True)
class Job:
    team: Team
    opponent: Team
    games: int
    tag: object = None          # caller's identifier, returned untouched


@dataclass(frozen=True)
class JobResult:
    tag: object
    wins: int
    losses: int
    ties: int
    turns: float

    @property
    def games(self) -> int:
        return self.wins + self.losses + self.ties


class BattlePool:
    def __init__(self, spec: FormatSpec, ctx=None, *, policy: str = "greedy", opponent_policy: str | None = None,
                 pairs: int = 6, concurrency: int = 4, seed: int = 0):
        self.spec = spec
        self.ctx = ctx or policy_context(spec)
        self.runners = [
            MatchRunner(spec.sim_format, make_policy(policy, self.ctx, seed + 2 * i),
                        make_policy(opponent_policy or policy, self.ctx, seed + 2 * i + 1),
                        concurrency=concurrency, validate=False)
            for i in range(pairs)
        ]

    async def run(self, jobs: list[Job]) -> list[JobResult]:
        """Teams must already be legal (the generator and OpponentPool guarantee it)."""
        queue: asyncio.Queue = asyncio.Queue()
        for i, j in enumerate(jobs):
            queue.put_nowait((i, j))
        out: list[JobResult | None] = [None] * len(jobs)

        async def worker(runner: MatchRunner):
            while True:
                try:
                    i, j = queue.get_nowait()
                except asyncio.QueueEmpty:
                    return
                m = await runner.play(j.team, j.opponent, j.games)
                turns = sum(g.turns for g in m.games) / max(len(m.games), 1)
                out[i] = JobResult(j.tag, m.wins_a, m.wins_b, m.ties, turns)

        await asyncio.gather(*(worker(r) for r in self.runners))
        return out  # type: ignore[return-value]


# --- multi-process --------------------------------------------------------------------------

def _serve(spec_key: str, stats_override: tuple, policy: str, opponent_policy: str | None, pairs: int,
           seed: int, jobs: mp.Queue, results: mp.Queue) -> None:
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
        stats = (spec.stats.month, spec.stats.cutoff, spec.stats.format)
        for w in range(self.workers):
            p = ctx.Process(target=_serve, args=(spec.key, stats, policy, opponent_policy, pairs,
                                                 seed + 1000 * w, self._jobs, self._results), daemon=True)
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
