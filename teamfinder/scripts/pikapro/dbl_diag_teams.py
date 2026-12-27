"""Diagnosis 2026-12-27 (pure python + numpy): team features for the 'where does it lose' split.

  archetype(text)            one label per team, first match wins: trick_room > weather_terrain > tailwind > redirect_support > other
  nearest_train(text)        how close an unseen team is to the training set: max shared species with any train team (<= 4 by construction of the groups),
                             and the max number of members whose COMPLETE set (species, item, ability, nature, spread, four moves) also appears in a train team
"""
from __future__ import annotations
import re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import dbl_augment as A
import dbl_pairs as P

WEATHER_ABILITIES = {"drizzle", "drought", "sand stream", "snow warning", "orichalcum pulse", "hadron engine", "electric surge", "grassy surge", "misty surge", "psychic surge",
                     "seed sower", "desolate land", "primordial sea", "delta stream", "sand spit"}
WEATHER_MOVES = {"rain dance", "sunny day", "sandstorm", "snowscape", "electric terrain", "grassy terrain", "misty terrain", "psychic terrain"}
REDIRECT = {"follow me", "rage powder", "helping hand", "wide guard", "coaching"}


def facts(text: str) -> dict:
    mons = []
    for b in A.split_blocks(text):
        ab = re.search(r"^Ability: (.+)$", b, re.M); mv = [l[2:].strip().lower() for l in b.splitlines() if l.startswith("- ")]
        mons.append(dict(species=A.species(b), item=A.item(b), ability=(ab.group(1).strip().lower() if ab else ""), moves=mv,
                         key=(A.species(b), A.item(b), tuple(sorted(mv)), "|".join(l for l in b.splitlines() if l.startswith(("EVs", "Ability")) or l.endswith("Nature")))))
    return dict(mons=mons, species={m["species"] for m in mons}, moves={x for m in mons for x in m["moves"]}, abilities={m["ability"] for m in mons},
                megas=sum(1 for m in mons if m["item"].lower().endswith(("ite", "ite x", "ite y", "ite z")) and m["item"].lower() not in ("eviolite",)))


def archetype(text: str) -> str:
    f = facts(text)
    if "trick room" in f["moves"]: return "trick_room"
    if f["abilities"] & WEATHER_ABILITIES or f["moves"] & WEATHER_MOVES: return "weather_terrain"
    if "tailwind" in f["moves"]: return "tailwind"
    if f["moves"] & REDIRECT: return "redirect_support"
    return "other"


class Train:
    def __init__(self):
        pool = P.load_pool(); self.facts = [facts(t["text"]) for t in pool if t["split"] == "train"]
        self.sets = {m["key"] for f in self.facts for m in f["mons"]}; self.species = [f["species"] for f in self.facts]

    def nearest(self, text: str) -> dict:
        f = facts(text); share = max(len(f["species"] & s) for s in self.species)
        return dict(max_shared_species=share, identical_sets=sum(m["key"] in self.sets for m in f["mons"]))
