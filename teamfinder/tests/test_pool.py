import pytest

from teamfinder.constraints import Constraints
from teamfinder.pool import CandidatePool

from .conftest import needs_showdown

pytestmark = needs_showdown


def test_dex_format_info(dex_md):
    f = dex_md.format
    assert (f.game_type, f.picked_team_size, f.team_size, f.level) == ("doubles", 4, 6, 50)
    assert (f.stat_point_total, f.stat_point_max, f.item_clause, f.species_clause) == (66, 32, 1, True)


def test_dex_mega_mapping(dex_md):
    assert dex_md.mega_forme("Tyranitar", "Tyranitarite") == "Tyranitar-Mega"
    assert dex_md.mega_forme("Charizard", "Charizardite Y") == "Charizard-Mega-Y"
    assert dex_md.mega_forme("Excadrill", "Tyranitarite") is None
    assert dex_md.out_of_battle("Floette-Mega") == "Floette-Eternal"


def test_dex_learnsets_are_champions(dex_md):
    assert dex_md.can_learn("Pinsir", "Storm Throw")
    assert not dex_md.can_learn("Pinsir", "Double-Edge")


def test_mega_candidates(mini_stats, dex_md):
    pool = CandidatePool.build(mini_stats, dex_md)
    tm = pool["Tyranitar-Mega"]
    assert (tm.species, tm.mega_stone, tm.is_mega, tm.items) == ("Tyranitar", "Tyranitarite", True, {"Tyranitarite": 1.0})
    fl = pool["Floette-Mega"]
    assert fl.species == "Floette-Eternal" and fl.base_species == "Floette"


def test_mega_ability_comes_from_base_forme(mini_stats, dex_md):
    pool = CandidatePool.build(mini_stats, dex_md)
    sm = pool["Staraptor-Mega"]
    assert sm.ability_source == "base-forme stats"
    assert max(sm.abilities, key=sm.abilities.get) == "Intimidate"
    pm = pool["Pinsir-Mega"]       # no plain Pinsir entry in the stats
    assert pm.ability_source == "dex default" and pm.abilities == {"Hyper Cutter": 1.0}


def test_non_mega_items_exclude_stones_and_moves_are_legal(mini_stats, dex_md):
    pool = CandidatePool.build(mini_stats, dex_md)
    for c in pool:
        if not c.is_mega:
            assert not any(i and dex_md.is_mega_stone(i) for i in c.items)
        assert all(dex_md.can_learn(c.species, m) for m in c.moves)
        if c.items:
            assert sum(c.items.values()) == pytest.approx(1.0)


def test_exclude_top_n_is_species_level(mini_stats, dex_md):
    pool = CandidatePool.build(mini_stats, dex_md, Constraints(exclude_top_n=1))
    assert pool.excluded_top == {"sneasler"}
    assert "Sneasler" not in pool.candidates
    # Basculegion and Basculegion-F share a species; both formes go together
    pool5 = CandidatePool.build(mini_stats, dex_md, Constraints(exclude_top_n=5))
    gone = {"Basculegion", "Basculegion-F"} & set(pool5.candidates)
    assert gone in (set(), {"Basculegion", "Basculegion-F"})


def test_required_species_survive_exclusion(mini_stats, dex_md):
    pool = CandidatePool.build(mini_stats, dex_md, Constraints(exclude_top_n=1, required_species={"Sneasler"}))
    assert "Sneasler" in pool.candidates


def test_type_filter_base_vs_battle_forme(mini_stats, dex_md):
    base = CandidatePool.build(mini_stats, dex_md, Constraints(allowed_types={"Normal"}))
    battle = CandidatePool.build(mini_stats, dex_md, Constraints(allowed_types={"normal"}, type_forme="battle"))
    assert {"Staraptor", "Staraptor-Mega"} <= set(base.candidates)        # Normal/Flying base forme
    assert "Staraptor" in battle.candidates and "Staraptor-Mega" not in battle.candidates  # Fighting/Flying


def test_banning_a_stone_drops_that_mega(mini_stats, dex_md):
    pool = CandidatePool.build(mini_stats, dex_md, Constraints(banned_items={"Tyranitarite"}))
    assert "Tyranitar-Mega" not in pool.candidates


def test_banned_moves_removed_from_distributions(mini_stats, dex_md):
    pool = CandidatePool.build(mini_stats, dex_md, Constraints(banned_moves={"Fake Out"}))
    assert all("Fake Out" not in c.moves for c in pool)


def test_format_bans_apply(mini_stats, dex_mc):
    # M-C bans Choice Specs / Choice Band / Assault Vest; they must vanish from item distributions
    pool = CandidatePool.build(mini_stats, dex_mc)
    banned = {"Choice Specs", "Choice Band", "Assault Vest"}
    assert all(not (banned & set(c.items)) for c in pool)


def test_required_species_without_usage_gets_dex_candidate(mini_stats, dex_md):
    pool = CandidatePool.build(mini_stats, dex_md, Constraints(required_species={"Heatran"}))
    assert pool["Heatran"].source == "dex" and pool["Heatran"].usage == 0
    assert "Protect" in pool["Heatran"].moves


def test_required_species_that_is_illegal_raises(mini_stats, dex_mc):
    with pytest.raises(ValueError, match="not legal here"):     # Heatran is banned in Reg M-C
        CandidatePool.build(mini_stats, dex_mc, Constraints(required_species={"Heatran"}))


def test_teammate_weights_renormalised_within_pool(mini_stats, dex_md):
    pool = CandidatePool.build(mini_stats, dex_md, Constraints(banned_species={"Excadrill"}))
    w = pool.teammate_weights("Tyranitar-Mega")
    assert "Excadrill" not in w and sum(w.values()) == pytest.approx(1.0)
    w2 = pool.teammate_weights("Tyranitar-Mega", exclude_bases={"milotic"})
    assert "Milotic" not in w2
