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


def illusion_brought_p(revealed_other: int, bring: int, team: int) -> float:
    """P(an opposing Illusion user was brought at all), given that `revealed_other` distinct *other* members of that
    team have been seen in this battle. With a uniformly chosen bring of `bring` from `team`, that is
    (bring - r) / (team - r): 4/6 before anything is seen in doubles, 0 once all four brought Pokemon have been seen
    without it. A disguise never adds a species (Illusion copies a brought teammate), so distinct species are real."""
    if revealed_other >= bring:
        return 0.0
    return (bring - revealed_other) / max(team - revealed_other, 1)


def illusion_weight(displayed: Sequence[str], hidden_users: int, n_brought_left: int = 3,
                    p_brought: float = 1.0) -> list[float]:
    """P(each active foe is really an unrevealed Illusion user), by slot.

    `displayed` are the active foes' species ids, `hidden_users` how many unrevealed, unfainted
    Zoroark/Zorua the opponent's sheet lists. If it was brought, the disguise is one of the brought Pokemon not yet
    confirmed elsewhere, so each active foe is the impostor with probability ~1/n_brought_left; that is scaled by
    `p_brought` (see `illusion_brought_p`). A species that appears in both slots is certain to include one (each is
    then 50%, whatever the prior)."""
    if hidden_users <= 0:
        return [0.0] * len(displayed)
    out = []
    for sp in displayed:
        if sp and sum(1 for d in displayed if d == sp) > 1:
            out.append(0.5)
        else:
            out.append(min(1.0, hidden_users / max(n_brought_left, 1)) * p_brought)
    return [0.0 if not sp else w for sp, w in zip(displayed, out)]


# ---- archetype play: heuristics shared by both sides, not per-team scripts -------------------------------

TRAP_ABILITIES = {"shadowtag", "arenatrap", "magnetpull"}
TRAP_MOVES = {"meanlook", "block", "spiritshackle", "anchorshot", "jawlock", "thousandwaves", "octolock"}
MOVE_TRAP_P = 0.7                   # a trapping move that is still to be used lands this often
SCREEN_TURNS = 2.0                  # screens last 5 turns; count the first couple as ours
SCREEN_REDUCTION = 1 / 3            # doubles: damage x2/3
PERISH_COST = 0.15                  # per Pokemon of ours that also gets the counter, if it can leave
PERISH_STUCK_COST = 0.5             # ... if it cannot
SETUP_COVER = 0.7                   # share of a setup move's unrealised value a redirector secures
SETTER_COVER_FAKE_OUT = 0.3         # Fake Out beside a Tailwind / Trick Room setter
STALL_PERISH = 0.35                 # Protect value per trapped foe that is counting down
STALL_FIELD = 0.18                  # Protect while a hostile Trick Room / Tailwind runs out


def _trap_immune(foe) -> bool:
    return "Ghost" in foe.types or foe.item == "shedshell"


def trap_chance(trappers: Sequence[tuple[str, Sequence[str]]], foe) -> float:
    """P(`foe` cannot switch out) given our actives as (ability, moves). Ghosts and Shed Shell always
    escape. Shadow Tag / Arena Trap (grounded) / Magnet Pull (Steel) trap at once, a trapping move only
    if we still get to use it."""
    if _trap_immune(foe):
        return 0.0
    grounded = "Flying" not in foe.types and foe.ability != "levitate" and foe.item != "airballoon"
    best = 0.0
    for ability, moves in trappers:
        if ability == "shadowtag" and foe.ability != "shadowtag":
            best = 1.0
        elif ability == "arenatrap" and grounded:
            best = 1.0
        elif ability == "magnetpull" and "Steel" in foe.types:
            best = 1.0
        elif TRAP_MOVES & set(moves):
            best = max(best, MOVE_TRAP_P)
    return best


def perish_song_value(trap: Sequence[float], already: Sequence[bool], n_mine: int, can_leave: bool) -> float:
    """Value of Perish Song: foes that cannot switch die in three turns, while our own Pokemon must
    switch out or stall. `trap` is the trap chance per active foe, `already` whether it already counts down."""
    fresh = [t for t, a in zip(trap, already) if not a]
    if not fresh:
        return -0.3
    cost = (PERISH_COST if can_leave else PERISH_STUCK_COST) * n_mine
    return 0.6 * sum(fresh) + 0.04 * len(fresh) - cost


def perish_leave_value(my_counter: int | None, my_expiring: int, foe_expiring_trapped: int) -> float:
    """Bonus for switching out a Pokemon whose Perish count is about to hit zero, unless we trade favourably:
    more trapped foes expire this turn than Pokemon of ours."""
    if my_counter is None or my_counter > 1:
        return 0.0
    return 0.0 if foe_expiring_trapped > my_expiring else 1.2


def perish_stall_value(foe_counters: Sequence[int | None], trap: Sequence[float], succ: float) -> float:
    """Protect while trapped foes count down: we only need to survive the turns."""
    return succ * STALL_PERISH * sum(t for c, t in zip(foe_counters, trap) if c is not None and c > 0)


def hostile_field_stall(hurts_us: bool, turns_left: int, succ: float) -> float:
    """Protect to burn turns of an opposing Trick Room / Tailwind that favours the other side."""
    if not hurts_us or turns_left <= 1:
        return 0.0
    return succ * STALL_FIELD * min(turns_left, 4) / 4


def screens_value(incoming_total: float, category_share: float) -> float:
    """Reflect / Light Screen / Aurora Veil are worth the damage they shave off the next few turns.
    `incoming_total` is the foes' predicted damage on our actives, `category_share` the share of it the
    screen covers (1.0 for Aurora Veil)."""
    return min(0.8, max(0.1, SCREEN_REDUCTION * SCREEN_TURNS * incoming_total * category_share))


def setup_cover_bonus(setup_raw: float, setup_taken: float) -> float:
    """A redirector protects the setter, so the part of the setup value that danger discounting removed comes back."""
    return SETUP_COVER * max(0.0, setup_raw - setup_taken)


INTIMIDATE_IMMUNE = {"clearbody", "whitesmoke", "fullmetalbody", "hypercutter", "innerfocus", "oblivious",
                     "owntempo", "scrappy", "mirrorarmor"}


def intimidate_boosts(ability: str) -> dict[str, int]:
    """Stat changes an Intimidate hit causes on a Pokemon with `ability`: -1 Attack, unless it is immune, and the
    reactions it triggers (Defiant +2 Attack, Competitive +2 Sp. Atk, Rattled +1 Speed, Contrary reverses the drop,
    Guard Dog turns it into +1 Attack)."""
    if ability in INTIMIDATE_IMMUNE:
        return {}
    if ability == "guarddog":
        return {"atk": 1}
    if ability == "contrary":
        return {"atk": 1}
    out = {"atk": -1}
    if ability == "defiant":
        out["atk"] += 2
    elif ability == "competitive":
        out["spa"] = 2
    elif ability == "rattled":
        out["spe"] = 1
    return out


def stat_drop_reaction(ability: str, drops: dict[str, int]) -> dict[str, int]:
    """Boosts a Pokemon gains when a foe's move lowers its stats (Defiant, Competitive)."""
    n = sum(1 for v in drops.values() if v < 0)
    if not n:
        return {}
    if ability == "defiant":
        return {"atk": 2 * n}
    if ability == "competitive":
        return {"spa": 2 * n}
    return {}


def contrary_boosts(boosts: dict, ability: str) -> dict:
    """Stat changes a Pokemon gives itself, as they land: reversed by Contrary, doubled by Simple."""
    k = -1 if ability == "contrary" else 2 if ability == "simple" else 1
    return {s: n * k for s, n in boosts.items()}


def self_move_boosts(data: dict, ability: str = "") -> dict:
    """The user's own stat changes from a damaging move that hits: `self.boosts` (Leaf Storm, Close Combat, Draco Meteor),
    a sure `secondary.self.boosts` (Flame Charge, Trailblaze) or `selfBoost` (Scale Shot); Contrary reverses them."""
    out: dict = {}
    for src in ((data.get("self") or {}).get("boosts"), (data.get("selfBoost") or {}).get("boosts")):
        for s, n in (src or {}).items():
            out[s] = out.get(s, 0) + n
    sec = data.get("secondary") or {}
    if sec.get("chance") == 100:
        for s, n in ((sec.get("self") or {}).get("boosts") or {}).items():
            out[s] = out.get(s, 0) + n
    return contrary_boosts(out, ability) if out else {}
