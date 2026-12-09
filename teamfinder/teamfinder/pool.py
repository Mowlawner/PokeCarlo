"""Candidate pools built from usage stats + format data + constraints.

A Candidate is one Smogon stats entry, i.e. one battle forme. "Tyranitar" and
"Tyranitar-Mega" are separate candidates sharing a species-clause identity, so a team
can hold any number of Mega candidates (only one may Mega Evolve per battle - that is
the bot's decision, not the pool's).

Mega mapping: the stats key Megas by forme ("Charizard-Mega-Y"), with the stone as a
100% item and the *Mega's* ability. The team sheet needs the out-of-battle species
(Charizard; Floette-Eternal for Floette-Mega), the stone, and the base forme's
ability, which the Mega entry does not record. That comes from the base forme's own
stats entry when present, else the dex's first ability.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

from .constraints import NO_CONSTRAINTS, Constraints, MemberInfo
from .dex import Dex, to_id
from .stats import Spread, SpeciesUsage, UsageStats


@dataclass
class Candidate:
    forme: str                       # Smogon/battle forme, e.g. "Tyranitar-Mega"
    species: str                     # team-sheet species, e.g. "Tyranitar"
    base_species: str                # species-clause identity
    mega_stone: str | None           # required item for Mega candidates
    types: tuple[str, ...]           # battle forme types
    base_types: tuple[str, ...]      # team-sheet forme types
    usage: float
    rank: int                        # 1 = most used forme
    species_rank: int                # rank of base species by summed forme usage
    abilities: dict[str, float]      # team-sheet ability name -> prob
    items: dict[str | None, float]   # item name (None = no item) -> prob, renormalised
    moves: dict[str, float]          # move name -> P(in moveset), legal moves only
    spreads: dict[Spread, float]     # legal spreads, renormalised
    teammates: dict[str, float]      # forme -> P(teammate | this)
    ability_source: str = "stats"    # "stats" | "base-forme stats" | "dex default"
    data: SpeciesUsage | None = field(default=None, repr=False)

    @property
    def is_mega(self) -> bool:
        return self.mega_stone is not None


def _renorm(d: dict) -> dict:
    tot = sum(d.values())
    return {k: v / tot for k, v in d.items()} if tot > 0 else {}


def _make_candidate(u: SpeciesUsage, stats: UsageStats, dex: Dex, cons: Constraints,
                    rank: int, species_rank: int) -> tuple[Candidate | None, str]:
    sp = dex.species.get(to_id(u.name))
    if sp is None:
        return None, "unknown to this format's dex"
    team_sp = dex.get_species(sp["outOfBattle"])
    is_mega = bool(sp["isMega"])
    stone = sp["requiredItem"] if is_mega else None
    if sp["banned"] or team_sp["banned"]:
        return None, "banned in format"
    if stone and dex.item_banned(stone):
        return None, f"stone {stone} banned in format"

    banned_items = {to_id(i) for i in cons.banned_items}
    banned_moves = {to_id(m) for m in cons.banned_moves}

    # abilities (team-sheet forme)
    legal_abils = {to_id(a): a for a in team_sp["abilities"]}
    src_usage, ability_source = u, "stats"
    if is_mega or sp["battleOnly"]:
        src_usage = stats.get(team_sp["name"])
        ability_source = "base-forme stats" if src_usage else "dex default"
    abilities = {}
    if src_usage:
        abilities = {legal_abils[a]: p for a, p in src_usage.abilities.items() if a in legal_abils}
    if not abilities:
        abilities, ability_source = {team_sp["abilities"][0]: 1.0}, "dex default"
    abilities = _renorm(abilities)

    # items
    if stone:
        items: dict[str | None, float] = {stone: 1.0}
    else:
        items = {}
        for iid, p in u.items.items():
            if iid == "nothing":
                items[None] = items.get(None, 0.0) + p
                continue
            it = dex.items.get(iid)
            if it is None or it["banned"] or iid in banned_items or dex.is_mega_stone(iid):
                continue   # unknown/banned, or a stone this forme can't use
            items[it["name"]] = items.get(it["name"], 0.0) + p
        items = _renorm(items) or {None: 1.0}

    moves = {}
    for mid, p in u.moves.items():
        mv = dex.moves.get(mid)
        if mv is None or mv["banned"] or mid in banned_moves or not dex.can_learn(team_sp["name"], mid):
            continue
        moves[mv["name"]] = p

    fmt = dex.format
    spreads = _renorm({s: p for s, p in u.spreads.items()
                       if to_id(s.nature) in dex.natures and len(s.evs) == 6
                       and max(s.evs) <= fmt.stat_point_max and sum(s.evs) <= fmt.stat_point_total})

    return Candidate(
        forme=sp["name"], species=team_sp["name"], base_species=sp["baseSpecies"], mega_stone=stone,
        types=tuple(sp["types"]), base_types=tuple(team_sp["types"]), usage=u.usage, rank=rank,
        species_rank=species_rank, abilities=abilities, items=items, moves=moves, spreads=spreads,
        teammates=dict(u.teammates), ability_source=ability_source, data=u,
    ), ""


@dataclass
class CandidatePool:
    stats: UsageStats
    dex: Dex
    constraints: Constraints
    candidates: dict[str, Candidate]            # forme -> candidate (kept)
    dropped: list[tuple[str, str]]              # (forme, reason)
    excluded_top: frozenset[str]                # base-species ids removed by exclude_top_n
    species_usage: dict[str, float]             # base species -> summed usage

    @classmethod
    def build(cls, stats: UsageStats, dex: Dex, constraints: Constraints = NO_CONSTRAINTS) -> "CandidatePool":
        # species-level usage: a team holds at most one forme of a species, so forme shares add
        species_usage: dict[str, float] = defaultdict(float)
        base_of: dict[str, str] = {}
        for u in stats.ranked():
            sp = dex.species.get(to_id(u.name))
            base = sp["baseSpecies"] if sp else u.name
            base_of[u.name] = base
            species_usage[base] += u.usage
        species_order = sorted(species_usage, key=lambda b: -species_usage[b])
        species_rank = {b: i + 1 for i, b in enumerate(species_order)}
        mandatory = constraints.mandatory_species()
        excluded_top = frozenset(to_id(b) for b in species_order[: constraints.exclude_top_n])

        kept: dict[str, Candidate] = {}
        dropped: list[tuple[str, str]] = []
        for rank, u in enumerate(stats.ranked(), 1):
            cand, why = _make_candidate(u, stats, dex, constraints, rank, species_rank[base_of[u.name]])
            if cand is None:
                dropped.append((u.name, why))
                continue
            probs = constraints.allows_candidate(cand, excluded_top)
            if probs:
                dropped.append((u.name, "; ".join(probs)))
                continue
            kept[cand.forme] = cand

        missing = [m for m in mandatory
                   if not any(MemberInfo.of_candidate(c).matches(m) for c in kept.values())]
        # build-around full sets don't need usage data; bare species names do
        set_species = {to_id(s.species) for s in constraints.build_around_sets}
        missing = [m for m in missing if m not in set_species]
        if missing:
            raise ValueError(f"required species {missing} not in the candidate pool "
                             f"(no usage data or filtered); supply full sets via build_around")
        return cls(stats, dex, constraints, kept, dropped, excluded_top, dict(species_usage))

    # ---- queries
    def __len__(self) -> int:
        return len(self.candidates)

    def __iter__(self):
        return iter(self.candidates.values())

    def __getitem__(self, forme: str) -> Candidate:
        return self.candidates[forme]

    def megas(self) -> list[Candidate]:
        return [c for c in self if c.is_mega]

    def formes_of(self, base_species: str) -> list[Candidate]:
        return [c for c in self if to_id(c.base_species) == to_id(base_species)]

    def teammate_weights(self, forme: str, exclude_bases: set[str] = frozenset()) -> dict[str, float]:
        """P(partner | forme) restricted to this pool and renormalised. Formes whose base species
        is in `exclude_bases` (species clause) are dropped."""
        c = self.candidates[forme]
        w = {t: p for t, p in c.teammates.items()
             if t in self.candidates and to_id(self.candidates[t].base_species) not in exclude_bases}
        return _renorm(w)

    def usage_weights(self) -> dict[str, float]:
        return _renorm({c.forme: c.usage for c in self})
