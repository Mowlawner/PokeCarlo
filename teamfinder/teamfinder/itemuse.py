"""Item activation: how often does each held item actually do something in a game?

`ItemObserver` reads a battle's protocol messages (`['', '-damage', 'p1a: Name', '88/100', '[from] item: Life Orb']`, ...)
and records, per Pokemon, the item effects that showed up. `fired(role, team)` then says, for each of our sets, whether its item
did something this game. Three kinds of item:

- logged: the server prints the effect (Life Orb recoil, Leftovers and Black Sludge heals, Shell Bell, Rocky Helmet, every consumed berry,
  Sash, gem, herb, Air Balloon, Weakness Policy, `item: X` in -activate/-block messages);
- passive and derived from play: Choice items (the holder used a move), a Mega stone (the holder Mega Evolved), Expert Belt (it landed a
  super effective hit), type boosters (it used a damaging move of the type), Assault Vest (it took a special hit), Eviolite (it took a hit);
- unobservable: anything else (Light Clay, Covert Cloak, Safety Goggles, Booster Energy, ...). These are reported as unobservable and are
  never treated as rarely triggered.

This is a diagnostic. It is not part of any team score.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path
from dataclasses import dataclass, field

from .deadweight import CONSUMABLE_HINT, TYPE_BOOST
from .dex import to_id

CHOICE = {"choiceband", "choicespecs", "choicescarf"}
LOGGED = {"lifeorb", "leftovers", "blacksludge", "shellbell", "rockyhelmet", "airballoon", "weaknesspolicy", "stickybarb",
          "ejectbutton", "redcard", "focussash", "focusband", "quickclaw", "kingsrock"}
PASSIVE = CHOICE | {"expertbelt", "assaultvest", "eviolite"} | set(TYPE_BOOST)
_ITEM = re.compile(r"item: (.+)")


def observable(item: str | None, dex) -> bool:
    """Can the diagnostic tell whether this item did something?"""
    i = to_id(item)
    if not i:
        return False
    return (i in LOGGED or i in PASSIVE or dex.is_mega_stone(item) or any(h in i for h in CONSUMABLE_HINT)
            or i.endswith("berry") or i.endswith("gem"))


@dataclass
class Obs:
    items: Counter = field(default_factory=Counter)    # item id -> logged effects
    moves: int = 0
    damaging_types: set = field(default_factory=set)   # types of damaging moves it used
    mega: bool = False
    super_effective: int = 0                           # super effective hits it landed
    special_hits: int = 0                              # special-move hits it took
    hits: int = 0


class ItemObserver:
    """Feed it every protocol message of one battle (both sides)."""

    def __init__(self, dex):
        self.dex = dex
        self.obs: dict[tuple[str, str], Obs] = {}
        self._last: tuple[str, str, dict | None] | None = None      # side, name id, move data of the move being resolved

    def _get(self, ident: str) -> Obs:
        side, _, name = ident.partition(": ")
        return self.obs.setdefault((side[:2], to_id(name)), Obs())

    def _credit(self, ident: str, item_name: str) -> None:
        self._get(ident).items[to_id(item_name)] += 1

    def feed(self, e: list[str]) -> None:
        if len(e) < 3:
            return
        kind, a = e[1], e[2]
        if kind == "move" and len(e) > 3:
            data = self.dex.moves.get(to_id(e[3]))
            o = self._get(a)
            o.moves += 1
            if data and data["category"] != "Status":
                o.damaging_types.add(data["type"])
            self._last = (a[:2], to_id(a.partition(": ")[2]), data)
        elif kind == "-mega":
            self._get(a).mega = True
        elif kind == "-supereffective" and self._last and self._last[0] != a[:2]:
            self.obs.setdefault((self._last[0], self._last[1]), Obs()).super_effective += 1
        elif kind in ("-damage", "-heal") and len(e) > 3:
            src = next((f for f in e[4:] if f.startswith("[from] item:")), None)
            if src:
                name = src.split("item:", 1)[1].strip()
                holder = a
                if to_id(name) == "rockyhelmet":                # printed on the attacker, credited to the one wearing it
                    of = next((f for f in e[4:] if f.startswith("[of]")), None)
                    holder = of.split("]", 1)[1].strip() if of else a
                self._credit(holder, name)
            elif kind == "-damage" and not any(f.startswith("[from]") for f in e[4:]):
                o = self._get(a)
                o.hits += 1
                if self._last and self._last[0] != a[:2] and self._last[2] and self._last[2]["category"] == "Special":
                    o.special_hits += 1
        elif kind == "-enditem" and len(e) > 3:
            tags = e[4:]
            if not any(t.startswith("[from] move:") or "stealeat" in t or "[from] item" in t for t in tags):
                self._credit(a, e[3])
        elif kind in ("-activate", "-block", "-boost", "-unboost", "-fail", "-immune"):
            for f in e[3:]:
                m = _ITEM.search(f)
                if m:
                    self._credit(a, m.group(1).split("|")[0])
                    break

    def fired(self, role: str, team) -> dict[str, bool | None]:
        """species id -> did its item do something this game (None: unobservable item, or no item)."""
        out: dict[str, bool | None] = {}
        for s in team.sets:
            iid = to_id(s.item)
            # Showdown labels a mon without nickname by its base species (Zoroark-Hisui is "Zoroark"); Illusion shows the
            # actions under another mon's name, so those sets cannot be followed
            o = self.obs.get((role, to_id(self.dex.base_species(s.species))))
            if not observable(s.item, self.dex) or to_id(s.ability) == "illusion":
                out[to_id(s.species)] = None
                continue
            if o is None:
                out[to_id(s.species)] = False
                continue
            hit = o.items[iid] > 0
            if iid in CHOICE:
                hit = hit or o.moves > 0
            elif self.dex.is_mega_stone(s.item):
                hit = hit or o.mega
            elif iid == "expertbelt":
                hit = hit or o.super_effective > 0
            elif iid in TYPE_BOOST:
                hit = hit or TYPE_BOOST[iid] in o.damaging_types
            elif iid == "assaultvest":
                hit = hit or o.special_hits > 0
            elif iid == "eviolite":
                hit = hit or o.hits > 0
            out[to_id(s.species)] = hit
        return out


def rare_items(team, fired: dict[str, int], brought: dict[str, int], dex, threshold: float, min_brought: int = 24) -> list[int]:
    """Indices of members whose (observable, non-Mega-stone) item fired in fewer than `threshold` of the games the member was brought."""
    if threshold <= 0:
        return []
    out = []
    for i, s in enumerate(team.sets):
        n = brought.get(to_id(s.species), 0)
        if n < min_brought or not observable(s.item, dex) or dex.is_mega_stone(s.item):
            continue
        if fired.get(to_id(s.species), 0) / n < threshold:
            out.append(i)
    return out


# ---- item-matter rates (itemmatter.py diagnostic, pooled per item) -> an opt-in bias for item mutations -------------------------

RATES_JSON = Path(__file__).resolve().parent.parent / "benchmarks" / "item_matter_rates.json"
_RATES: dict | None = None


def matter_rates(path: Path = RATES_JSON) -> dict[str, tuple[float, int]]:
    """item id -> (share of games the item mattered, games brought), pooled over the diagnostic's teams."""
    global _RATES
    if _RATES is None or path != RATES_JSON:
        raw = json.loads(path.read_text()) if path.exists() else {}
        out = {k: (v["rate"], v["n"]) for k, v in raw.items()}
        if path != RATES_JSON:
            return out
        _RATES = out
    return _RATES


def matter_factor(item: str | None, bias: float, rates: dict | None = None, k: float = 100.0) -> float:
    """Weight of an item in a mutation draw: (its rate, shrunk toward the mean with k pseudo-games, over the mean rate) ** bias.
    Items without data (and bias 0) weigh 1. A rarely mattering item weighs well under 1, one that often matters over 1."""
    if bias <= 0 or not item:
        return 1.0
    rates = matter_rates() if rates is None else rates
    hit = rates.get(to_id(item))
    if hit is None or not rates:
        return 1.0
    total = sum(n for _, n in rates.values())
    mean = sum(r * n for r, n in rates.values()) / total
    r, n = hit
    shrunk = (r * n + mean * k) / (n + k)
    return (max(shrunk, 0.01) / max(mean, 0.01)) ** bias
