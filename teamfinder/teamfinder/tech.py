"""Tech discovery: which moves and abilities of a team are rare, and do they earn their slot?

A "tech" option is a move or ability used by less than TECH_USAGE of the species in the usage stats (the search can draw
them from the full legal learnset, see `TeamSampler.tech_rate`). `find_tech` lists them for a team; `ablation` builds the
same team with the standard (most used) option instead. An option is only called tech if the team with it beats the
ablated team under the robust check: `verdict` pairs the two teams by opponent over every policy pair and calls it tech
when the 95% interval of the mean paired difference excludes 0 on the positive side (and the robust min doesn't drop).
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from .benchmark import paired_by_opponent
from .dex import to_id
from .generator import LOCKED_ITEMS, TECH_USAGE, TeamSampler
from .pool import PROTECT_LIKE
from .setsanity import attack_users, bad_set, primary_attack


@dataclass(frozen=True)
class TechOption:
    slot: int
    species: str
    kind: str                # "move" | "ability"
    name: str
    usage: float             # share of this species using it (0 = never in the stats)
    standard: str            # the most-used alternative that fits the set

    def describe(self) -> str:
        return f"{self.species}: {self.kind} {self.name} ({self.usage:.1%} usage), standard instead: {self.standard}"


MIN_SPECIES_USAGE = 0.01   # species used less than this have too few sets in the stats to call an option rare


def find_tech(team, sampler: TeamSampler, threshold: float = TECH_USAGE,
              min_species_usage: float = MIN_SPECIES_USAGE, force: frozenset[str] = frozenset()) -> list[TechOption]:
    """Options with usage below `threshold`, plus any move/ability named in `force` (ids) whatever its usage."""
    dex = sampler.dex
    out: list[TechOption] = []
    for i, s in enumerate(team.sets):
        c = sampler._candidate(sampler._forme_of_set(s))
        if not c.moves or not c.abilities or c.usage < min_species_usage:   # too little data to tell what is rare
            continue
        users = attack_users(s, dex)
        prim = primary_attack(s, users)
        held = {to_id(m) for m in s.moves}
        for m in s.moves:
            u = c.moves.get(m, 0.0)
            if u >= threshold and to_id(m) not in force:
                continue
            alts = [a for a, _ in sorted(c.moves.items(), key=lambda kv: -kv[1])
                    if to_id(a) not in held and to_id(a) in dex.moves and to_id(a) not in bad_set(dex)
                    and not (to_id(s.item) in LOCKED_ITEMS and dex.moves[to_id(a)]["category"] == "Status")
                    and not (to_id(a) in PROTECT_LIKE and held & PROTECT_LIKE)
                    and not (prim and users[prim] >= 2 and dex.moves[to_id(a)]["category"] != "Status"
                             and (dex.moves[to_id(a)]["category"] == "Physical") != (prim == "atk"))]
            if alts:
                out.append(TechOption(i, s.species, "move", m, u, alts[0]))
        if s.ability and (c.abilities.get(s.ability, 0.0) < threshold or to_id(s.ability) in force):
            alts = [a for a, _ in sorted(c.abilities.items(), key=lambda kv: -kv[1]) if to_id(a) != to_id(s.ability)]
            if alts:
                out.append(TechOption(i, s.species, "ability", s.ability, c.abilities.get(s.ability, 0.0), alts[0]))
    return out


def ablation(team, opt: TechOption):
    s = team.sets[opt.slot]
    if opt.kind == "move":
        new = replace(s, moves=tuple(opt.standard if m == opt.name else m for m in s.moves))
    else:
        new = replace(s, ability=opt.standard)
    return replace(team.with_set(opt.slot, new), name=f"{team.name} no {opt.name}")


def verdict(merged, base: str, ablated: str) -> dict:
    """Paired by opponent over all policy pairs; `tech` only if the interval excludes 0 on the positive side."""
    cfg = merged.meta["config"]
    names = [t[0] for t in cfg["teams"]]
    ib, ia = names.index(base), names.index(ablated)
    a, b = {}, {}
    per_pair = {}
    for p, pair in enumerate(cfg["pairs"]):
        pa, pb = {}, {}
        for o, opp in enumerate(cfg["opponents"]):
            cb, ca = merged.cells.get((p, ib, o)), merged.cells.get((p, ia, o))
            if not cb or not ca:
                continue
            pa[opp[0]] = (cb[0] + 0.5 * cb[2], sum(cb))
            pb[opp[0]] = (ca[0] + 0.5 * ca[2], sum(ca))
            a[f"{p}:{opp[0]}"], b[f"{p}:{opp[0]}"] = pa[opp[0]], pb[opp[0]]
        if pa:
            per_pair[f"{pair[0]} vs {pair[1]}"] = paired_by_opponent(pa, pb)["mean"] * 100
    r = paired_by_opponent(a, b)
    lo, hi = (x * 100 for x in r["ci"])
    mean = r["mean"] * 100
    label = ("tech: holds up" if lo > 0 and min(per_pair.values()) >= 0 else
             "worse than the standard option" if hi < 0 else "no measurable gain (interval includes 0)")
    return {"delta": mean, "ci": (lo, hi), "per_pair": per_pair, "label": label}
