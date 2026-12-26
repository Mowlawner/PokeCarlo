"""Fix 2 (2026-12-26): a foe that stayed a whole turn without Mega Evolving is no longer scored as its Mega forme."""
from types import SimpleNamespace

from teamfinder.bot.state import HitCounter


def _feed(c, line):
    c.feed(line.split("|"))


def test_had_full_turn_counts_whole_turns_on_the_field():
    c = HitCounter()
    gyara = object()
    battle = SimpleNamespace(team={}, opponent_team={"p2: Gyarados": gyara}, turn=1)
    _feed(c, "|switch|p2a: Gyarados|Gyarados, L50|100/100")     # lead, before turn 1
    _feed(c, "|turn|1")
    assert not c.had_full_turn(battle, gyara)                   # deciding turn 1: it can still Mega Evolve now
    _feed(c, "|turn|2")
    battle.turn = 2
    assert c.had_full_turn(battle, gyara)                       # it chose an action in turn 1 without Mega Evolving


def test_a_mid_turn_switch_in_gets_its_first_decision_next_turn():
    c = HitCounter()
    gyara = object()
    battle = SimpleNamespace(team={}, opponent_team={"p2: Gyarados": gyara}, turn=3)
    _feed(c, "|turn|3")
    _feed(c, "|switch|p2a: Gyarados|Gyarados, L50|100/100")     # comes in during turn 3 (switch or U-turn)
    _feed(c, "|turn|4")
    battle.turn = 4
    assert not c.had_full_turn(battle, gyara)                   # turn 4 is its first chance to Mega Evolve
    _feed(c, "|turn|5")
    battle.turn = 5
    assert c.had_full_turn(battle, gyara)


def test_illusion_reveal_is_not_an_entry():
    c = HitCounter()
    z = object()
    battle = SimpleNamespace(team={}, opponent_team={"p2: Zoroark": z}, turn=3)
    _feed(c, "|switch|p2a: Zoroark|Zoroark, L50|100/100")
    _feed(c, "|turn|1"); _feed(c, "|turn|2")
    _feed(c, "|replace|p2a: Zoroark|Zoroark, L50")
    _feed(c, "|turn|3")
    assert c.had_full_turn(battle, z)
