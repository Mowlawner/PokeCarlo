"""A per-turn view of a poke-env battle in terms of the Champions calc.

Own Pokémon come from our team sheet (exact spreads). Opponents come from what's known
(open team sheets reveal species/item/ability/moves/nature in VGC) filled in with the
usage-stats prior (most common spread for that forme and nature; top ability/item/moves
when unrevealed, as in singles).
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field, replace

from poke_env.battle import AbstractBattle, DoubleBattle, Effect, Field, SideCondition, Status, Weather
from poke_env.battle.pokemon import Pokemon

from ..calc import SEMI_INVULNERABLE, CalcField, CalcMon, DamageResult, boosted, mon_from_set, total_damage
from ..dex import Dex, to_id
from ..pool import CandidatePool
from ..teams import PokemonSet

WEATHER = {Weather.SUNNYDAY: "sunnyday", Weather.RAINDANCE: "raindance", Weather.SANDSTORM: "sandstorm",
           Weather.SNOWSCAPE: "snowscape", Weather.HAIL: "snowscape", Weather.DESOLATELAND: "desolateland",
           Weather.PRIMORDIALSEA: "primordialsea"}
TERRAIN = {Field.ELECTRIC_TERRAIN: "electricterrain", Field.GRASSY_TERRAIN: "grassyterrain",
           Field.PSYCHIC_TERRAIN: "psychicterrain", Field.MISTY_TERRAIN: "mistyterrain"}
STATUS = {Status.BRN: "brn", Status.PAR: "par", Status.PSN: "psn", Status.TOX: "tox", Status.SLP: "slp",
          Status.FRZ: "frz"}
SCREENS = {SideCondition.REFLECT: "reflect", SideCondition.LIGHT_SCREEN: "lightscreen",
           SideCondition.AURORA_VEIL: "auroraveil"}
WEATHER_SPEED = {"swiftswim": ("raindance", "primordialsea"), "chlorophyll": ("sunnyday", "desolateland"),
                 "sandrush": ("sandstorm",), "slushrush": ("snowscape",)}
AURAS = {"fairyaura", "darkaura", "aurabreak"}
MEGA_STAY = False         # singles: drop the Mega belief of a foe that stayed a whole turn without Mega Evolving (fix 2).
#                           Off: its pre-registered validation was -0.14 [-0.40, +0.11] (results/2026-12-26-singles-bot-fixes.md);
#                           opt in per player with the `~megastay` policy option


_MEGA_INDEX: dict[int, dict[str, list[dict]]] = {}


def _megas_by_base(dex: Dex) -> dict[str, list[dict]]:
    idx = _MEGA_INDEX.get(id(dex))
    if idx is None:
        idx = {}
        for sp in dex.species.values():
            if sp["isMega"]:
                idx.setdefault(sp["baseSpecies"], []).append(sp)
        _MEGA_INDEX[id(dex)] = idx
    return idx


def _ident(raw: str) -> str:
    """'p1a: Annihilape' -> 'p1: Annihilape' (the key poke-env uses for battle.team / battle.opponent_team)."""
    side, _, name = raw.partition(": ")
    return f"{side[:2]}: {name}"


class HitCounter:
    """Times each Pokemon has been hit by a move since it came in, for Rage Fist (base power 50 + 50 per hit, max 350).

    Showdown adds one per damaging hit of another Pokemon's move (each hit of a multi-hit move), and the Champions mod
    clears the count with the other volatiles when the Pokemon leaves the field. Fed the battle's split messages in order:
    a `-damage` with no `[from]` after a `move` line is a hit from that move."""

    def __init__(self):
        self.hits: dict[str, int] = {}
        self._src: str | None = None
        self.turn = 0                       # the latest |turn| number
        self.entered: dict[str, int] = {}   # ident -> turn number when it came in (switch / drag)

    def feed(self, msg: list[str]) -> None:
        if len(msg) < 3:
            return
        kind = msg[1]
        if kind == "move":
            self._src = _ident(msg[2])
        elif kind == "turn" or kind == "upkeep":
            self._src = None
            if kind == "turn" and msg[2].isdigit():
                self.turn = int(msg[2])
        elif kind in ("switch", "drag", "replace"):
            self.hits.pop(_ident(msg[2]), None)
            if kind != "replace":           # Illusion ending is not an entry
                self.entered[_ident(msg[2])] = self.turn
        elif kind == "faint":
            self.hits.pop(_ident(msg[2]), None)
        elif kind == "-damage" and self._src and not any(x.startswith("[from]") for x in msg[4:]):
            tgt = _ident(msg[2])
            if tgt != self._src:
                self.hits[tgt] = self.hits.get(tgt, 0) + 1

    def had_full_turn(self, battle, p) -> bool:
        """True if `p` has been on the field through at least one whole turn (it chose an action in it): it came in
        before turn N started and we are now deciding turn N+1 or later."""
        for team in (battle.team, battle.opponent_team):
            for k, v in team.items():
                if v is p:
                    t = self.entered.get(_ident(k))
                    return t is not None and battle.turn >= t + 2
        return False

    def of(self, battle, p) -> int:
        for team in (battle.team, battle.opponent_team):
            for k, v in team.items():
                if v is p:
                    return self.hits.get(k, 0)
        return 0


def charging(p) -> str:
    """The semi-invulnerable condition of a Pokemon in the middle of a two-turn move (it strikes this turn), else ''."""
    mv = getattr(p, "preparing_move", None)
    if mv is None or not getattr(p, "preparing", False):
        return ""
    return SEMI_INVULNERABLE.get(getattr(mv, "id", ""), "")


class SetGuesser:
    """Fills unknown parts of opposing sets from the usage prior."""

    def __init__(self, prior: CandidatePool, *, belief: str = "sample", seed: int | None = None):
        assert belief in ("sample", "mode")
        self.prior = prior
        self.dex = prior.dex
        self.belief = belief             # closed sheets: "sample" a set per game (determinization) or take the "mode"
        self.rng = random.Random(seed)
        self._cache: dict[tuple, PokemonSet] = {}
        self._beliefs: dict[tuple, dict] = {}       # (battle tag, foe species) -> the sampled set's parts
        self._by_species: dict[str, list] | None = None

    # ---- closed sheets: a belief over each foe's set, sampled once per game and updated by reveals
    def _group(self, species: str) -> list:
        if self._by_species is None:
            self._by_species = {}
            for c in self.prior.candidates.values():
                self._by_species.setdefault(to_id(c.species), []).append(c)
        return self._by_species.get(to_id(species), [])

    def _pick(self, weights: dict):
        keys = list(weights)
        return self.rng.choices(keys, weights=[max(weights[k], 1e-9) for k in keys])[0]

    def _draw_moves(self, c, known: tuple[str, ...]) -> list[str]:
        """Up to four moves, known ones first, the rest drawn without replacement by usage."""
        out = list(known)
        pool = {m: p for m, p in c.moves.items() if to_id(m) not in known}
        while len(out) < 4 and pool:
            m = self._pick(pool)
            out.append(to_id(m))
            pool.pop(m)
        return out

    def _sample_parts(self, c, b: dict, keep: set) -> None:
        if "spread" not in keep:
            b["spread"] = self._pick(c.spreads) if c.spreads else None
        if "ability" not in keep:
            b["ability"] = self._pick(c.abilities) if c.abilities else None
        if "item" not in keep:
            b["item"] = c.mega_stone if c.mega_stone else (self._pick(c.items) if c.items else None)
        if "extras" not in keep:
            b["extras"] = self._draw_moves(c, ())

    def _sampled(self, key: tuple, forme: str, species: str, item, ability, moves: tuple[str, ...],
                 mega_used: bool) -> PokemonSet | None:
        """The foe's set for this game: sampled from the usage prior on first sight (including whether it holds
        its Mega stone), then kept and corrected as moves, an item or an ability are revealed."""
        base = self.prior.candidates.get(forme)
        group = self._group(species)
        if base is None or not group:
            return None
        mega_forme = bool(base.is_mega)
        options = [base] if mega_forme else [c for c in group if not c.is_mega][:1]
        if not mega_forme and not mega_used:
            options += [c for c in group if c.is_mega]
        if item is not None:                    # a revealed item rules candidates out: its stone, or no Mega at all
            stone = [c for c in options if c.is_mega and to_id(c.mega_stone) == to_id(item)]
            options = stone or [c for c in options if not c.is_mega] or options
        b = self._beliefs.get(key)
        if b is None or b["cand"] not in {c.forme for c in options}:
            c = self.rng.choices(options, weights=[max(o.usage, 1e-9) for o in options])[0]
            b = {"cand": c.forme}
            self._sample_parts(c, b, set())
            self._beliefs[key] = b
            if len(self._beliefs) > 4000:       # forget the oldest games
                for k in list(self._beliefs)[:1000]:
                    del self._beliefs[k]
        c = self.prior.candidates[b["cand"]]
        if item is not None:
            b["item"] = item
        if ability:
            b["ability"] = ability
        known = tuple(moves)
        mv = list(known) + [m for m in b["extras"] if m not in known]
        sp = b["spread"]
        return PokemonSet(species=species, moves=tuple(mv[:4]), ability=b["ability"], item=b["item"],
                          nature=sp.nature if sp else "Serious", evs=tuple(sp.evs) if sp else (2, 32, 0, 0, 0, 32))

    def guess(self, forme: str, *, species: str, nature: str | None, item: str | None,
              ability: str | None, moves: tuple[str, ...], key: tuple | None = None,
              mega_used: bool = False) -> PokemonSet:
        if self.belief == "sample" and key is not None and nature is None:     # nature is only known from an open sheet
            s = self._sampled(key, forme, species, item, ability, moves, mega_used)
            if s is not None:
                return s
        key = (forme, nature, item, ability, moves)
        if key in self._cache:
            return self._cache[key]
        c = self.prior.candidates.get(forme)
        if c is None:   # unseen forme: try any forme of the species
            alts = self.prior.formes_of(self.dex.base_species(forme))
            c = alts[0] if alts else None
        spread_nature, evs = (nature or "Serious"), (2, 32, 0, 0, 0, 32)
        if c and c.spreads:
            same = [s for s in c.spreads if not nature or to_id(s.nature) == to_id(nature)]
            best = (same or list(c.spreads))[0]
            spread_nature, evs = best.nature, best.evs
        if not ability:
            ability = max(c.abilities, key=c.abilities.get) if c else self.dex.get_species(species)["abilities"][0]
        if item is None and c:
            item = max(c.items, key=lambda k: c.items[k]) if c.items else None
        if not moves and c:
            moves = tuple(list(c.moves)[:4])
        s = PokemonSet(species=species, moves=moves, ability=ability, item=item,
                       nature=nature or spread_nature, evs=tuple(evs))
        self._cache[key] = s
        return s


@dataclass
class MonView:
    poke: Pokemon
    mine: bool
    slot: int | None                  # 0/1 for actives, None for bench
    set: PokemonSet                   # our sheet, or the guessed opposing set
    calc: CalcMon                     # current forme with live state
    mega_calc: CalcMon | None = None  # Mega forme with live state, if it can still Mega Evolve
    moves: tuple[str, ...] = ()       # move ids
    hp_frac: float = 1.0
    spe: int = 0                      # effective speed now
    mega_spe: int = 0

    @property
    def fainted(self) -> bool:
        return self.poke.fainted

    def as_calc(self, mega: bool) -> CalcMon:
        return self.mega_calc if (mega and self.mega_calc) else self.calc

    @property
    def disguise_up(self) -> bool:
        return self.calc.species == "Mimikyu" and self.calc.ability == "disguise"

    def busted(self) -> "MonView":
        """The same Pokemon once its Disguise is gone (the form later hits are calculated against)."""
        return replace(self, calc=replace(self.calc, species="Mimikyu-Busted"))


@dataclass
class BattleView:
    battle: AbstractBattle
    dex: Dex
    guesser: SetGuesser
    own_sets: dict[str, PokemonSet]
    me: list[MonView | None] = field(default_factory=list)
    opp: list[MonView | None] = field(default_factory=list)
    my_bench: list[MonView] = field(default_factory=list)
    opp_bench: list[MonView] = field(default_factory=list)
    _dmg_cache: dict = field(default_factory=dict)
    shared_cache: dict | None = None       # content-keyed calc memo shared by the views of one search
    illusion: MonView | None = None        # an enemy Zoroark/Zorua that has not been revealed yet
    _illusion_q: list[float] = field(default_factory=lambda: [0.0, 0.0])

    @classmethod
    def build(cls, battle: AbstractBattle, dex: Dex, guesser: SetGuesser,
              own_sets: dict[str, PokemonSet]) -> "BattleView":
        v = cls(battle, dex, guesser, own_sets)
        actives = battle.active_pokemon if isinstance(battle.active_pokemon, list) else [battle.active_pokemon]
        opp_actives = (battle.opponent_active_pokemon if isinstance(battle.opponent_active_pokemon, list)
                       else [battle.opponent_active_pokemon])
        can_mega_flags = battle.can_mega_evolve if isinstance(battle.can_mega_evolve, list) else [battle.can_mega_evolve]
        v.me = [v._own(p, i, bool(can_mega_flags[i]) if i < len(can_mega_flags) else False)
                if p and not p.fainted else None for i, p in enumerate(actives)]
        v.opp = [v._opp(p, i) if p and not p.fainted else None for i, p in enumerate(opp_actives)]
        active_ids = {id(p) for p in actives if p} | {id(p) for p in opp_actives if p}
        marked = any(p._selected_in_teampreview for p in battle.team.values())
        brought = [p for p in battle.team.values() if not p.fainted and id(p) not in active_ids
                   and (p._selected_in_teampreview or not marked)]
        v.my_bench = [v._own(p, None, False) for p in brought]
        v.opp_bench = [v._opp(p, None) for p in battle.opponent_team.values()
                       if not p.fainted and id(p) not in active_ids]
        v.opp_bench += [v._opp(p, None) for p in v._unseen_preview()]
        v._find_illusion(opp_actives)
        return v

    def _unseen_preview(self) -> list[Pokemon]:
        """Foes known only from team preview (closed sheets: the battle lists a foe once it has been on the field)."""
        team = self.battle.opponent_team
        seen = {to_id(p.species) for p in team.values()}
        return [p for p in getattr(self.battle, "teampreview_opponent_team", None) or ()
                if to_id(p.species) not in seen]

    def _find_illusion(self, opp_actives) -> None:
        """An opposing Zoroark/Zorua (Illusion, visible on the open team sheet) that has never been seen
        as itself may be any displayed foe: poke-env reports the disguise as the active Pokemon.
        The suspicion is scaled by the chance it was brought at all, given the distinct other members seen so far,
        and drops to 0 once the whole bring has been seen without it."""
        from .rules import ILLUSION_USERS, illusion_brought_p, illusion_weight
        hidden = [p for p in self.battle.opponent_team.values()
                  if to_id(p.species) in ILLUSION_USERS and not p.fainted and not p.revealed
                  and to_id(p.ability or "") == "illusion"]
        hidden += [p for p in self._unseen_preview() if to_id(p.species) in ILLUSION_USERS]   # closed sheets
        if not hidden or not isinstance(opp_actives, list):
            return
        shown = [to_id(p.species) if p and not p.fainted else "" for p in opp_actives]
        seen = {to_id(p.species) for p in self.battle.opponent_team.values()
                if p.revealed and to_id(p.species) not in ILLUSION_USERS}
        seen |= {sp for sp in shown if sp and sp not in ILLUSION_USERS}
        fmt = self.dex.format
        team = len(getattr(self.battle, "teampreview_opponent_team", None) or ()) or fmt.team_size
        p_brought = illusion_brought_p(len(seen), fmt.picked_team_size, team)
        n_left = fmt.picked_team_size - len(seen - set(shown))     # brought slots not confirmed off the field
        self._illusion_q = illusion_weight(shown, len(hidden), n_left, p_brought) + [0.0] * (2 - len(shown))
        if any(self._illusion_q):
            self.illusion = self._opp(hidden[0], None)

    def illusion_q(self, slot: int) -> float:
        return self._illusion_q[slot] if self.illusion is not None and slot < len(self._illusion_q) else 0.0

    def illusion_view(self, slot: int) -> MonView:
        """The hidden Illusion user, at the displayed foe's HP fraction."""
        z = self.illusion
        shown = self.opp[slot]
        calc = replace(z.calc, hp=max(1, round((shown.hp_frac if shown else 1.0) * z.calc.max_hp)))
        return replace(z, calc=calc, slot=slot, hp_frac=shown.hp_frac if shown else 1.0)

    # ---- construction
    def _forme_of(self, p: Pokemon) -> str:
        sp = self.dex.species.get(to_id(p.species))
        name = sp["name"] if sp else p.species
        base = sp["baseSpecies"] if sp else name
        # poke-env keeps the base name after an opposing Mega Evolution but updates base stats
        for cand in _megas_by_base(self.dex).get(base, ()):
            if cand["baseStats"] == p.base_stats:
                return cand["name"]
        return name

    def _live(self, c: CalcMon, p: Pokemon, mine: bool) -> CalcMon:
        c.boosts = {k: v for k, v in p.boosts.items() if v}
        c.status = STATUS.get(p.status, "") if p.status else ""
        if mine:
            c.hp = p.current_hp
        else:
            c.hp = max(1, round(p.current_hp_fraction * c.max_hp)) if not p.fainted else 0
        item = p.item
        if item is not None and item not in ("unknown_item", ""):
            c.item = to_id(item)
        elif item is None and p.revealed:
            c.item = ""
        if p.ability and not c.species.endswith(("-Mega", "-Mega-X", "-Mega-Y", "-Mega-Z")):
            c.ability = to_id(p.ability)
        counter = getattr(self.battle, "_tf_hits", None)
        if counter is not None and getattr(p, "active", False):
            c.times_hit = counter.of(self.battle, p)
        effects = getattr(p, "effects", {}) or {}
        c.glaive_rush = Effect.GLAIVE_RUSH in effects
        c.invuln = charging(p)
        return c

    def _own(self, p: Pokemon, slot: int | None, can_mega: bool) -> MonView:
        forme = self._forme_of(p)
        sheet = self.own_sets.get(to_id(self.dex.out_of_battle(forme))) if to_id(forme) in self.dex.species else None
        if sheet is None:
            sheet = self.own_sets.get(to_id(p.species)) or self._fallback_set(p)
        is_mega = self.dex.get_species(forme)["isMega"]
        calc = self._live(mon_from_set(self.dex, sheet, mega=is_mega), p, True)
        mega_calc = None
        if can_mega and not is_mega and sheet.mega_forme(self.dex):
            mega_calc = self._live(mon_from_set(self.dex, sheet, mega=True), p, True)
        mv = tuple(to_id(m) for m in sheet.moves)
        view = MonView(p, True, slot, sheet, calc, mega_calc, mv, p.current_hp_fraction)
        self._speeds(view, mine=True)
        return view

    def _opp(self, p: Pokemon, slot: int | None) -> MonView:
        forme = self._forme_of(p)
        team_species = self.dex.out_of_battle(forme)
        known_moves = tuple(sorted(to_id(m) for m in p.moves))
        item = p.item if p.item not in (None, "unknown_item", "") else None
        is_mega = self.dex.get_species(forme)["isMega"]
        no_mega = bool(getattr(self.battle, "opponent_used_mega_evolve", False)) or (
            not is_mega and self._stayed_without_mega(p))
        sheet = self.guesser.guess(forme, species=team_species, nature=getattr(p, "_nature", None),
                                   item=item, ability=p.ability if p.ability else None, moves=known_moves,
                                   key=(getattr(self.battle, "battle_tag", None), to_id(team_species)),
                                   mega_used=no_mega)
        calc = self._live(mon_from_set(self.dex, sheet, mega=is_mega), p, False)
        mega_calc = None
        if not is_mega and not no_mega and sheet.mega_forme(self.dex):
            mega_calc = self._live(mon_from_set(self.dex, sheet, mega=True), p, False)
        mv = known_moves or tuple(to_id(m) for m in sheet.moves)
        view = MonView(p, False, slot, sheet, calc, mega_calc, mv, p.current_hp_fraction)
        self._speeds(view, mine=False)
        return view

    def _stayed_without_mega(self, p: Pokemon) -> bool:
        """Singles: a foe that spent a whole turn on the field without Mega Evolving (while its side still could) is taken
        not to hold its stone, so it is no longer scored as its Mega forme (2026-12-26 fix: Ground moves into an on-field
        Gyarados believed to become Mega Gyarados). Opt-in: MEGA_STAY or the `~megastay` policy option."""
        from ..calc import rules_off, rules_on
        if not (MEGA_STAY or "megastay" in rules_on()) or "megastay" in rules_off() or isinstance(self.battle, DoubleBattle):
            return False
        counter = getattr(self.battle, "_tf_hits", None)
        return bool(counter is not None and getattr(p, "active", False) and counter.had_full_turn(self.battle, p))

    def _fallback_set(self, p: Pokemon) -> PokemonSet:
        return PokemonSet(species=self.dex.out_of_battle(self._forme_of(p)), moves=tuple(p.moves),
                          ability=p.ability, item=p.item if p.item not in ("unknown_item",) else None)

    # ---- field
    @property
    def weather(self) -> str:
        return next((WEATHER[w] for w in self.battle.weather if w in WEATHER), "")

    @property
    def terrain(self) -> str:
        return next((TERRAIN[f] for f in self.battle.fields if f in TERRAIN), "")

    @property
    def trick_room(self) -> bool:
        return Field.TRICK_ROOM in self.battle.fields

    def tailwind(self, mine: bool) -> bool:
        sc = self.battle.side_conditions if mine else self.battle.opponent_side_conditions
        return SideCondition.TAILWIND in sc

    def field_turns_left(self, kind: str) -> int:
        """Turns left (this one included) of Trick Room (5 turns) or Tailwind (4); both sides' Tailwind count."""
        turn = self.battle.turn
        if kind == "trickroom":
            started = getattr(self.battle.fields, "get", lambda k: None)(Field.TRICK_ROOM)
            return 0 if started is None else max(0, started + 5 - turn)
        started = [t for sc in (self.battle.side_conditions, self.battle.opponent_side_conditions)
                   for k, t in sc.items() if k == SideCondition.TAILWIND]
        return max((max(0, t + 4 - turn) for t in started), default=0)

    def actives(self) -> list[MonView]:
        return [m for m in self.me + self.opp if m]

    def field_against(self, defender: MonView) -> CalcField:
        sc = self.battle.side_conditions if defender.mine else self.battle.opponent_side_conditions
        abilities = {m.calc.ability for m in self.actives()}
        ally_side = self.me if defender.mine else self.opp
        friend_guard = any(m and m is not defender and m.calc.ability == "friendguard" for m in ally_side)
        return CalcField(
            doubles=self.dex.format.doubles, weather=self.weather, terrain=self.terrain,
            weather_suppressed=bool(abilities & {"cloudnine", "airlock"}),
            gravity=Field.GRAVITY in self.battle.fields,
            defender_screens=frozenset(SCREENS[s] for s in sc if s in SCREENS),
            auras=frozenset(abilities & AURAS), friend_guard=friend_guard,
        )

    # ---- speed
    def _speed_of(self, c: CalcMon, mine: bool) -> int:
        s = boosted(c.stats["spe"], c.boosts.get("spe", 0))
        if c.item == "choicescarf":
            s = s * 3 // 2
        if c.ability in WEATHER_SPEED and self.weather in WEATHER_SPEED[c.ability]:
            s *= 2
        if c.ability == "unburden" and not c.item:
            s *= 2
        if c.status == "par" and c.ability != "quickfeet":
            s //= 2
        if c.ability == "quickfeet" and c.status:
            s = s * 3 // 2
        if self.tailwind(mine):
            s *= 2
        return s

    def _speeds(self, v: MonView, mine: bool) -> None:
        v.spe = self._speed_of(v.calc, mine)
        v.mega_spe = self._speed_of(v.mega_calc, mine) if v.mega_calc else v.spe

    def moves_first(self, a: MonView, b: MonView, a_prio: int = 0, b_prio: int = 0,
                    a_mega: bool = False, b_mega: bool = False) -> float:
        """P(a acts before b)."""
        if a_prio != b_prio:
            return 1.0 if a_prio > b_prio else 0.0
        sa = a.mega_spe if a_mega else a.spe
        sb = b.mega_spe if b_mega else b.spe
        if sa == sb:
            return 0.5
        faster = sa > sb
        if self.trick_room:
            faster = not faster
        return 1.0 if faster else 0.0

    # ---- damage
    def dmg(self, atk: MonView, dfn: MonView, move: str, *, atk_mega: bool = False, dfn_mega: bool = False,
            spread: bool = False, helping: bool = False) -> DamageResult:
        if self.shared_cache is not None:
            return self._dmg_shared(atk, dfn, move, atk_mega, dfn_mega, spread, helping)
        # keyed on the two MonViews' identity; each entry keeps both views alive, so a freed temporary (busted(),
        # illusion_view()) can't hand its id, and with it this entry, to a different Pokemon (tests/test_calc_memo_ids.py)
        key = (id(atk), id(dfn), move, atk_mega, dfn_mega, spread, helping)
        entry = self._dmg_cache.get(key)
        hit = entry[0] if entry is not None else None
        if hit is None:
            if move not in self.dex.moves:
                hit = DamageResult([], "???")
            else:
                attacker = atk.as_calc(atk_mega)
                if helping:
                    attacker = replace(attacker, helping_hand=True)
                hit = total_damage(self.dex, attacker, dfn.as_calc(dfn_mega), move,
                                   self.field_against(dfn), spread=spread)
            self._dmg_cache[key] = (hit, atk, dfn)
        return hit

    def _dmg_shared(self, atk, dfn, move, atk_mega, dfn_mega, spread, helping) -> DamageResult:
        """Same as `dmg`, memoised on the *contents* of both Pokemon and the field, so the many positions of a
        search tree (which differ in a few HP values and boosts) reuse each other's calcs."""
        attacker, defender = atk.as_calc(atk_mega), dfn.as_calc(dfn_mega)
        f = self.field_against(dfn)
        key = (_calc_key(attacker), _calc_key(defender), move, spread, helping, f.weather, f.terrain,
               f.weather_suppressed, f.gravity, f.defender_screens, f.auras, f.friend_guard)
        hit = self.shared_cache.get(key)
        if hit is None:
            if move not in self.dex.moves:
                hit = DamageResult([], "???")
            else:
                if helping:
                    attacker = replace(attacker, helping_hand=True)
                hit = total_damage(self.dex, attacker, defender, move, f, spread=spread)
            self.shared_cache[key] = hit
        return hit


def _calc_key(c: CalcMon) -> tuple:
    return (tuple(sorted(c.stats.items())), tuple(sorted(c.attack_stats.items())) if c.attack_stats else None, c.species, c.hp, tuple(sorted(c.boosts.items())), c.status, c.item, c.ability,
            c.helping_hand, c.fainted_allies, c.flash_fire, c.can_mega, c.times_hit, c.glaive_rush, c.invuln)


def perish_counter(p: Pokemon) -> int | None:
    """Turns of Perish Song left on a Pokemon (3, 2, 1: faints at the end of this turn if it stays), else None."""
    from poke_env.battle import Effect
    for n, e in ((0, Effect.PERISH0), (1, Effect.PERISH1), (2, Effect.PERISH2), (3, Effect.PERISH3)):
        if e in getattr(p, "effects", {}):
            return n
    return None


def is_trapped(p: Pokemon) -> bool:
    from poke_env.battle import Effect
    return bool({Effect.TRAPPED, Effect.PARTIALLY_TRAPPED, Effect.BIND, Effect.SNAP_TRAP} & set(getattr(p, "effects", {})))
