import pytest

from teamfinder.evaluate import ResultCache, policy_version, team_hash, wilson

from .conftest import needs_server


def test_wilson_interval():
    lo, hi = wilson(50, 100)
    assert lo == pytest.approx(0.404, abs=0.002) and hi == pytest.approx(0.596, abs=0.002)
    assert wilson(0, 0) == (0.0, 1.0)
    lo, hi = wilson(10, 10)
    assert hi == 1.0 and lo > 0.7


def test_team_hash_is_order_insensitive(sand):
    from teamfinder.teams import Team
    assert team_hash(sand) == team_hash(Team(tuple(reversed(sand.sets)), name="other"))


def test_policy_version_tracks_code():
    assert policy_version("random").startswith("random-")
    assert policy_version("greedy") == policy_version("greedy")


def test_result_cache_accumulates(tmp_path):
    c = ResultCache(tmp_path / "r.sqlite")
    c.add("f", "p", "t", "o", 2, 1, 0)
    c.add("f", "p", "t", "o", 1, 0, 1)
    assert c.get("f", "p", "t", "o") == (3, 1, 1)
    assert c.get("f", "p", "t", "other") == (0, 0, 0)


@needs_server
def test_evaluator_uses_cache(sand, tmp_path):
    from teamfinder.battle import policy_context
    from teamfinder.evaluate import Evaluator, OpponentPool
    from teamfinder.formats import get_format
    spec = get_format("doubles-md")
    ctx = policy_context(spec)
    opps = OpponentPool.sample(ctx, 2, seed=99, format_id=spec.sim_format)
    ev = Evaluator(spec, ctx, opps, games_per_opponent=2, cache=ResultCache(tmp_path / "r.sqlite"))
    (first,) = ev.evaluate_sync([sand])
    (second,) = ev.evaluate_sync([sand])
    assert first.games == second.games == 4
    assert first.new_games == 4 and second.new_games == 0
    assert len(first.matchups) == 2
