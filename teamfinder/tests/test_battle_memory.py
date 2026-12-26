"""Battle-pool runners forget finished battles (the 2026-12-25 islands grew ~170 MB per 1,000 games per worker and swapped)."""
import asyncio

from teamfinder import mdusage
from teamfinder.battlepool import BattlePool, Job
from teamfinder.formats import get_format

from .conftest import needs_server


@needs_server
def test_pool_runners_drop_finished_battles():
    spec = get_format("singles-md")
    opps = mdusage.load_pool("train")
    pool = BattlePool(spec, policy="greedy", pairs=1, concurrency=2)
    assert pool.runners[0].keep_battles is False

    async def go():
        for k in range(3):
            res = await pool.run([Job(opps[k], opps[k + 1], 2)])
            assert res[0].wins + res[0].losses + res[0].ties == 2
    asyncio.run(go())
    r = pool.runners[0]
    # only the last job's battles remain, and their tracking with them
    assert len(r.player_a._battles) <= 2 and len(r.player_a.tracking.played) <= 2


@needs_server
def test_standalone_runner_keeps_battles():
    from teamfinder import battle
    spec = get_format("singles-md")
    opps = mdusage.load_pool("train")
    ctx = battle.policy_context(spec)

    async def go():
        r = battle.MatchRunner(spec.sim_format, battle.make_policy("greedy", ctx, 1), battle.make_policy("greedy", ctx, 2),
                               concurrency=2, validate=False)
        for k in range(2):
            await r.play(opps[k], opps[k + 1], 1)
        return r
    r = asyncio.run(go())
    assert len(r.player_a._battles) == 2


@needs_server
def test_late_messages_for_dropped_battles_are_ignored_and_policy_state_freed():
    """A late message for a battle drop_finished already forgot must not re-seed the policy or re-create the battle, and
    the policy's per-battle generators are freed (they grew one entry per game before 2026-12-26)."""
    spec = get_format("singles-md")
    opps = mdusage.load_pool("train")
    pool = BattlePool(spec, policy="greedy", pairs=1, concurrency=2)

    async def go():
        for k in range(3):
            await pool.run([Job(opps[k], opps[k + 1], 2, crn=5)])
        r = pool.runners[0]
        r.drop_finished()
        p = r.player_a
        assert p.tracking.dropped and not p._battles
        assert len(p.policy._battle_rngs) == 0 and not p.policy.preview
        tag = next(iter(p.tracking.dropped))
        await p._handle_battle_message([[">" + tag], ["", "deinit"]])
        assert tag not in p.tracking.seeded and tag not in p._battles and tag not in p.policy._battle_rngs
        assert p.tracking.stray == 1
    asyncio.run(go())
