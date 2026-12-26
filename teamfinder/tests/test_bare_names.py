"""Regression (2026-12-14 no-prior run): regional formes looked up by a bare identifier.

Showdown calls an un-nicknamed Arcanine-Hisui "Arcanine" in battle messages; poke-env keys it from the sheet as
"Arcanine-Hisui". A lookup with no details string (the PP-pressure path: `_pressure_on` -> `_get_target_mon`) used to
try to add a seventh member and raise "team already has 4 pokemons".
"""
import logging

import pytest
from poke_env.battle import DoubleBattle, Pokemon

from teamfinder.battle import install_bare_name_fallback


def _battle(opp_species, fallback=True):
    b = DoubleBattle("battle-gen9championsvgc2026regmd-1", "me", logging.getLogger("test"), gen=9)
    b._player_role = "p1"
    b._team_size = {"p1": 4, "p2": 4}
    for sp in opp_species:
        b._opponent_team[f"p2: {sp}"] = Pokemon(gen=9, species=sp.lower().replace("-", ""))
    if fallback:
        install_bare_name_fallback(b)
    return b


OPP = ["Arcanine-Hisui", "Slowbro-Galar", "Gholdengo", "Milotic"]


def test_unpatched_battle_fails_on_bare_base_name():
    b = _battle(OPP, fallback=False)
    with pytest.raises(ValueError, match="already has 4"):
        b.get_pokemon("p2a: Arcanine")


@pytest.mark.parametrize("ident,key", [("p2a: Arcanine", "p2: Arcanine-Hisui"), ("p2b: Slowbro", "p2: Slowbro-Galar"),
                                       ("p2: Arcanine", "p2: Arcanine-Hisui")])
def test_bare_base_name_resolves_to_the_regional_forme(ident, key):
    b = _battle(OPP)
    assert b.get_pokemon(ident) is b._opponent_team[key]
    assert len(b._opponent_team) == 4                           # nothing added


def test_exact_names_and_ambiguity_are_left_to_poke_env():
    b = _battle(OPP)
    assert b.get_pokemon("p2a: Gholdengo") is b._opponent_team["p2: Gholdengo"]
    # two members answering to the same base name: no guess, poke-env's own handling (here: the team is full)
    b2 = _battle(["Arcanine-Hisui", "Arcanine", "Gholdengo", "Milotic"])
    assert b2.get_pokemon("p2a: Arcanine") is b2._opponent_team["p2: Arcanine"]      # exact key wins
    b3 = _battle(["Zoroark-Hisui", "Gholdengo", "Milotic", "Slowbro-Galar"])
    with pytest.raises(ValueError):
        b3.get_pokemon("p2a: Pikachu")                         # a genuinely unknown Pokemon still errors


def test_pressure_path_no_longer_raises():
    b = _battle(OPP)
    b._player_role = "p1"
    # the call poke-env makes for PP tracking: target looked up by identifier only
    assert b._get_target_mon("p1a: Whoever", "normal", "p2a: Arcanine") is b._opponent_team["p2: Arcanine-Hisui"]
