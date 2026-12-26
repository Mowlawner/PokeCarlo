"""Append mono-Grass variants of '3 Top 1 (g6-11)' with Scovillain (the only Grass/Fire: Fire is 4x on Mega Golisopod) to my_teams.txt."""
import dataclasses, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from teamfinder.teams import Team, TeamFile, parse_set
tf = TeamFile.load("my_teams.txt")
base = tf.get("Search Mono Grass/3 Top 1 (g6-11) (39.7%)")
SCOV = {
 "fire-wisp": """Scovillain @ Scovillainite
Ability: Insomnia
Level: 50
EVs: 2 HP / 32 SpA / 32 Spe
Modest Nature
- Flamethrower
- Giga Drain
- Protect
- Will-O-Wisp""",
}
out = []
for label, text in SCOV.items():
    s = parse_set(text, scale="sp")
    for drop in ("Gourgeist-Small", "Appletun"):
        sets = tuple(s if x.species == drop else x for x in base.sets)
        out.append(Team(sets, name=f"3 Top 1 + Scovillain for {drop} ({label})", format=base.format, folder="Search Mono Grass Variants"))
have = {(t.folder, t.name) for t in tf.teams}
tf.append([t for t in out if (t.folder, t.name) not in have])
print([t.name for t in out])
