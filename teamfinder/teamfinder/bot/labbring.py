"""A lab-like team preview: the real Battle Lab's bring and lead choices modelled as a softmax over our own scorer's values.

The real lab brings members our bot never does (Serperior led half the games for 1b) and skips members ours always brings
(Island 4's Sylveon: 50% for us, never in the lab). A team whose sim score depends on our argmax bring is overrated against
the lab. This module draws a bring of 4 and a lead pair from

    P(S) ∝ exp(BETA_BRING · subset_value(S)),   P(lead | S) ∝ exp(BETA_LEAD · lead_value(lead, S))

using the preview scorer's own values (`GreedyPolicy.last_preview`). β = 0 is a uniform random bring; β → ∞ is our argmax.
BETA_* are fitted by maximum likelihood on the per-member brought/led counts of the real lab reports
(`scripts/experiments/lab_bring_fit.py`; protocol `benchmarks/preregistered/bring_robust_validation.md`).

`LabBringMixin` plays the lab-like bring in a share `lab_share` of battles (1.0 = always) and records our scorer's own bring
for every battle in `own_bring`, so bring rates (dead-member flags) stay those of our own choice.

Singles (bring 3, lead 1): the fitted β come from doubles reports only, and there is no real singles lab data to check that
they transfer (`benchmarks/preregistered/singles_bring_protocol.md`). So in singles the mixin is a no-op unless β is given
explicitly (`+lab<pct>b<beta>`, e.g. `+lab100b0` = uniform random bring and lead).
"""

from __future__ import annotations

import itertools
import math

from ..dex import to_id
from .greedy import PreviewInfo

# fitted on the Anti25 Top 2 Repaired and Top 7 Glimmora reports (24 matchups); see the module docstring
BETA_BRING = 3.0
BETA_LEAD = 3.0


def _softmax(xs: list[float], beta: float) -> list[float]:
    if beta <= 0 or not xs:
        return [1.0 / len(xs)] * len(xs) if xs else []
    m = max(xs)
    e = [math.exp(beta * (x - m)) for x in xs]
    z = sum(e)
    return [x / z for x in e]


def option_table(lp: dict, bring: int = 4) -> tuple[list[tuple[int, ...]], list[float], list[list[tuple[tuple[int, ...], float]]]]:
    """(brings, their subset values, per bring the leads (pairs in doubles, single members in singles) with their lead values)
    from a preview's `last_preview`."""
    n = len(lp["names"])
    parts, lead_value, k = lp["parts"], lp["lead_value"], lp.get("lead_size", 2)
    subs = list(itertools.combinations(range(n), min(bring, n)))
    sv = [sum(parts(s).values()) for s in subs]
    leads = [[(pr, lead_value(pr, s)) for pr in itertools.combinations(s, k)] for s in subs]
    return subs, sv, leads


def distribution(subs, sv, leads, beta_bring: float, beta_lead: float) -> list[tuple[tuple[int, ...], tuple[int, int], float]]:
    """Every (bring, lead pair, probability) under the model."""
    out = []
    for s, ps, ls in zip(subs, _softmax(sv, beta_bring), leads):
        for (pr, _), pl in zip(ls, _softmax([v for _, v in ls], beta_lead)):
            out.append((s, pr, ps * pl))
    return out


def marginals(dist, n: int) -> tuple[list[float], list[float]]:
    """P(member i brought), P(member i leads)."""
    b, ld = [0.0] * n, [0.0] * n
    for s, pr, p in dist:
        for i in s:
            b[i] += p
        for i in pr:
            ld[i] += p
    return b, ld


def sample(dist, rng) -> tuple[tuple[int, ...], tuple[int, int]]:
    x = rng.random()
    acc = 0.0
    for s, pr, p in dist:
        acc += p
        if x <= acc:
            return s, pr
    return dist[-1][0], dist[-1][1]


class LabBringMixin:
    """Mix in before a GreedyPolicy subclass. `lab_share` of battles use the lab-like bring (singles: only with explicit β)."""
    lab_share: float = 1.0
    beta_bring: float | None = None      # None: the module's fitted values
    beta_lead: float | None = None

    def _preview_choice(self, battle, bring):
        order = super()._preview_choice(battle, bring)
        tag = battle.battle_tag
        mine = list(battle.team.values())[:self.dex.format.team_size]
        own = getattr(self, "own_bring", None)
        if own is None:
            own = self.own_bring = {}
        own[tag] = tuple(mine[i - 1].species for i in order[:bring])
        lp = getattr(self, "last_preview", None)
        doubles = self.dex.format.doubles
        if not lp or (doubles and bring < 2) or (not doubles and self.beta_bring is None) or lp.get("lead_size", 2) != (2 if doubles else 1):
            return order
        if self.rng.random() >= self.lab_share:
            return order
        bb = BETA_BRING if self.beta_bring is None else self.beta_bring
        bl = BETA_LEAD if self.beta_lead is None else self.beta_lead
        subs, sv, leads = option_table(lp, bring)
        s, pr = sample(distribution(subs, sv, leads, bb, bl), self.rng)
        idx = list(pr) + [i for i in s if i not in pr]
        info = self.preview.get(tag)
        if info is not None:        # designate the best Mega among the brought
            brought = {to_id(mine[i].species) for i in idx}
            live = {k: v for k, v in info.mega_value.items() if any(k.startswith(b) or b.startswith(k) for b in brought)}
            self.preview[tag] = PreviewInfo(info.mega_value, max(live, key=live.get) if live else None)
        return [i + 1 for i in idx]


_CLASSES: dict[type, type] = {}


def with_lab_bring(policy, share: float, beta_bring: float | None = None, beta_lead: float | None = None):
    """The same policy object, playing the lab-like bring in `share` of its battles."""
    base = type(policy)
    cls = _CLASSES.get(base)
    if cls is None:
        cls = _CLASSES[base] = type(f"{base.__name__}LabBring", (LabBringMixin, base), {})
    policy.__class__ = cls
    policy.lab_share = share
    policy.beta_bring, policy.beta_lead = beta_bring, beta_lead
    policy.own_bring = {}
    return policy
