"""The partner is not a legal target for harmful single-target status moves when ally_status=False."""

from types import SimpleNamespace as NS

from teamfinder.bot import greedy


def test_ally_status_ok_set_excludes_enemy_moves():
    assert "partingshot" not in greedy.ALLY_STATUS_OK and "hypnosis" not in greedy.ALLY_STATUS_OK
    assert "healpulse" in greedy.ALLY_STATUS_OK and "helpinghand" in greedy.ALLY_STATUS_OK


def test_policy_flag_defaults_to_old_behaviour():
    p = greedy.GreedyPolicy.__new__(greedy.GreedyPolicy)
    import inspect
    assert inspect.signature(greedy.GreedyPolicy.__init__).parameters["ally_status"].default is True


def test_ally_cost_is_opt_in_and_registered():
    import inspect
    from teamfinder import battle
    assert inspect.signature(greedy.GreedyPolicy.__init__).parameters["ally_cost"].default is False
    assert {"search-d1-allycost", "search-d1-noally"} <= set(battle.POLICIES)
