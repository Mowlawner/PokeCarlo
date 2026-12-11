"""Items and slots that do nothing on a team.

`unusable_items` flags items that cannot trigger given the rest of the team (a terrain seed with no terrain setter, Room
Service without Trick Room, a weather rock on a holder with no matching weather move or ability, ...). `bring_rates`
turns per-game bring counts into a rate per member; with bring-4-of-6 a member that is almost never brought costs nothing,
so `dead_slots` lists the slots below a threshold (the search mutates those first).
"""

from __future__ import annotations

from .dex import to_id

SEED_TERRAIN = {"electricseed": "electricterrain", "grassyseed": "grassyterrain", "mistyseed": "mistyterrain",
                "psychicseed": "psychicterrain"}
TERRAIN_ABILITY = {"electricsurge": "electricterrain", "hadronengine": "electricterrain",
                   "grassysurge": "grassyterrain", "seedsower": "grassyterrain",
                   "mistysurge": "mistyterrain", "psychicsurge": "psychicterrain"}
ROCK_WEATHER = {"damprock": ("raindance", {"drizzle", "primordialsea"}), "heatrock": ("sunnyday", {"drought", "desolateland"}),
                "smoothrock": ("sandstorm", {"sandstream"}), "icyrock": ("snowscape", {"snowwarning"})}
TYPE_BOOST = {"miracleseed": "Grass", "charcoal": "Fire", "mysticwater": "Water", "magnet": "Electric", "hardstone": "Rock",
              "metalcoat": "Steel", "blackglasses": "Dark", "blackbelt": "Fighting", "dragonfang": "Dragon",
              "fairyfeather": "Fairy", "nevermeltice": "Ice", "poisonbarb": "Poison", "sharpbeak": "Flying",
              "silkscarf": "Normal", "silverpowder": "Bug", "softsand": "Ground", "spelltag": "Ghost",
              "twistedspoon": "Psychic"}
SPECIES_ITEMS = {"leek": {"farfetchd", "sirfetchd", "farfetchdgalar"}, "stick": {"farfetchd", "sirfetchd", "farfetchdgalar"},
                 "lightball": {"pikachu"}, "thickclub": {"cubone", "marowak", "marowakalola"},
                 "luckypunch": {"chansey"}, "metalpowder": {"ditto"}, "quickpowder": {"ditto"},
                 "deepseatooth": {"clamperl"}, "deepseascale": {"clamperl"}}
FIXED_TYPE_MOVES_IGNORED = {"weatherball", "judgment", "multiattack", "terrainpulse", "revelationdance", "ivycudgel",
                            "ragingbull", "hiddenpower", "naturalgift", "technoblast", "tera blast", "terablast"}
CONSUMABLE_HINT = ("berry", "seed", "herb", "sash", "gem", "policy", "button", "pack", "booster")


def _moves(s) -> set[str]:
    return {to_id(m) for m in s.moves}


def team_terrains(team) -> set[str]:
    out = set()
    for s in team.sets:
        out |= {t for m, t in ((m, m) for m in _moves(s)) if t in SEED_TERRAIN.values()}
        out |= {TERRAIN_ABILITY[to_id(s.ability)]} if to_id(s.ability) in TERRAIN_ABILITY else set()
    return out


def _dead_item_for_set(s, item: str, dex) -> str | None:
    """Why an item can never matter on this holder alone (species-locked items, type boosters and gems with no move of
    the type), or None. Needs the dex for move types."""
    if item in SPECIES_ITEMS and to_id(dex.base_species(s.species)) not in SPECIES_ITEMS[item] and to_id(s.species) not in SPECIES_ITEMS[item]:
        return "holder is not the species this item works for"
    boost = TYPE_BOOST.get(item) or (item[:-3].capitalize() if item.endswith("gem") and item[:-3].capitalize() in
                                     {"Normal", "Fire", "Water", "Electric", "Grass", "Ice", "Fighting", "Poison", "Ground",
                                      "Flying", "Psychic", "Bug", "Rock", "Ghost", "Dragon", "Dark", "Steel", "Fairy"} else None)
    if boost:
        ms = _moves(s)
        if ms & FIXED_TYPE_MOVES_IGNORED:
            return None
        if not any(dex.moves.get(m, {}).get("type") == boost and dex.moves[m].get("category") != "Status" for m in ms):
            return f"holder has no damaging {boost} move"
    return None


def unusable_items(team, dex=None) -> list[tuple[str, str, str]]:
    """(species, item, why) for each item that cannot trigger on this team."""
    terrains = team_terrains(team)
    has_tr = any("trickroom" in _moves(s) for s in team.sets)
    out = []
    for s in team.sets:
        item, ability = to_id(s.item), to_id(s.ability)
        why_dead = _dead_item_for_set(s, item, dex) if dex is not None and item else None
        if why_dead:
            out.append((s.species, s.item, why_dead))
        elif item in SEED_TERRAIN and SEED_TERRAIN[item] not in terrains:
            why = f"no {SEED_TERRAIN[item].replace('terrain', ' Terrain')} setter on the team"
            if ability == "unburden":
                why += " (so Unburden never activates from it)"
            out.append((s.species, s.item, why))
        elif item == "terrainextender" and not terrains:
            out.append((s.species, s.item, "no terrain setter on the team"))
        elif item == "roomservice" and not has_tr:
            out.append((s.species, s.item, "no Trick Room user on the team"))
        elif item in ROCK_WEATHER:
            move, abilities = ROCK_WEATHER[item]
            if move not in _moves(s) and ability not in abilities:
                out.append((s.species, s.item, f"holder has no matching weather move or ability ({move})"))
        elif item == "lightclay" and not _moves(s) & {"reflect", "lightscreen", "auroraveil"}:
            out.append((s.species, s.item, "holder has no screen move (Reflect, Light Screen, Aurora Veil)"))
        elif item == "boosterenergy" and ability not in {"protosynthesis", "quarkdrive"}:
            out.append((s.species, s.item, "holder has no Protosynthesis or Quark Drive"))
        elif item == "throatspray" and dex is not None:
            if not any(dex.moves.get(m, {}).get("flags", {}).get("sound") for m in _moves(s)):
                out.append((s.species, s.item, "holder has no sound-based move"))
    return out


def bring_rates(team, brought: dict[str, int], games: int) -> dict[str, float]:
    """species -> share of games it was brought (brought: poke-env species id -> count)."""
    return {s.species: (brought.get(to_id(s.species), 0) / games if games else 0.0) for s in team.sets}


def dead_slots(team, brought: dict[str, int], games: int, threshold: float = 0.10, min_games: int = 24) -> list[int]:
    """Indices of members brought in fewer than `threshold` of the games (needs `min_games` to judge)."""
    if threshold <= 0 or games < min_games:
        return []
    rates = bring_rates(team, brought, games)
    return [i for i, s in enumerate(team.sets) if rates[s.species] < threshold]
