"""Readable battle logs and behaviour counts, for checking *how* a team wins.

`render` turns raw Showdown protocol into short turn-by-turn lines (US / OPP).
`behaviour` counts what matters for spotting bot exploitation: voluntary switches,
Protect use and failures, failed/immune moves, setup boosts, KOs, Mega timing.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

PROTECTS = {"Protect", "Detect", "Spiky Shield", "King's Shield", "Baneful Bunker", "Silk Trap", "Burning Bulwark"}


def _side(ident: str, role: str) -> str:
    return "US " if ident.startswith(role) else "OPP"


def _name(ident: str) -> str:
    return ident.split(": ", 1)[-1]


def render(log: list[list[str]], role: str) -> list[str]:
    out: list[str] = []
    for e in log:
        k = e[1] if len(e) > 1 else ""
        a = e[2] if len(e) > 2 else ""
        if k == "turn":
            out.append(f"-- turn {a} --")
        elif k == "move":
            tgt = f" -> {_side(e[4], role).strip()} {_name(e[4])}" if len(e) > 4 and e[4] and ":" in e[4] else ""
            out.append(f"  {_side(a, role)} {_name(a)}: {e[3]}{tgt}")
        elif k in ("switch", "drag") and len(e) > 3:
            out.append(f"  {_side(a, role)} sends {e[3].split(',')[0]} ({e[4] if len(e) > 4 else ''})")
        elif k == "-damage" and len(e) > 3:
            src = f" [{e[4].replace('[from] ', '')}]" if len(e) > 4 and e[4].startswith("[from]") else ""
            out.append(f"      {_side(a, role)} {_name(a)} -> {e[3]}{src}")
        elif k == "-heal" and len(e) > 3:
            out.append(f"      {_side(a, role)} {_name(a)} healed -> {e[3]}")
        elif k == "faint":
            out.append(f"      {_side(a, role)} {_name(a)} FAINTED")
        elif k == "-mega":
            out.append(f"      {_side(a, role)} {_name(a)} MEGA EVOLVED")
        elif k in ("-boost", "-unboost") and len(e) > 4:
            sign = "+" if k == "-boost" else "-"
            out.append(f"      {_side(a, role)} {_name(a)} {e[3]} {sign}{e[4]}")
        elif k in ("-fail", "-immune", "-miss"):
            out.append(f"      {k[1:]}: {_side(a, role)} {_name(a)}")
        elif k == "-activate" and len(e) > 3 and "Protect" in e[3]:
            out.append(f"      {_side(a, role)} {_name(a)} protected")
        elif k == "-status" and len(e) > 3:
            out.append(f"      {_side(a, role)} {_name(a)} is {e[3]}")
        elif k == "cant" and len(e) > 3:
            out.append(f"      {_side(a, role)} {_name(a)} can't move ({e[3]})")
        elif k in ("-weather",) and a and a != "none" and not (len(e) > 3 and e[3] == "[upkeep]"):
            out.append(f"      weather: {a}")
        elif k in ("-fieldstart", "-sidestart"):
            out.append(f"      {e[-1] if k == '-sidestart' else ''} {a.replace('move: ', '')} starts".strip())
        elif k == "win":
            out.append(f"== winner: {a}")
    return out


@dataclass
class Behaviour:
    games: int = 0
    wins: int = 0
    turns: int = 0
    counts: Counter = field(default_factory=Counter)

    def per_game(self, key: str) -> float:
        return self.counts[key] / max(self.games, 1)

    def add(self, other: "Behaviour") -> None:
        self.games += other.games
        self.wins += other.wins
        self.turns += other.turns
        self.counts.update(other.counts)


def behaviour(log: list[list[str]], role: str, our_name: str | None = None) -> Behaviour:
    b = Behaviour(games=1)
    turn = 0
    fainted_since_turn = {"US ": 0, "OPP": 0}
    last_mover, last_move = None, None
    for e in log:
        k = e[1] if len(e) > 1 else ""
        a = e[2] if len(e) > 2 else ""
        if k == "turn":
            turn = int(a)
            fainted_since_turn = {"US ": 0, "OPP": 0}
        elif k == "move":
            side = _side(a, role)
            last_mover, last_move = side, e[3]
            b.counts[f"{side.strip()} moves"] += 1
            if e[3] in PROTECTS:
                b.counts[f"{side.strip()} protect"] += 1
        elif k in ("switch",) and turn >= 1:
            side = _side(a, role)
            if fainted_since_turn[side] > 0:
                fainted_since_turn[side] -= 1          # replacing a fainted Pokémon
            else:
                b.counts[f"{side.strip()} voluntary switches"] += 1
        elif k == "faint":
            side = _side(a, role)
            fainted_since_turn[side] += 1
            b.counts[f"{side.strip()} fainted"] += 1
        elif k == "-fail" and last_mover:
            b.counts[f"{last_mover.strip()} failed moves"] += 1
            if last_move in PROTECTS:
                b.counts[f"{last_mover.strip()} failed protects"] += 1
        elif k == "-immune" and last_mover:
            b.counts[f"{last_mover.strip()} moves into immunity"] += 1
        elif k == "-boost" and len(e) > 4:
            b.counts[f"{_side(a, role).strip()} boost stages"] += int(e[4])
        elif k == "-mega":
            b.counts[f"{_side(a, role).strip()} mega turn"] += turn
        elif k == "win":
            b.wins += int(our_name is not None and a == our_name)
    b.turns = turn
    return b


KEYS = ("US voluntary switches", "OPP voluntary switches", "US protect", "OPP protect", "US failed protects",
        "OPP failed protects", "US failed moves", "OPP failed moves", "OPP moves into immunity",
        "US boost stages", "OPP boost stages", "OPP fainted", "US fainted")


def summary_line(b: Behaviour) -> str:
    parts = [f"win {b.wins / max(b.games, 1):.0%}", f"turns {b.turns / max(b.games, 1):.1f}"]
    parts += [f"{k.lower()} {b.per_game(k):.2f}" for k in KEYS]
    return "; ".join(parts)
