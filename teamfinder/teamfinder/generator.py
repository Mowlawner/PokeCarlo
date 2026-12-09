"""Sample sets and teams from usage statistics.

Teams: seed one forme weighted by usage, then add partners by teammate correlation
(averaged over the current members, renormalised within the pool), enforcing species
and item clauses. Sets: ability/item/spread from their usage distributions, moves from
marginal move probabilities with coherence rules (no Protect or status moves on
Choice/Assault Vest, at least one damaging move).
"""

from __future__ import annotations

import random
from dataclasses import dataclass

from .constraints import NO_CONSTRAINTS, Constraints
from .dex import Dex, to_id
from .pool import Candidate, CandidatePool
from .teams import PokemonSet, Team

LOCKED_ITEMS = {"choiceband", "choicespecs", "choicescarf", "assaultvest"}
ALWAYS_MOVE_P = 0.9      # moves at least this common are always included
PARTNER_PRIOR = 0.02     # weight floor so uncorrelated formes stay reachable


def _weighted(rng: random.Random, weights: dict) -> object:
    keys = list(weights)
    return rng.choices(keys, weights=[weights[k] for k in keys], k=1)[0]


def _is_status(dex: Dex, move: str) -> bool:
    return dex.moves[to_id(move)]["category"] == "Status"


def sample_moves(c: Candidate, dex: Dex, rng: random.Random, item: str | None) -> tuple[str, ...]:
    locked = to_id(item) in LOCKED_ITEMS
    probs = {m: p for m, p in c.moves.items() if not (locked and _is_status(dex, m))}
    if not probs:
        probs = dict(c.moves)
    chosen = [m for m, p in sorted(probs.items(), key=lambda kv: -kv[1]) if p >= ALWAYS_MOVE_P][:4]
    rest = {m: p for m, p in probs.items() if m not in chosen}
    while len(chosen) < 4 and rest:
        m = _weighted(rng, rest)
        chosen.append(m)
        del rest[m]
    if chosen and all(_is_status(dex, m) for m in chosen):
        damaging = {m: p for m, p in probs.items() if not _is_status(dex, m)}
        if damaging:
            chosen[-1] = max(damaging, key=damaging.get)
    return tuple(chosen)


def sample_set(c: Candidate, dex: Dex, rng: random.Random, used_items: set[str] = frozenset()) -> PokemonSet:
    ability = _weighted(rng, c.abilities)
    if c.mega_stone:
        item = c.mega_stone
    else:
        items = {i: p for i, p in c.items.items() if i is None or to_id(i) not in used_items}
        item = _weighted(rng, items) if items else None
    moves = sample_moves(c, dex, rng, item)
    if c.spreads:
        top = dict(list(c.spreads.items())[:30])
        spread = _weighted(rng, top)
        nature, evs = spread.nature, spread.evs
    else:
        nature, evs = "Serious", (2, 32, 0, 0, 0, 32)
    return PokemonSet(species=c.species, moves=moves, ability=ability, item=item, nature=nature,
                      evs=tuple(evs), level=50)


@dataclass
class TeamSampler:
    pool: CandidatePool
    constraints: Constraints = NO_CONSTRAINTS
    max_tries: int = 50

    @property
    def dex(self) -> Dex:
        return self.pool.dex

    def sample_formes(self, rng: random.Random, size: int | None = None) -> list[str]:
        size = size or self.dex.format.team_size
        usage = self.pool.usage_weights()
        formes = [_weighted(rng, usage)]
        bases = {to_id(self.pool[formes[0]].base_species)}
        while len(formes) < size:
            scores: dict[str, float] = {}
            for f in formes:
                for t, p in self.pool.teammate_weights(f, exclude_bases=bases).items():
                    scores[t] = scores.get(t, 0.0) + p / len(formes)
            total_usage = sum(usage.values()) or 1.0
            for c in self.pool:
                if to_id(c.base_species) not in bases:
                    scores[c.forme] = scores.get(c.forme, 0.0) + PARTNER_PRIOR * usage[c.forme] / total_usage
            if not scores:
                raise ValueError("candidate pool too small for a full team")
            pick = _weighted(rng, scores)
            formes.append(pick)
            bases.add(to_id(self.pool[pick].base_species))
        return formes

    def fill(self, formes: list[str], rng: random.Random, name: str = "") -> Team:
        used: set[str] = set()
        # Megas first: their item is fixed, so other members don't take a stone slot they need
        order = sorted(range(len(formes)), key=lambda i: not self.pool[formes[i]].is_mega)
        filled: dict[int, PokemonSet] = {}
        for i in order:
            s = sample_set(self.pool[formes[i]], self.dex, rng, used)
            if s.item:
                used.add(to_id(s.item))
            filled[i] = s
        sets = [filled[i] for i in range(len(formes))]
        return Team(tuple(sets), name=name, format=self.dex.format.id)

    def sample(self, rng: random.Random, name: str = "") -> Team:
        last: list[str] = []
        for _ in range(self.max_tries):
            team = self.fill(self.sample_formes(rng), rng, name)
            last = self.constraints.check_team(team, self.dex, self.pool.excluded_top)
            if not last:
                return team
        raise ValueError(f"no valid team after {self.max_tries} tries; last problems: {last}")
