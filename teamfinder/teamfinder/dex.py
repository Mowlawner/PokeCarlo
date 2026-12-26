"""Format-specific game data, taken from Showdown itself (never hand-maintained).

`Dex.load(format_id)` asks the node bridge for species/items/moves/learnsets and the
format's rules, and caches the result per (format, Showdown revision).
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from . import showdown

STAT_IDS = ("hp", "atk", "def", "spa", "spd", "spe")
DEX_SCHEMA = 3   # bump when tools/bridge.js changes what `dex` returns


def to_id(name: str | None) -> str:
    return re.sub(r"[^a-z0-9]", "", (name or "").lower())


@dataclass(frozen=True)
class FormatInfo:
    id: str
    name: str
    game_type: str          # "doubles" | "singles"
    picked_team_size: int   # bring N (4 doubles / 3 singles under Flat Rules)
    team_size: int
    level: int
    stat_point_total: int   # 66 in Champions
    stat_point_max: int     # 32 in Champions
    item_clause: int | None
    species_clause: bool

    @property
    def doubles(self) -> bool:
        return self.game_type == "doubles"


class Dex:
    def __init__(self, raw: dict):
        f = raw["format"]
        self.format = FormatInfo(
            id=f["id"], name=f["name"], game_type=f["gameType"],
            picked_team_size=f["pickedTeamSize"] or f["maxTeamSize"], team_size=f["maxTeamSize"],
            level=f["adjustLevel"] or 50, stat_point_total=f["evLimit"],
            stat_point_max=32 if f["statPoints"] else 252,
            item_clause=f["itemClause"], species_clause=f["speciesClause"],
        )
        self.species: dict[str, dict] = raw["species"]
        self.items: dict[str, dict] = raw["items"]
        self.moves: dict[str, dict] = raw["moves"]
        self.abilities: dict[str, dict] = raw["abilities"]
        self.natures: dict[str, dict] = raw["natures"]
        self.types: dict[str, dict[str, int]] = raw["types"]   # defender type -> attack type -> code
        self._learnsets = {k: frozenset(v["learnset"]) for k, v in self.species.items()}
        # stone id -> (out-of-battle species name, mega forme name)
        self.stone_to_mega: dict[str, tuple[str, str]] = {}
        for item in self.items.values():
            for base, mega in (item["megaStone"] or {}).items():
                mega_sp = self.species.get(to_id(mega))
                if mega_sp:
                    self.stone_to_mega[item["id"]] = (mega_sp["outOfBattle"], mega_sp["name"])

    # ---- loading
    @classmethod
    def load(cls, format_id: str, cache_dir: Path = showdown.CACHE_DIR) -> "Dex":
        return _load_cached(format_id, str(cache_dir))

    # ---- lookups
    def get_species(self, name: str) -> dict:
        sp = self.species.get(to_id(name))
        if sp is None:
            raise KeyError(f"Unknown species {name!r} in {self.format.id}")
        return sp

    def species_name(self, name: str) -> str:
        return self.get_species(name)["name"]

    def item_name(self, item_id: str) -> str:
        it = self.items.get(to_id(item_id))
        return it["name"] if it else item_id

    def move_name(self, move_id: str) -> str:
        mv = self.moves.get(to_id(move_id))
        return mv["name"] if mv else move_id

    def ability_name(self, ability_id: str) -> str:
        ab = self.abilities.get(to_id(ability_id))
        return ab["name"] if ab else ability_id

    def learnset(self, species: str) -> frozenset[str]:
        return self._learnsets.get(to_id(species), frozenset())

    def can_learn(self, species: str, move: str) -> bool:
        return to_id(move) in self._learnsets.get(to_id(species), frozenset())

    def is_mega_stone(self, item: str | None) -> bool:
        return to_id(item) in self.stone_to_mega

    def mega_forme(self, species: str, item: str | None) -> str | None:
        """The Mega forme `species` turns into when holding `item`, if any."""
        hit = self.stone_to_mega.get(to_id(item))
        if hit and to_id(hit[0]) == to_id(species):
            return hit[1]
        return None

    def out_of_battle(self, forme: str) -> str:
        """Team-sheet species for a (possibly battle-only) forme: Tyranitar-Mega -> Tyranitar,
        Floette-Mega -> Floette-Eternal."""
        return self.get_species(forme)["outOfBattle"]

    def base_species(self, forme: str) -> str:
        """Species-clause identity (Showdown's baseSpecies)."""
        return self.get_species(forme)["baseSpecies"]

    def item_banned(self, item: str) -> bool:
        it = self.items.get(to_id(item))
        return it is None or it["banned"]


@cache
def _load_cached(format_id: str, cache_dir: str) -> Dex:
    rev = showdown.showdown_revision()
    path = Path(cache_dir) / f"dex-{format_id}-{rev}-v{DEX_SCHEMA}.json"
    if path.exists():
        raw = json.loads(path.read_text(encoding="utf-8"))
    else:
        raw = showdown.bridge().call("dex", format=format_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(raw), encoding="utf-8")
    return Dex(raw)
