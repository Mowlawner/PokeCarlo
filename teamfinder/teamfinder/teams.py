"""Pokémon sets, teams, and the single multi-team file (`my_teams.txt`).

Spreads are stored as Champions *stat points* (0-32 per stat, 66 total), which is
also what Showdown's Champions mod reads from the `EVs:` line. Sets imported in the
classic 0-252 EV scale are converted exactly (see `ev_to_stat_points`).
"""

from __future__ import annotations

import re
import warnings
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import TYPE_CHECKING, Iterable

if TYPE_CHECKING:
    from .dex import Dex

STATS = ("hp", "atk", "def", "spa", "spd", "spe")
STAT_LABELS = {"hp": "HP", "atk": "Atk", "def": "Def", "spa": "SpA", "spd": "SpD", "spe": "Spe"}
_LABEL_TO_STAT = {v.lower(): k for k, v in STAT_LABELS.items()}
SP_MAX, SP_TOTAL = 32, 66


def ev_to_stat_points(ev: int) -> int:
    """Stat points giving the same level-50 stat as `ev` classic EVs (IV 31).

    Mainline L50: floor((2B + 31 + floor(EV/4)) / 2) + 5; Champions: B + 20 + SP.
    These agree iff floor(EV/4) in {2SP-1, 2SP}, hence SP = (floor(EV/4) + 1) // 2.
    """
    return min((ev // 4 + 1) // 2, SP_MAX)


def _id(s: str | None) -> str:
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


class ScaleWarning(UserWarning):
    pass


@dataclass(frozen=True)
class PokemonSet:
    species: str                      # team-sheet species (base forme for Megas)
    moves: tuple[str, ...]
    ability: str | None = None
    item: str | None = None
    nature: str = "Serious"
    evs: tuple[int, ...] = (0, 0, 0, 0, 0, 0)   # stat points, HP/Atk/Def/SpA/SpD/Spe
    ivs: tuple[int, ...] = (31, 31, 31, 31, 31, 31)
    level: int = 50
    name: str | None = None           # nickname
    gender: str | None = None         # "M" | "F" | None
    shiny: bool = False

    def __post_init__(self):
        if len(self.evs) != 6 or len(self.ivs) != 6:
            raise ValueError("evs/ivs must have 6 entries")
        object.__setattr__(self, "moves", tuple(self.moves))

    # identity used for caching: cosmetic fields excluded, moves order-insensitive
    def key(self) -> tuple:
        return (_id(self.species), _id(self.item), _id(self.ability), _id(self.nature),
                tuple(sorted(_id(m) for m in self.moves)), self.evs, self.ivs, self.level)

    @property
    def sp_total(self) -> int:
        return sum(self.evs)

    def mega_forme(self, dex: "Dex") -> str | None:
        return dex.mega_forme(self.species, self.item)

    def to_showdown(self) -> str:
        # ASCII apostrophe: poke-env's team parser turns the typographic one (Sirfetch’d) into U+FFFD and then
        # fails to find the species; Showdown matches on ids, so either spelling validates
        species = self.species.replace("’", "'")
        head = f"{self.name} ({species})" if self.name and self.name != self.species else species
        if self.gender:
            head += f" ({self.gender})"
        if self.item:
            head += f" @ {self.item}"
        lines = [head]
        if self.ability:
            lines.append(f"Ability: {self.ability}")
        if self.level != 100:
            lines.append(f"Level: {self.level}")
        if self.shiny:
            lines.append("Shiny: Yes")
        evs = [f"{v} {STAT_LABELS[s]}" for s, v in zip(STATS, self.evs) if v]
        if evs:
            lines.append("EVs: " + " / ".join(evs))
        lines.append(f"{self.nature} Nature")
        ivs = [f"{v} {STAT_LABELS[s]}" for s, v in zip(STATS, self.ivs) if v != 31]
        if ivs:
            lines.append("IVs: " + " / ".join(ivs))
        lines += [f"- {m}" for m in self.moves]
        return "\n".join(lines)


@dataclass(frozen=True)
class Team:
    sets: tuple[PokemonSet, ...]
    name: str = ""
    format: str | None = None          # e.g. gen9championsvgc2026regmc
    folder: str | None = None

    def __post_init__(self):
        object.__setattr__(self, "sets", tuple(self.sets))

    def key(self) -> tuple:
        """Order-insensitive identity (team order only matters for previews, not strength)."""
        return tuple(sorted(s.key() for s in self.sets))

    @property
    def species(self) -> list[str]:
        return [s.species for s in self.sets]

    def megas(self, dex: "Dex") -> list[str]:
        return [m for s in self.sets if (m := s.mega_forme(dex))]

    def to_showdown(self) -> str:
        return "\n\n".join(s.to_showdown() for s in self.sets) + "\n"

    def header(self) -> str:
        label = f"{self.folder}/{self.name}" if self.folder else self.name
        fmt = f"[{self.format}] " if self.format else ""
        return f"=== {fmt}{label} ==="

    def with_set(self, index: int, new: PokemonSet) -> "Team":
        sets = list(self.sets)
        sets[index] = new
        return replace(self, sets=tuple(sets))


# --- parsing ------------------------------------------------------------------

_HEAD_RE = re.compile(r"^(?P<body>.*?)(?:\s+@\s+(?P<item>.+))?$")
_GENDER_RE = re.compile(r"\s+\((M|F)\)$")
_NICK_RE = re.compile(r"^(?P<nick>.*)\s+\((?P<species>[^()]+)\)$")
_STATS_RE = re.compile(r"(\d+)\s+(HP|Atk|Def|SpA|SpD|Spe)", re.I)


def _parse_stats(text: str, default: int) -> list[int]:
    vals = dict.fromkeys(STATS, default)
    for num, label in _STATS_RE.findall(text):
        vals[_LABEL_TO_STAT[label.lower()]] = int(num)
    return [vals[s] for s in STATS]


def parse_set(block: str, *, scale: str = "auto") -> PokemonSet:
    """Parse one Showdown export block.

    scale: "sp" (stat points), "ev" (classic 0-252, converted), or "auto" (EV scale iff
    any value > 32 or the total > 66).
    """
    lines = [ln.strip() for ln in block.strip().splitlines() if ln.strip()]
    if not lines:
        raise ValueError("empty set")
    m = _HEAD_RE.match(lines[0])
    body, item = m.group("body").strip(), (m.group("item") or "").strip() or None
    gender = None
    if g := _GENDER_RE.search(body):
        gender, body = g.group(1), body[: g.start()].strip()
    nick = None
    if n := _NICK_RE.match(body):
        nick, body = n.group("nick").strip(), n.group("species").strip()
    species = body

    ability, level, nature, shiny = None, 50, "Serious", False
    evs, ivs, moves = [0] * 6, [31] * 6, []
    raw_ev_line = None
    for ln in lines[1:]:
        low = ln.lower()
        if ln.startswith("-"):
            moves.append(ln[1:].strip())
        elif low.startswith("ability:"):
            ability = ln.split(":", 1)[1].strip()
        elif low.startswith("level:"):
            level = int(ln.split(":", 1)[1])
        elif low.startswith("evs:"):
            raw_ev_line = ln
            evs = _parse_stats(ln.split(":", 1)[1], 0)
        elif low.startswith("ivs:"):
            ivs = _parse_stats(ln.split(":", 1)[1], 31)
        elif low.startswith("shiny:"):
            shiny = "yes" in low
        elif low.endswith(" nature"):
            nature = ln[: -len(" nature")].strip()
        # Tera Type / Happiness / Pokeball / Gigantamax lines are irrelevant in Champions

    is_ev_scale = scale == "ev" or (scale == "auto" and (max(evs) > SP_MAX or sum(evs) > SP_TOTAL))
    if is_ev_scale:
        converted = [ev_to_stat_points(e) for e in evs]
        msg = f"{species}: converted 0-252 EVs {raw_ev_line!r} to stat points {converted}"
        near_max = [STAT_LABELS[s] for s, e in zip(STATS, evs) if 236 <= e < 252]
        if near_max:
            msg += f" ({', '.join(near_max)} below 252 EVs give 31 points, not 32)"
        if sum(converted) > SP_TOTAL:
            msg += f"; total {sum(converted)} exceeds {SP_TOTAL}"
        warnings.warn(msg, ScaleWarning, stacklevel=2)
        evs = converted
    return PokemonSet(species=species, moves=tuple(moves), ability=ability, item=item,
                      nature=nature, evs=tuple(evs), ivs=tuple(ivs), level=level,
                      name=nick, gender=gender, shiny=shiny)


def parse_team(text: str, *, name: str = "", format: str | None = None,
               folder: str | None = None, scale: str = "auto") -> Team:
    blocks = [b for b in re.split(r"\n\s*\n", text.strip()) if b.strip()]
    return Team(sets=tuple(parse_set(b, scale=scale) for b in blocks), name=name,
                format=format, folder=folder)


# --- the multi-team file ------------------------------------------------------

_HEADER_RE = re.compile(r"^===\s*(?:\[(?P<fmt>[^\]]+)\]\s*)?(?P<label>.*?)\s*===\s*$")


def parse_team_file(text: str, *, scale: str = "auto") -> list[Team]:
    """Parse Showdown's multi-team backup format: `=== [format] Folder/Name ===` headers."""
    teams: list[Team] = []
    current: dict | None = None
    buf: list[str] = []

    def flush():
        if current is not None and "".join(buf).strip():
            teams.append(parse_team("\n".join(buf), scale=scale, **current))

    for line in text.splitlines():
        if h := _HEADER_RE.match(line.strip()):
            flush()
            label = h.group("label")
            folder, _, name = label.rpartition("/")
            current = {"name": name.strip(), "format": h.group("fmt"), "folder": folder.strip() or None}
            buf = []
        else:
            buf.append(line)
    if current is None and "".join(buf).strip():   # a bare single-team export
        current = {"name": "", "format": None, "folder": None}
    flush()
    return teams


def format_team_file(teams: Iterable[Team]) -> str:
    return "\n".join(f"{t.header()}\n\n{t.to_showdown()}" for t in teams)


@dataclass
class TeamFile:
    """`my_teams.txt`: every team lives in this one file."""

    path: Path
    teams: list[Team] = field(default_factory=list)

    @classmethod
    def load(cls, path: str | Path) -> "TeamFile":
        p = Path(path)
        return cls(p, parse_team_file(p.read_text(encoding="utf-8")) if p.exists() else [])

    def get(self, name: str) -> Team:
        if "/" in name:        # "Folder/Name" disambiguates teams with the same name in different folders
            folder, _, short = name.rpartition("/")
            hits = [t for t in self.teams if t.name.lower() == short.lower() and (t.folder or "").lower() == folder.lower()]
        else:
            hits = [t for t in self.teams if t.name.lower() == name.lower()]
        if not hits:
            raise KeyError(f"No team named {name!r} in {self.path} (have: {[t.name for t in self.teams]})")
        if len(hits) > 1:
            raise KeyError(f"Ambiguous team name {name!r} in {self.path}")
        return hits[0]

    def upsert(self, team: Team) -> None:
        for i, t in enumerate(self.teams):
            if t.name == team.name and t.folder == team.folder:
                self.teams[i] = team
                return
        self.teams.append(team)

    def save(self) -> None:
        self.path.write_text(format_team_file(self.teams), encoding="utf-8")

    def append(self, teams: list[Team]) -> None:
        """Append teams to the end of the file without rewriting what's already there."""
        existing = self.path.read_text(encoding="utf-8") if self.path.exists() else ""
        sep = "" if not existing or existing.endswith("\n\n") else ("\n" if existing.endswith("\n") else "\n\n")
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(sep + format_team_file(teams))
        self.teams.extend(teams)
