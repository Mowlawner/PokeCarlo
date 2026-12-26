"""Lead and bring terms: what the opposing six are likely to do on turn 1 and who on our side copes with it.

At team preview only the foes' species (and, with open sheets, their sets) are known, so each foe gets a probability
of being in their lead pair, and from those the chance that the lead has an Intimidate user, a Fake Out user or a
redirector. Each of our Pokemon gets traits (does Intimidate help it: Competitive, Defiant, Guard Dog; hurt it: a
physical attacker; can it block Fake Out and other priority: Queenly Majesty, Armor Tail, Dazzling; is it immune to
Fake Out; does it redirect). `bring_extra` and `lead_extra` turn these into additive terms for the subset and lead
scores. All weights are judgment, not tuned.
"""

from __future__ import annotations

from dataclasses import dataclass

from . import rules

BLOCKERS = {"queenlymajesty", "armortail", "dazzling"}
REDIRECTORS = {"followme", "ragepowder"}
LEAD_SETUP = {"tailwind", "trickroom", "followme", "ragepowder", "helpinghand", "fakeout"}

# weights
W_INT_PUNISH = 1.0         # a Competitive/Defiant mon's gain per unit chance of an Intimidate lead
W_FO_COST = 0.8            # a Fake Out costs its target this fraction of one attacking turn
BACK_COVER = 0.35          # share of the Fake Out cost that remains when the blocker waits in the back (it switches in)
W_BRING_PUNISH = 0.6
W_BRING_COVER = 0.5
W_REDIRECT_FOE = 0.15      # single-target lead facing a Follow Me / Rage Powder user
W_BEATUP_COMBO = 0.6       # a Beat Up user leading with a Justified partner (the partner starts at +2..+4 Attack)
W_REDIRECT_OWN = 0.3       # a redirector shields its partner from this share of the partner's incoming damage


@dataclass
class Pressure:
    lead_p: list[float]        # per foe: chance it is in their lead pair
    p_int: float               # chance their lead has an Intimidate user
    p_fo: float                # ... a Fake Out user
    p_redirect: float          # ... a Follow Me / Rage Powder user
    n_prio: int                # foes (of the six) with a priority attack besides Fake Out


@dataclass
class Traits:
    punish: float              # gain from an Intimidate (Competitive/Defiant/Guard Dog), 0 otherwise
    hurt: float                # loss from an Intimidate (a physical attacker without immunity or a reaction)
    blocker: bool              # its side blocks Fake Out and other priority moves
    fo_immune: bool            # a Fake Out does nothing to it (Ghost)
    redirector: bool
    spread_share: float        # share of its damaging moves that hit both foes
    beatup: bool = False       # has Beat Up (aimed at a Justified partner it gives that partner +1 Attack per healthy member)
    justified: bool = False    # Justified with a physical attack


def _abilities(v) -> set[str]:
    return {v.calc.ability} | ({v.mega_calc.ability} if v.mega_calc else set())


def foe_pressure(dex, foes: list) -> Pressure:
    """Lead propensity: foes that start the game (Fake Out, Intimidate, speed control, redirection) lead more often."""
    w = []
    for f in foes:
        mv = set(f.moves)
        weight = 1.0
        weight += 0.6 * ("fakeout" in mv) + 0.5 * ("intimidate" in _abilities(f))
        weight += 0.4 * bool(mv & {"tailwind", "trickroom", "followme", "ragepowder", "helpinghand"})
        w.append(weight)
    total = sum(w) or 1.0
    lead_p = [min(0.9, 2.0 * x / total) for x in w]

    def anyp(pred) -> float:
        q = 1.0
        for f, p in zip(foes, lead_p):
            if pred(f):
                q *= 1 - p
        return 1 - q

    def prio_attack(f) -> bool:
        for m in f.moves:
            d = dex.moves.get(m)
            if d and d.get("priority", 0) > 0 and d["category"] != "Status" and m != "fakeout":
                return True
        return False

    return Pressure(lead_p, anyp(lambda f: "intimidate" in _abilities(f)), anyp(lambda f: "fakeout" in f.moves),
                    anyp(lambda f: bool(set(f.moves) & REDIRECTORS)), sum(1 for f in foes if prio_attack(f)))


def traits(dex, v) -> Traits:
    abil = _abilities(v)
    cats = []
    for m in v.moves:
        d = dex.moves.get(m)
        if d and d["category"] != "Status":
            cats.append(d)
    phys = sum(1 for d in cats if d["category"] == "Physical")
    spec = sum(1 for d in cats if d["category"] == "Special")
    punish = 0.0
    if "competitive" in abil:
        punish = 0.35 if spec else 0.05
    if "defiant" in abil:
        punish = max(punish, 0.35 if phys else 0.05)
    if abil & {"guarddog", "contrary"}:
        punish = max(punish, 0.15)
    immune = bool(abil & rules.INTIMIDATE_IMMUNE)
    hurt = 0.0
    if not punish and not immune and phys > spec:
        hurt = 0.2
    spread = sum(1 for d in cats if d["target"] in ("allAdjacentFoes", "allAdjacent"))
    return Traits(punish + (0.05 if immune else 0.0), hurt, bool(abil & BLOCKERS), "Ghost" in v.calc.types,
                  bool(set(v.moves) & REDIRECTORS), spread / len(cats) if cats else 0.0,
                  "beatup" in v.moves, "justified" in abil and phys > 0)


def bring_extra(sub: tuple[int, ...], tr: list[Traits], p: Pressure, punish_w: float = W_BRING_PUNISH) -> float:
    """Extra value of bringing `sub`: something that profits from Intimidate, something that can block Fake Out and
    priority (kept in the back it covers the whole game)."""
    v = punish_w * p.p_int * max((tr[i].punish for i in sub), default=0.0)
    need = min(1.0, 0.7 * p.p_fo + 0.15 * p.n_prio)
    if any(tr[i].blocker for i in sub):
        v += W_BRING_COVER * need
    if any(tr[i].beatup for i in sub) and any(tr[i].justified for i in sub):
        v += 0.5 * W_BEATUP_COMBO
    return v


def lead_extra(pair: tuple[int, int], brought: tuple[int, ...], tr: list[Traits], p: Pressure, offavg: list[float],
               dfn_avg: list[float]) -> float:
    """Extra value of leading `pair`: Intimidate, Fake Out exposure and who covers it, redirection."""
    x, y = pair
    v = p.p_int * W_INT_PUNISH * sum(tr[i].punish - tr[i].hurt for i in pair)
    target = x if offavg[x] >= offavg[y] else y
    if not tr[target].fo_immune:
        cost = p.p_fo * W_FO_COST * offavg[target]
        if any(tr[i].blocker for i in pair):
            cost = 0.0
        elif any(tr[i].blocker for i in brought if i not in pair):
            cost *= BACK_COVER
        v -= cost
    v -= p.p_redirect * W_REDIRECT_FOE * (1.0 - sum(tr[i].spread_share for i in pair) / 2.0)
    if (tr[x].beatup and tr[y].justified) or (tr[y].beatup and tr[x].justified):
        v += W_BEATUP_COMBO
    for r, o in ((x, y), (y, x)):
        if tr[r].redirector:
            v += W_REDIRECT_OWN * dfn_avg[o]
    return v
