"""Real Battle Lab report parsing, fixed-lineup derivation, and the replay mixin (no Showdown server needed)."""

import random
from types import SimpleNamespace as NS

from teamfinder import labreport as L
from teamfinder.bot import lablineup as LL

REPORT = """# Local Simulation results

- Your team: T
- Roster: A, B, C, D, E, F

## Opponent 1 · Foo

- Your matchup record: 30 wins, 0 draws, 70 losses / 100 battles
- Opponent roster: P, Q, R, S, T, U
- Opponent contribution · P: 100/100 battles brought, 33/100 led, 5/100 survived, 10 credited KOs, 1% HP direct damage, 0 successful support actions
- Opponent contribution · Q: 67/100 battles brought, 67/100 led, 5/67 survived, 20 credited KOs, 1% HP direct damage, 0 successful support actions
- Opponent contribution · R: 100/100 battles brought, 0/100 led, 5/100 survived, 30 credited KOs, 1% HP direct damage, 0 successful support actions
- Opponent contribution · S: 33/100 battles brought, 0/100 led, survival unavailable, 0 credited KOs, 0% HP direct damage, 0 successful support actions
- Opponent contribution · T: 33/100 battles brought, 0/100 led, 1/33 survived, 1 credited KOs, 0% HP direct damage, 0 successful support actions
- Opponent contribution · U: 67/100 battles brought, 0/100 led, 1/67 survived, 1 credited KOs, 0% HP direct damage, 0 successful support actions
"""


def test_parse_report():
    rep = L.parse_report(REPORT)
    o = rep["opponents"]["Foo"]
    assert rep["team"] == "T" and o["wins"] == 30 and o["roster"] == list("PQRSTU")
    assert o["opp"]["Q"] == {"brought": 67, "led": 67, "n": 100, "ko": 20}


def test_derive_lineups_explains_fixed_lineups_but_not_random_piloting():
    names = list("ABCDEF")
    # three lineups cycled 34/33/33
    plan = [(("A", "B"), ("C", "D")), (("A", "B"), ("C", "E")), (("A", "C"), ("D", "F"))]
    c = {x: {"brought": 0, "led": 0, "n": 100, "ko": 0} for x in names}
    for g in range(100):
        ld, bk = plan[g % 3]
        for x in ld + bk:
            c[x]["brought"] += 1
        for x in ld:
            c[x]["led"] += 1
    sols = L.derive_lineups(c, names)
    assert sols and all(len(s) == 3 for s in sols)
    rng = random.Random(0)
    c = {x: {"brought": 0, "led": 0, "n": 100, "ko": 0} for x in names}
    for _ in range(100):
        b = rng.sample(names, 4)
        for x in b:
            c[x]["brought"] += 1
        for x in b[:2]:
            c[x]["led"] += 1
    assert not L.derive_lineups(c, names)


def test_mixin_replays_table_lineups_and_falls_back(monkeypatch):
    entry = {"role": "opp", "own": ["Golisopod", "Charizard", "Politoed", "Archaludon", "Grimmsnarl", "Farigiraf"],
             "foe": ["Drampa", "Aerodactyl", "Glimmora", "Dragonite", "Samurott-Hisui", "Kommo-o"],
             "solutions": [[[["Politoed", "Archaludon"], ["Farigiraf", "Golisopod"]]]]}
    monkeypatch.setattr(LL, "load_table", lambda *a: [entry])

    class Base:
        preview = {}
        rng = random.Random(1)

        def _preview_choice(self, b, bring):
            return [9, 9, 9, 9]

    class P(LL.LabLineupMixin, Base):
        lab_roles = ("opp",)

    mk = lambda names: [NS(species=n) for n in names]
    team = mk(["golisopod", "charizard", "politoed", "archaludon", "grimmsnarl", "farigiraf"])
    b = NS(team=dict(enumerate(team)), battle_tag="t",
           teampreview_opponent_team=mk(["drampa", "aerodactyl", "glimmora", "dragonite", "samurotthisui", "kommoo"]))
    assert P()._preview_choice(b, 4) == [3, 4, 6, 1]                      # Politoed, Archaludon lead; Farigiraf, Golisopod back
    b.teampreview_opponent_team = mk(["a", "b", "c", "d", "e", "f"])
    assert P()._preview_choice(b, 4) == [9, 9, 9, 9]                      # not in the table: the base policy's choice


def test_mixin_handles_duplicate_species_entry(monkeypatch):
    entry = {"role": "ours", "own": ["Drampa", "Samurott-Hisui", "Kommo-o"], "foe": ["Foo"],
             "solutions": [[[["Samurott-Hisui", "Drampa"], ["Kommo-o"]]]]}
    monkeypatch.setattr(LL, "load_table", lambda *a: [entry])

    class Base:
        preview = {}
        rng = random.Random(1)

        def _preview_choice(self, b, bring):
            return [9]

    class P(LL.LabLineupMixin, Base):
        pass

    mk = lambda names: [NS(species=n) for n in names]
    b = NS(team=dict(enumerate(mk(["drampa", "samurotthisui", "kommoo", "samurotthisui"]))), battle_tag="t",
           teampreview_opponent_team=mk(["foo"]))
    assert P()._preview_choice(b, 3) == [2, 1, 3]
