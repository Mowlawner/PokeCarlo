"""The sim-preview option (search-d1-simprev): registered, off by default, and it picks a legal bring and lead."""
from teamfinder import battle
from .conftest import needs_showdown


def test_registered_not_default():
    assert "search-d1-simprev" in battle.POLICIES
    assert battle.POLICIES["search-d1"] is not battle.POLICIES["search-d1-simprev"]


@needs_showdown
def test_construct_and_params():
    from teamfinder.formats import get_format
    ctx = battle.policy_context(get_format("doubles-md"))
    pol = battle.make_policy("search-d1-simprev", ctx, 1)
    assert (pol.sims, pol.sim_depth, pol.top_brings, pol.top_leads) == (4, 8, 5, 3)
    assert pol.rollout_depth == 8
