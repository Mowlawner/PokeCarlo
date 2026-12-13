"""Did the held item matter in this game? A stricter diagnostic than `itemuse` (rules in docs/item-activation.md).

`MatterTracker` replays one battle's protocol (both sides) with the two teams' real sets, tracking HP, boosts, status, weather,
terrain, screens and Tailwind, and records per item *events*, each with a probability p that the item changed something:

- activated: the server printed the item doing its job (consumed berry / herb / gem / Sash / Balloon / Booster Energy / Weakness Policy /
  Eject Button / Red Card, Rocky Helmet damage, Clear Amulet / Safety Goggles blocks, Flame / Toxic Orb status, Quick Claw), p = 1;
  healing items (Leftovers, Black Sludge, Shell Bell) count only once they have healed 25% of the holder's max HP over the game;
- damage: a KO by the holder's hit that its item made (Life Orb, Choice Band / Specs, Expert Belt, Muscle Band, Wise Glasses, type boosters),
  p = the share of damage rolls that KO with the item but not without it, among the rolls that KO with it (same roll index, so exact for
  the calc, which matches Showdown roll for roll);
- bulk: the holder (Assault Vest, Eviolite) survived a hit that would have KO'd it without the item, p = P(KO without | survived with);
- speed: Choice Scarf: the holder moved before a foe that it would not have outsped without the Scarf, and its move KO'd that foe, p = 1;
- cloak: Covert Cloak: a foe's damaging move with a secondary effect hit the holder, p = the secondary's chance;
- goggles: Safety Goggles: a sandstorm tick passed while the holder was not immune to it, p = 1.

The game-level probability that an item mattered is 1 - product(1 - p) over its events. Not modelled: Light Clay, Wide / Scope / Zoom Lens, Big Root and
other items with no event we can see (reported as unobservable). Crits use the protocol's `-crit`; ability / item effects the calc does not model
are as in the calc. Illusion sets are not followed. This is a diagnostic and is not part of any score.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace

from .calc import CalcField, CalcMon, boosted, mon_from_set, total_damage
from .deadweight import CONSUMABLE_HINT, TYPE_BOOST
from .dex import to_id

DAMAGE_ITEMS = {"lifeorb", "choiceband", "choicespecs", "expertbelt", "muscleband", "wiseglasses"} | set(TYPE_BOOST)
BULK_ITEMS = {"assaultvest", "eviolite"}
HEAL_ITEMS = {"leftovers", "blacksludge", "shellbell"}
ACTIVATED = {"rockyhelmet", "airballoon", "weaknesspolicy", "ejectbutton", "redcard", "focussash", "focusband", "quickclaw", "flameorb",
             "toxicorb", "clearamulet", "boosterenergy", "powerherb", "mentalherb", "whiteherb", "stickybarb"}
HEAL_THRESHOLD = 0.25
SAND_PROOF_TYPES = {"Rock", "Ground", "Steel"}
SAND_PROOF_ABILITIES = {"sandveil", "sandrush", "sandforce", "overcoat", "magicguard"}
WEATHER = {"sunnyday": "sunnyday", "desolateland": "sunnyday", "raindance": "raindance", "primordialsea": "raindance", "sandstorm": "sandstorm",
           "snow": "snowscape", "snowscape": "snowscape", "hail": "snowscape"}
TERRAIN = {"electricterrain", "grassyterrain", "psychicterrain", "mistyterrain"}
SCREENS = {"reflect": "reflect", "lightscreen": "lightscreen", "auroraveil": "auroraveil"}
_ITEM = re.compile(r"item: (.+)")


def rule_of(item: str | None, dex) -> str | None:
    """Which rule decides whether this item mattered (None: unobservable)."""
    i = to_id(item)
    if not i:
        return None
    if dex.is_mega_stone(item):
        return "mega"
    if i in DAMAGE_ITEMS:
        return "damage"
    if i in BULK_ITEMS:
        return "bulk"
    if i == "choicescarf":
        return "speed"
    if i in HEAL_ITEMS:
        return "heal"
    if i == "covertcloak":
        return "cloak"
    if i == "safetygoggles":
        return "goggles"
    if i in ACTIVATED or i.endswith("berry") or i.endswith("gem") or any(h in i for h in CONSUMABLE_HINT):
        return "activated"
    return None


@dataclass
class Mon:
    side: str
    spid: str
    set: object
    calc: CalcMon                       # current forme with the live item
    hp: float = 1.0                     # fraction of max HP
    boosts: dict = field(default_factory=dict)
    status: str = ""

    def state(self, hp_units: int | None = None) -> CalcMon:
        hp = hp_units if hp_units is not None else max(0, round(self.hp * self.calc.max_hp))
        return replace(self.calc, hp=hp, boosts={k: v for k, v in self.boosts.items() if v}, status=self.status)


class MatterTracker:
    def __init__(self, dex, team_a, team_b, our_name: str):
        self.dex = dex
        self.our_name = our_name
        self.me: str | None = None
        self.teams = {"a": team_a, "b": team_b}
        self.roster: dict[str, dict[str, Mon]] = {}      # side -> species ids -> Mon (filled once the sides are known)
        self.active: dict[str, Mon | None] = {}
        self.weather = ""
        self.terrain = ""
        self.trick_room = False
        self.screens: dict[str, set] = {"p1": set(), "p2": set()}
        self.tailwind: dict[str, bool] = {"p1": False, "p2": False}
        self.events: dict[tuple[str, str], list[tuple[str, float, str]]] = {}   # (side, spid) -> (kind, p, item id)
        self.healed: dict[tuple[str, str], float] = {}
        self.moved: set[str] = set()
        self.cur: tuple[str, Mon, str] | None = None     # the move being resolved: attacker position, attacker, move id
        self.scarf_pending: set[str] = set()
        self.crit = False
        self.skipped = 0

    # ---- setup
    def _fill(self) -> None:
        if self.roster or self.me is None:
            return
        for key, side in (("a", self.me), ("b", "p2" if self.me == "p1" else "p1")):
            d = {}
            for s in self.teams[key].sets:
                d[to_id(s.species)] = d[to_id(self.dex.base_species(s.species))] = Mon(side, to_id(self.dex.base_species(s.species)), s, mon_from_set(self.dex, s))
            self.roster[side] = d

    def _mon(self, ident: str) -> Mon | None:
        pos = ident[:3]
        return self.active.get(pos)

    def _event(self, mon: Mon | None, kind: str, p: float, item: str) -> None:
        if mon is not None and p > 0:
            self.events.setdefault((mon.side, mon.spid), []).append((kind, p, to_id(item)))

    # ---- field
    def _field(self, dfn_side: str) -> CalcField:
        abilities = {m.calc.ability for m in self.active.values() if m}
        return CalcField(doubles=self.dex.format.doubles, weather=self.weather, terrain=self.terrain,
                         weather_suppressed=bool(abilities & {"cloudnine", "airlock"}),
                         defender_screens=frozenset(self.screens.get(dfn_side, ())),
                         auras=frozenset(abilities & {"fairyaura", "darkaura", "aurabreak"}))

    def _speed(self, m: Mon, scarf: bool = True) -> float:
        s = boosted(m.calc.stats["spe"], m.boosts.get("spe", 0))
        if scarf and m.calc.item == "choicescarf":
            s = s * 3 // 2
        if m.status == "par":
            s //= 2
        if self.tailwind.get(m.side):
            s *= 2
        return s

    # ---- protocol
    def feed(self, e: list[str]) -> None:
        if len(e) < 3:
            return
        kind = e[1]
        if kind == "player" and len(e) > 3:
            if e[3] == self.our_name:
                self.me = e[2]
                self._fill()
            return
        if not self.roster:
            return
        fn = getattr(self, "_" + kind.strip("-").replace("-", "_"), None)
        if fn is not None:
            fn(e)

    def _hp(self, s: str) -> float:
        if s.startswith("0"):
            return 0.0
        m = re.match(r"(\d+)/(\d+)", s)
        return int(m.group(1)) / max(int(m.group(2)), 1) if m else 1.0

    def _switch(self, e) -> None:
        pos, side = e[2][:3], e[2][:2]
        species = to_id(e[3].split(",")[0])
        mon = self.roster[side].get(species) or self.roster[side].get(to_id(self.dex.base_species(species))) if species else None
        if mon is not None:
            mon.boosts = {}
            if len(e) > 4:
                mon.hp = self._hp(e[4])
        self.active[pos] = mon
        self.scarf_pending.discard(pos)

    _drag = _switch

    def _mega(self, e) -> None:
        m = self._mon(e[2])
        if m is not None and self.dex.is_mega_stone(m.set.item):
            m.calc = mon_from_set(self.dex, m.set, mega=True)

    def _move(self, e) -> None:
        pos = e[2][:3]
        m = self.active.get(pos)
        self.crit = False
        self.scarf_pending = set()
        if m is None or len(e) < 4:
            self.cur = None
            return
        mid = to_id(e[3])
        self.cur = (pos, m, mid)
        data = self.dex.moves.get(mid) or {}
        if m.side == self.me and m.calc.item == "choicescarf" and not self.trick_room and not data.get("priority"):
            mine_slow = self._speed(m, scarf=False)
            for fpos, f in self.active.items():
                if f is not None and f.side != m.side and fpos not in self.moved and f.hp > 0 and self._speed(f) > mine_slow:
                    self.scarf_pending.add(fpos)
        self.moved.add(pos)

    def _crit(self, e) -> None:
        self.crit = True

    def _faint(self, e) -> None:
        pos = e[2][:3]
        m = self.active.get(pos)
        if m is not None:
            m.hp = 0.0
        if pos in self.scarf_pending and self.cur and self.cur[1].side == self.me:
            self._event(self.cur[1], "speed", 1.0, "choicescarf")
        self.scarf_pending.discard(pos)

    def _damage(self, e) -> None:
        m = self._mon(e[2])
        if m is None or len(e) < 4:
            return
        after = self._hp(e[3])
        src = next((f for f in e[4:] if f.startswith("[from] item:")), None)
        if src:
            name = src.split("item:", 1)[1].strip()
            holder = m
            if to_id(name) == "rockyhelmet":
                of = next((f for f in e[4:] if f.startswith("[of]")), None)
                holder = self._mon(of.split("]", 1)[1].strip()) if of else m
            if to_id(name) != "lifeorb":
                self._event(holder, "activated", 1.0, name)
        elif not any(f.startswith("[from]") for f in e[4:]) and self.cur is not None:
            self._hit(self.cur[1], m, self.cur[2], m.hp, after, self.crit)
            self.crit = False
        m.hp = after

    def _hit(self, atk: Mon, dfn: Mon, move_id: str, before: float, after: float, crit: bool) -> None:
        data = self.dex.moves.get(move_id)
        if not data or data["category"] == "Status" or atk is dfn:
            return
        ko = after <= 0
        item_a, item_d = atk.calc.item, dfn.calc.item
        check = ((atk.side == self.me and item_a in DAMAGE_ITEMS and ko) or (dfn.side == self.me and item_d in BULK_ITEMS and not ko))
        if check:
            hp_units = max(1, round(before * dfn.calc.max_hp))
            spread = False
            if data["target"] in ("allAdjacentFoes", "allAdjacent"):
                spread = sum(1 for p, x in self.active.items() if x is not None and x.hp > 0 and x.side == dfn.side) > 1
            A, D = atk.state(), dfn.state(hp_units)
            f = self._field(dfn.side)
            with_item = total_damage(self.dex, A, D, move_id, f, spread=spread, crit=crit)
            if atk.side == self.me and item_a in DAMAGE_ITEMS and ko:
                without = total_damage(self.dex, replace(A, item=""), D, move_id, f, spread=spread, crit=crit)
                k1, k0 = with_item.ko_chance(hp_units), without.ko_chance(hp_units)
                self._event(atk, "damage", 1.0 - k0 / k1 if k1 > 0 else 0.0, item_a)
                if k1 <= 0:
                    self.skipped += 1
            elif dfn.side == self.me and item_d in BULK_ITEMS and not ko:
                without = total_damage(self.dex, A, replace(D, item=""), move_id, f, spread=spread, crit=crit)
                k1, k0 = with_item.ko_chance(hp_units), without.ko_chance(hp_units)
                self._event(dfn, "bulk", (k0 - k1) / (1.0 - k1) if k1 < 1 else 0.0, item_d)
        if dfn.side == self.me and item_d == "covertcloak" and after > 0:
            sec = data.get("secondary") or {}
            if sec and "self" not in sec and atk.calc.ability != "sheerforce" and dfn.calc.ability != "shielddust":
                flinch = sec.get("volatileStatus") == "flinch"
                if not (flinch and self._pos_of(dfn) in self.moved):
                    self._event(dfn, "cloak", sec.get("chance", 100) / 100.0, item_d)

    def _pos_of(self, m: Mon) -> str | None:
        return next((p for p, x in self.active.items() if x is m), None)

    def _heal(self, e) -> None:
        m = self._mon(e[2])
        if m is None or len(e) < 4:
            return
        new = self._hp(e[3])
        src = next((f for f in e[4:] if f.startswith("[from] item:")), None)
        if src:
            name = src.split("item:", 1)[1].strip()
            if to_id(name) in HEAL_ITEMS:
                key = (m.side, m.spid)
                self.healed[key] = self.healed.get(key, 0.0) + max(0.0, new - m.hp)
        m.hp = new

    _sethp = _heal

    def _enditem(self, e) -> None:
        m = self._mon(e[2])
        if m is None or len(e) < 4:
            return
        tags = e[4:]
        if not any(t.startswith("[from] move:") or "stealeat" in t or "[from] item" in t for t in tags):
            self._event(m, "activated", 1.0, e[3])
        m.calc = replace(m.calc, item="")

    def _status(self, e) -> None:
        m = self._mon(e[2])
        if m is None or len(e) < 4:
            return
        m.status = e[3]
        src = next((f for f in e[4:] if f.startswith("[from] item:")), None)
        if src:
            self._event(m, "activated", 1.0, src.split("item:", 1)[1].strip())

    def _curestatus(self, e) -> None:
        m = self._mon(e[2])
        if m is not None:
            m.status = ""

    def _boost(self, e) -> None:
        m = self._mon(e[2])
        if m is not None and len(e) > 4:
            m.boosts[e[3]] = max(-6, min(6, m.boosts.get(e[3], 0) + int(e[4])))

    def _unboost(self, e) -> None:
        m = self._mon(e[2])
        if m is not None and len(e) > 4:
            m.boosts[e[3]] = max(-6, min(6, m.boosts.get(e[3], 0) - int(e[4])))

    def _setboost(self, e) -> None:
        m = self._mon(e[2])
        if m is not None and len(e) > 4:
            m.boosts[e[3]] = int(e[4])

    def _clearboost(self, e) -> None:
        m = self._mon(e[2])
        if m is not None:
            m.boosts = {}

    def _clearallboost(self, e) -> None:
        for m in self.active.values():
            if m is not None:
                m.boosts = {}

    def _activate_like(self, e) -> None:
        for f in e[3:]:
            mt = _ITEM.search(f)
            if mt:
                self._event(self._mon(e[2]), "activated", 1.0, mt.group(1).split("|")[0])
                break

    _activate = _block = _fail = _immune = _activate_like

    def _weather(self, e) -> None:
        w = to_id(e[2])
        self.weather = WEATHER.get(w, "")
        if "[upkeep]" in e[3:] and self.weather == "sandstorm":
            for m in self.active.values():
                if (m is not None and m.side == self.me and m.hp > 0 and m.calc.item == "safetygoggles"
                        and not (set(m.calc.types) & SAND_PROOF_TYPES) and m.calc.ability not in SAND_PROOF_ABILITIES):
                    self._event(m, "goggles", 1.0, "safetygoggles")

    def _fieldstart(self, e) -> None:
        name = to_id(e[2].split(":", 1)[-1])
        if name in TERRAIN:
            self.terrain = name
        elif name == "trickroom":
            self.trick_room = True

    def _fieldend(self, e) -> None:
        name = to_id(e[2].split(":", 1)[-1])
        if name in TERRAIN:
            self.terrain = ""
        elif name == "trickroom":
            self.trick_room = False

    def _sidestart(self, e) -> None:
        side, name = e[2][:2], to_id(e[3].split(":", 1)[-1]) if len(e) > 3 else ""
        if name in SCREENS:
            self.screens[side].add(SCREENS[name])
        elif name == "tailwind":
            self.tailwind[side] = True

    def _sideend(self, e) -> None:
        side, name = e[2][:2], to_id(e[3].split(":", 1)[-1]) if len(e) > 3 else ""
        self.screens[side].discard(SCREENS.get(name))
        if name == "tailwind":
            self.tailwind[side] = False

    def _turn(self, e) -> None:
        self.moved.clear()
        self.cur = None
        self.scarf_pending = set()
        self.crit = False

    def _upkeep(self, e) -> None:
        self.cur = None

    # ---- results
    def matter(self) -> dict[str, tuple[float | None, str | None]]:
        """spid -> (probability its item mattered this game, rule), for our members (None: unobservable or Mega stone)."""
        out = {}
        if self.me is None:
            return out
        for s in self.teams["a"].sets:
            spid = to_id(self.dex.base_species(s.species))
            rule = rule_of(s.item, self.dex)
            if rule in (None, "mega") or to_id(s.ability) == "illusion":
                out[spid] = (None, rule)
                continue
            iid = to_id(s.item)
            key = (self.me, spid)
            if rule == "heal":
                p = 1.0 if self.healed.get(key, 0.0) >= HEAL_THRESHOLD else 0.0
            else:
                keep = 1.0
                for kind, p_e, item in self.events.get(key, []):
                    if item == iid:
                        keep *= 1.0 - p_e
                p = 1.0 - keep
            out[spid] = (round(p, 4), rule)
        return out
