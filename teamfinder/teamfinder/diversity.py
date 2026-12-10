"""Keeping a search population from collapsing onto one core, and measuring how many distinct cores a list holds.

Two teams share a *core* when they have at least `overlap` species in common (default 4 of 6). `diverse_select` picks
k records greedily by score minus a crowding penalty per already-picked team in the same core (a deterministic form of
fitness sharing); with `hard=True` a team that shares a core with a better pick is only taken once nothing else is left.
`clusters` groups a ranked list into cores by leader clustering (a team joins the first earlier leader it shares a core
with), which is what "how many distinct cores are in the top 10" counts.
"""

from __future__ import annotations

from collections import Counter

from .dex import to_id


def species_ids(team) -> frozenset[str]:
    return frozenset(to_id(s.species) for s in team.sets)


def shares_core(a: frozenset, b: frozenset, overlap: int = 4) -> bool:
    return len(a & b) >= overlap


def diverse_select(records: list, k: int, *, overlap: int = 4, penalty: float = 0.0, hard: bool = False) -> list:
    """The k records to keep from `records` (each with .team and .score), best first."""
    ranked = sorted(records, key=lambda r: -r.score)
    if (penalty <= 0 and not hard) or len(ranked) <= 1:
        return ranked[:k]
    sets = {id(r): species_ids(r.team) for r in ranked}
    picked: list = []
    left = list(ranked)
    while left and len(picked) < k:
        def crowd(r) -> int:
            return sum(shares_core(sets[id(r)], sets[id(p)], overlap) for p in picked)
        pool = left
        if hard:
            fresh = [r for r in left if crowd(r) == 0]
            pool = fresh or left
        best = max(pool, key=lambda r: (r.score - penalty * crowd(r), r.score))
        picked.append(best)
        left.remove(best)
    return picked


def clusters(teams: list, overlap: int = 4) -> list[list[int]]:
    """Indices of `teams` (best first) grouped into cores by leader clustering."""
    sets = [species_ids(t) for t in teams]
    leaders: list[int] = []
    groups: list[list[int]] = []
    for i, s in enumerate(sets):
        for g, lead in enumerate(leaders):
            if shares_core(s, sets[lead], overlap):
                groups[g].append(i)
                break
        else:
            leaders.append(i)
            groups.append([i])
    return groups


def core_species(teams: list, idxs: list[int]) -> list[str]:
    """Species that most of the cluster's teams contain (its core), most common first."""
    count = Counter(sp for i in idxs for sp in {s.species for s in teams[i].sets})
    need = max(1, (len(idxs) + 1) // 2)
    return [sp for sp, c in count.most_common() if c >= need]


def archetype_anchors(prior) -> dict[str, list[str]]:
    """Species ids that set up Snow or Trick Room, from usage: ability Snow Warning, Snowscape / Aurora Veil, Trick Room."""
    out: dict[str, set[str]] = {"snow": set(), "trick-room": set()}
    for c in prior.candidates.values():
        sid = to_id(c.base_species)
        if c.abilities.get("Snow Warning", 0) >= 0.5 or c.moves.get("Snowscape", 0) >= 0.3 \
                or c.moves.get("Aurora Veil", 0) >= 0.3:
            out["snow"].add(sid)
        if c.moves.get("Trick Room", 0) >= 0.4:
            out["trick-room"].add(sid)
    return {k: sorted(v) for k, v in out.items() if v}
