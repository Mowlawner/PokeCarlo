"""Integration: needs a local Showdown server on :8000."""

import asyncio
from dataclasses import replace

import pytest

from teamfinder.battle import InvalidTeamError, MatchRunner
from teamfinder.showdown import validate_teams

from .conftest import needs_server, needs_showdown


@needs_showdown
def test_validator_accepts_fixtures_and_rejects_illegal(sand, pest):
    ok = validate_teams("gen9championsvgc2026regmd", [sand.to_showdown(), pest.to_showdown()])
    assert ok == [[], []]
    pinsir = pest.sets[0]
    bad = pest.with_set(0, replace(pinsir, moves=("Double-Edge",) + pinsir.moves[1:]))  # not in Champions learnset
    (probs,) = validate_teams("gen9championsvgc2026regmd", [bad.to_showdown()])
    assert any("Double-Edge" in p for p in probs)


@needs_server
@pytest.mark.parametrize("fmt,bring", [("gen9championsvgc2026regmd", 4), ("gen9championsbssregmd", 3)])
def test_full_battles(sand, pest, fmt, bring):
    async def go():
        return await MatchRunner(fmt).play(sand, pest, 6)
    res = asyncio.run(go())
    assert len(res.games) == 6 and res.wins_a + res.wins_b + res.ties == 6
    for g in res.games:
        assert len(g.brought_a) == bring and len(g.brought_b) <= bring
        assert not g.errors
        assert g.turns >= 1


@needs_server
def test_illegal_team_rejected_before_challenge(sand, pest):
    bad = sand.with_set(1, replace(sand.sets[1], item="Life Orb"))   # item clause
    with pytest.raises(InvalidTeamError):
        asyncio.run(MatchRunner("gen9championsvgc2026regmd").play(bad, pest, 1))
