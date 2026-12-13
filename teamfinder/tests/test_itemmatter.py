"""Item-matter diagnostic (itemmatter.py): synthetic protocol streams with real sets and the real calc (rules in docs/item-activation.md)."""
from types import SimpleNamespace as NS

import pytest

from teamfinder.itemmatter import MatterTracker, rule_of
from teamfinder.teams import Team, parse_set

from .conftest import needs_showdown

pytestmark = needs_showdown

LO = """Garchomp @ Life Orb
Ability: Rough Skin
EVs: 2 HP / 32 Atk / 32 Spe
Jolly Nature
- Earthquake
- Dragon Claw
- Protect
- Rock Slide"""
AV = """Incineroar @ Assault Vest
Ability: Intimidate
EVs: 32 HP / 32 Atk / 2 SpD
Adamant Nature
- Flare Blitz
- Knock Off
- Fake Out
- Parting Shot"""
SCARF = """Zoroark @ Choice Scarf
Ability: Illusion
EVs: 2 HP / 32 SpA / 32 Spe
Timid Nature
- Shadow Ball
- Protect
- Flamethrower
- Hyper Voice"""
SCARFER = """Gengar @ Choice Scarf
Ability: Cursed Body
EVs: 2 HP / 32 SpA / 32 Spe
Timid Nature
- Shadow Ball
- Sludge Bomb
- Protect
- Focus Blast"""
CLOAK = """Sinistcha @ Covert Cloak
Ability: Hospitality
EVs: 32 HP / 32 Def / 2 SpD
Bold Nature
- Matcha Gotcha
- Rage Powder
- Life Dew
- Protect"""
SITRUS = """Mimikyu @ Sitrus Berry
Ability: Disguise
EVs: 2 HP / 32 Atk / 32 Spe
Jolly Nature
- Play Rough
- Shadow Sneak
- Protect
- Swords Dance"""
LEFT = """Rillaboom @ Leftovers
Ability: Grassy Surge
EVs: 32 HP / 32 Atk / 2 Def
Adamant Nature
- Fake Out
- Grassy Glide
- Wood Hammer
- High Horsepower"""
WEAVILE = """Weavile @ Sitrus Berry
Ability: Pressure
EVs: 2 HP / 32 Atk / 32 Spe
Jolly Nature
- Ice Beam
- Knock Off
- Low Kick
- Protect"""
FOE = """Kingambit @ Black Glasses
Ability: Defiant
EVs: 32 HP / 32 Atk / 2 Def
Brave Nature
- Kowtow Cleave
- Sucker Punch
- Low Kick
- Protect"""
FRAIL = """Dragonite @ Dragoninite
Ability: Multiscale
EVs: 2 HP / 32 SpA / 32 Spe
Modest Nature
- Dragon Pulse
- Protect
- Tailwind
- Heat Wave"""


@pytest.fixture(scope="module")
def dex():
    from teamfinder.dex import Dex
    return Dex.load("gen9championsvgc2026regmd")


def team(*texts):
    return Team(tuple(parse_set(t, scale="sp") for t in texts), name="t", format="gen9championsvgc2026regmd")


def play(dex, mine, theirs, events):
    t = MatterTracker(dex, mine, theirs, "us")
    for e in [("player", "p1", "us"), ("player", "p2", "them"), *events]:
        t.feed(["", *e])
    return t


def test_rules_are_assigned(dex):
    assert [rule_of(i, dex) for i in ("Life Orb", "Choice Scarf", "Assault Vest", "Leftovers", "Covert Cloak", "Safety Goggles", "Focus Sash", "Sitrus Berry", "Rocky Helmet", "Light Clay", "Garchompite")] == [
        "damage", "speed", "bulk", "heal", "cloak", "goggles", "activated", "activated", "activated", None, "mega"]


def test_consumed_berry_counts_and_unused_one_does_not(dex):
    t = play(dex, team(SITRUS, LO), team(FOE),
             [("switch", "p1a: Mimikyu", "Mimikyu, L50, M", "100/100"), ("switch", "p2a: Kingambit", "Kingambit, L50, M", "100/100"),
              ("-enditem", "p1a: Mimikyu", "Sitrus Berry", "[eat]")])
    m = t.matter()
    assert m["mimikyu"] == (1.0, "activated") and m["garchomp"] == (0.0, "damage")


def test_life_orb_counts_only_when_it_made_the_ko(dex):
    # Garchomp (Life Orb) Earthquake KOs a 3% Kingambit; at 3% HP the KO happens with or without the Orb
    t = play(dex, team(LO), team(FOE),
             [("switch", "p1a: Garchomp", "Garchomp, L50, M", "100/100"), ("switch", "p2a: Kingambit", "Kingambit, L50, M", "3/100"),
              ("move", "p1a: Garchomp", "Earthquake", "p2a: Kingambit"), ("-damage", "p2a: Kingambit", "0 fnt"), ("faint", "p2a: Kingambit")])
    assert t.matter()["garchomp"][0] == pytest.approx(0.0)
    # at a HP where only the strongest rolls KO with the Orb and none do without it, the item made the KO
    from teamfinder.calc import total_damage
    from dataclasses import replace
    g = t.roster["p1"]["garchomp"]; k = t.roster["p2"]["kingambit"]
    hp = max(1, round(k.calc.max_hp * 1.0))
    base = total_damage(dex, replace(g.state(), item=""), replace(k.state(hp)), "earthquake", t._field("p2"))
    boosted_ = total_damage(dex, g.state(), k.state(hp), "earthquake", t._field("p2"))
    target = (max(base.rolls) + max(boosted_.rolls)) // 2          # killable only with the Orb
    frac = target / k.calc.max_hp
    t2 = play(dex, team(LO), team(FOE),
              [("switch", "p1a: Garchomp", "Garchomp, L50, M", "100/100"), ("switch", "p2a: Kingambit", "Kingambit, L50, M", f"{round(frac * 1000)}/1000"),
               ("move", "p1a: Garchomp", "Earthquake", "p2a: Kingambit"), ("-damage", "p2a: Kingambit", "0 fnt"), ("faint", "p2a: Kingambit")])
    assert t2.matter()["garchomp"][0] > 0.3


def test_assault_vest_matters_only_if_the_hit_would_have_ko_d(dex):
    # a Gengar Shadow Ball into a 40% Incineroar: with the Vest it survives (what we see), without it the hit may KO
    t = play(dex, team(AV), team(SCARFER),
             [("switch", "p1a: Incineroar", "Incineroar, L50, M", "40/100"), ("switch", "p2a: Gengar", "Gengar, L50, M", "100/100"),
              ("move", "p2a: Gengar", "Sludge Bomb", "p1a: Incineroar"), ("-damage", "p1a: Incineroar", "7/100")])
    p, rule = t.matter()["incineroar"]
    assert rule == "bulk" and p > 0.5
    quiet = play(dex, team(AV), team(SCARFER),
                 [("switch", "p1a: Incineroar", "Incineroar, L50, M", "100/100"), ("switch", "p2a: Gengar", "Gengar, L50, M", "100/100"),
                  ("move", "p2a: Gengar", "Sludge Bomb", "p1a: Incineroar"), ("-damage", "p1a: Incineroar", "70/100")])
    assert quiet.matter()["incineroar"][0] == pytest.approx(0.0)


def test_scarf_matters_when_it_outspeeds_and_kos(dex):
    # our Scarf Gengar moves before a faster-than-unscarfed foe (Garchomp-speed foe) and KOs it
    t = play(dex, team(SCARFER), team(WEAVILE),
             [("switch", "p1a: Gengar", "Gengar, L50, M", "100/100"), ("switch", "p2a: Weavile", "Weavile, L50, M", "30/100"),
              ("move", "p1a: Gengar", "Shadow Ball", "p2a: Weavile"), ("-damage", "p2a: Weavile", "0 fnt"), ("faint", "p2a: Weavile")])
    assert t.matter()["gengar"] == (1.0, "speed")
    slow = play(dex, team(SCARFER), team(WEAVILE),       # the foe already moved first: no credit
                [("switch", "p1a: Gengar", "Gengar, L50, M", "100/100"), ("switch", "p2a: Weavile", "Weavile, L50, M", "30/100"),
                 ("move", "p2a: Weavile", "Protect", "p2a: Weavile"),
                 ("move", "p1a: Gengar", "Shadow Ball", "p2a: Weavile"), ("-damage", "p2a: Weavile", "0 fnt"), ("faint", "p2a: Weavile")])
    assert slow.matter()["gengar"] == (0.0, "speed")


def test_covert_cloak_blocks_a_secondary_effect(dex):
    # Fake Out's flinch would have landed: the Cloak mattered. After the holder moved, the flinch does nothing.
    t = play(dex, team(CLOAK), team(LEFT),
             [("switch", "p1a: Sinistcha", "Sinistcha, L50, M", "100/100"), ("switch", "p2a: Rillaboom", "Rillaboom, L50, M", "100/100"),
              ("move", "p2a: Rillaboom", "Fake Out", "p1a: Sinistcha"), ("-damage", "p1a: Sinistcha", "90/100")])
    assert t.matter()["sinistcha"] == (1.0, "cloak")


def test_healing_items_need_a_real_total(dex):
    ev = [("switch", "p1a: Rillaboom", "Rillaboom, L50, M", "50/100")]
    ev += [("-heal", "p1a: Rillaboom", f"{50 + 6 * (i + 1)}/100", "[from] item: Leftovers") for i in range(3)]
    t = play(dex, team(LEFT), team(FOE), ev)
    assert t.matter()["rillaboom"][0] == 0.0            # 3 x 6% = 18%: below the 25% bar
    t = play(dex, team(LEFT), team(FOE), ev + [("-heal", "p1a: Rillaboom", f"{68 + 6 * (i + 1)}/100", "[from] item: Leftovers") for i in range(2)])
    assert t.matter()["rillaboom"][0] == 1.0


def test_unobservable_items_and_mega_stones_are_not_scored(dex):
    t = play(dex, team(FRAIL), team(FOE), [])
    assert t.matter()["dragonite"] == (None, "mega")
