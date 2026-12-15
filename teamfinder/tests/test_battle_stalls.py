"""Regressions for the two rare stalls of the 2026-12-14 long run (6 showteam IndexErrors and 4 Tailwind KeyErrors in 1.2M games)."""
import logging

import pytest
from poke_env.battle import DoubleBattle, Pokemon, SideCondition

from teamfinder.battle import SHOWTEAM_MISMATCHES, install_safe_side_end, unmatched_preview


def _battle(role="p1"):
    b = DoubleBattle("battle-gen9championsvgc2026regmd-1", "me", logging.getLogger("test"), gen=9)
    b._player_role = role
    return b


def test_unpatched_side_end_raises_on_a_tailwind_it_never_saw():
    b = _battle()
    with pytest.raises(KeyError):
        b.side_end("p1", "move: Tailwind")


def test_safe_side_end_ignores_an_unseen_start_and_still_ends_a_seen_one():
    b = _battle()
    install_safe_side_end(b)
    b.side_end("p1", "move: Tailwind")                       # never started: no-op
    b.side_end("p2", "move: Tailwind")
    b._side_start("p1", "move: Tailwind")
    b._side_start("p2", "Stealth Rock")
    assert SideCondition.TAILWIND in b.side_conditions and SideCondition.STEALTH_ROCK in b.opponent_side_conditions
    b.side_end("p1", "move: Tailwind")
    b.side_end("p2", "Stealth Rock")
    assert not b.side_conditions and not b.opponent_side_conditions
    b.side_end("p1", "some brand new condition")             # unknown names were already ignored


PACKED = "Gholdengo|||||||||||]Arcanine-Hisui|||||||||||]Milotic|||||||||||]Slowbro-Galar|||||||||||"


def _showteam_msg(role="p2"):
    return ["", "showteam", role, *PACKED.split("|")]


def test_a_preview_entry_without_a_sheet_entry_is_found_and_the_sheet_ones_are_not():
    b = _battle()
    for det in ("Gholdengo, L50", "Arcanine-Hisui, L50, M", "Pikachu, L50, F", "Milotic, L50"):
        b._register_teampreview_pokemon("p2", det)
    before = len(SHOWTEAM_MISMATCHES)
    found = unmatched_preview(b, [[">battle-x"], _showteam_msg()])
    assert [m.species for _, _, m in found] == ["pikachu"]
    assert found[0][1] == 2
    assert SHOWTEAM_MISMATCHES[before:][0]["preview"] == "Pikachu, L50, F" and "Milotic" in SHOWTEAM_MISMATCHES[-1]["sheet"]


def test_poke_env_handler_expression_raises_on_that_entry():
    """What the unpatched handler does with the same data (the comprehension in Player._handle_battle_message)."""
    from poke_env.teambuilder import Teambuilder
    b = _battle()
    b._register_teampreview_pokemon("p2", "Pikachu, L50, F")
    sheet = Teambuilder.parse_packed_team(PACKED)
    with pytest.raises(IndexError):
        [m for m in sheet if m.nickname is not None and b.teampreview_opponent_team[0].identifies_as(m.nickname)][0]


def test_everything_matches_when_the_sheet_is_complete_and_own_role_uses_own_preview():
    b = _battle()
    for det in ("Gholdengo, L50", "Arcanine-Hisui, L50, M", "Milotic, L50", "Slowbro-Galar, L50"):
        b._register_teampreview_pokemon("p2", det)
    assert unmatched_preview(b, [[">battle-x"], _showteam_msg("p2")]) == []
    b.teampreview_team = [Pokemon(gen=9, details="Pikachu, L50")]
    assert [m.species for _, _, m in unmatched_preview(b, [[">battle-x"], _showteam_msg("p1")])] == ["pikachu"]
