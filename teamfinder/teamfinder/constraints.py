"""Composable search constraints ("modes").

One `Constraints` value drives both
  * pool filtering   - `allows_candidate()` (used when building the candidate pool), and
  * team validation  - `check_team()` (used by generator, mutator and optimizer alike).
Format legality itself (learnsets, bans, clauses) is Showdown's job; see
`showdown.validate_teams`. Mega count is never capped; `min_megas` is a floor.

Species names match by forme or by base species: "Tyranitar" matches Tyranitar and
Tyranitar-Mega, while "Tyranitar-Mega" matches only the Mega.
"""

from __future__ import annotations

from dataclasses import dataclass, fields
from typing import TYPE_CHECKING, Iterable

from .dex import Dex, to_id
from .teams import PokemonSet, Team, parse_set

if TYPE_CHECKING:
    from .pool import Candidate

TYPE_FORMES = ("base", "battle", "both", "either")
TYPE_MATCHES = ("any", "all")


class ConstraintError(ValueError):
    pass


def _ids(xs: Iterable[str]) -> frozenset[str]:
    return frozenset(to_id(x) for x in xs)


@dataclass(frozen=True)
class MemberInfo:
    """What constraints need to know about one team member."""
    forme: str              # battle forme (Mega forme if holding its stone)
    species: str            # team-sheet species
    base_species: str       # species-clause identity
    base_types: tuple[str, ...]
    battle_types: tuple[str, ...]
    is_mega: bool

    @classmethod
    def of_set(cls, s: PokemonSet, dex: Dex) -> "MemberInfo":
        sp = dex.get_species(s.species)
        forme = dex.mega_forme(s.species, s.item) or sp["name"]
        fsp = dex.get_species(forme)
        return cls(forme, sp["name"], sp["baseSpecies"], tuple(sp["types"]), tuple(fsp["types"]),
                   forme != sp["name"])

    @classmethod
    def of_candidate(cls, c: "Candidate") -> "MemberInfo":
        return cls(c.forme, c.species, c.base_species, c.base_types, c.types, c.is_mega)

    def matches(self, name_id: str) -> bool:
        return name_id in (to_id(self.forme), to_id(self.species), to_id(self.base_species))


@dataclass(frozen=True)
class Constraints:
    exclude_top_n: int = 0                       # drop the N most-used species (candidates only)
    exclude_rank: str = "smogon"                 # which usage ranks them: "smogon" (the stats source) | "pikalytics"
    allowed_types: frozenset[str] = frozenset()  # empty = any type
    type_forme: str = "base"                     # which forme the type check looks at
    type_match: str = "any"                      # any: >=1 allowed type; all: only allowed types
    build_around: tuple[str | PokemonSet, ...] = ()
    banned_species: frozenset[str] = frozenset()
    required_species: frozenset[str] = frozenset()
    banned_items: frozenset[str] = frozenset()
    required_items: frozenset[str] = frozenset()
    banned_moves: frozenset[str] = frozenset()
    required_moves: frozenset[str] = frozenset()
    min_megas: int = 0
    min_usage: float = 0.0                       # drop candidates below this usage share

    def __post_init__(self):
        if self.type_forme not in TYPE_FORMES:
            raise ConstraintError(f"type_forme must be one of {TYPE_FORMES}")
        if self.type_match not in TYPE_MATCHES:
            raise ConstraintError(f"type_match must be one of {TYPE_MATCHES}")
        if self.exclude_rank not in ("smogon", "pikalytics"):
            raise ConstraintError("exclude_rank must be 'smogon' or 'pikalytics'")
        if self.exclude_top_n < 0 or self.min_megas < 0:
            raise ConstraintError("exclude_top_n and min_megas must be >= 0")
        if self.min_megas > 6:
            raise ConstraintError("min_megas cannot exceed 6")
        for f in fields(self):
            v = getattr(self, f.name)
            if isinstance(v, (set, list, tuple)) and f.type.startswith("frozenset"):
                object.__setattr__(self, f.name, frozenset(v))
        bt = tuple(parse_set(b) if isinstance(b, str) and "\n" in b else b for b in self.build_around)
        object.__setattr__(self, "build_around", bt)
        object.__setattr__(self, "allowed_types", frozenset(t.capitalize() for t in self.allowed_types))

    # ---- composition
    def merge(self, other: "Constraints") -> "Constraints":
        """Combine two constraint sets; the result is at least as strict as both."""
        def u(a, b):
            return frozenset(a) | frozenset(b)
        types = (self.allowed_types & other.allowed_types if self.allowed_types and other.allowed_types
                 else self.allowed_types or other.allowed_types)
        return Constraints(
            exclude_top_n=max(self.exclude_top_n, other.exclude_top_n), allowed_types=types,
            exclude_rank="pikalytics" if "pikalytics" in (self.exclude_rank, other.exclude_rank) else "smogon",
            type_forme=other.type_forme if other.allowed_types else self.type_forme,
            type_match=other.type_match if other.allowed_types else self.type_match,
            build_around=self.build_around + other.build_around,
            banned_species=u(self.banned_species, other.banned_species),
            required_species=u(self.required_species, other.required_species),
            banned_items=u(self.banned_items, other.banned_items),
            required_items=u(self.required_items, other.required_items),
            banned_moves=u(self.banned_moves, other.banned_moves),
            required_moves=u(self.required_moves, other.required_moves),
            min_megas=max(self.min_megas, other.min_megas),
            min_usage=max(self.min_usage, other.min_usage),
        )

    # ---- derived
    @property
    def build_around_species(self) -> list[str]:
        return [b.species if isinstance(b, PokemonSet) else b for b in self.build_around]

    @property
    def build_around_sets(self) -> list[PokemonSet]:
        return [b for b in self.build_around if isinstance(b, PokemonSet)]

    def mandatory_species(self) -> frozenset[str]:
        """Species ids every team must contain (exempt from exclude_top_n)."""
        return _ids(self.build_around_species) | _ids(self.required_species)

    def types_ok(self, m: MemberInfo) -> bool:
        if not self.allowed_types:
            return True

        def ok(types: tuple[str, ...]) -> bool:
            hits = [t in self.allowed_types for t in types]
            return all(hits) if self.type_match == "all" else any(hits)

        base, battle = ok(m.base_types), ok(m.battle_types)
        return {"base": base, "battle": battle, "both": base and battle, "either": base or battle}[self.type_forme]

    def _is_mandatory(self, m: MemberInfo) -> bool:
        return any(m.matches(x) for x in self.mandatory_species())

    def member_problems(self, m: MemberInfo, excluded_top: frozenset[str] = frozenset()) -> list[str]:
        """Problems for one member, excluding team-level requirements."""
        probs = []
        if any(m.matches(x) for x in _ids(self.banned_species)):
            probs.append(f"{m.forme} is banned")
        if not self.types_ok(m):
            probs.append(f"{m.forme} fails allowed_types {sorted(self.allowed_types)} ({self.type_forme} forme)")
        if to_id(m.base_species) in excluded_top and not self._is_mandatory(m):
            probs.append(f"{m.forme} is in the excluded top-{self.exclude_top_n}")
        return probs

    def allows_candidate(self, c: "Candidate", excluded_top: frozenset[str] = frozenset()) -> list[str]:
        """Reasons the candidate is filtered out of the pool ([] = kept)."""
        m = MemberInfo.of_candidate(c)
        probs = self.member_problems(m, excluded_top)
        if c.mega_stone and to_id(c.mega_stone) in _ids(self.banned_items):
            probs.append(f"{c.forme} needs banned item {c.mega_stone}")
        if c.usage < self.min_usage and not self._is_mandatory(m):
            probs.append(f"{c.forme} usage {c.usage:.4f} < min_usage")
        return probs

    def check_team(self, team: Team, dex: Dex, excluded_top: frozenset[str] = frozenset()) -> list[str]:
        """All constraint violations for a full team ([] = valid). Includes clause checks so
        the optimizer can reject cheaply before calling Showdown's validator."""
        fmt = dex.format
        probs: list[str] = []
        if len(team.sets) != fmt.team_size:
            probs.append(f"team has {len(team.sets)} members, format needs {fmt.team_size}")
        members = [MemberInfo.of_set(s, dex) for s in team.sets]
        if fmt.species_clause:
            bases = [to_id(m.base_species) for m in members]
            if len(set(bases)) != len(bases):
                probs.append("species clause: duplicate species")
        if fmt.item_clause:
            items = [to_id(s.item) for s in team.sets if s.item]
            if len(set(items)) != len(items):
                probs.append("item clause: duplicate items")
        for s, m in zip(team.sets, members):
            probs += self.member_problems(m, excluded_top)
            if s.item and to_id(s.item) in _ids(self.banned_items):
                probs.append(f"{s.species} holds banned item {s.item}")
            for mv in s.moves:
                if to_id(mv) in _ids(self.banned_moves):
                    probs.append(f"{s.species} uses banned move {mv}")
            if max(s.evs) > fmt.stat_point_max or sum(s.evs) > fmt.stat_point_total:
                probs.append(f"{s.species} spread {s.evs} exceeds {fmt.stat_point_max}/{fmt.stat_point_total}")
        for req in self.mandatory_species():
            if not any(m.matches(req) for m in members):
                probs.append(f"missing required species {req}")
        keys = {s.key() for s in team.sets}
        for b in self.build_around_sets:
            if b.key() not in keys:
                probs.append(f"missing build-around set {b.species} @ {b.item}")
        held = {to_id(s.item) for s in team.sets}
        for it in _ids(self.required_items) - held:
            probs.append(f"missing required item {it}")
        used = {to_id(mv) for s in team.sets for mv in s.moves}
        for mv in _ids(self.required_moves) - used:
            probs.append(f"missing required move {mv}")
        n_megas = sum(m.is_mega for m in members)
        if n_megas < self.min_megas:
            probs.append(f"only {n_megas} Megas, min_megas={self.min_megas}")
        return probs


NO_CONSTRAINTS = Constraints()


def constraints_from_dict(d: dict) -> Constraints:
    """Build from a plain dict (e.g. parsed TOML/JSON); unknown keys are an error."""
    known = {f.name for f in fields(Constraints)}
    bad = set(d) - known
    if bad:
        raise ConstraintError(f"unknown constraint keys: {sorted(bad)}")
    return Constraints(**{k: (tuple(v) if k == "build_around" else v) for k, v in d.items()})


__all__ = ["Constraints", "ConstraintError", "MemberInfo", "NO_CONSTRAINTS", "constraints_from_dict"]
