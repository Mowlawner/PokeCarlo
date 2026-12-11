"""Entry hazards for the singles bot (Stealth Rock, Spikes, Toxic Spikes, Sticky Web) and their removal.

Doubles teams almost never run hazards and the doubles bot has never modelled them (the moves are in setsanity.BAD_IN_DOUBLES),
but in singles they decide matches: every switch-in pays, so the bot has to price them both ways. Everything here is gated by
the format being singles, so the doubles policy is untouched.

Units are the scorer's "fraction of one Pokemon's HP". Values are judgment, as in lead.py.
"""

from __future__ import annotations

from poke_env.battle import SideCondition

from ..calc import CalcField, grounded, type_mod

SETTERS = {"stealthrock": SideCondition.STEALTH_ROCK, "spikes": SideCondition.SPIKES,
           "toxicspikes": SideCondition.TOXIC_SPIKES, "stickyweb": SideCondition.STICKY_WEB}
REMOVERS = {"rapidspin", "defog", "courtchange", "mortalspin", "tidyup"}
SPIKE_LOSS = {1: 1 / 8, 2: 1 / 6, 3: 1 / 4}
MAX_LAYERS = {"spikes": 3, "toxicspikes": 2, "stealthrock": 1, "stickyweb": 1}
TOXIC_COST = 0.12          # a Pokemon poisoned on entry (badly poisoned from two layers): about this much of its HP and tempo
WEB_COST = 0.08            # -1 Speed on entry
BOOTS = "heavydutyboots"


def on_side(view, mine: bool) -> dict[str, int]:
    sc = view.battle.side_conditions if mine else view.battle.opponent_side_conditions
    return {"stealthrock": int(SideCondition.STEALTH_ROCK in sc),
            "spikes": int(sc.get(SideCondition.SPIKES, 0) or 0),
            "toxicspikes": int(sc.get(SideCondition.TOXIC_SPIKES, 0) or 0),
            "stickyweb": int(SideCondition.STICKY_WEB in sc)}


def entry_cost(dex, view, mon, mine: bool) -> float:
    """What `mon` loses coming in against the hazards on its side (HP fraction, with small charges for status and Speed)."""
    h = on_side(view, mine)
    if not any(h.values()):
        return 0.0
    c = mon.calc
    if c.item == BOOTS:
        return 0.0
    cost = 0.0
    if h["stealthrock"]:
        steps = type_mod(dex, "Rock", c.types, "stealthrock", "")
        cost += 0.125 * (2 ** steps if steps is not None else 0)
    f = CalcField(doubles=False)
    if grounded(c, f):
        if h["spikes"]:
            cost += SPIKE_LOSS[min(h["spikes"], 3)]
        if h["toxicspikes"] and "Poison" not in c.types and "Steel" not in c.types and not c.status \
                and c.ability not in ("immunity", "poisonheal", "magicguard", "comatose"):
            cost += TOXIC_COST * h["toxicspikes"]
        if h["stickyweb"]:
            cost += WEB_COST
    if c.ability == "magicguard":
        cost = min(cost, (WEB_COST if h["stickyweb"] and grounded(c, f) else 0.0))
    return cost


def foe_bench_estimate(view, picked: int = 3) -> float:
    """How many more foes are expected to switch in: unseen or benched foes, capped by what a bring of `picked` still holds."""
    fainted = sum(1 for p in view.battle.opponent_team.values() if p.fainted)
    alive_brought = max(0, picked - fainted)
    return float(max(0, min(len(view.opp_bench), alive_brought - 1)))


def setter_value(view, move_id: str, picked: int = 3) -> float:
    """Value of laying a hazard on the foe's side: what each expected switch-in will pay, discounted for later layers."""
    h = on_side(view, False)
    layers = h[move_id]
    if layers >= MAX_LAYERS[move_id]:
        return -0.2
    n = foe_bench_estimate(view, picked)
    if move_id == "stealthrock":
        per = 0.125 * 1.1
    elif move_id == "spikes":
        per = (SPIKE_LOSS[layers + 1] - SPIKE_LOSS.get(layers, 0.0)) * 0.7      # grounded share
    elif move_id == "toxicspikes":
        per = TOXIC_COST * 0.6
    else:
        per = WEB_COST
    return per * n


def removal_value(dex, view, picked: int = 3) -> float:
    """Value of clearing the hazards on our side: the cost our remaining bench would have paid."""
    if not any(on_side(view, True).values()):
        return 0.0
    bench = [b for b in view.my_bench if b.hp_frac > 0]
    n = len(bench)
    if not n:
        return 0.0
    return 0.8 * sum(entry_cost(dex, view, b, True) for b in bench) / n * min(n, 2)
