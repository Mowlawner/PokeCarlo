"""Entry hazards for the singles bot (Stealth Rock, Spikes, Toxic Spikes, Sticky Web) and their removal.

Doubles teams almost never run hazards and the doubles bot has never modelled them (the moves are in setsanity.BAD_IN_DOUBLES),
but in singles they decide matches: every switch-in pays, so the bot has to price them both ways. Everything here is gated by
the format being singles, so the doubles policy is untouched.

Units are the scorer's "fraction of one Pokemon's HP". Values are judgment, as in lead.py.
"""

from __future__ import annotations

from dataclasses import replace

from poke_env.battle import SideCondition

from ..calc import CalcField, grounded, type_mod

SETTERS = {"stealthrock": SideCondition.STEALTH_ROCK, "spikes": SideCondition.SPIKES,
           "toxicspikes": SideCondition.TOXIC_SPIKES, "stickyweb": SideCondition.STICKY_WEB}
REMOVERS = {"rapidspin", "defog", "courtchange", "mortalspin", "tidyup"}
SPIKE_LOSS = {1: 1 / 8, 2: 1 / 6, 3: 1 / 4}
MAX_LAYERS = {"spikes": 3, "toxicspikes": 2, "stealthrock": 1, "stickyweb": 1}
TOXIC_COST = 0.12          # a Pokemon poisoned on entry (badly poisoned from two layers): about this much of its HP and tempo
WEB_COST = 0.08            # -1 Speed on entry
ABSORB_BONUS = 0.06        # a grounded Poison-type absorbing Toxic Spikes spares the later switch-ins (small)
BOTH_SIDES = {"defog", "tidyup"}      # clear the hazards on both sides (Rapid Spin and Mortal Spin: ours only)
SWAP = {"courtchange"}               # swaps the two sides' hazards
BOOTS = "heavydutyboots"


def on_side(view, mine: bool) -> dict[str, int]:
    sc = view.battle.side_conditions if mine else view.battle.opponent_side_conditions
    return {"stealthrock": int(SideCondition.STEALTH_ROCK in sc),
            "spikes": int(sc.get(SideCondition.SPIKES, 0) or 0),
            "toxicspikes": int(sc.get(SideCondition.TOXIC_SPIKES, 0) or 0),
            "stickyweb": int(SideCondition.STICKY_WEB in sc)}


def entry_parts(dex, view, mon, mine: bool, full: bool = False, h: dict | None = None) -> tuple[float, float]:
    """(HP fraction `mon` loses coming in, soft charge for status / Speed / absorbed hazards) against the hazards on its side.

    `h` overrides the side's hazards (for marginal values). With `full`, a grounded Poison-type that comes in against Toxic Spikes absorbs them:
    a small negative soft charge (their later victims are spared) instead of a cost."""
    h = on_side(view, mine) if h is None else h
    if not any(h.values()):
        return 0.0, 0.0
    c = mon.calc
    if c.item == BOOTS:
        return 0.0, 0.0
    hp = soft = 0.0
    if h["stealthrock"]:
        steps = type_mod(dex, "Rock", c.types, "stealthrock", "")
        hp += 0.125 * (2 ** steps if steps is not None else 0)
    f = CalcField(doubles=False)
    if grounded(c, f):
        if h["spikes"]:
            hp += SPIKE_LOSS[min(h["spikes"], 3)]
        if h["toxicspikes"]:
            if full and "Poison" in c.types:
                soft -= ABSORB_BONUS * h["toxicspikes"]
            elif "Poison" not in c.types and "Steel" not in c.types and not c.status \
                    and c.ability not in ("immunity", "poisonheal", "magicguard", "comatose"):
                soft += TOXIC_COST * h["toxicspikes"]
        if h["stickyweb"]:
            soft += WEB_COST
    if c.ability == "magicguard":
        hp, soft = 0.0, (WEB_COST if h["stickyweb"] and grounded(c, f) else 0.0)
    return hp, soft


def entry_cost(dex, view, mon, mine: bool, full: bool = False, h: dict | None = None) -> float:
    """What `mon` loses coming in against the hazards on its side (HP fraction, with small charges for status and Speed)."""
    hp, soft = entry_parts(dex, view, mon, mine, full, h)
    return hp + soft


def entered(mon, hp_loss: float):
    """`mon` as it stands right after switching in against hazards: HP reduced by the entry chip (so KO chances are computed on what is left)."""
    if hp_loss <= 0:
        return mon
    c = mon.calc
    hp = max(1, c.cur_hp - round(hp_loss * c.max_hp))
    return replace(mon, calc=replace(c, hp=hp), hp_frac=max(0.0, mon.hp_frac - hp_loss))


def foe_bench_estimate(view, picked: int = 3) -> float:
    """How many more foes are expected to switch in: unseen or benched foes, capped by what a bring of `picked` still holds."""
    fainted = sum(1 for p in view.battle.opponent_team.values() if p.fainted)
    alive_brought = max(0, picked - fainted)
    return float(max(0, min(len(view.opp_bench), alive_brought - 1)))


def _bench_cost(dex, view, bench, h: dict, full: bool, mine: bool) -> float:
    """What the bench would pay in all against hazards `h` (the removal-value scale: 0.8 x the mean entry cost x at most two switch-ins)."""
    if not bench or not any(h.values()):
        return 0.0
    return 0.8 * sum(entry_cost(dex, view, b, mine, full, h) for b in bench) / len(bench) * min(len(bench), 2)


def setter_value(view, move_id: str, picked: int = 3, full: bool = False) -> float:
    """Value of laying a hazard on the foe's side: what each expected switch-in will pay, discounted for later layers.

    With `full`: a foe with Magic Bounce (active) sends it back (a loss, not a gain), and the per-switch-in value follows the foes' actual
    typing / Heavy-Duty Boots on the bench (a Charizard pays four times what a Kingambit does) instead of one flat average."""
    h = on_side(view, False)
    layers = h[move_id]
    if layers >= MAX_LAYERS[move_id]:
        return -0.2
    if full and any(f is not None and f.calc.ability == "magicbounce" for f in view.opp):
        return -0.3
    n = foe_bench_estimate(view, picked)
    if full and view.opp_bench:
        h2 = dict(h)
        h2[move_id] = layers + 1
        bench = [b for b in view.opp_bench if b.hp_frac > 0] or list(view.opp_bench)
        per = sum(entry_cost(view.dex, view, b, False, True, h2) - entry_cost(view.dex, view, b, False, True, h) for b in bench) / len(bench)
        if move_id == "spikes":
            per *= 0.7                 # (the grounded share is already in the typed cost; this keeps the later-layer discount)
        return per * n
    if move_id == "stealthrock":
        per = 0.125 * 1.1
    elif move_id == "spikes":
        per = (SPIKE_LOSS[layers + 1] - SPIKE_LOSS.get(layers, 0.0)) * 0.7      # grounded share
    elif move_id == "toxicspikes":
        per = TOXIC_COST * 0.6
    else:
        per = WEB_COST
    return per * n


def removal_value(dex, view, picked: int = 3, move_id: str = "", foe=None, full: bool = False) -> float:
    """Value of clearing the hazards on our side: the cost our remaining bench would have paid.

    With `full`: Rapid Spin does nothing to a Ghost-type target (the move is immune), Defog and Tidy Up also clear the hazards we laid on the foe's
    side (a loss), and Court Change swaps the two sides' hazards (our bench stops paying ours and starts paying theirs; the foe's bench the reverse)."""
    mine_h, theirs_h = on_side(view, True), on_side(view, False)
    if not full:
        if not any(mine_h.values()):
            return 0.0
        bench = [b for b in view.my_bench if b.hp_frac > 0]
        n = len(bench)
        if not n:
            return 0.0
        return 0.8 * sum(entry_cost(dex, view, b, True) for b in bench) / n * min(n, 2)
    if move_id == "rapidspin" and foe is not None and "Ghost" in foe.calc.types:
        return 0.0
    us = [b for b in view.my_bench if b.hp_frac > 0]
    them = [b for b in view.opp_bench if b.hp_frac > 0][:int(foe_bench_estimate(view, picked))]
    ours = _bench_cost(dex, view, us, mine_h, True, True)
    if move_id in BOTH_SIDES:
        return ours - _bench_cost(dex, view, them, theirs_h, True, False)
    if move_id in SWAP:
        return (ours + _bench_cost(dex, view, them, mine_h, True, False)
                - _bench_cost(dex, view, them, theirs_h, True, False) - _bench_cost(dex, view, us, theirs_h, True, True))
    return ours
