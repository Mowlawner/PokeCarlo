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


def test_ally_stay_charges_by_who_holds_the_drop():
    """Switches go first, so a switching partner's replacement takes the drop; a pivoting partner that is hit first resets it."""
    from types import SimpleNamespace as NS
    pol = greedy.GreedyPolicy.__new__(greedy.GreedyPolicy)
    pol.dex = NS(moves={"closecombat": {"category": "Physical"}})
    pol._drop_loss_per_turn = lambda view, mon, loss: 0.4        # what the holder's offence loses per turn
    view = NS(my_bench=[NS(poke="bench-mon")])
    loss = {"Physical": 0.33, "Special": 0.33}
    hitter = NS(ally_drop=(0.8, loss, True, (2.0, view)))
    mk = lambda **kw: NS(kind="move", move="closecombat", switch_to=None, dmg={}, protects=False, **kw)
    assert pol._ally_drop_joint(hitter, mk(), {}) == 0.8                                   # stays and attacks: full persistent cost
    assert pol._ally_drop_joint(hitter, NS(**{**vars(mk()), "move": "uturn"}), {}) == 0.0  # faster user, partner pivots away
    sw = NS(kind="switch", move=None, switch_to="bench-mon", dmg={}, protects=False)
    assert abs(pol._ally_drop_joint(hitter, sw, {}) - 0.8) < 1e-9                          # the switch-in holds it for a fresh stay
    from teamfinder import battle
    assert "search-d1-allystay" in battle.POLICIES
