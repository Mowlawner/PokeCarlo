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
    source: str = "stats"            # "stats" (usage data) | "dex" (no usage data: neutral prior)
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


GENERIC_ITEMS = ("Sitrus Berry", "Focus Sash", "Life Orb", "Leftovers", "Choice Scarf", "Assault Vest",
                 "Choice Band", "Choice Specs", "Expert Belt", "Rocky Helmet", "Mental Herb", "Clear Amulet")
PROTECT_LIKE = {"protect", "detect", "spikyshield", "kingsshield", "banefulbunker", "silktrap", "burningbulwark"}


def dex_candidate(dex: Dex, forme_name: str, cons: Constraints = NO_CONSTRAINTS, rb: bool = False) -> Candidate | None:
    """A candidate for a format-legal forme with no usage data: neutral, structured priors. rb=True takes moves, abilities
    and items from Showdown's Champions random-battle sets where the species has one (see rbsets.py); the stat-based
    prior stays as a thin tail so mutations can still explore."""
    sp = dex.species.get(to_id(forme_name))
    if sp is None or sp["banned"]:
        return None
    team_sp = dex.get_species(sp["outOfBattle"])
    if team_sp["banned"]:
        return None
    stone = sp["requiredItem"] if sp["isMega"] else None
    if stone and (dex.item_banned(stone) or to_id(stone) in {to_id(i) for i in cons.banned_items}):
        return None
    banned_items = {to_id(i) for i in cons.banned_items}
    banned_moves = {to_id(m) for m in cons.banned_moves}
    abilities = _renorm({a: 1.0 for a in team_sp["abilities"] if not dex.abilities.get(to_id(a), {}).get("banned")})
    if stone:
        items: dict[str | None, float] = {stone: 1.0}
    else:
        items = _renorm({i: 1.0 for i in GENERIC_ITEMS
                         if not dex.item_banned(i) and to_id(i) not in banned_items}) or {None: 1.0}
    types = set(sp["types"])
    base = sp["baseStats"]
    physical = base["atk"] >= base["spa"]
    raw: dict[str, float] = {}
    for mid in dex.learnset(team_sp["name"]):
        mv = dex.moves.get(mid)
        if not mv or mv["banned"] or mid in banned_moves:
            continue
        if mv["category"] == "Status":
            w = 0.9 if mid == "protect" else 0.25 if mid in ("tailwind", "trickroom", "followme", "ragepowder",
                                                             "helpinghand", "fakeout", "spore", "willowisp",
                                                             "swordsdance", "nastyplot", "calmmind", "dragondance")                 else 0.02
        else:
            bp = mv.get("basePower") or 0
            if bp <= 0:
                continue
            on_side = (mv["category"] == "Physical") == physical
            w = (bp / 100) * (1.5 if mv["type"] in types else 1.0) * (1.0 if on_side else 0.3)
            w *= (mv["accuracy"] / 100) if isinstance(mv.get("accuracy"), int) else 1.0
            flags = mv.get("flags", {})
            self_effect = (mv.get("self") or {}).get("volatileStatus")
            if self_effect == "mustrecharge" or mv.get("mindBlownRecoil") or mv.get("selfdestruct") \
                    or mv.get("ohko") or flags.get("charge") or flags.get("futuremove"):
                w *= 0.1     # recharge, self-damage, self-KO, OHKO, charge turn or delayed hit
            if mid == "fakeout":
                w = 0.4
        raw[mv["name"]] = w
    status = {m for m in raw if dex.moves[to_id(m)]["category"] == "Status"}
    top = max((w for m, w in raw.items() if m not in status), default=1.0)
    scale = 0.9 / top if top else 1.0
    moves = {m: (min(0.9, w) if m in status else min(0.9, w * scale)) for m, w in raw.items()}
    moves = {m: p for m, p in sorted(moves.items(), key=lambda kv: -kv[1]) if p > 0.01}
    rbp = None
    if rb:
        from . import rbsets
        rbp = rbsets.prior(to_id(sp["name"]), to_id(team_sp["name"]), dex.format.doubles)
    if rbp:
        legal = {to_id(m): dex.moves[to_id(m)]["name"] for m in dex.learnset(team_sp["name"]) if to_id(m) in dex.moves
                 and not dex.moves[to_id(m)]["banned"] and to_id(m) not in banned_moves}
        tail = {m: p * 0.15 for m, p in moves.items()}
        top = {legal[to_id(m)]: w for m, w in rbp["moves"].items() if to_id(m) in legal}
        moves = {m: max(top.get(m, 0.0), tail.get(m, 0.0)) for m in set(top) | set(tail)}
        moves = {m: p for m, p in sorted(moves.items(), key=lambda kv: -kv[1]) if p > 0.01}
        ab = {a: w for a, w in rbp["abilities"].items() if a in team_sp["abilities"]}
        if ab:
            abilities = _renorm(ab)
        if not stone:
            it = {i: w for i, w in rbp["items"].items() if not dex.item_banned(i) and to_id(i) not in banned_items}
            if it:
                items = _renorm(it)
        dmg = [m for m in top if dex.moves[to_id(m)]["category"] != "Status"]
        phys = sum(dex.moves[to_id(m)]["category"] == "Physical" for m in dmg)
        if dmg:
            physical = phys * 2 >= len(dmg)
    atk_nat = "Adamant" if physical else "Modest"
    spe_nat = "Jolly" if physical else "Timid"
    off = (0, 32, 0, 0, 0, 32) if physical else (0, 0, 0, 32, 0, 32)
    spreads = {Spread(spe_nat, (2,) + off[1:]): 0.4, Spread(atk_nat, (2,) + off[1:]): 0.3,
               Spread(atk_nat, (32, 32, 0, 0, 2, 0) if physical else (32, 0, 0, 32, 2, 0)): 0.3}
    return Candidate(
        forme=sp["name"], species=team_sp["name"], base_species=sp["baseSpecies"], mega_stone=stone,
        types=tuple(sp["types"]), base_types=tuple(team_sp["types"]), usage=0.0, rank=10_000,
        species_rank=10_000, abilities=abilities, items=items, moves=moves, spreads=spreads, teammates={},
        ability_source="dex default", source="dex",
    )


def dex_formes(dex: Dex) -> list[str]:
    """Team-buildable formes in the format: regular formes plus Megas (not other battle-only formes)."""
    return [s["name"] for s in dex.species.values()
            if not s["banned"] and (not s["battleOnly"] or s["isMega"]) and not s["isNonstandard"]]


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
    def build(cls, stats: UsageStats, dex: Dex, constraints: Constraints = NO_CONSTRAINTS,
              include_unused: bool = False, rank_stats: UsageStats | None = None,
              rb_sets: bool = False, usage_free: bool = False) -> "CandidatePool":
        """include_unused: also add format-legal formes with no usage data (neutral priors, usage 0;
        reachable only through prior-free mutations or constraints).
        rank_stats: rank species for `exclude_top_n` by these stats instead (e.g. the hybrid Pikalytics M-D source).
        usage_free: ignore the usage data entirely; every format-legal forme gets a dex candidate (neutral priors, or
        Showdown's random-battle sets with rb_sets), so nothing about a candidate depends on usage."""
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
        if rank_stats is not None and constraints.exclude_top_n:
            rank_usage: dict[str, float] = defaultdict(float)
            for u in rank_stats.ranked():
                sp = dex.species.get(to_id(u.name))
                rank_usage[sp["baseSpecies"] if sp else u.name] += u.usage
            species_order = sorted(rank_usage, key=lambda b: -rank_usage[b])
        excluded_top = frozenset(to_id(b) for b in species_order[: constraints.exclude_top_n])

        kept: dict[str, Candidate] = {}
        dropped: list[tuple[str, str]] = []
        for rank, u in enumerate(() if usage_free else stats.ranked(), 1):
            cand, why = _make_candidate(u, stats, dex, constraints, rank, species_rank[base_of[u.name]])
            if cand is None:
                dropped.append((u.name, why))
                continue
            probs = constraints.allows_candidate(cand, excluded_top)
            if probs:
                dropped.append((u.name, "; ".join(probs)))
                continue
            kept[cand.forme] = cand

        seen_formes = {to_id(c.forme) for c in kept.values()} | {to_id(f) for f, _ in dropped}
        extra = [f for f in dex_formes(dex) if to_id(f) not in seen_formes] if include_unused or usage_free else []
        # mandatory species with no usage data still get a (dex-prior) candidate
        for m in mandatory:
            if not any(MemberInfo.of_candidate(c).matches(m) for c in kept.values()):
                extra += [f for f in dex_formes(dex) if m in (to_id(f), to_id(dex.get_species(f)["baseSpecies"]),
                                                           to_id(dex.get_species(f)["outOfBattle"]))]
        for f in dict.fromkeys(extra):
            cand = dex_candidate(dex, f, constraints, rb=rb_sets)
            if cand is None or cand.forme in kept:
                continue
            probs = constraints.allows_candidate(cand, excluded_top)
            if probs:
                dropped.append((f, "; ".join(probs)))
                continue
            kept[cand.forme] = cand

        missing = [m for m in mandatory
                   if not any(MemberInfo.of_candidate(c).matches(m) for c in kept.values())]
        set_species = {to_id(s.species) for s in constraints.build_around_sets}
        missing = [m for m in missing if m not in set_species]
        if missing:
            raise ValueError(f"required species {missing} are not legal here or are excluded by other constraints")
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
        """Usage-prior weights; dex-only candidates (usage 0) are never drawn from these."""
        return _renorm({c.forme: c.usage for c in self if c.usage > 0})

    def for_species(self, name: str) -> list[Candidate]:
        """Candidates matching a species/forme name (constraint matching rules)."""
        nid = to_id(name)
        return [c for c in self if MemberInfo.of_candidate(c).matches(nid)]
