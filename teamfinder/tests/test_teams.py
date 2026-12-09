import warnings

import pytest

from teamfinder.teams import (ScaleWarning, TeamFile, ev_to_stat_points, format_team_file, parse_set,
                              parse_team, parse_team_file)

PEST_512 = """
Pinsir @ Pinsirite
Ability: Hyper Cutter
Level: 50
EVs: 16 HP / 248 Atk / 244 Spe
Jolly Nature
- Feint
- Protect
- Lunge
- Storm Throw

Clefable @ Sitrus Berry
Ability: Unaware
Level: 50
EVs: 248 HP / 152 Def / 108 SpD
Calm Nature
- Follow Me
- Dazzling Gleam
- Life Dew
- Helping Hand
"""


def test_fixture_file_has_both_teams(team_file):
    fixtures = [t for t in team_file.teams if t.folder == "Fixtures"]
    assert [t.name for t in fixtures] == ["Sand", "Pest Control"]
    assert all(t.format == "gen9championsvgc2026regmc" for t in fixtures)
    assert all(len(t.sets) == 6 for t in team_file.teams)


def test_set_fields_parsed(sand):
    ttar = sand.sets[0]
    assert (ttar.species, ttar.item, ttar.ability, ttar.nature, ttar.level) == \
        ("Tyranitar", "Tyranitarite", "Sand Stream", "Jolly", 50)
    assert ttar.evs == (18, 16, 0, 0, 0, 32)
    assert ttar.moves == ("Rock Slide", "Knock Off", "Dragon Dance", "Protect")
    assert all(s.sp_total == 66 for s in sand.sets)


def test_roundtrip_file(team_file, tmp_path):
    text = format_team_file(team_file.teams)
    again = parse_team_file(text)
    assert [t.key() for t in again] == [t.key() for t in team_file.teams]
    assert [t.header() for t in again] == [t.header() for t in team_file.teams]
    tf = TeamFile(tmp_path / "t.txt", list(again))
    tf.save()
    assert [t.key() for t in TeamFile.load(tf.path).teams] == [t.key() for t in team_file.teams]


def test_team_key_ignores_order_and_move_order(sand):
    shuffled = parse_team("\n\n".join(s.to_showdown() for s in reversed(sand.sets)))
    assert shuffled.key() == sand.key()


def test_header_without_format_or_folder():
    teams = parse_team_file("=== Plain ===\n\nDitto @ Choice Scarf\nAbility: Imposter\n- Transform\n")
    assert (teams[0].name, teams[0].format, teams[0].folder) == ("Plain", None, None)


def test_nickname_and_gender():
    s = parse_set("Rocky (Tyranitar) (F) @ Tyranitarite\nAbility: Sand Stream\n- Protect")
    assert (s.name, s.species, s.gender, s.item) == ("Rocky", "Tyranitar", "F", "Tyranitarite")
    assert s.to_showdown().startswith("Rocky (Tyranitar) (F) @ Tyranitarite")


@pytest.mark.parametrize("ev,sp", [(0, 0), (4, 1), (12, 2), (16, 2), (244, 31), (248, 31), (252, 32)])
def test_ev_to_stat_points(ev, sp):
    assert ev_to_stat_points(ev) == sp


def test_ev_conversion_matches_l50_formula():
    for base in (45, 100, 155):
        for ev in range(0, 253, 4):
            mainline = (2 * base + 31 + ev // 4) * 50 // 100 + 5
            assert mainline == base + 20 + ev_to_stat_points(ev)


def test_512_import_converts_and_warns():
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        team = parse_team(PEST_512)
    assert team.sets[0].evs == (2, 31, 0, 0, 0, 31)
    assert team.sets[1].evs == (31, 0, 19, 0, 14, 0)
    msgs = [str(x.message) for x in w if issubclass(x.category, ScaleWarning)]
    assert len(msgs) == 2 and "give 31 points, not 32" in msgs[0]


def test_stat_point_input_not_converted(pest):
    assert pest.sets[0].evs == (2, 32, 0, 0, 0, 32)
