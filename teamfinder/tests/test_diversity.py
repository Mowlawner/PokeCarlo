"""Diversity selection, core clustering and archetype anchors."""

from __future__ import annotations

from teamfinder import diversity as dv
from teamfinder.teams import Team, parse_set

from .conftest import needs_showdown


def team(*species):
    return Team([parse_set(f"{s} @ Leftovers\nAbility: Pressure\n- Protect", scale="sp") for s in species])


class Rec:
    def __init__(self, score, team):
        self.score, self.team = score, team


def rec(score, *species):
    return Rec(score, team(*species))


A = ["Garchomp", "Rillaboom", "Dragonite", "Politoed", "Scolipede"]


def test_plain_truncation_is_unchanged_without_a_penalty():
    rs = [rec(0.9 - 0.01 * i, *A, f"X{i}") for i in range(6)]
    assert [r.score for r in dv.diverse_select(rs, 3)] == [0.9, 0.89, 0.88]


def test_penalty_lets_a_distinct_team_in_ahead_of_clones():
    clones = [rec(0.80 - 0.01 * i, *A, f"Clone{i}") for i in range(5)]
    other = rec(0.70, "Incineroar", "Sneasler", "Kingambit", "Gholdengo", "Tyranitar", "Sinistcha")
    picked = dv.diverse_select(clones + [other], 3, penalty=0.05)
    assert other in picked and picked[0] is clones[0]
    assert dv.diverse_select(clones + [other], 3) == clones[:3]


def test_hard_mode_never_takes_a_same_core_team_while_others_remain():
    clones = [rec(0.80 - 0.01 * i, *A, f"Clone{i}") for i in range(4)]
    others = [rec(0.60, "Incineroar", "Sneasler", "Kingambit", "Gholdengo", "Tyranitar", "Sinistcha"),
              rec(0.55, "Pelipper", "Archaludon", "Basculegion", "Staraptor", "Gengar", "Farigiraf")]
    picked = dv.diverse_select(clones + others, 3, hard=True)
    assert [r for r in picked if r in clones] == [clones[0]] and set(others) <= set(picked)
    assert len(dv.diverse_select(clones, 3, hard=True)) == 3        # falls back when nothing distinct is left


def test_clusters_count_cores_and_name_them():
    ts = [team(*A, "Kingambit"), team(*A, "Sneasler"), team("Incineroar", "Sneasler", "Kingambit", "Gholdengo",
                                                          "Tyranitar", "Sinistcha"), team(*A, "Pawmot")]
    groups = dv.clusters(ts)
    assert groups == [[0, 1, 3], [2]]
    assert set(dv.core_species(ts, groups[0])) >= {"Garchomp", "Rillaboom", "Dragonite"}


@needs_showdown
def test_archetype_anchors_find_setters():
    from teamfinder.battle import policy_context
    from teamfinder.formats import get_format
    anchors = dv.archetype_anchors(policy_context(get_format("doubles-md")).prior)
    assert anchors.get("trick-room") and anchors.get("snow")
    assert "indeedee" in anchors["trick-room"] or "hatterene" in anchors["trick-room"] or "farigiraf" in anchors["trick-room"]
