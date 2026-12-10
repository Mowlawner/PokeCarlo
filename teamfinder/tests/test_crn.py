"""Common random numbers: the same (matchup, seed, game index) replays the same game, whatever the concurrency."""

from __future__ import annotations

import asyncio


from teamfinder.battle import MatchRunner, make_policy, policy_context
from teamfinder.formats import get_format

from .conftest import needs_server, needs_showdown

pytestmark = [needs_showdown, needs_server]


def play(sand, pest, seed: int, concurrency: int, first_game: int = 0, n: int = 6):
    spec = get_format("doubles-mc")
    ctx = policy_context(spec)

    async def go():
        r = MatchRunner(spec.sim_format, make_policy("greedy", ctx, 5), make_policy("greedy", ctx, 6),
                        concurrency=concurrency)
        m = await r.play(sand, pest, n, crn=seed, first_game=first_game)
        return sorted((g.turns, g.winner, g.brought_a, g.mega_a) for g in m.games)
    return asyncio.run(go())


def test_same_seed_replays_the_same_games_at_any_concurrency(sand, pest):
    a = play(sand, pest, 11, concurrency=1)
    b = play(sand, pest, 11, concurrency=6)
    assert a == b


def test_other_seed_or_game_offset_gives_other_games(sand, pest):
    a = play(sand, pest, 11, concurrency=6, n=10)
    assert play(sand, pest, 12, concurrency=6, n=10) != a
    assert play(sand, pest, 11, concurrency=6, first_game=10, n=10) != a


def test_policy_battle_generators_are_independent_per_battle():
    from teamfinder.battle import make_policy, policy_context
    ctx = policy_context(get_format("doubles-mc"))
    p = make_policy("greedy", ctx, 0)
    p.begin_battle("b1", 7)
    p.begin_battle("b2", 7)
    p.focus("b1")
    first = [p.rng.random() for _ in range(3)]
    p.focus("b2")
    p.rng.random()          # drawing in b2 doesn't move b1's stream
    p.focus("b1")
    assert [p.rng.random() for _ in range(3)] != first        # b1 continues, it doesn't restart
    q = make_policy("greedy", ctx, 0)
    q.begin_battle("b1", 7)
    q.focus("b1")
    assert [q.rng.random() for _ in range(3)] == first


def test_unfocused_policy_is_unchanged():
    ctx = policy_context(get_format("doubles-mc"))
    p = make_policy("greedy", ctx, 3)
    r = p.rng
    p.focus("never-registered")
    assert p.rng is r


def test_curly_apostrophe_species_survive_poke_env_parsing():
    from poke_env.teambuilder import ConstantTeambuilder
    from teamfinder.teams import parse_set
    s = parse_set("Sirfetch\u2019d @ Leek\nAbility: Steadfast\n- Protect", scale="sp")
    tb = ConstantTeambuilder(s.to_showdown())
    assert tb.team[0].species == "Sirfetch'd" or "fetch" in (tb.team[0].nickname or "").lower()
    assert "\ufffd" not in tb.team[0].nickname
