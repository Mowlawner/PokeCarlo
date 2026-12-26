"""The singles (Champions BSS, bring 3 of 6) opponent pool.

Two kinds of opponent, split deterministically into a SELECT part (searches and screens may use it) and a HELD-OUT third
(only for scoring finished teams; nothing in search/tuning code may read it):

  * synthetic: ~27 archetype teams built from the Smogon BSS usage stats: one seed species per archetype, filled with its
    most common teammates (P(teammate | members so far), summed), each member on its modal ability/item/moves/spread;
  * real: community-posted replica teams on op.gg (https://op.gg/pokemon-champions/replica-teams, battleFormat=SINGLE),
    scraped by `data/runs/singles/opgg_scrape.py`, stored in `benchmarks/singles_real_opgg.json` with their ids.

`build()` writes `benchmarks/singles_pool.json`; `load()` reads it (no network).
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from . import showdown
from .generator import coherent_moves
from .teams import Team, PokemonSet, parse_set

BENCH_DIR = showdown.PACKAGE_ROOT / "benchmarks"
POOL_JSON = BENCH_DIR / "singles_pool.json"
REAL_JSON = BENCH_DIR / "singles_real_opgg.json"
FORMAT = "gen9championsbssregmd"
HELD_OUT = "held-out"
SELECT = "select"

# seed species, one per archetype (Smogon forme names; usage-ranked BSS M-C, covering the main roles)
SEEDS = [
    ("Primarina", "bulky water / fairy"), ("Garchomp", "scarf ground offense"), ("Hippowdon", "sand / hazard tank"),
    ("Mimikyu", "disguise sweeper"), ("Salamence-Mega", "Mega dragon offense"), ("Gholdengo", "steel / ghost wincon"),
    ("Corviknight", "defensive pivot"), ("Archaludon", "rain / bulky steel"), ("Golisopod-Mega", "Mega bug, first impression"),
    ("Lucario-Mega-Z", "Mega fighting offense"), ("Charizard-Mega-Y", "sun offense"), ("Metagross-Mega", "Mega steel offense"),
    ("Garchomp-Mega-Z", "Mega ground offense"), ("Dragonite-Mega", "Mega dragon bulky offense"), ("Meowscarada", "grass / sash lead"),
    ("Aegislash", "ghost / steel wall"), ("Baxcalibur", "ice dragon sweeper"), ("Rillaboom", "grassy terrain"),
    ("Glimmora", "hazards / toxic"), ("Sneasler", "fighting / poison speed"), ("Kingambit", "dark / steel late game"),
    ("Tyranitar", "sand rock"), ("Samurott-Hisui", "water / dark sash"), ("Starmie-Mega", "Mega water / psychic"),
    ("Gyarados-Mega", "Mega dragon dance"), ("Hatterene", "psychic / trick room"), ("Venusaur-Mega", "Mega grass / poison"),
    ("Blaziken-Mega", "Mega fire / fighting"),
]


def modal_set(c, dex, used_items: set[str]) -> PokemonSet:
    ability = next(iter(c.abilities))
    item = c.mega_stone or next((i for i in c.items if i is None or i.lower().replace(" ", "") not in used_items), None)
    probs = dict(c.moves)
    top = [m for m, _ in sorted(probs.items(), key=lambda kv: -kv[1])[:6]]
    moves = tuple(coherent_moves(top[:4], dex, item, probs))
    nature, evs = "Serious", (2, 32, 0, 0, 0, 32)
    if c.spreads:
        sp = next(iter(c.spreads))
        nature, evs = sp.nature, tuple(sp.evs)
    return PokemonSet(species=c.species, moves=moves, ability=ability, item=item, nature=nature, evs=evs, level=50)


def synthetic_teams(pool, dex, max_megas: int = 2) -> list[tuple[str, str, Team]]:
    out = []
    for seed, role in SEEDS:
        if seed not in pool.candidates:
            continue
        chosen = [seed]
        score: dict[str, float] = {}
        while len(chosen) < 6:
            for f in chosen[-1:]:
                for t, p in pool.candidates[f].teammates.items():
                    score[t] = score.get(t, 0.0) + p
            bases = {pool.candidates[f].base_species for f in chosen}
            megas = sum(1 for f in chosen if pool.candidates[f].mega_stone)
            for f, _ in sorted(score.items(), key=lambda kv: -kv[1]):
                c = pool.candidates.get(f)
                if not c or f in chosen or c.base_species in bases or (c.mega_stone and megas >= max_megas):
                    continue
                chosen.append(f)
                break
            else:
                break
        used: set[str] = set()
        sets = []
        for f in chosen:
            s = modal_set(pool.candidates[f], dex, used)
            used.add((s.item or "").lower().replace(" ", ""))
            sets.append(s)
        out.append((f"S-{seed}", role, Team(tuple(sets), name=f"S-{seed}", format=FORMAT, folder="Singles pool")))
    return out


def split_of(index: int) -> str:
    """Every third team (by position in its own list) is held out."""
    return HELD_OUT if index % 3 == 2 else SELECT


SPECIES_FIX = {"Heat Rotom": "Rotom-Heat", "Wash Rotom": "Rotom-Wash", "Mow Rotom": "Rotom-Mow", "Frost Rotom": "Rotom-Frost",
               "Fan Rotom": "Rotom-Fan"}


def norm_species(name: str) -> str:
    n = name.strip()
    n = SPECIES_FIX.get(n, n)
    n = re.sub(r"\s*\(Family of (?:Three|Four)\)", "", n)
    if n.startswith("Mega "):
        n = re.sub(r"\s+[XYZ]$", "", n[5:])
    n = re.sub(r"\s*\((?:Shield|Blade) Forme\)", "", n)
    n = re.sub(r"\s*\((Male|Female)\)", lambda m: "" if m.group(1) == "Male" else "-F", n)
    n = re.sub(r"\s*\(Battle Bond\)", "-Bond", n)
    for pre, suf in (("Hisuian ", "-Hisui"), ("Alolan ", "-Alola"), ("Galarian ", "-Galar"), ("Paldean ", "-Paldea")):
        if n.startswith(pre):
            n = n[len(pre):] + suf
    return n


def real_teams(dex) -> list[tuple[str, str, Team]]:
    raw = json.loads(REAL_JSON.read_text(encoding="utf-8"))
    out = []
    for tid, mons in sorted(raw.items()):
        sets = []
        for m in mons:
            item = (m["item"] or "").replace("�", "'") or None
            species = norm_species(m["species"])
            ability = m["ability"]
            if m["species"].startswith("Mega "):
                # op.gg lists the post-Mega ability; the sheet needs the base species' own (the Mega's replaces it in battle)
                ability = dex.get_species(species)["abilities"][0]
                item = item or species + "ite"
            moves = tuple(m["moves"]) or (("Transform",) if species == "Ditto" else ())
            ev = m["sp"]
            evs = tuple(ev.get(k, 0) for k in ("hp", "atk", "def", "spa", "spd", "spe"))
            sets.append(PokemonSet(species=species, moves=moves, ability=ability, item=item,
                                   nature=m["nature"], evs=evs, level=50))
        out.append((f"R-{tid}", f"https://op.gg/pokemon-champions/replica-teams/{tid}",
                    Team(tuple(sets), name=f"R-{tid}", format=FORMAT, folder="Singles pool")))
    return out


def build(pool, dex) -> dict:
    """Legal teams only; rejected teams are listed with the validator's problems."""
    entries, rejected = [], []
    for kind, lst in (("synthetic", synthetic_teams(pool, dex)), ("real", real_teams(dex))):
        texts = [t.to_showdown() for _, _, t in lst]
        probs = showdown.validate_teams(FORMAT, texts)
        keep = [(n, s, t) for (n, s, t), p in zip(lst, probs) if not p]
        rejected += [{"name": n, "kind": kind, "problems": p} for (n, s, t), p in zip(lst, probs) if p]
        for i, (n, s, t) in enumerate(keep):
            entries.append({"name": n, "kind": kind, "source": s, "split": split_of(i), "showdown": t.to_showdown()})
    return {"format": FORMAT, "teams": entries, "rejected": rejected}


def load(split: str | None = None, path: Path = POOL_JSON) -> list[Team]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    out = []
    for e in raw["teams"]:
        if split and e["split"] != split:
            continue
        sets = tuple(parse_set(b, scale="sp") for b in re.split(r"\n\s*\n", e["showdown"].strip()))
        out.append(Team(sets, name=e["name"], format=raw["format"], folder="Singles pool"))
    return out
