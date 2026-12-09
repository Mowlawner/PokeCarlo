"""Search, ablation and exploit-check plumbing (milestone 5)."""

import random

import pytest

from teamfinder.battlelog import behaviour, render
from teamfinder.search import SearchConfig, estimate

from .conftest import needs_server


def test_games_per_generation_follows_halving():
    sc = SearchConfig(population=16, offspring=24, immigrants=4, opponents_per_round=16, games=1, eta=2)
    # 44 -> 22 -> 16 candidates, each round vs 16 fresh opponents
    assert sc.games_per_generation() == (44 + 22 + 16) * 16
    sc2 = SearchConfig(population=8, offspring=8, immigrants=0, opponents_per_round=10, games=2, eta=2)
    assert sc2.games_per_generation() == (16 + 8) * 10 * 2
    e = estimate(sc, n_baselines=2, ablate=1, exploit=3)
    assert e["total"] == e["search"] + e["heldout"] + e["ablation"] + e["exploit_check"]


LOG = [
    ["", "turn", "1"],
    ["", "move", "p1a: Pinsir", "Protect", "p1a: Pinsir"],
    ["", "move", "p2a: Sneasler", "Close Combat", "p1a: Pinsir"],
    ["", "-activate", "p1a: Pinsir", "move: Protect"],
    ["", "turn", "2"],
    ["", "switch", "p2a: Garchomp", "Garchomp, L50", "100/100"],          # voluntary
    ["", "move", "p1a: Pinsir", "Protect", "p1a: Pinsir"],
    ["", "-fail", "p1a: Pinsir"],
    ["", "move", "p1b: Beedrill", "Fell Stinger", "p2b: Kingambit"],
    ["", "faint", "p2b: Kingambit"],
    ["", "-boost", "p1b: Beedrill", "atk", "3"],
    ["", "switch", "p2b: Incineroar", "Incineroar, L50", "100/100"],      # replacing a faint
    ["", "turn", "3"],
    ["", "win", "me"],
]


def test_behaviour_counts():
    b = behaviour(LOG, "p1", "me")
    assert b.wins == 1 and b.turns == 3
    assert b.counts["OPP voluntary switches"] == 1
    assert b.counts["US protect"] == 2 and b.counts["US failed protects"] == 1
    assert b.counts["US boost stages"] == 3 and b.counts["OPP fainted"] == 1
    text = "\n".join(render(LOG, "p1"))
    assert "US  Pinsir: Protect" in text and "OPP Kingambit FAINTED" in text


@needs_server
def test_opponent_stream_is_fresh():
    from teamfinder.battle import policy_context
    from teamfinder.formats import get_format
    from teamfinder.search import OpponentStream
    ctx = policy_context(get_format("doubles-md"))
    first = OpponentStream(ctx, seed=1).draw(5)
    stream = OpponentStream(ctx, seed=2, exclude={t.key() for t in first})
    later = stream.draw(10) + stream.draw(10)
    keys = [t.key() for t in later]
    assert len(set(keys)) == 20 and not set(keys) & {t.key() for t in first}


@needs_server
def test_tiny_search_end_to_end(tmp_path, sand, dex_md):
    from teamfinder.config import RunConfig
    from teamfinder.constraints import Constraints
    from teamfinder.evaluate import ResultCache
    from teamfinder.search import run_search
    cfg = RunConfig(constraints=Constraints(min_megas=2))
    sc = SearchConfig(population=4, offspring=4, immigrants=1, generations=1, opponents_per_round=3,
                      final_top=2, heldout_opponents=4, heldout_games=1, workers=1, pairs=3, seed=3)
    res = run_search(cfg, sc, baselines=[sand], run_dir=tmp_path, log=lambda *_: None,
                     cache=ResultCache(tmp_path / "r.sqlite"))
    assert len(res.finalists) == 2 and len(res.baselines) == 1
    assert all(len(f.team.megas(dex_md)) >= 2 for f in res.finalists)
    assert all(f.games == 4 for f in res.finalists + res.baselines)
    assert res.search_games == sc.games_per_generation()
    assert (tmp_path / "heldout.json").exists() and (tmp_path / "finalists.txt").exists()


@needs_server
def test_tiny_ablation(sand):
    from teamfinder.ablation import ablate
    from teamfinder.battle import policy_context
    from teamfinder.battlepool import ProcessBattlePool
    from teamfinder.evaluate import OpponentPool, policy_version
    from teamfinder.formats import get_format
    from teamfinder.generator import TeamSampler
    from teamfinder.pool import CandidatePool
    from teamfinder.stats import UsageStats
    spec = get_format("doubles-md")
    ctx = policy_context(spec)
    sampler = TeamSampler(CandidatePool.build(UsageStats.load(spec.stats), ctx.dex))
    held = OpponentPool.sample(ctx, 4, seed=77, format_id=spec.sim_format).teams
    pid = f"{policy_version('greedy')}/vs/{policy_version('greedy')}"
    with ProcessBattlePool(spec, workers=1, pairs=3) as bp:
        rows = ablate(sand, sampler, bp, ctx, held, pid, n_alts=2, n_random=0, selection_opponents=3,
                      games=1, log=lambda *_: None)
    assert len(rows) == 6
    for r in rows:
        assert r.best_alternative is None or r.best_alternative.species != r.member.species
        assert r.delta is None or -1 <= r.delta <= 1


def test_battle_pool_recovers_from_stuck_battles(sand, pest):
    import asyncio
    from types import SimpleNamespace
    from teamfinder.battlepool import BattlePool, Job

    class Stuck:
        async def play(self, *a, **k):
            raise TimeoutError("stuck battle")

    class Flaky:
        calls = 0

        async def play(self, team, opp, games, timeout=None):
            Flaky.calls += 1
            if Flaky.calls == 1:
                raise TimeoutError("first try fails")
            g = SimpleNamespace(turns=7)
            return SimpleNamespace(wins_a=games, wins_b=0, ties=0, games=[g] * games)

    def pool_with(factory):
        bp = BattlePool.__new__(BattlePool)        # no server connections
        bp.failed_jobs, bp._made = 0, 0
        bp.runners = [factory()]
        bp._new_runner = factory
        return bp

    bp = pool_with(Stuck)
    (res,) = asyncio.run(bp.run([Job(sand, pest, 1, "a")]))
    assert res.games == 0 and bp.failed_jobs == 1          # reported as no games, not a loss
    bp = pool_with(Flaky)
    (res,) = asyncio.run(bp.run([Job(sand, pest, 2, "b")]))
    assert (res.wins, res.games, bp.failed_jobs) == (2, 2, 0)   # retried on a fresh pair
