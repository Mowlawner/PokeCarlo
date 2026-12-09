"""Saved battle positions and a policy-analysis tool: "what should I play here, and how sure is the bot?"

A position is a JSON file (see `benchmarks/positions/`):

    {"name": "...", "turn": 1, "weather": "", "trick_room": false,
     "tailwind": {"ours": false, "theirs": false}, "mega_used": {"ours": false, "theirs": false},
     "ours":   {"active": [MON, MON], "bench": [MON, ...]},
     "theirs": {"active": [MON, MON], "bench": [MON, ...]}}

where MON is a Showdown set (stat-point `EVs:` lines) as a string, or
`{"set": "...", "hp": 0.6, "boosts": {"spa": 2}, "status": "brn", "first_turn": true}`. `first_turn` (default true
on turn 1) matters for Fake Out. Pokemon that hold their Mega Stone can Mega Evolve unless that side's Mega is used.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from types import SimpleNamespace

from poke_env.battle import Field, SideCondition, Weather

from .bot.search import SearchPolicy, Side, SimState
from .bot.state import MonView
from .calc import mon_from_set
from .dex import to_id
from .teams import parse_set

WEATHERS = {"sun": Weather.SUNNYDAY, "rain": Weather.RAINDANCE, "sand": Weather.SANDSTORM,
            "snow": Weather.SNOWSCAPE}


def _mon(dex, spec, mine: bool, slot: int | None, turn: int, mega_used: bool, closed: bool = False) -> MonView:
    spec = {"set": spec} if isinstance(spec, str) else dict(spec)
    s = parse_set(spec["set"], scale="sp")
    calc = mon_from_set(dex, s)
    hp = float(spec.get("hp", 1.0))
    if hp < 1.0:
        calc.hp = max(1, round(calc.max_hp * hp))
    calc.boosts = {k: int(v) for k, v in spec.get("boosts", {}).items() if v}
    calc.status = spec.get("status", "")
    mega = None
    if not mega_used and s.mega_forme(dex):
        mega = mon_from_set(dex, s, mega=True)
        mega.hp, mega.boosts = calc.hp, dict(calc.boosts)
    poke = SimpleNamespace(fainted=False, protect_counter=0, first_turn=bool(spec.get("first_turn", turn <= 1)),
                           revealed=True, active=slot is not None, species=s.species, effects={},
                           moves={to_id(m): None for m in s.moves}, item=s.item, ability=s.ability)
    if closed and not mine:     # closed sheets: only what the bot has seen is public (`revealed_*` keys)
        poke.moves = {to_id(m): None for m in spec.get("revealed_moves", [])}
        poke.item = s.item if spec.get("revealed_item") else None
        poke.ability = s.ability if spec.get("revealed_ability") else None
    return MonView(poke, mine, slot, s, calc, mega, tuple(to_id(m) for m in s.moves),
                   calc.cur_hp / max(calc.max_hp, 1))


def load_position(spec: dict | str | Path, ctx, closed: bool = False) -> tuple[SimState, str]:
    if not isinstance(spec, dict):
        spec = json.loads(Path(spec).read_text(encoding="utf-8"))
    dex, turn = ctx.dex, int(spec.get("turn", 1))
    used = spec.get("mega_used", {})
    sides = []
    for key, mine in (("ours", True), ("theirs", False)):
        mu = bool(used.get(key, False))
        d = spec[key]
        active = [_mon(dex, m, mine, i, turn, mu, closed) if m else None for i, m in enumerate(d["active"])]
        bench = [_mon(dex, m, mine, None, turn, mu, closed) for m in d.get("bench", [])]
        sc = {SideCondition.TAILWIND: turn} if spec.get("tailwind", {}).get(key) else {}
        sides.append(Side(active, bench, mu, sc))
    weather = {WEATHERS[spec["weather"]]: turn} if spec.get("weather") else {}
    fields = {Field.TRICK_ROOM: turn} if spec.get("trick_room") else {}
    return SimState(sides[0], sides[1], weather, fields, turn), spec.get("name", "position")


def describe(option) -> str:
    if option.kind == "switch":
        return f"switch to {getattr(option.switch_to, 'species', '?')}"
    if option.kind == "move":
        target = getattr(option.order, "move_target", 0)
        tgt = {0: "", 1: " -> foe 1", 2: " -> foe 2", -1: " -> ally 2", -2: " -> ally 1"}.get(target, f" -> {target}")
        return f"{option.move}{' +Mega' if option.mega else ''}{tgt}"
    return option.kind


def joint(ab) -> str:
    return " + ".join(describe(o) for o in ab)


def analyse(state: SimState, policy: SearchPolicy, shown: int = 8) -> dict:
    """Run `policy` from the position (as side a) and return its ranking of our joint actions."""
    view, shim = policy._perspective(state, "a")
    t0 = time.perf_counter()
    policy.stats.decisions += 1
    policy._search(shim, view, t0)
    policy.stats.searched += 1
    policy.stats.seconds += time.perf_counter() - t0
    last = policy.last
    rows = []
    for entry in last["ours"]:
        if len(entry) == 3 and isinstance(entry[1], int) and not isinstance(entry[1], bool):
            wr, n, ab = entry                      # MCTS: win rate, visits
            rows.append({"line": joint(ab), "estimate": wr, "visits": n,
                         "se": (wr * (1 - wr) / (n + 1)) ** 0.5})
        else:
            val, _, ab = entry                     # search: value, greedy value
            rows.append({"line": joint(ab), "estimate": val, "visits": None})
    return {"rows": rows[:shown], "seconds": time.perf_counter() - t0, "stats": policy.stats.line()}


def rank_greedy(state: SimState, greedy, helper: SearchPolicy, shown: int = 8) -> dict:
    """The one-turn greedy scorer's ranking of our joint actions (value in HP-fraction units, not a win rate)."""
    view, shim = helper._perspective(state, "a")
    t0 = time.perf_counter()
    scored = sorted(greedy._joint_scored(shim, view)[0], key=lambda x: -x[0])
    return {"rows": [{"line": joint(ab), "estimate": v, "visits": None} for v, ab in scored[:shown]],
            "seconds": time.perf_counter() - t0, "stats": ""}


def believe(state: SimState, policy) -> SimState:
    """Closed sheets: replace each foe's true set by the bot's belief (one draw, revealed facts kept), so the root
    view holds nothing the bot could not know. `policy` is an MCTSPolicy (it owns the belief sampler)."""
    s = state.clone()
    s.b.active = [policy._resample(m, "root", s.b.mega_used) if m else None for m in s.b.active]
    s.b.bench = [policy._resample(m, "root", s.b.mega_used) for m in s.b.bench]
    return s
