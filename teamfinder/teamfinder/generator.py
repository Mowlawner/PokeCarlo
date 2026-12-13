"""Team generation, neighbours and mutations from usage statistics, under constraints.

Generation is constructive, so constraints hold by construction rather than by luck:
  1. mandatory members first: build-around full sets (fixed), then build-around /
     required species (forme drawn by usage among the matching formes);
  2. Megas until `min_megas` is met (never capped: more Megas arrive naturally);
  3. remaining slots by teammate correlation, renormalised within the pool: each forme is
     weighted by its usage times its (smoothed) lift with every current member;
  4. sets from usage distributions with item clause and move/item coherence;
  5. required items/moves placed on members that can use them;
  6. constraint check, then Showdown validation (the generator only returns legal teams).

Neighbours keep k members and resample the rest; mutations change one member, item,
move, spread or ability. A fraction of resampling (`prior_free_rate`) ignores the usage
prior entirely: species uniform over the pool, sets uniform over legal options.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field, replace

from . import showdown
from .constraints import Constraints, MemberInfo
from .dex import Dex, to_id
from .itemuse import matter_factor
from .pool import PROTECT_LIKE, Candidate, CandidatePool, dex_candidate
from .teams import PokemonSet, Team

LOCKED_ITEMS = {"choiceband", "choicespecs", "choicescarf", "assaultvest"}
ALWAYS_MOVE_P = 0.9      # moves at least this common are always included
LIFT_SMOOTHING = 0.02    # smoothing for teammate lifts P(x|m) / P(x)
MUTATION_KINDS = ("member", "item", "move", "spread", "ability")
TECH_KIND = "tech"          # drawn at `tech_rate`, not uniformly with the kinds above
TECH_USAGE = 0.05           # an option used by less than this share of a species is a "tech" option


class GenerationError(ValueError):
    pass


def _weighted(rng: random.Random, weights: dict) -> object:
    keys = [k for k, w in weights.items() if w > 0]
    if not keys:
        raise GenerationError("nothing to choose from")
    return rng.choices(keys, weights=[weights[k] for k in keys], k=1)[0]


def _is_status(dex: Dex, move: str) -> bool:
    return dex.moves[to_id(move)]["category"] == "Status"


def coherent_moves(moves: list[str], dex: Dex, item: str | None, probs: dict[str, float]) -> list[str]:
    """Enforce move/item coherence: no status moves on Choice/Assault Vest, one Protect-like
    move at most, at least one damaging move (when the species has any)."""
    locked = to_id(item) in LOCKED_ITEMS
    out: list[str] = []
    for m in moves:
        if locked and _is_status(dex, m):
            continue
        if to_id(m) in PROTECT_LIKE and any(to_id(x) in PROTECT_LIKE for x in out):
            continue
        if m not in out:
            out.append(m)
    pool = sorted(probs, key=lambda m: -probs[m])
    for m in pool:                                    # refill dropped slots
        if len(out) >= min(4, len(moves) or 4):
            break
        if m in out or (locked and _is_status(dex, m)) or (
                to_id(m) in PROTECT_LIKE and any(to_id(x) in PROTECT_LIKE for x in out)):
            continue
        out.append(m)
    if out and all(_is_status(dex, m) for m in out):
        damaging = [m for m in pool if not _is_status(dex, m)]
        if damaging:
            out[-1] = damaging[0]
    return out[:4]


def sample_moves(c: Candidate, dex: Dex, rng: random.Random, item: str | None) -> tuple[str, ...]:
    locked = to_id(item) in LOCKED_ITEMS
    probs = {m: p for m, p in c.moves.items() if not (locked and _is_status(dex, m))} or dict(c.moves)
    chosen = [m for m, p in sorted(probs.items(), key=lambda kv: -kv[1]) if p >= ALWAYS_MOVE_P][:4]
    rest = {m: p for m, p in probs.items() if m not in chosen}
    while len(chosen) < 4 and rest:
        m = _weighted(rng, rest)
        chosen.append(m)
        del rest[m]
    return tuple(coherent_moves(chosen, dex, item, probs))


def _random_spread(dex: Dex, rng: random.Random) -> tuple[str, tuple[int, ...]]:
    a, b, c = rng.sample(range(6), 3)
    evs = [0] * 6
    evs[a], evs[b], evs[c] = 32, 32, 2
    nature = dex.natures[rng.choice(sorted(dex.natures))]["name"]
    return nature, tuple(evs)


def sample_set(c: Candidate, dex: Dex, rng: random.Random, used_items: set[str] = frozenset(),
               cons: Constraints | None = None, prior_free: bool = False) -> PokemonSet:
    if prior_free:
        return sample_set_prior_free(c, dex, rng, used_items, cons)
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


def legal_items(dex: Dex, cons: Constraints | None) -> list[str]:
    banned = {to_id(i) for i in (cons.banned_items if cons else ())}
    return sorted(it["name"] for it in dex.items.values()
                  if not it["banned"] and not it["megaStone"] and it["id"] not in banned)


def legal_moves(dex: Dex, species: str, cons: Constraints | None) -> list[str]:
    banned = {to_id(m) for m in (cons.banned_moves if cons else ())}
    return sorted(dex.moves[m]["name"] for m in dex.learnset(species)
                  if m in dex.moves and not dex.moves[m]["banned"] and m not in banned)


def sample_set_prior_free(c: Candidate, dex: Dex, rng: random.Random, used_items: set[str] = frozenset(),
                          cons: Constraints | None = None) -> PokemonSet:
    """Ignores usage entirely: uniform over legal abilities, items, moves and spread templates."""
    sp = dex.get_species(c.species)
    ability = rng.choice([a for a in sp["abilities"] if not dex.abilities.get(to_id(a), {}).get("banned")]
                         or sp["abilities"])
    if c.mega_stone:
        item = c.mega_stone
    else:
        item = rng.choice([i for i in legal_items(dex, cons) if to_id(i) not in used_items])
    learn = legal_moves(dex, c.species, cons)
    damaging = [m for m in learn if not _is_status(dex, m) and (dex.moves[to_id(m)].get("basePower") or 0) > 0]
    k = min(rng.randint(2, 4), len(damaging))
    moves = rng.sample(damaging, k)
    others = [m for m in learn if m not in moves]
    moves += rng.sample(others, min(4 - len(moves), len(others)))
    nature, evs = _random_spread(dex, rng)
    uniform = {m: 1.0 for m in learn}
    return PokemonSet(species=c.species, moves=tuple(coherent_moves(moves, dex, item, uniform)), ability=ability,
                      item=item, nature=nature, evs=evs, level=50)


@dataclass
class TeamSampler:
    pool: CandidatePool
    constraints: Constraints | None = None   # defaults to the pool's own constraints
    prior_free_rate: float = 0.0             # share of resampled slots/mutations that ignore usage
    max_tries: int = 60
    validate: bool = True                    # Showdown-validate before returning
    sanity: bool = True                      # repair nonsense sets (setsanity.py) in new/changed slots
    tech_rate: float = 0.0                   # share of mutations that draw a rare move/ability from the full legal learnset
    species_prior: str = "usage"             # "even": every legal species equally likely (then a forme of it, equally)
    sane_sets: bool = False                  # prior-free draws change the species only; sets keep their sensible priors
    item_matter_bias: float = 0.0            # item mutations: slots holding rarely-mattering items are picked more, rarely-mattering replacements less (0 = off; itemuse.matter_factor)
    _legal: dict = field(default_factory=dict, repr=False)

    def __post_init__(self):
        if self.constraints is None:
            self.constraints = self.pool.constraints

    @property
    def dex(self) -> Dex:
        return self.pool.dex

    @property
    def size(self) -> int:
        return self.dex.format.team_size

    # ------------------------------------------------------------------ public API
    def sample(self, rng: random.Random, name: str = "") -> Team:
        """One new team satisfying the constraints (and legal, if `validate`)."""
        return self._until_valid(lambda: self._construct(rng, name), "sample")

    def generate(self, rng: random.Random, n: int, prefix: str = "Gen") -> list[Team]:
        return [self.sample(rng, name=f"{prefix} {i}") for i in range(n)]

    def neighbor(self, team: Team, rng: random.Random, k: int | None = None, name: str | None = None) -> Team:
        """Keep k members (mandatory ones always kept) and resample the rest."""
        def make():
            keep = self._choose_kept(team, rng, k)
            t = self._complete(team, keep, rng, name or team.name)
            if t.key() == team.key():
                raise GenerationError("neighbor identical to the original")
            return t
        return self._until_valid(make, "neighbor")

    def mutate(self, team: Team, rng: random.Random, kind: str | None = None,
               name: str | None = None, targets: list[int] | None = None) -> tuple[Team, str]:
        """One small change: a member, an item, a move, a spread or an ability. `targets` = slot indices to change
        (dead slots first); the change falls back to the whole team if none of them can be mutated."""
        out: list[str] = []

        def make():
            t, desc = self._mutate_once(team, rng, kind, name or team.name, targets)
            if t.key() == team.key():
                raise GenerationError("mutation changed nothing")
            out.append(desc)
            return t
        t = self._until_valid(make, "mutate")
        return t, out[-1]

    def is_legal(self, team: Team) -> list[str]:
        """Constraint problems + Showdown problems ([] = good). Showdown results are cached."""
        probs = self.constraints.check_team(team, self.dex, self.pool.excluded_top)
        if probs or not self.validate:
            return probs
        key = team.key()
        if key not in self._legal:
            self._legal[key] = showdown.validate_teams(self.dex.format.id, [team.to_showdown()])[0]
        return list(self._legal[key])

    # ------------------------------------------------------------------ construction
    def _until_valid(self, make, what: str) -> Team:
        last: list[str] = []
        for _ in range(self.max_tries):
            try:
                team = make()
            except GenerationError as e:
                last = [str(e)]
                continue
            last = self.is_legal(team)
            if not last:
                return team
        raise GenerationError(f"{what}: no valid team after {self.max_tries} tries; last problems: {last}")

    def _info(self, s: PokemonSet) -> MemberInfo:
        return MemberInfo.of_set(s, self.dex)

    def _forme_of_set(self, s: PokemonSet) -> str:
        return self.dex.mega_forme(s.species, s.item) or self.dex.species_name(s.species)

    def _candidate(self, forme: str) -> Candidate:
        c = self.pool.candidates.get(forme)
        if c is None:
            c = dex_candidate(self.dex, forme, self.constraints)
            if c is None:
                raise GenerationError(f"no candidate for {forme}")
        return c

    def _mandatory_slots(self, rng: random.Random, have: list[PokemonSet]) -> tuple[list[PokemonSet], list[str]]:
        """Fixed sets and mandatory formes still missing from `have`."""
        cons = self.constraints
        have_keys = {s.key() for s in have}
        fixed = [s for s in cons.build_around_sets if s.key() not in have_keys]
        members = [self._info(s) for s in have + fixed]
        formes: list[str] = []
        for name in sorted(cons.mandatory_species()):
            if any(m.matches(name) for m in members) or any(
                    MemberInfo.of_candidate(self._candidate(f)).matches(name) for f in formes):
                continue
            bases = {to_id(m.base_species) for m in members} | {to_id(self._candidate(f).base_species) for f in formes}
            options = [c for c in self.pool.for_species(name) if to_id(c.base_species) not in bases]
            if not options:
                raise GenerationError(f"required species {name} can't be added")
            weights = {c.forme: c.usage + 1e-6 for c in options}
            formes.append(_weighted(rng, weights))
        return fixed, formes

    def _next_forme(self, current: list[str], bases: set[str], rng: random.Random,
                    megas_only: bool = False) -> str:
        options = [c for c in self.pool if to_id(c.base_species) not in bases and (c.is_mega or not megas_only)]
        if not options:
            raise GenerationError("candidate pool too small for a full team" + (" (Megas)" if megas_only else ""))
        if self.species_prior == "even":
            return self._even_forme(options, rng)
        if self.prior_free_rate and rng.random() < self.prior_free_rate:
            return rng.choice(options).forme
        # P(x | team) ~ P(x) * prod_m lift(x, m), lifts smoothed: keeps strong cores (sand,
        # rain) together while marginals still track usage (see README, generator fidelity)
        informative = [f for f in current if f in self.pool.candidates and self.pool[f].teammates]
        scores: dict[str, float] = {}
        for c in options:
            if c.usage <= 0:
                continue
            v = c.usage
            for f in informative:
                v *= (self.pool[f].teammates.get(c.forme, 0.0) + LIFT_SMOOTHING) / (c.usage + LIFT_SMOOTHING)
            scores[c.forme] = v
        if not scores:   # only dex-prior candidates left
            return rng.choice(options).forme
        return _weighted(rng, scores)

    @staticmethod
    def _even_forme(options, rng: random.Random) -> str:
        by_base: dict[str, list] = {}
        for c in options:
            by_base.setdefault(to_id(c.base_species), []).append(c)
        return rng.choice(by_base[rng.choice(sorted(by_base))]).forme

    def _complete(self, base: Team | None, keep: list[PokemonSet], rng: random.Random, name: str) -> Team:
        """Fill a team around `keep` (sets kept verbatim)."""
        fixed, mandatory_formes = self._mandatory_slots(rng, keep)
        kept = list(keep) + fixed
        formes = [self._forme_of_set(s) for s in kept] + mandatory_formes
        bases = {to_id(self._info(s).base_species) for s in kept} | {
            to_id(self._candidate(f).base_species) for f in mandatory_formes}
        if len(formes) > self.size:
            raise GenerationError("mandatory members exceed the team size")
        n_megas = sum(self._info(s).is_mega for s in kept) + sum(self._candidate(f).is_mega for f in mandatory_formes)
        while n_megas < self.constraints.min_megas and len(formes) < self.size:
            f = self._next_forme(formes, bases, rng, megas_only=True)
            formes.append(f)
            bases.add(to_id(self._candidate(f).base_species))
            n_megas += 1
        while len(formes) < self.size:
            if not formes:
                f = (self._even_forme(list(self.pool), rng) if self.species_prior == "even"
                     else _weighted(rng, self.pool.usage_weights()))
            else:
                f = self._next_forme(formes, bases, rng)
            formes.append(f)
            bases.add(to_id(self._candidate(f).base_species))

        # sets: kept verbatim; new ones Megas first so stones don't collide with item draws
        sets: list[PokemonSet | None] = list(kept) + [None] * (len(formes) - len(kept))
        used = {to_id(s.item) for s in kept if s.item}
        new_idx = sorted(range(len(kept), len(formes)), key=lambda i: not self._candidate(formes[i]).is_mega)
        for i in new_idx:
            pf = bool(self.prior_free_rate) and not self.sane_sets and rng.random() < self.prior_free_rate
            s = sample_set(self._candidate(formes[i]), self.dex, rng, used, self.constraints, prior_free=pf)
            if s.item:
                used.add(to_id(s.item))
            sets[i] = s
        sets = self._enforce_requirements(list(sets), set(range(len(kept))), rng)   # kept sets stay verbatim
        sets = self._sanitize(sets, range(len(kept), len(sets)), rng)
        fmt = base.format if base else self.dex.format.id
        return Team(tuple(sets), name=name, format=fmt, folder=base.folder if base else None)

    def _construct(self, rng: random.Random, name: str) -> Team:
        return self._complete(None, [], rng, name)

    def _enforce_requirements(self, sets: list[PokemonSet], locked: set[int], rng: random.Random) -> list[PokemonSet]:
        cons, dex = self.constraints, self.dex
        held = {to_id(s.item) for s in sets if s.item}
        for item in sorted(cons.required_items):
            iid = to_id(item)
            if iid in held:
                continue
            if dex.is_mega_stone(iid):
                raise GenerationError(f"required stone {item}: add its species via required_species instead")
            elig = [i for i, s in enumerate(sets) if i not in locked and not self._info(s).is_mega]
            if not elig:
                raise GenerationError(f"no member can take required item {item}")
            w = {i: 1e-3 + self._candidate(self._forme_of_set(sets[i])).items.get(dex.item_name(iid), 0.0)
                 for i in elig}
            i = _weighted(rng, w)
            c = self._candidate(self._forme_of_set(sets[i]))
            name = dex.item_name(iid)
            sets[i] = replace(sets[i], item=name,
                              moves=tuple(coherent_moves(list(sets[i].moves), dex, name, c.moves or {})))
            held = {to_id(s.item) for s in sets if s.item}
        used = {to_id(m) for s in sets for m in s.moves}
        for move in sorted(cons.required_moves):
            mid = to_id(move)
            if mid in used:
                continue
            mv_name = dex.move_name(mid)
            elig = [i for i, s in enumerate(sets) if i not in locked and dex.can_learn(s.species, mid)
                    and not (to_id(s.item) in LOCKED_ITEMS and _is_status(dex, mv_name))]
            if not elig:
                raise GenerationError(f"no member can use required move {move}")
            w = {i: 1e-3 + self._candidate(self._forme_of_set(sets[i])).moves.get(mv_name, 0.0) for i in elig}
            i = _weighted(rng, w)
            c = self._candidate(self._forme_of_set(sets[i]))
            moves = list(sets[i].moves)
            if len(moves) >= 4:
                protected = {to_id(m) for m in cons.required_moves}
                victims = [m for m in moves if to_id(m) not in protected]
                victim = min(victims, key=lambda m: c.moves.get(m, 0.0))
                moves[moves.index(victim)] = mv_name
            else:
                moves.append(mv_name)
            sets[i] = replace(sets[i], moves=tuple(moves))
            used.add(mid)
        return sets

    # ------------------------------------------------------------------ neighbours / mutations
    def _locked_indices(self, team: Team) -> set[int]:
        """Members a neighbour/mutation may not remove: build-around sets and one member per
        mandatory species."""
        cons = self.constraints
        locked = {i for i, s in enumerate(team.sets) if s.key() in {b.key() for b in cons.build_around_sets}}
        infos = [self._info(s) for s in team.sets]
        for name in cons.mandatory_species():
            if not any(infos[i].matches(name) for i in locked):
                hit = next((i for i, m in enumerate(infos) if m.matches(name)), None)
                if hit is not None:
                    locked.add(hit)
        return locked

    def _choose_kept(self, team: Team, rng: random.Random, k: int | None) -> list[PokemonSet]:
        locked = self._locked_indices(team)
        k = rng.randint(3, self.size - 1) if k is None else k
        k = max(k, len(locked))
        others = [i for i in range(len(team.sets)) if i not in locked]
        keep = sorted(locked) + rng.sample(others, max(0, min(k, len(team.sets)) - len(locked)))
        # Megas beyond what `min_megas` needs are fine; dropping below it is repaired by _complete
        return [team.sets[i] for i in keep]

    def _mutate_once(self, team: Team, rng: random.Random, kind: str | None, name: str,
                     targets: list[int] | None = None) -> tuple[Team, str]:
        if kind is None and self.tech_rate and rng.random() < self.tech_rate:
            kind = TECH_KIND
        kind = kind or rng.choice(MUTATION_KINDS)
        pf = bool(self.prior_free_rate) and not self.sane_sets and rng.random() < self.prior_free_rate
        tag = " (prior-free)" if pf else ""
        build = {b.key() for b in self.constraints.build_around_sets}
        free = [i for i in (targets or []) if team.sets[i].key() not in build]
        if kind == "member":
            if free:
                drop = rng.choice(free)
                kept = [x for j, x in enumerate(team.sets) if j != drop]
            else:
                kept = self._choose_kept(team, rng, self.size - 1)
            t = self._complete(team, kept, rng, name)
            if free:   # a targeted slot must actually change species: redraw a few times
                dropped = to_id(team.sets[drop].species)
                for _ in range(20):
                    if all(to_id(x.species) != dropped for x in t.sets):
                        break
                    t = self._complete(team, kept, rng, name)
            gone =[s.species for s in team.sets if s.key() not in {x.key() for x in t.sets}]
            new = [s.species for s in t.sets if s.key() not in {x.key() for x in team.sets}]
            return t, f"member: {', '.join(gone)} -> {', '.join(new)}{tag}"
        mutable = [i for i, s in enumerate(team.sets) if s.key() not in build]
        if not mutable:
            raise GenerationError("every member is a fixed build-around set")
        cands = [j for j in mutable if j in free] or mutable
        if kind == "item" and self.item_matter_bias > 0:
            i = rng.choices(cands, weights=[1.0 / matter_factor(team.sets[j].item, self.item_matter_bias) for j in cands], k=1)[0]
        else:
            i = rng.choice(cands)
        s = team.sets[i]
        c = self._candidate(self._forme_of_set(s))
        dex, cons = self.dex, self.constraints
        if kind == "item":
            if self._info(s).is_mega:
                raise GenerationError("Mega stones aren't mutated (change the member instead)")
            used = {to_id(x.item) for j, x in enumerate(team.sets) if j != i and x.item}
            if pf:
                options = [x for x in legal_items(dex, cons) if to_id(x) not in used and to_id(x) != to_id(s.item)]
                item = rng.choice(options)
            else:
                dist = {x: p for x, p in c.items.items() if x and to_id(x) not in used and to_id(x) != to_id(s.item)}
                if dist and self.item_matter_bias > 0:
                    dist = {x: p * matter_factor(x, self.item_matter_bias) for x, p in dist.items()}
                item = _weighted(rng, dist) if dist else rng.choice(legal_items(dex, cons))
            new = replace(s, item=item, moves=tuple(coherent_moves(list(s.moves), dex, item, c.moves or {})))
            desc = f"item: {s.species} {s.item} -> {item}{tag}"
        elif kind == "move":
            required = {to_id(m) for m in cons.required_moves}
            victims = [m for m in s.moves if to_id(m) not in required] or list(s.moves)
            out = rng.choice(victims)
            if pf:
                options = [m for m in legal_moves(dex, s.species, cons) if m not in s.moves]
                mv = rng.choice(options)
            else:
                dist = {m: p for m, p in c.moves.items() if m not in s.moves}
                mv = _weighted(rng, dist) if dist else rng.choice(legal_moves(dex, s.species, cons))
            moves = [mv if m == out else m for m in s.moves]
            if to_id(s.item) in LOCKED_ITEMS and _is_status(dex, mv):
                raise GenerationError("status move on a locked item")
            if to_id(mv) in PROTECT_LIKE and sum(to_id(m) in PROTECT_LIKE for m in moves) > 1:
                raise GenerationError("second Protect-like move")
            new = replace(s, moves=tuple(moves))
            desc = f"move: {s.species} {out} -> {mv}{tag}"
        elif kind == "spread":
            if pf or not c.spreads:
                nature, evs = _random_spread(dex, rng)
            else:
                sp = _weighted(rng, dict(list(c.spreads.items())[:30]))
                nature, evs = sp.nature, sp.evs
            if (nature, tuple(evs)) == (s.nature, s.evs):
                raise GenerationError("same spread")
            new = replace(s, nature=nature, evs=tuple(evs))
            desc = f"spread: {s.species} {s.nature}:{'/'.join(map(str, s.evs))} -> {nature}:{'/'.join(map(str, evs))}{tag}"
        elif kind == TECH_KIND:
            new, desc = self._tech_change(s, c, rng)
        elif kind == "ability":
            options = [a for a in dex.get_species(s.species)["abilities"] if to_id(a) != to_id(s.ability)]
            if not options:
                raise GenerationError("no other ability")
            ability = rng.choice(options) if pf else _weighted(rng, {a: c.abilities.get(a, 0.0) + 1e-3 for a in options})
            new = replace(s, ability=ability)
            desc = f"ability: {s.species} {s.ability} -> {ability}{tag}"
        else:
            raise ValueError(f"unknown mutation kind {kind!r}; known: {MUTATION_KINDS}")
        sets = self._sanitize(list(team.with_set(i, new).sets), [i], rng)
        return replace(team.with_set(i, new), sets=tuple(sets), name=name), desc

    def _tech_change(self, s: PokemonSet, c: Candidate, rng: random.Random) -> tuple[PokemonSet, str]:
        """A rare move or ability from the species' full legal M-D learnset/abilities (usage below TECH_USAGE). Whether
        the result is legal (learnset, item clause, species clause) is decided by the usual Showdown validation."""
        from .setsanity import bad_set
        dex, cons = self.dex, self.constraints
        if rng.random() < 0.7 or self._info(s).is_mega:
            required = {to_id(m) for m in cons.required_moves}
            victims = [m for m in s.moves if to_id(m) not in required]
            if not victims:
                raise GenerationError("every move is required")
            locked = to_id(s.item) in LOCKED_ITEMS
            held = {to_id(m) for m in s.moves}
            options = [m for m in legal_moves(dex, s.species, cons)
                       if to_id(m) not in held and (c.moves or {}).get(m, 0.0) < TECH_USAGE
                       and to_id(m) not in bad_set(dex) and not (locked and _is_status(dex, m))
                       and not (to_id(m) in PROTECT_LIKE and held & PROTECT_LIKE)]
            if not options:
                raise GenerationError("no rare move to draw")
            mv, out = rng.choice(options), rng.choice(victims)
            moves = [mv if m == out else m for m in s.moves]
            return replace(s, moves=tuple(moves)), f"tech move: {s.species} {out} -> {mv}"
        options = [a for a in dex.get_species(s.species)["abilities"] if to_id(a) != to_id(s.ability)
                   and not dex.abilities.get(to_id(a), {}).get("banned") and c.abilities.get(a, 0.0) < TECH_USAGE]
        if not options:
            raise GenerationError("no rare ability to draw")
        ability = rng.choice(options)
        return replace(s, ability=ability), f"tech ability: {s.species} {s.ability} -> {ability}"

    def _sanitize(self, sets: list[PokemonSet], idxs, rng: random.Random) -> list[PokemonSet]:
        """Repair moves, stat points, nature and items of the given slots (never required moves/items)."""
        if not self.sanity:
            return sets
        from .setsanity import repair_items, repair_set
        cons, dex = self.constraints, self.dex
        pm = frozenset(to_id(m) for m in cons.required_moves)
        pi = frozenset(to_id(i) for i in cons.required_items)
        banned = frozenset(cons.banned_moves)
        sets = list(sets)
        pools = {}
        for i in idxs:
            c = self._candidate(self._forme_of_set(sets[i]))
            sets[i] = repair_set(sets[i], dex, rng, c.moves, protected_moves=pm, banned_moves=banned)
            pools[i] = {k: v for k, v in c.items.items() if k and to_id(k) not in {to_id(b) for b in cons.banned_items}}
        return repair_items(sets, idxs, dex, pools, protected_items=pi)

