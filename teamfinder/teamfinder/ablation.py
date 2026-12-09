"""Per-member ablation: how much does each member pull its weight?

For member i of a team, candidate replacements are scored like the generator scores
partners (usage x teammate lift with the other five), plus a couple of prior-free picks.
Each candidate gets its most common set; swaps must stay legal and inside the mode's
constraints. The best replacement is picked on a *selection* stream of fresh opponents,
then the team and that best variant are measured on the held-out pool against the same
opponents. delta = team - best variant (positive = the member is pulling weight).
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, replace

from .dex import to_id
from .generator import LIFT_SMOOTHING, LOCKED_ITEMS, TeamSampler, coherent_moves
from .pool import Candidate
from .search import OpponentStream, batch_evaluate
from .teams import PokemonSet, Team


def modal_set(c: Candidate, dex, used_items: set[str]) -> PokemonSet:
    """The most common set for a candidate (respecting the item clause)."""
    ability = max(c.abilities, key=c.abilities.get)
    if c.mega_stone:
        item = c.mega_stone
    else:
        items = sorted((i for i in c.items if i is None or to_id(i) not in used_items), key=lambda i: -c.items[i])
        item = items[0] if items else None
    ranked = sorted(c.moves, key=lambda m: -c.moves[m])
    if to_id(item) in LOCKED_ITEMS:
        ranked = [m for m in ranked if dex.moves[to_id(m)]["category"] != "Status"]
    moves = coherent_moves(ranked[:4], dex, item, c.moves)
    spread = next(iter(c.spreads)) if c.spreads else None
    return PokemonSet(species=c.species, moves=tuple(moves), ability=ability, item=item,
                      nature=spread.nature if spread else "Serious",
                      evs=tuple(spread.evs) if spread else (2, 32, 0, 0, 0, 32))


@dataclass
class MemberAblation:
    member: PokemonSet
    team_rate: float
    best_alternative: PokemonSet | None
    alternative_rate: float | None
    delta: float | None                 # team - best alternative, on the held-out pool
    delta_ci: tuple[float, float] | None
    tried: list[tuple[str, float]]      # (species, selection-stream win rate)

    def line(self) -> str:
        if self.best_alternative is None:
            return f"{self.member.species:18} no legal alternative under the mode's constraints"
        lo, hi = self.delta_ci
        verdict = ("pulling weight" if lo > 0 else "replaceable (alternative better)" if hi < 0
                   else "no clear difference")
        return (f"{self.member.species:18} {self.delta * 100:+5.1f} pts  [{lo * 100:+5.1f}, {hi * 100:+5.1f}]  "
                f"best swap: {self.best_alternative.species} ({self.alternative_rate:.1%})  -> {verdict}")


def _paired_ci(a, b) -> tuple[float, float, float]:
    """Mean and 95% CI of per-opponent differences (same opponents for both teams)."""
    diffs = [x.rate - y.rate for x, y in zip(a.matchups, b.matchups)]
    n = len(diffs)
    mean = sum(diffs) / n
    var = sum((d - mean) ** 2 for d in diffs) / max(n - 1, 1)
    half = 1.96 * math.sqrt(var / n)
    return mean, mean - half, mean + half


def alternatives(sampler: TeamSampler, team: Team, i: int, n_alts: int, n_random: int,
                 rng: random.Random) -> list[Team]:
    dex, pool = sampler.dex, sampler.pool
    others = [s for j, s in enumerate(team.sets) if j != i]
    other_formes = [sampler._forme_of_set(s) for s in others]
    bases = {to_id(sampler._info(s).base_species) for s in others}
    used = {to_id(s.item) for s in others if s.item}
    informative = [f for f in other_formes if f in pool.candidates and pool[f].teammates]
    scored = []
    for c in pool:
        if to_id(c.base_species) in bases or c.forme == sampler._forme_of_set(team.sets[i]) or c.usage <= 0:
            continue
        v = c.usage
        for f in informative:
            v *= (pool[f].teammates.get(c.forme, 0.0) + LIFT_SMOOTHING) / (c.usage + LIFT_SMOOTHING)
        scored.append((v, c))
    scored.sort(key=lambda x: -x[0])
    picks = [c for _, c in scored[:n_alts * 3]]
    rest = [c for _, c in scored[n_alts * 3:]]
    picks += rng.sample(rest, min(n_random, len(rest)))
    variants: list[Team] = []
    for c in picks:
        if len(variants) >= n_alts + n_random:
            break
        variant = team.with_set(i, modal_set(c, dex, used))
        if sampler.is_legal(variant):
            continue
        variants.append(replace(variant, name=f"{team.name} [{team.sets[i].species}->{c.species}]"))
    return variants


def ablate(team: Team, sampler: TeamSampler, bp, ctx, heldout_opponents: list[Team], policy_id: str, *,
           n_alts: int = 8, n_random: int = 2, selection_opponents: int = 40, selection_games: int = 1,
           games: int = 2, seed: int = 0, log=print) -> list[MemberAblation]:
    rng = random.Random(seed)
    fmt = sampler.dex.format.id
    stream = OpponentStream(ctx, seed=seed * 31 + 5, exclude={t.key() for t in heldout_opponents})
    sel_opps = stream.draw(selection_opponents)
    (base,), _ = batch_evaluate(bp, [team], heldout_opponents, games, fmt, policy_id)
    out: list[MemberAblation] = []
    for i, member in enumerate(team.sets):
        variants = alternatives(sampler, team, i, n_alts, n_random, rng)
        if not variants:
            out.append(MemberAblation(member, base.rate, None, None, None, None, []))
            continue
        sel, _ = batch_evaluate(bp, variants, sel_opps, selection_games, fmt, policy_id)
        best = max(sel, key=lambda e: e.rate)
        (best_h,), _ = batch_evaluate(bp, [best.team], heldout_opponents, games, fmt, policy_id)
        mean, lo, hi = _paired_ci(base, best_h)
        tried = sorted(((e.team.sets[i].species, e.rate) for e in sel), key=lambda x: -x[1])
        out.append(MemberAblation(member, base.rate, best.team.sets[i], best_h.rate, mean, (lo, hi), tried))
        log("  " + out[-1].line())
    return out
