"""Sensible sets for species with no usage data, from Showdown's Champions random-battle sets.

`data/random-battles/champions/{doubles-sets,sets}.json` list, per species, a few roles with a movepool and the
abilities a competent set uses (Serperior is Contrary, Virizion is Justified, Roserade is Natural Cure ...). They are
read straight from the pinned Showdown checkout. `prior(forme_id, base_id, doubles)` returns the move/ability/item
weights for the dex-only candidate (`pool.dex_candidate`); the doubles file wins where it has the species, the singles
file fills in the rest (Virizion, for one, only has a singles set), and singles-only moves are dropped for doubles.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from .showdown import SHOWDOWN_DIR

DIR = Path(SHOWDOWN_DIR) / "data" / "random-battles" / "champions"
SINGLES_ONLY = {"stealthrock", "spikes", "toxicspikes", "swagger", "roar", "whirlwind", "sleeptalk", "rest", "stickyweb"}
ROLE_ITEMS = {
    "choice": ("Choice Band", "Choice Specs", "Choice Scarf"),
    "bulky": ("Sitrus Berry", "Leftovers", "Assault Vest", "Rocky Helmet"),
    "offense": ("Life Orb", "Focus Sash", "Sitrus Berry", "Expert Belt"),
    "support": ("Sitrus Berry", "Focus Sash", "Mental Herb", "Leftovers"),
}


@lru_cache(maxsize=2)
def _load(name: str) -> dict:
    p = DIR / name
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def _id(s: str) -> str:
    return "".join(ch for ch in s.lower() if ch.isalnum())


def sets_for(forme_id: str, base_id: str, doubles: bool) -> list[dict]:
    files = ("doubles-sets.json", "sets.json") if doubles else ("sets.json", "doubles-sets.json")
    for fn in files:
        data = _load(fn)
        for key in (forme_id, base_id):
            if key in data and data[key].get("sets"):
                return data[key]["sets"]
    return []


def role_kind(role: str) -> str:
    r = role.lower()
    if "choice" in r:
        return "choice"
    if "bulky" in r:
        return "bulky"
    if "support" in r:
        return "support"
    return "offense"


def prior(forme_id: str, base_id: str, doubles: bool) -> dict | None:
    """{'moves': {name: weight}, 'abilities': {name: w}, 'items': {name: w}, 'roles': [...]} or None."""
    sets = sets_for(forme_id, base_id, doubles)
    if not sets:
        return None
    n = len(sets)
    moves: dict[str, float] = {}
    abilities: dict[str, float] = {}
    items: dict[str, float] = {}
    for s in sets:
        pool = [m for m in s["movepool"] if _id(m) not in SINGLES_ONLY or not doubles]
        w = 0.9 if len(pool) <= 4 else 0.9 * 4 / len(pool) + 0.1
        for m in pool:
            moves[m] = min(0.9, moves.get(m, 0.0) + w / n)
        for a in s.get("abilities", []):
            abilities[a] = abilities.get(a, 0.0) + 1.0 / n / len(s["abilities"])
        for it in ROLE_ITEMS[role_kind(s["role"])]:
            items[it] = items.get(it, 0.0) + 1.0 / n / len(ROLE_ITEMS[role_kind(s["role"])])
    return {"moves": moves, "abilities": abilities, "items": items, "roles": [s["role"] for s in sets]}
