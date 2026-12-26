"""Set sanity: catch and repair generated sets that make no sense.

The usage-prior sampler mixes marginals (nature, spread, moves, item are drawn from different species-level distributions or
resampled independently), so it can produce a physical attacker with Special Attack points, a fast attacker with a
Speed-lowering nature, singles-only moves in doubles, or an item that can never trigger. `check_set` lists the problems,
`repair_set` fixes them locally (moves first, then stat points, then the nature), and `repair_items` swaps items that cannot
trigger. Sets that the user fixed (build-around sets, fixtures, required moves/items) are never touched.

Rules (stat points are 0-32 per stat, 66 total):
  * a move is bad if it is singles-only/useless in doubles (Stealth Rock, Spikes, Swagger, ...) or doubles-only in singles;
  * Attack points only with a move that uses Attack, Special Attack points only with a move that uses Special Attack,
    and the primary attack stat (most attacks) holds at least as many points as the secondary one
    (Foul Play uses the target's Attack and Body Press uses Defense, so they don't count);
  * the nature must not lower the stat the set attacks with, must not raise an attack stat nothing uses, and must not lower
    Speed when the set invests in Speed (8 or more points; a Trick Room set with 0-2 Speed points keeps its minus-Speed nature);
  * the item must be able to trigger (see deadweight.unusable_items) and fit the moves (Choice Band needs a physical move,
    Assault Vest no status moves, Choice items no status moves via coherent_moves in the generator).
"""

from __future__ import annotations

import random
from dataclasses import replace

from .dex import Dex, to_id

STATS = ("hp", "atk", "def", "spa", "spd", "spe")
BAD_IN_DOUBLES = {"stealthrock", "spikes", "toxicspikes", "swagger", "attract", "roar", "whirlwind", "sleeptalk", "snore",
                  "nightmare", "dreameater", "splash", "celebrate"}
BAD_IN_SINGLES = {"followme", "ragepowder", "helpinghand", "allyswitch", "wideguard", "quickguard", "matblock", "afteryou",
                  "decorate", "coaching"}
JUNK_MOVES = {"hyperbeam", "gigaimpact", "uproar", "struggle", "tackle", "scratch", "pound", "splash", "bide"}   # recharge / locks / no-ops
SLOW_SP = 8          # Speed points at or above this make a Speed-lowering nature a mistake
UNUSED_SP = 0        # any point in an attack stat nothing uses is wasted


def bad_moves(set_, dex: Dex) -> list[str]:
    bad = BAD_IN_DOUBLES if dex.format.doubles else BAD_IN_SINGLES
    out = [m for m in set_.moves if to_id(m) in bad or to_id(m) in JUNK_MOVES]
    out += [m for m in off_role_moves(set_, dex) if m not in out]
    return out


def _is_stab(set_, dex: Dex, mv: dict) -> bool:
    sp = dex.get_species(set_.species) or {}
    types = set(sp.get("types") or [])
    if dex.mega_forme(set_.species, set_.item):
        types |= set((dex.get_species(dex.mega_forme(set_.species, set_.item)) or {}).get("types") or [])
    return mv.get("type") in types


def off_role_moves(set_, dex: Dex) -> list[str]:
    """Damaging moves that do not fit the set: they use an attack stat the set has not invested in (the main attack stat
    holds 20+ points, this one at most 2 and its nature does not raise it), or a non-STAB recoil move that is the fourth
    attack beside three STAB attacks (Wood Hammer on a Mimikyu with Play Rough / Shadow Sneak / Shadow Claw)."""
    users = attack_users(set_, dex)
    prim = primary_attack(set_, users)
    out = []
    plus = dex.natures.get(to_id(set_.nature), {}).get("plus")
    damaging = []
    for m in set_.moves:
        mv = dex.moves.get(to_id(m))
        if mv and mv["category"] != "Status" and (mv.get("basePower") or 0) > 0 and not (
                mv.get("overrideOffensivePokemon") == "target" or mv.get("overrideOffensiveStat") in ("def", "spd")):
            damaging.append((m, mv))
    if prim:
        other = "spa" if prim == "atk" else "atk"
        oi, pi = STATS.index(other), STATS.index(prim)
        if set_.evs[pi] >= 20 and set_.evs[oi] <= 2 and plus != other:
            for m, mv in damaging:
                utility = (mv.get("priority", 0) > 0 or mv.get("selfSwitch") or mv.get("forceSwitch")
                           or (mv.get("self") or {}).get("boosts") or (mv.get("secondary") or {}).get("self"))
                if (mv["category"] == "Physical") == (other == "atk") and len(damaging) > 1 and not utility:
                    out.append(m)
    stab = [m for m, mv in damaging if _is_stab(set_, dex, mv)]
    if len(damaging) >= 4 or len(stab) >= 3:
        for m, mv in damaging:
            if not _is_stab(set_, dex, mv) and mv.get("recoil") and len(stab) >= 3 and m not in out:
                out.append(m)
    return out


def attack_users(set_, dex: Dex) -> dict[str, int]:
    """How many damaging moves use own Attack / Special Attack."""
    users = {"atk": 0, "spa": 0}
    for m in set_.moves:
        mv = dex.moves.get(to_id(m))
        if not mv or mv["category"] == "Status" or not (mv.get("basePower") or mv.get("damage") or mv.get("ohko")):
            continue
        if mv.get("overrideOffensivePokemon") == "target" or mv.get("overrideOffensiveStat") in ("def", "spd"):
            continue    # Foul Play, Body Press
        users["atk" if mv["category"] == "Physical" else "spa"] += 1
    return users


def primary_attack(set_, users: dict[str, int]) -> str | None:
    if not users["atk"] and not users["spa"]:
        return None
    if users["atk"] != users["spa"]:
        return "atk" if users["atk"] > users["spa"] else "spa"
    return "atk" if set_.evs[1] >= set_.evs[3] else "spa"


def check_set(set_, dex: Dex) -> list[tuple[str, str]]:
    """(code, text) per problem in one set (item triggering is checked at team level by `check_team`)."""
    out: list[tuple[str, str]] = []
    bad = BAD_IN_DOUBLES if dex.format.doubles else BAD_IN_SINGLES
    off = set(off_role_moves(set_, dex))
    for m in bad_moves(set_, dex):
        if to_id(m) in bad:
            out.append(("bad-move", f"{set_.species}: {m} is {'singles-only/useless in doubles' if dex.format.doubles else 'doubles-only'}"))
        elif to_id(m) in JUNK_MOVES:
            out.append(("junk-move", f"{set_.species}: {m} (recharge, lock-in or no-op move)"))
        elif m in off:
            out.append(("off-role-move", f"{set_.species}: {m} does not fit the set (uses an attack stat it has not invested in, "
                        f"or a non-STAB recoil move as the fourth attack)"))
    users = attack_users(set_, dex)
    for stat, idx in (("atk", 1), ("spa", 3)):
        if not users[stat] and set_.evs[idx] > UNUSED_SP:
            out.append(("wasted-points", f"{set_.species}: {set_.evs[idx]} {stat.capitalize()} points but no move uses {stat.capitalize()}"))
    nat = dex.natures.get(to_id(set_.nature), {})
    plus, minus = nat.get("plus"), nat.get("minus")
    prim = primary_attack(set_, users)
    minor = {"atk": "spa", "spa": "atk"}.get(prim)
    if minor and users[minor] and set_.evs[STATS.index(minor)] > set_.evs[STATS.index(prim)]:
        out.append(("points-on-minor-stat", f"{set_.species}: {set_.evs[STATS.index(minor)]} {minor.capitalize()} points but "
                    f"{users[prim]} of its attacks use {prim.capitalize()} ({set_.evs[STATS.index(prim)]} points)"))
    if minus in ("atk", "spa") and users[minus] and prim == minus:
        out.append(("nature-lowers-attack", f"{set_.species}: {set_.nature} lowers {minus.capitalize()}, its main attacking stat"))
    if plus in ("atk", "spa") and not users[plus]:
        out.append(("nature-raises-unused", f"{set_.species}: {set_.nature} raises {plus.capitalize()}, which no move uses"))
    if minus == "spe" and set_.evs[5] >= SLOW_SP:
        out.append(("slow-nature", f"{set_.species}: {set_.nature} lowers Speed with {set_.evs[5]} Speed points"))
    item = to_id(set_.item)
    status = [m for m in set_.moves if dex.moves.get(to_id(m), {}).get("category") == "Status"]
    prim = primary_attack(set_, users)
    if (item == "choiceband" and prim == "spa") or (item == "choicespecs" and prim == "atk"):
        out.append(("item-mismatch", f"{set_.species}: {set_.item} boosts a stat its main attacks do not use"))
    if item == "choiceband" and not users["atk"] or item == "choicespecs" and not users["spa"]:
        out.append(("item-mismatch", f"{set_.species}: {set_.item} without a move that uses the boosted stat"))
    if item == "assaultvest" and status:
        out.append(("item-mismatch", f"{set_.species}: Assault Vest with status moves ({', '.join(status)})"))
    return out


def advisories(set_, dex: Dex) -> list[tuple[str, str]]:
    """Report-only findings: odd but sometimes intended, so the generator never repairs them.

    `uninvested-attack`: the set's main attacking stat has 0 points and the nature does not raise it (a physical set with
    0 Atk points and no Atk nature, e.g. Impish Kommo-o with X-Scissor/Double-Edge). Intended cases exist (Foul Play-like
    support, chip damage from a bulky body), so this only reports.
    """
    out: list[tuple[str, str]] = []
    users = attack_users(set_, dex)
    prim = primary_attack(set_, users)
    if prim and users[prim] >= 2:      # a single attack is usually a support set's chip move
        plus = dex.natures.get(to_id(set_.nature), {}).get("plus")
        if set_.evs[STATS.index(prim)] == 0 and plus != prim:
            out.append(("uninvested-attack", f"{set_.species}: {users[prim]} {prim.capitalize()}-based attack(s) with 0 "
                        f"{prim.capitalize()} points and {set_.nature} Nature"))
    return out


def advise_team(team, dex: Dex) -> list[tuple[str, str]]:
    return [p for s in team.sets for p in advisories(s, dex)]


def check_team(team, dex: Dex) -> list[tuple[str, str]]:
    from .deadweight import unusable_items
    out = [p for s in team.sets for p in check_set(s, dex)]
    out += [("item-cannot-trigger", f"{sp}: {it} {why}") for sp, it, why in unusable_items(team, dex)]
    return out


def _nature_for(dex: Dex, plus: str | None, minus: str | None, fallback: str) -> str:
    if plus is None or minus is None or plus == minus:
        return fallback
    for n in dex.natures.values():
        if n["plus"] == plus and n["minus"] == minus:
            return n["name"]
    return fallback


def repair_set(set_, dex: Dex, rng: random.Random, move_pool: dict[str, float] | None = None,
               protected_moves: frozenset[str] = frozenset(), banned_moves: frozenset[str] = frozenset(), _again: bool = True):
    """A repaired copy (or the same object when nothing was wrong). Moves, then stat points, then nature."""
    from .generator import PROTECT_LIKE, LOCKED_ITEMS, legal_moves

    moves = list(set_.moves)
    bad = {to_id(m) for m in bad_moves(set_, dex)} - protected_moves
    if bad:
        have = {to_id(m) for m in moves}
        locked = to_id(set_.item) in LOCKED_ITEMS
        pool = [m for m, _ in sorted((move_pool or {}).items(), key=lambda kv: -kv[1])]
        pool += sorted((m for m in legal_moves(dex, set_.species, None) if m not in pool),
                       key=lambda m: -(dex.moves[to_id(m)].get("basePower") or 0))
        banned = bad_set(dex) | {to_id(b) for b in banned_moves}
        u0 = attack_users(set_, dex)
        p0 = primary_attack(set_, u0)
        for i, m in enumerate(moves):
            if to_id(m) not in bad:
                continue
            for cand in pool:
                cid = to_id(cand)
                if cid in have or cid in banned or cid not in dex.moves or dex.moves[cid].get("isNonstandard"):
                    continue
                if locked and dex.moves[cid]["category"] == "Status":
                    continue
                cat = dex.moves[cid]["category"]
                if p0 and u0[p0] >= 2 and cat != "Status" and (cat == "Physical") != (p0 == "atk"):
                    continue        # keep a one-sided attacker one-sided
                if cid in PROTECT_LIKE and any(to_id(x) in PROTECT_LIKE for x in moves):
                    continue
                have.discard(to_id(m)); have.add(cid)
                moves[i] = cand
                break
    s = replace(set_, moves=tuple(moves))

    users = attack_users(s, dex)
    prim = primary_attack(s, users)
    sp = list(s.evs)
    freed = 0
    for stat, idx in (("atk", 1), ("spa", 3)):
        if not users[stat] and sp[idx] > UNUSED_SP:
            freed += sp[idx]
            sp[idx] = 0
    if freed:
        order = ([STATS.index(prim)] if prim else []) + [0, 2, 4]
        for idx in order:
            take = min(freed, 32 - sp[idx])
            sp[idx] += take
            freed -= take
        if freed:                   # everything capped: Speed last
            take = min(freed, 32 - sp[5])
            sp[5] += take
    minor = {"atk": "spa", "spa": "atk"}.get(prim)
    if minor and users[minor] and sp[STATS.index(minor)] > sp[STATS.index(prim)]:     # points on the secondary attack stat
        a, b = STATS.index(prim), STATS.index(minor)
        sp[a], sp[b] = sp[b], sp[a]
    s = replace(s, evs=tuple(sp))

    nat = dex.natures.get(to_id(s.nature), {})
    plus, minus = nat.get("plus"), nat.get("minus")
    unused = [st for st in ("atk", "spa") if not users[st]]
    if plus in ("atk", "spa") and not users[plus] and prim:
        plus = prim
    bad_minus = (minus in ("atk", "spa") and users[minus] and prim == minus) or (minus == "spe" and sp[5] >= SLOW_SP)
    if bad_minus:
        if unused:
            minus = unused[0]
        else:       # mixed attacker: lower the defensive stat with the fewest points
            minus = "def" if sp[2] <= sp[4] else "spd"
    if plus == minus:
        plus = None
    if plus is None and minus is not None and prim and prim != minus:
        plus = prim
    if (plus, minus) != (nat.get("plus"), nat.get("minus")):
        s = replace(s, nature=_nature_for(dex, plus, minus, s.nature))
    if _again and {to_id(m) for m in off_role_moves(s, dex)} - protected_moves:     # stat repair can make a move off-role
        s = repair_set(s, dex, rng, move_pool, protected_moves, banned_moves, _again=False)
    return set_ if s == set_ else s


def bad_set(dex: Dex) -> set[str]:
    return (BAD_IN_DOUBLES if dex.format.doubles else BAD_IN_SINGLES) | JUNK_MOVES


def repair_items(sets: list, idxs, dex: Dex, item_pools: dict[int, dict[str, float]],
                 protected_items: frozenset[str] = frozenset()) -> list:
    """Swap items that cannot trigger or don't fit the set for the most-used item that works. `item_pools[i]` = usage
    distribution for slot i. Mega stones and protected (required/fixed) items stay."""
    from .deadweight import unusable_items
    from .generator import LOCKED_ITEMS
    from .teams import Team

    sets = list(sets)

    def flagged(i: int) -> bool:
        s = sets[i]
        t = Team(tuple(sets), name="x", format=dex.format.id)
        if any(sp == s.species for sp, _, _ in unusable_items(t, dex)):
            return True
        return any(c == "item-mismatch" for c, _ in check_set(s, dex))

    for i in idxs:
        s = sets[i]
        if not s.item or dex.is_mega_stone(s.item) or to_id(s.item) in protected_items or not flagged(i):
            continue
        used = {to_id(x.item) for j, x in enumerate(sets) if j != i and x.item}
        for cand, _ in sorted(item_pools.get(i, {}).items(), key=lambda kv: -kv[1]):
            if not cand or to_id(cand) in used or to_id(cand) == to_id(s.item) or dex.is_mega_stone(cand):
                continue
            if to_id(cand) in LOCKED_ITEMS and any(dex.moves.get(to_id(m), {}).get("category") == "Status" for m in s.moves):
                continue
            trial = replace(s, item=cand)
            sets[i] = trial
            if not flagged(i):
                break
            sets[i] = s
    return sets
