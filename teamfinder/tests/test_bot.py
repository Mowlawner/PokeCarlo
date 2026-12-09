"""Greedy bot integration tests (need the local server)."""

import asyncio

import pytest

from teamfinder.battle import MatchRunner, make_policy, policy_context
from teamfinder.formats import get_format

from .conftest import needs_server

pytestmark = needs_server


@pytest.fixture(scope="module")
def ctx_doubles():
    return policy_context(get_format("doubles-md"))


@pytest.mark.parametrize("fmt", ["doubles-md", "singles-md"])
def test_greedy_beats_random(sand, pest, fmt):
    spec = get_format(fmt)
    ctx = policy_context(spec)
    greedy = make_policy("greedy", ctx, seed=0)

    async def go():
        r = MatchRunner(spec.sim_format, greedy, make_policy("random", ctx, seed=0))
        a = await r.play(sand, pest, 30)
        b = await r.play(pest, sand, 30)
        return a, b
    a, b = asyncio.run(go())
    # greedy wins ~85%; 60 games with a 70% bar keeps false failures around 0.1%
    assert a.wins_a + b.wins_a >= 42
    assert greedy.failures == 0
    for g in a.games + b.games:
        assert not g.errors


def test_greedy_preview_brings_sand_core(sand, pest, ctx_doubles):
    spec = get_format("doubles-md")
    greedy = make_policy("greedy", ctx_doubles, seed=0)

    async def go():
        return await MatchRunner(spec.sim_format, greedy, make_policy("greedy", ctx_doubles, seed=1)).play(sand, pest, 4)
    res = asyncio.run(go())
    for g in res.games:
        assert len(set(g.brought_a)) == 4
        # sand setter and abuser travel together
        assert {"tyranitar", "excadrill"} <= set(g.brought_a)
    assert all(g.mega_a for g in res.games), "a Mega should be used every game"


def test_one_mega_per_side(sand, pest, ctx_doubles):
    spec = get_format("doubles-md")
    r = MatchRunner(spec.sim_format, make_policy("greedy", ctx_doubles, 2), make_policy("greedy", ctx_doubles, 3))
    r.player_a.tracking.log = {}
    asyncio.run(r.play(pest, sand, 6))
    for tag, log in r.player_a.tracking.log.items():
        megas = [m[2][:2] for m in log if m[1] == "-mega"]
        assert megas.count("p1") <= 1 and megas.count("p2") <= 1
