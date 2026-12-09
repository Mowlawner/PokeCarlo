"""Small battle rules the greedy bot applies, as pure functions so they can be unit-tested.

Each one answers a question the bot used to get wrong (found in Battle Lab calibration logs):

* `contact_recoil`   - Rocky Helmet / Rough Skin / Iron Barbs punish contact moves.
* `redirect_split`   - a single-target move aimed past a Follow Me / Rage Powder user is redirected.
* `speed_drop_value` - lowering foes' Speed (Icy Wind, Electroweb) helps, except under Trick Room.
* `low_hp_protect`   - a nearly dead Pokemon that will probably be KO'd should Protect.
* `illusion_weight`  - an enemy Zoroark that has not been revealed may be any displayed foe.
"""

from __future__ import annotations

from typing import Sequence

ROCKY_HELMET = 1 / 6
ROUGH_SKIN = 1 / 8                  # Rough Skin, Iron Barbs
REDIRECT_MOVES = {"followme", "ragepowder", "spotlight"}
REDIRECT_P = 0.55                   # chance a foe that knows Follow Me / Rage Powder uses it this turn
UNREDIRECTABLE_ABILITIES = {"stalwart", "propellertail"}
UNREDIRECTABLE_MOVES = {"snipeshot"}
SINGLE_TARGET = {"normal", "any", "adjacentFoe", "randomNormal"}
SPEED_DROP = 0.08                   # per foe hit by a guaranteed Speed drop (outside Trick Room)
SPEED_DROP_TRICK_ROOM = -0.12       # under Trick Room a slower foe moves first
LOW_HP = 0.4                        # "low": below this share of max HP
LOW_HP_PROTECT = 0.5                # extra Protect value at full danger
ILLUSION_USERS = {"zoroark", "zoroarkhisui", "zorua", "zoruahisui"}


def contact_recoil(move: dict, attacker, defender) -> float:
    """Share of the attacker's max HP lost by making contact with `defender` (0 if no contact)."""
    if not (move.get("flags") or {}).get("contact"):
        return 0.0
    if attacker.ability == "longreach" or attacker.item == "protectivepads":
        return 0.0
    loss = 0.0
    if defender.item == "rockyhelmet":
        loss += ROCKY_HELMET
    if defender.ability in ("roughskin", "ironbarbs"):
        loss += ROUGH_SKIN
    return loss


def redirect_split(move: dict, attacker, foes: Sequence, target_slot: int) -> tuple[int, float] | None:
    """(slot of the redirecting foe, probability) when a single-target `move` aimed at foe slot
    `target_slot` can be pulled onto its partner by Follow Me / Rage Powder; None if it cannot.

    `foes` are the two opposing slots (MonView or None). Spread moves never redirect, Stalwart /
    Propeller Tail / Snipe Shot ignore it, and Rage Powder does not affect Grass types, Overcoat
    or Safety Goggles users."""
    if move.get("target") not in SINGLE_TARGET or move["id"] in UNREDIRECTABLE_MOVES:
        return None
    if attacker.ability in UNREDIRECTABLE_ABILITIES:
        return None
    for r, foe in enumerate(foes):
        if foe is None or r == target_slot:
            continue
        for rm in REDIRECT_MOVES & set(foe.moves):
            if rm == "ragepowder" and ("Grass" in attacker.types or attacker.ability == "overcoat"
                                       or attacker.item == "safetygoggles"):
                continue
            return r, REDIRECT_P
    return None


def speed_drop_value(trick_room: bool, n_targets: int, act: float = 1.0) -> float:
    """Value of a guaranteed Speed drop on `n_targets` foes; negative under Trick Room, where the
    slowed foe moves *earlier*."""
    return (SPEED_DROP_TRICK_ROOM if trick_room else SPEED_DROP) * n_targets * act


def low_hp_protect(hp_frac: float, danger: float, succ: float) -> float:
    """Bonus for Protect when the user is low on HP and likely to be KO'd before it can act."""
    if hp_frac >= LOW_HP or danger < 0.3:
        return 0.0
    return succ * LOW_HP_PROTECT * danger * (1 - hp_frac / LOW_HP * 0.5)


def illusion_weight(displayed: Sequence[str], hidden_users: int, n_brought_left: int = 3) -> list[float]:
    """P(each active foe is really an unrevealed Illusion user), by slot.

    `displayed` are the active foes' species ids, `hidden_users` how many unrevealed, unfainted
    Zoroark/Zorua the opponent's sheet lists. The disguise is one of the other brought Pokemon, so each
    active foe is the impostor with probability ~1/n_brought_left; a species that appears in both
    slots is certain to include one (each is then 50%)."""
    if hidden_users <= 0:
        return [0.0] * len(displayed)
    out = []
    for sp in displayed:
        if sp and sum(1 for d in displayed if d == sp) > 1:
            out.append(0.5)
        else:
            out.append(min(1.0, hidden_users / max(n_brought_left, 1)))
    return [0.0 if not sp else w for sp, w in zip(displayed, out)]
