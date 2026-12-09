import pytest

from teamfinder.stats import Spread


def test_sorted_by_usage(mini_stats):
    usages = [u.usage for u in mini_stats.ranked()]
    assert usages == sorted(usages, reverse=True)
    assert mini_stats.ranked()[0].name == "Sneasler"
    assert mini_stats.n_battles > 1_000_000


def test_probabilities_normalised(mini_stats):
    s = mini_stats.get("Sneasler")
    assert sum(s.abilities.values()) == pytest.approx(1.0, abs=1e-6)
    assert s.abilities["unburden"] == pytest.approx(0.818, abs=0.01)
    assert 0 < sum(s.items.values()) <= 1.0 + 1e-9
    assert s.moves["closecombat"] == pytest.approx(0.999, abs=0.01)
    assert all(0 < p <= 1.0 + 1e-9 for p in s.teammates.values())


def test_spreads_are_stat_points(mini_stats):
    sp = next(iter(mini_stats.get("Sneasler").spreads))
    assert sp == Spread("Adamant", (2, 32, 0, 0, 0, 32))
    assert all(max(s.evs) <= 32 and sum(s.evs) <= 66 for u in mini_stats.ranked() for s in u.spreads)


def test_megas_keyed_by_forme_with_stone(mini_stats):
    tm = mini_stats.get("Tyranitar-Mega")
    assert tm.items == {"tyranitarite": pytest.approx(1.0)}
    assert mini_stats.get("Staraptor-Mega").abilities == {"contrary": pytest.approx(1.0)}  # the Mega's ability
    assert "Tyranitar-Mega" in mini_stats.get("Excadrill").teammates
