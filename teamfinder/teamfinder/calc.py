"""Champions damage calculator (pure Python, fast enough to call many times per turn).

Mirrors Showdown's gen-9 pipeline (sim/battle-actions.ts getDamage/modifyDamage), which
the Champions mod uses unchanged apart from messages: 4096-based modifiers chained per
event, `modify` rounding, 16 random rolls (100..85%). Validated roll-for-roll against
the simulator (see tests/test_calc.py and `python -m teamfinder calc-check`).

Mechanics it does not model are listed in `UNMODELED_*` and surfaced via
`DamageResult.unmodeled`, so callers can tell an exact number from an estimate.
"""

from __future__ import annotations

import contextlib
import contextvars
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .dex import Dex

STATS = ("hp", "atk", "def", "spa", "spd", "spe")
BOOST_TABLE = (1, 1.5, 2, 2.5, 3, 3.5, 4)


# --- arithmetic exactly as Showdown does it -------------------------------------

def tr(x: float) -> int:
    return int(x)  # values are non-negative, so trunc == floor


def to4096(num: float, den: float = 1) -> int:
    return tr(num * 4096 / den)


def chain(mods) -> int:
    """Chain modifiers (each a float or (num, den)) into one 4096-based modifier."""
    m = 4096
    for x in mods:
        n = to4096(*x) if isinstance(x, tuple) else to4096(x)
        m = (m * n + 2048) >> 12
    return m


def apply_mod(value: int, mod4096: int) -> int:
    return tr((tr(value * mod4096) + 2048 - 1) / 4096)


def modify(value: int, num: float, den: float = 1) -> int:
    return apply_mod(value, to4096(num, den))


# --- stats ------------------------------------------------------------------------

def calc_stats(base: dict, evs, nature: dict | None) -> dict[str, int]:
    """Champions stats: HP = B + 75 + SP; others = (B + 20 + SP) x nature (Lv50, IV31)."""
    out = {}
    for i, s in enumerate(STATS):
        if s == "hp":
            out[s] = 1 if base["hp"] == 1 else base["hp"] + 75 + evs[0]
            continue
        v = base[s] + 20 + evs[i]
        if nature and nature.get("plus") == s:
            v = v * 110 // 100
        elif nature and nature.get("minus") == s:
            v = v * 90 // 100
        out[s] = v
    return out


def boosted(stat: int, boost: int) -> int:
    boost = max(-6, min(6, boost))
    return tr(stat * BOOST_TABLE[boost]) if boost >= 0 else tr(stat / BOOST_TABLE[-boost])


# --- tables --------------------------------------------------------------------------

TYPE_ITEMS = {
    "charcoal": "Fire", "mysticwater": "Water", "seaincense": "Water", "waveincense": "Water",
    "miracleseed": "Grass", "roseincense": "Grass", "magnet": "Electric", "nevermeltice": "Ice",
    "blackbelt": "Fighting", "poisonbarb": "Poison", "softsand": "Ground", "sharpbeak": "Flying",
    "twistedspoon": "Psychic", "oddincense": "Psychic", "silverpowder": "Bug", "hardstone": "Rock",
    "rockincense": "Rock", "spelltag": "Ghost", "dragonfang": "Dragon", "blackglasses": "Dark",
    "metalcoat": "Steel", "silkscarf": "Normal", "fairyfeather": "Fairy",
}
RESIST_BERRIES = {
    "occaberry": "Fire", "passhoberry": "Water", "wacanberry": "Electric", "rindoberry": "Grass",
    "yacheberry": "Ice", "chopleberry": "Fighting", "kebiaberry": "Poison", "shucaberry": "Ground",
    "cobaberry": "Flying", "payapaberry": "Psychic", "tangaberry": "Bug", "chartiberry": "Rock",
    "kasibberry": "Ghost", "habanberry": "Dragon", "colburberry": "Dark", "babiriberry": "Steel",
    "roseliberry": "Fairy", "chilanberry": "Normal",
}
TYPE_CHANGERS = {"aerilate": "Flying", "pixilate": "Fairy", "refrigerate": "Ice", "galvanize": "Electric",
                 "dragonize": "Dragon"}
NO_TYPE_CHANGE = {"judgment", "multiattack", "naturalgift", "revelationdance", "technoblast",
                  "terrainpulse", "weatherball"}
PINCH = {"overgrow": "Grass", "blaze": "Fire", "torrent": "Water", "swarm": "Bug"}
ABSORB = {"flashfire": "Fire", "wellbakedbody": "Fire", "waterabsorb": "Water", "stormdrain": "Water",
          "dryskin": "Water", "voltabsorb": "Electric", "lightningrod": "Electric", "motordrive": "Electric",
          "sapsipper": "Grass", "eartheater": "Ground"}
MOLD_BREAKERS = {"moldbreaker", "teravolt", "turboblaze"}
# abilities flagged `breakable` in Showdown that this calc consults
BREAKABLE = {"disguise", "shellarmor", "battlearmor", "levitate", "eelevate", "flashfire", "wellbakedbody", "waterabsorb", "stormdrain", "dryskin",
             "voltabsorb", "lightningrod", "motordrive", "sapsipper", "eartheater", "bulletproof",
             "soundproof", "windrider", "wonderguard", "multiscale", "filter", "solidrock", "furcoat",
             "fluffy", "icescales", "punkrock", "thickfat", "heatproof", "waterbubble", "purifyingsalt",
             "marvelscale", "grasspelt", "unaware", "auraguard", "friendguard"}
WEATHER_SUPPRESSORS = {"cloudnine", "airlock"}
TERRAIN_TYPES = {"electricterrain": "Electric", "grassyterrain": "Grass", "psychicterrain": "Psychic"}
WEATHER_TYPES = {"sunnyday": "Fire", "desolateland": "Fire", "raindance": "Water", "primordialsea": "Water",
                 "sandstorm": "Rock", "snowscape": "Ice", "hail": "Ice"}
SUPREME_OVERLORD = (4096, 4506, 4915, 5325, 5734, 6144)
SCREEN_BREAKERS = {"brickbreak", "psychicfangs", "ragingbull"}   # remove screens before dealing damage
# semi-invulnerable charge turns (the volatile Showdown sets on the user): moves that still connect, and those that hit for double
SEMI_INVULNERABLE = {"fly": "fly", "bounce": "fly", "skydrop": "fly", "dig": "dig", "dive": "dive",
                     "phantomforce": "phantomforce", "shadowforce": "phantomforce"}
INVULN_HITS = {"fly": {"gust", "twister", "skyuppercut", "thunder", "hurricane", "smackdown", "thousandarrows"},
               "dig": {"earthquake", "magnitude"}, "dive": {"surf", "whirlpool"}, "phantomforce": set()}
INVULN_DOUBLE = {"dig": {"earthquake", "magnitude"}, "dive": {"surf", "whirlpool"}}
FIXED_DAMAGE = {"seismictoss", "nightshade", "superfang", "naturesmadness", "ruination", "finalgambit",
                "endeavor", "counter", "mirrorcoat", "metalburst", "comeuppance"}
# moves whose power depends on battle history the calc can't see; base power is used
UNMODELED_ABILITIES = {"rivalry", "analytic", "stakeout", "protosynthesis", "quarkdrive", "supersweetsyrup",
                       "commander", "battery", "powerspot", "steelyspirit", "flowergift", "mindseye"}
UNMODELED_MOVES = {"assurance", "avalanche", "payback", "stompingtantrum", "temperflare",
                   "lashout", "round", "spitup", "beatup", "ficklebeam", "gravapple", "shellsidearm",
                   "ragingbull", "aurawheel", "infernalparade", "comeuppance", "counter", "mirrorcoat",
                   "metalburst"}


# --- inputs ----------------------------------------------------------------------------

@dataclass
class CalcMon:
    species: str                    # battle forme name
    types: tuple[str, ...]
    stats: dict[str, int]           # unboosted (hp = max HP)
    ability: str = ""               # id
    item: str = ""                  # id ("" = none / consumed)
    boosts: dict[str, int] = field(default_factory=dict)
    status: str = ""                # brn / par / psn / tox / slp / frz
    hp: int | None = None           # current HP (defaults to max)
    weightkg: float = 100.0
    nfe: bool = False               # for Eviolite
    fainted_allies: int = 0         # Last Respects / Supreme Overlord
    can_mega: bool = False          # holds its own (unused) stone: Knock Off gets no boost
    helping_hand: bool = False
    flash_fire: bool = False
    attack_stats: dict[str, int] | None = None   # stats when attacking, if a forme change applies (Stance Change)
    times_hit: int = 0              # hits taken from moves since it came in (Rage Fist; Champions resets it on switch-out)
    glaive_rush: bool = False       # used Glaive Rush and hasn't moved since: takes double damage
    invuln: str = ""                # mid charge turn of a semi-invulnerable move (fly / dig / dive / phantomforce)

    @property
    def max_hp(self) -> int:
        return self.stats["hp"]

    @property
    def cur_hp(self) -> int:
        return self.max_hp if self.hp is None else self.hp


@dataclass
class CalcField:
    doubles: bool = True
    weather: str = ""               # sunnyday / raindance / sandstorm / snowscape
    terrain: str = ""               # electricterrain / grassyterrain / psychicterrain / mistyterrain
    weather_suppressed: bool = False  # Cloud Nine / Air Lock on the field
    gravity: bool = False
    defender_screens: frozenset[str] = frozenset()  # reflect / lightscreen / auroraveil
    auras: frozenset[str] = frozenset()             # fairyaura / darkaura / aurabreak active anywhere
    friend_guard: bool = False      # defender's ally has Friend Guard


@dataclass
class DamageResult:
    rolls: list[int]                # 16 rolls, max first ([] = no damage / immune)
    move_type: str
    hits: int = 1                   # number of hits (rolls are per hit)
    expected_hits: float = 1.0
    unmodeled: tuple[str, ...] = ()
    disguised: bool = False         # intact Disguise: the hit deals 0 (rolls are the formula's value)
    pb: tuple[list[int], list[int]] | None = None   # Parental Bond: (hit-1 rolls, hit-2 rolls); `rolls` hold their sums
    pb_popped: bool = False         # Parental Bond into an intact Disguise: hit 1 popped it, `rolls` = chip + hit 2
    endure_hp: int = 0              # Focus Sash / Sturdy: from this HP (the target's max) a single hit leaves it at 1 HP

    @property
    def min(self) -> int:
        return min(self.rolls) * self.hits if self.rolls else 0

    @property
    def max(self) -> int:
        return max(self.rolls) * self.hits if self.rolls else 0

    @property
    def mean(self) -> float:
        return sum(self.rolls) / len(self.rolls) * self.expected_hits if self.rolls else 0.0

    def ko_chance(self, hp: int) -> float:
        """P(this attack alone KOs from `hp`), treating hits as identical rolls. Parental Bond hits roll independently
        (16 x 16); Focus Sash / Sturdy at full HP leave the target at 1 HP after its first hit (`MODEL_ENDURE`)."""
        if not self.rolls or hp <= 0:
            return 1.0 if hp <= 0 else 0.0
        endure = _endure_on() and self.endure_hp > 0 and hp >= self.endure_hp
        if self.pb is not None:
            r1s, r2s = self.pb
            n = 0
            for r1 in r1s:
                left = (1 if r1 >= hp else hp - r1) if endure else hp - r1
                n += sum(r2 >= left for r2 in r2s)
            return n / (len(r1s) * len(r2s))
        if endure and self.hits <= 1:
            return 0.0
        return sum(r * self.hits >= hp for r in self.rolls) / len(self.rolls)


# --- Parental Bond / endurance (2026-12-26 rules correction; flags for the A/B validation) ------------------------
MODEL_PARENTAL_BOND = True      # Mega Kangaskhan's second hit (Champions: 25% power, Showdown data/mods/champions/scripts.ts)
MODEL_ENDURE = True             # Focus Sash / Sturdy in KO chances

# Per-player overrides: a policy named `<policy>~nopb~noendure` plays with the pre-2026-12-26 rules (battle.make_policy);
# PolicyPlayer sets this around each decision, so two bots with different rules can share one process.
_RULES: contextvars.ContextVar[frozenset | None] = contextvars.ContextVar("calc_rules_off", default=None)
_RULES_ON: contextvars.ContextVar[frozenset | None] = contextvars.ContextVar("calc_rules_on", default=None)


def rules_off() -> frozenset:
    return _RULES.get() or frozenset()


def rules_on() -> frozenset:
    return _RULES_ON.get() or frozenset()


@contextlib.contextmanager
def calc_rules(off: frozenset | None, on: frozenset | None = None):
    """Within the block, the rules named in `off` ("pb", "endure", "megastay") are switched off and those in `on`
    (opt-in behaviour such as "megastay") switched on."""
    token = _RULES.set(frozenset(off) if off else None)
    token_on = _RULES_ON.set(frozenset(on) if on else None)
    try:
        yield
    finally:
        _RULES_ON.reset(token_on)
        _RULES.reset(token)


def _pb_on() -> bool:
    return MODEL_PARENTAL_BOND and "pb" not in rules_off()


def _endure_on() -> bool:
    return MODEL_ENDURE and "endure" not in rules_off()


def parental_bond_applies(mv: dict, attacker_ability: str, spread: bool = False) -> bool:
    """Showdown's parentalbond.onPrepareHit: damaging, not already multi-hit, not flagged noparentalbond / charge /
    futuremove, not OHKO, and not a spread hit (a move hitting more than one target in doubles)."""
    if not _pb_on() or attacker_ability != "parentalbond" or mv.get("category") == "Status":
        return False
    fl = mv.get("flags") or {}
    return not (mv.get("multihit") or fl.get("noparentalbond") or fl.get("charge") or fl.get("futuremove")
                or mv.get("ohko") or spread or mv.get("isZ") or mv.get("isMax"))


# --- helpers -------------------------------------------------------------------------------

def effective_weather(f: CalcField, mon: CalcMon, attacker: CalcMon) -> str:
    if f.weather_suppressed:
        return ""
    if attacker.ability == "megasol":
        return "sunnyday"
    w = f.weather
    if w in ("sunnyday", "raindance", "desolateland", "primordialsea") and mon.item == "utilityumbrella":
        return ""
    return w


def effective_priority(mv: dict, attacker: CalcMon, f: CalcField) -> int:
    p = mv.get("priority", 0)
    if mv["id"] == "grassyglide" and f.terrain == "grassyterrain" and grounded(attacker, f):
        p += 1
    if attacker.ability == "galewings" and mv["type"] == "Flying" and attacker.cur_hp >= attacker.max_hp:
        p += 1
    if attacker.ability == "prankster" and mv["category"] == "Status":
        p += 1
    if attacker.ability == "triage" and (mv.get("drain") or mv.get("heal")):
        p += 3
    return p


def priority_blocked(mv: dict, attacker: CalcMon, defender: CalcMon, defender_side_abilities, f: CalcField) -> bool:
    """Armor Tail / Queenly Majesty / Dazzling on the target's side stop priority moves
    aimed at that side (an onFoeTryMove effect, outside the damage formula)."""
    if effective_priority(mv, attacker, f) <= 0:
        return False
    if f.terrain == "psychicterrain" and grounded(defender, f, attacker.ability in MOLD_BREAKERS):
        return True     # Psychic Terrain: priority moves fail against grounded targets (Mold Breaker does not help)
    if attacker.ability in MOLD_BREAKERS:
        return False
    return bool(set(defender_side_abilities) & {"armortail", "queenlymajesty", "dazzling"})


def grounded(m: CalcMon, f: CalcField, mold_breaker: bool = False) -> bool:
    if f.gravity or m.item == "ironball":
        return True
    if "Flying" in m.types:
        return False
    if m.ability in ("levitate", "eelevate") and not mold_breaker:
        return False
    return m.item != "airballoon"


def type_mod(dex: "Dex", move_type: str, defender_types, move_id: str, attacker_ability: str) -> int | None:
    """Sum of effectiveness steps (+1 super effective, -1 resisted); None if immune."""
    total = 0
    for t in defender_types:
        code = dex.types.get(t, {}).get(move_type, 0)
        if move_id == "freezedry" and t == "Water":
            code = 1
        if code == 3:
            if t == "Ghost" and move_type in ("Normal", "Fighting") and attacker_ability in ("scrappy", "mindseye"):
                continue
            return None
        total += 1 if code == 1 else -1 if code == 2 else 0
        if move_id == "flyingpress":
            c2 = dex.types.get(t, {}).get("Flying", 0)
            if c2 == 3:
                return None
            total += 1 if c2 == 1 else -1 if c2 == 2 else 0
    return total


# --- main entry point ------------------------------------------------------------------------

def damage(dex: "Dex", attacker: CalcMon, defender: CalcMon, move_id: str, f: CalcField,
           *, spread: bool = False, crit: bool = False, _pb_hit: int = 0) -> DamageResult:
    """Damage rolls of one use of `move_id`. With Parental Bond the result covers both hits (`_pb_hit` is internal:
    2 = the 25%-power second hit alone)."""
    res = _damage(dex, attacker, defender, move_id, f, spread=spread, crit=crit, _pb_hit=_pb_hit)
    if _pb_hit or not res.rolls:
        return res
    if (defender.item == "focussash" or (defender.ability == "sturdy" and not (
            attacker.ability in MOLD_BREAKERS or dex.moves[move_id].get("ignoreAbility")))) \
            and defender.cur_hp >= defender.max_hp:
        res.endure_hp = defender.max_hp
    mv = dex.moves[move_id]
    if not parental_bond_applies(mv, attacker.ability, spread and f.doubles):
        return res
    # the target as the second hit finds it: Disguise popped, no longer at full HP (Multiscale, Sash), a resist berry or
    # a Knock Off-able item gone
    d2 = replace(defender, hp=max(1, defender.cur_hp - (0 if res.disguised else min(res.rolls))) if defender.cur_hp > 1 else 1,
                 times_hit=defender.times_hit + 1)
    if res.disguised:
        d2 = replace(d2, species="Mimikyu-Busted", hp=max(1, defender.cur_hp - max(1, defender.max_hp // 8)))
    if d2.cur_hp >= d2.max_hp:
        d2 = replace(d2, hp=d2.max_hp - 1)
    if RESIST_BERRIES.get(defender.item) == res.move_type or (move_id == "knockoff" and not _is_unremovable(defender)):
        d2 = replace(d2, item="")
    second = _damage(dex, attacker, d2, move_id, f, spread=spread, crit=crit, _pb_hit=2)
    if res.disguised:
        chip = max(1, defender.max_hp // 8)
        rolls = [chip + r for r in second.rolls] if second.rolls else [chip]
        return DamageResult(rolls, res.move_type, 1, 1.0, res.unmodeled, False, None, True, 0)
    if not second.rolls:
        return res
    rolls = [a + b for a, b in zip(res.rolls, second.rolls)]
    return DamageResult(rolls, res.move_type, 1, 1.0, res.unmodeled, False, (list(res.rolls), list(second.rolls)), False,
                        res.endure_hp)


def _damage(dex: "Dex", attacker: CalcMon, defender: CalcMon, move_id: str, f: CalcField,
            *, spread: bool = False, crit: bool = False, _pb_hit: int = 0) -> DamageResult:
    mv = dex.moves[move_id]
    unmodeled: list[str] = []
    if move_id in UNMODELED_MOVES:
        unmodeled.append(f"move:{move_id}")
    for ab in (attacker.ability, defender.ability):
        if ab in UNMODELED_ABILITIES:
            unmodeled.append(f"ability:{ab}")
    category = mv["category"]
    move_type = mv["type"]
    if category == "Status":
        return DamageResult([], move_type, unmodeled=tuple(unmodeled))
    crit = crit or bool(mv.get("willCrit"))   # Storm Throw, Wicked Blow, Surging Strikes, ...

    a_ab, d_ab = attacker.ability, defender.ability
    mold = a_ab in MOLD_BREAKERS or bool(mv.get("ignoreAbility"))
    d_ab_eff = "" if (mold and d_ab in BREAKABLE) else d_ab
    flags = mv.get("flags", {})
    a_weather = effective_weather(f, attacker, attacker)
    d_weather = effective_weather(f, defender, attacker)
    bp = mv.get("basePower", 0)

    # ---- type modification (ModifyType): move's own first, then the attacker's ability
    type_boosted = False
    if move_id == "weatherball" and a_weather in WEATHER_TYPES:
        move_type = WEATHER_TYPES[a_weather]
        bp *= 2
    if move_id == "terrainpulse" and f.terrain and grounded(attacker, f):
        move_type = {"electricterrain": "Electric", "grassyterrain": "Grass", "psychicterrain": "Psychic",
                     "mistyterrain": "Fairy"}[f.terrain]
        bp *= 2
    if a_ab in TYPE_CHANGERS and move_type == "Normal" and move_id not in NO_TYPE_CHANGE:
        move_type, type_boosted = TYPE_CHANGERS[a_ab], True
    elif a_ab == "normalize" and move_id not in NO_TYPE_CHANGE:
        move_type, type_boosted = "Normal", True
    elif a_ab == "liquidvoice" and flags.get("sound"):
        move_type = "Water"

    # ---- immunities (runImmunity)
    def none() -> DamageResult:
        return DamageResult([], move_type, unmodeled=tuple(unmodeled))

    if defender.invuln and not can_hit_invulnerable(move_id, defender.invuln, attacker.ability, defender.ability):
        return none()

    if move_type == "Ground" and not grounded(defender, f, mold) and move_id != "thousandarrows":
        return none()
    tm = type_mod(dex, move_type, defender.types, move_id, a_ab)
    if tm is None:
        return none()
    if ABSORB.get(d_ab_eff) == move_type:
        return none()
    if (d_ab_eff == "bulletproof" and flags.get("bullet")) or (d_ab_eff == "soundproof" and flags.get("sound")) \
            or (d_ab_eff == "windrider" and flags.get("wind")) or (d_ab_eff == "wonderguard" and tm <= 0):
        return none()

    if f.terrain == "psychicterrain" and effective_priority(mv, attacker, f) > 0 and grounded(defender, f, mold):
        return none()

    # ---- fixed damage
    if mv.get("ohko"):
        return DamageResult([defender.max_hp] * 16, move_type, unmodeled=tuple(unmodeled))
    if move_id in FIXED_DAMAGE or mv.get("damage"):
        if mv.get("damage") == "level" or move_id in ("seismictoss", "nightshade"):
            d = 50
        elif move_id in ("superfang", "naturesmadness", "ruination"):
            d = max(1, defender.cur_hp // 2)
        elif move_id == "finalgambit":
            d = attacker.cur_hp
        elif move_id == "endeavor":
            d = defender.cur_hp - attacker.cur_hp
            if d <= 0:
                return none()
        elif isinstance(mv.get("damage"), int):
            d = mv["damage"]
        else:
            unmodeled.append(f"move:{move_id}")
            return none()
        return DamageResult([d] * 16, move_type, unmodeled=tuple(unmodeled))

    # intact Disguise: neutral effectiveness and no crit in the formula, then the hit is absorbed
    disguised = d_ab_eff == "disguise" and defender.species == "Mimikyu"
    if disguised:
        tm, crit = 0, False
    if d_ab_eff in ("shellarmor", "battlearmor"):
        crit = False

    # ---- base power callbacks
    a_spe = boosted(attacker.stats["spe"], attacker.boosts.get("spe", 0))
    d_spe = boosted(defender.stats["spe"], defender.boosts.get("spe", 0))
    hits, expected_hits = 1, 1.0
    if move_id in ("lowkick", "grassknot"):
        w = defender.weightkg
        bp = 20 if w < 10 else 40 if w < 25 else 60 if w < 50 else 80 if w < 100 else 100 if w < 200 else 120
    elif move_id in ("heavyslam", "heatcrash"):
        ratio = attacker.weightkg / max(defender.weightkg, 0.1)
        bp = 120 if ratio >= 5 else 100 if ratio >= 4 else 80 if ratio >= 3 else 60 if ratio >= 2 else 40
    elif move_id in ("eruption", "waterspout", "dragonenergy"):
        bp = max(1, tr(bp * attacker.cur_hp / attacker.max_hp))
    elif move_id in ("flail", "reversal"):
        ratio = max(1, tr(attacker.cur_hp * 48 / attacker.max_hp))
        bp = 200 if ratio < 2 else 150 if ratio < 5 else 100 if ratio < 10 else 80 if ratio < 17 else 40 if ratio < 33 else 20
    elif move_id in ("crushgrip", "hardpress"):
        top = 120 if move_id == "crushgrip" else 100
        frac = tr(defender.cur_hp * 4096 / defender.max_hp)
        bp = tr(tr((top * (100 * frac) + 2048 - 1) / 4096) / 100) or 1
    elif move_id == "gyroball":
        bp = min(150, tr(25 * d_spe / max(a_spe, 1)) + 1)
    elif move_id == "electroball":
        r = a_spe / max(d_spe, 1)
        bp = 150 if r >= 4 else 120 if r >= 3 else 80 if r >= 2 else 60 if r >= 1 else 40
    elif move_id == "acrobatics" and not attacker.item:
        bp *= 2
    elif move_id == "hex" and defender.status:
        bp *= 2
    elif move_id == "lastrespects":
        bp = 50 + 50 * min(attacker.fainted_allies, 100)
    elif move_id == "ragefist":
        bp = min(350, 50 + 50 * attacker.times_hit)
    elif move_id in ("storedpower", "powertrip"):
        bp = 20 + 20 * sum(v for v in attacker.boosts.values() if v > 0)
    elif move_id == "risingvoltage" and f.terrain == "electricterrain" and grounded(defender, f):
        bp *= 2
    elif move_id == "tripleaxel":
        bp, hits, expected_hits = 20, 1, 1.0   # rolls for hit 1; see `multi_hit_damage`
    elif move_id == "watershuriken" and attacker.species == "Greninja-Ash":
        bp = 20
    if mv.get("multihit") and move_id != "tripleaxel":
        mh = mv["multihit"]
        if isinstance(mh, list):
            hits = 5 if a_ab == "skilllink" else 4 if attacker.item == "loadeddice" else 3
            expected_hits = 5.0 if a_ab == "skilllink" else 4.5 if attacker.item == "loadeddice" else 3.1
        else:
            hits = mh
            expected_hits = float(mh)
    if bp <= 0:
        return none()

    # ---- BasePower event: chained modifiers ordered by handler priority (high first)
    bp_mods: list[tuple[int, object]] = []
    is_phys = category == "Physical"
    if a_ab == "technician":
        bp_mods.append((30, "technician"))      # resolved below (depends on running modifier)
    if type_boosted:
        bp_mods.append((23, (4915, 4096)))
    if a_ab == "ironfist" and flags.get("punch"):
        bp_mods.append((23, (4915, 4096)))
    if a_ab == "reckless" and (mv.get("recoil") or mv.get("hasCrashDamage")):
        bp_mods.append((23, (4915, 4096)))
    if a_ab == "toughclaws" and flags.get("contact"):
        bp_mods.append((21, (5325, 4096)))
    if a_ab == "sandforce" and a_weather == "sandstorm" and move_type in ("Rock", "Ground", "Steel"):
        bp_mods.append((21, (5325, 4096)))
    if a_ab == "sheerforce" and (mv.get("secondary") or mv.get("secondaries") or mv.get("hasSheerForce")):
        bp_mods.append((21, (5325, 4096)))
    if a_ab == "supremeoverlord" and attacker.fainted_allies:
        bp_mods.append((21, (SUPREME_OVERLORD[min(attacker.fainted_allies, 5)], 4096)))
    if a_ab == "toxicboost" and attacker.status in ("psn", "tox") and is_phys:
        bp_mods.append((19, 2))
    if a_ab == "flareboost" and attacker.status == "brn" and not is_phys:
        bp_mods.append((19, 1.5))
    if a_ab == "strongjaw" and flags.get("bite"):
        bp_mods.append((19, 1.5))
    if a_ab == "megalauncher" and flags.get("pulse"):
        bp_mods.append((19, 1.5))
    if a_ab == "sharpness" and flags.get("slicing"):
        bp_mods.append((19, 1.5))
    if a_ab == "punkrock" and flags.get("sound"):
        bp_mods.append((8, (5325, 4096)))
    aura = {"Fairy": "fairyaura", "Dark": "darkaura"}.get(move_type)
    if aura and aura in f.auras:
        bp_mods.append((20, (3072 if "aurabreak" in f.auras else 5448, 4096)))
    if d_ab_eff == "dryskin" and move_type == "Fire":
        bp_mods.append((17, 1.25))
    if attacker.item.endswith("gem") and attacker.item[:-3] == move_type.lower():
        bp_mods.append((14, (5325, 4096)))   # consumed on use; callers clear the item afterwards
    if TYPE_ITEMS.get(attacker.item) == move_type:
        bp_mods.append((15, (4915, 4096)))
    if attacker.item == "muscleband" and is_phys:
        bp_mods.append((16, (4505, 4096)))
    if attacker.item == "wiseglasses" and not is_phys:
        bp_mods.append((16, (4505, 4096)))
    if attacker.helping_hand:
        bp_mods.append((10, 1.5))
    if f.terrain and move_type == TERRAIN_TYPES.get(f.terrain) and grounded(attacker, f):
        bp_mods.append((6, (5325, 4096)))
    if f.terrain == "mistyterrain" and move_type == "Dragon" and grounded(defender, f):
        bp_mods.append((6, 0.5))
    if f.terrain == "grassyterrain" and move_id in ("earthquake", "bulldoze", "magnitude") and grounded(defender, f):
        bp_mods.append((6, 0.5))
    # move-specific onBasePower (default priority 0)
    if move_id == "facade" and attacker.status and attacker.status != "slp":
        bp_mods.append((0, 2))
    if move_id == "knockoff" and defender.item and not defender.can_mega and not _is_unremovable(defender):
        bp_mods.append((0, 1.5))
    if move_id in ("venoshock", "barbbarrage") and defender.status in ("psn", "tox"):
        bp_mods.append((0, 2))
    if move_id == "brine" and defender.cur_hp * 2 <= defender.max_hp:
        bp_mods.append((0, 2))
    if move_id in ("solarbeam", "solarblade") and a_weather in ("raindance", "primordialsea", "sandstorm", "hail", "snowscape"):
        bp_mods.append((0, 0.5))
    if move_id == "expandingforce" and f.terrain == "psychicterrain" and grounded(attacker, f):
        bp_mods.append((0, 1.5))
    if move_id == "mistyexplosion" and f.terrain == "mistyterrain" and grounded(attacker, f):
        bp_mods.append((0, 1.5))
    bp_mods.sort(key=lambda x: -x[0])
    m = 4096
    for _, x in bp_mods:
        if x == "technician":
            if apply_mod(bp, m) <= 60:
                m = (m * to4096(1.5) + 2048) >> 12
            continue
        n = to4096(*x) if isinstance(x, tuple) else to4096(x)
        m = (m * n + 2048) >> 12
    bp = max(1, apply_mod(bp, m))

    # ---- attack and defense
    off_mon = defender if mv.get("overrideOffensivePokemon") == "target" else attacker
    atk_stat = mv.get("overrideOffensiveStat") or ("atk" if is_phys else "spa")
    def_stat = mv.get("overrideDefensiveStat") or ("def" if is_phys else "spd")
    atk_boost = off_mon.boosts.get(atk_stat, 0)
    def_boost = defender.boosts.get(def_stat, 0)
    if crit:
        atk_boost = max(atk_boost, 0)
        def_boost = min(def_boost, 0)
    if d_ab_eff == "unaware":
        atk_boost = 0
    if a_ab == "unaware" or mv.get("ignoreDefensive"):
        def_boost = 0
    off_stats = off_mon.stats
    if off_mon is attacker and attacker.attack_stats:
        off_stats = attacker.attack_stats
    attack = boosted(off_stats[atk_stat], atk_boost)
    defense = boosted(defender.stats[def_stat], def_boost)

    stat_kind = "atk" if is_phys else "spa"
    a_mods: list = []
    if stat_kind == "atk":
        if a_ab in ("hugepower", "purepower"):
            a_mods.append(2)
        if a_ab == "guts" and attacker.status:
            a_mods.append(1.5)
        if a_ab in ("hustle", "gorillatactics"):
            a_mods.append(1.5)
        if attacker.item == "choiceband":
            a_mods.append(1.5)
        if attacker.item == "lightball" and attacker.species.startswith("Pikachu"):
            a_mods.append(2)
    else:
        if a_ab == "solarpower" and a_weather in ("sunnyday", "desolateland"):
            a_mods.append(1.5)
        if attacker.item == "choicespecs":
            a_mods.append(1.5)
        if attacker.item == "lightball" and attacker.species.startswith("Pikachu"):
            a_mods.append(2)
    if a_ab == "firemane" and move_type == "Fire":
        a_mods.append(1.5)
    if attacker.flash_fire and move_type == "Fire":
        a_mods.append(1.5)
    if a_ab == "waterbubble" and move_type == "Water":
        a_mods.append(2)
    if (a_ab == "steelworker" and move_type == "Steel") or (a_ab == "dragonsmaw" and move_type == "Dragon") \
            or (a_ab == "rockypayload" and move_type == "Rock"):
        a_mods.append(1.5)
    if a_ab == "transistor" and move_type == "Electric":
        a_mods.append((5325, 4096))
    if PINCH.get(a_ab) == move_type and attacker.cur_hp * 3 <= attacker.max_hp:
        a_mods.append(1.5)
    if a_ab == "defeatist" and attacker.cur_hp * 2 <= attacker.max_hp:
        a_mods.append(0.5)
    if d_ab_eff == "thickfat" and move_type in ("Fire", "Ice"):
        a_mods.append(0.5)
    if d_ab_eff in ("heatproof", "waterbubble") and move_type == "Fire":
        a_mods.append(0.5)
    if d_ab_eff == "purifyingsalt" and move_type == "Ghost":
        a_mods.append(0.5)
    attack = apply_mod(attack, chain(a_mods))

    # weather defense boosts are a direct modify (priority 10) before the chained ones
    if def_stat == "spd" and d_weather == "sandstorm" and "Rock" in defender.types:
        defense = modify(defense, 1.5)
    if def_stat == "def" and d_weather == "snowscape" and "Ice" in defender.types:
        defense = modify(defense, 1.5)
    d_mods: list = []
    if def_stat == "spd" and defender.item == "assaultvest":
        d_mods.append(1.5)
    if defender.item == "eviolite" and defender.nfe:
        d_mods.append(1.5)
    if def_stat == "def":
        if d_ab_eff == "furcoat":
            d_mods.append(2)
        if d_ab_eff == "marvelscale" and defender.status:
            d_mods.append(1.5)
        if d_ab_eff == "grasspelt" and f.terrain == "grassyterrain":
            d_mods.append(1.5)
    defense = max(1, apply_mod(defense, chain(d_mods)))

    # ---- base damage
    base = tr(tr(tr(tr(2 * 50 / 5 + 2) * bp * attack) / defense) / 50)

    # ---- modifyDamage
    base += 2
    if spread and f.doubles:
        base = modify(base, 0.75)
    elif _pb_hit == 2:
        base = modify(base, 0.25)       # Parental Bond second hit (Champions / gen 7+)
    w_mod = 1.0
    if move_id == "hydrosteam" and a_weather == "sunnyday":
        w_mod = 1.5
    elif d_weather in ("sunnyday", "desolateland"):
        w_mod = 1.5 if move_type == "Fire" else 0.5 if move_type == "Water" else 1.0
    elif d_weather in ("raindance", "primordialsea"):
        w_mod = 1.5 if move_type == "Water" else 0.5 if move_type == "Fire" else 1.0
    if w_mod != 1.0:
        base = modify(base, w_mod)
    if crit:
        base = tr(base * 1.5)

    stab = 1.0
    if move_type in attacker.types:
        stab = 2.0 if a_ab == "adaptability" else 1.5

    final_mods: list = []
    if defender.cur_hp >= defender.max_hp and d_ab_eff in ("multiscale", "shadowshield"):
        final_mods.append(0.5)
    if tm > 0 and d_ab_eff in ("filter", "solidrock", "prismarmor"):
        final_mods.append(0.75)
    if f.friend_guard:
        final_mods.append(0.75)
    if defender.glaive_rush:
        final_mods.append(2)
    if defender.invuln and move_id in INVULN_DOUBLE.get(defender.invuln, ()):
        final_mods.append(2)
    if d_ab_eff == "fluffy":
        if flags.get("contact") and move_type != "Fire":
            final_mods.append(0.5)
        elif move_type == "Fire" and not flags.get("contact"):
            final_mods.append(2)
    if d_ab_eff == "icescales" and not is_phys:
        final_mods.append(0.5)
    if d_ab_eff == "punkrock" and flags.get("sound"):
        final_mods.append(0.5)
    if d_ab_eff == "auraguard" and flags.get("contact"):
        final_mods.append(0.5)
    berry = RESIST_BERRIES.get(defender.item)
    if berry == move_type and (tm > 0 or berry == "Normal") and a_ab != "unnerve":
        final_mods.append(0.5)
    if not crit and a_ab != "infiltrator" and move_id not in SCREEN_BREAKERS:
        screen = ("reflect" if is_phys else "lightscreen")
        if screen in f.defender_screens or "auroraveil" in f.defender_screens:
            final_mods.append((2732, 4096) if f.doubles else 0.5)
    if a_ab == "tintedlens" and tm < 0:
        final_mods.append(2)
    if a_ab == "sniper" and crit:
        final_mods.append(1.5)
    if a_ab == "neuroforce" and tm > 0:
        final_mods.append(1.25)
    if attacker.item == "expertbelt" and tm > 0:
        final_mods.append((4915, 4096))
    if attacker.item == "lifeorb":
        final_mods.append((5324, 4096))
    burn = attacker.status == "brn" and is_phys and a_ab != "guts" and move_id != "facade"
    final4096 = chain(final_mods)

    rolls = []
    for r in range(16):
        d = tr(tr(base * (100 - r)) / 100)
        if stab != 1.0:
            d = modify(d, stab)
        if tm > 0:
            d <<= tm
        elif tm < 0:
            for _ in range(-tm):
                d = tr(d / 2)
        if burn:
            d = modify(d, 0.5)
        d = apply_mod(d, final4096)
        rolls.append(d or 1)
    return DamageResult(rolls, move_type, hits, expected_hits, tuple(unmodeled), disguised)


def can_hit_invulnerable(move_id: str, cond: str, attacker_ability: str = "", defender_ability: str = "") -> bool:
    """Whether a move connects with a target in the semi-invulnerable turn `cond` (No Guard on either side always does)."""
    if not cond or "noguard" in (attacker_ability, defender_ability):
        return True
    return move_id in INVULN_HITS.get(cond, ())


def total_damage(dex: "Dex", attacker: CalcMon, defender: CalcMon, move_id: str, f: CalcField,
                 *, spread: bool = False, crit: bool = False) -> DamageResult:
    """Like `damage`, but rolls are totals over all hits of escalating multi-hit moves
    (Triple Axel: 20 + 40 + 60), which `damage` reports per hit as the simulator does."""
    if move_id != "tripleaxel":
        return damage(dex, attacker, defender, move_id, f, spread=spread, crit=crit)
    first = damage(dex, attacker, defender, move_id, f, spread=spread, crit=crit)
    if not first.rolls:
        return first
    # power scales linearly per hit (before rounding); 1x + 2x + 3x of the first hit is within a point
    rolls = [r * 6 for r in first.rolls]
    return DamageResult(rolls, first.move_type, 1, 1.0, first.unmodeled + ("approx:tripleaxel",), first.disguised)


def _is_unremovable(m: CalcMon) -> bool:
    # Mega stones on their own species, plus items Knock Off can't remove
    return m.species.endswith(("-Mega", "-Mega-X", "-Mega-Y", "-Mega-Z")) or m.item in ("", "boosterenergy")


# --- building inputs from team sets ------------------------------------------------------------

def mon_from_set(dex: "Dex", s, *, mega: bool = False) -> CalcMon:
    """CalcMon for a PokemonSet; `mega=True` uses its Mega forme (if it holds its stone)."""
    from .dex import to_id
    sp = dex.get_species(s.species)
    forme_name = dex.mega_forme(s.species, s.item) if mega else None
    forme = dex.get_species(forme_name) if forme_name else sp
    ability = to_id(forme["abilities"][0]) if forme_name else to_id(s.ability)
    nature = dex.natures.get(to_id(s.nature))
    attack_stats = None
    if ability == "stancechange" and forme["name"] == "Aegislash":
        attack_stats = calc_stats(dex.get_species("Aegislash-Blade")["baseStats"], s.evs, nature)
    return CalcMon(
        species=forme["name"], types=tuple(forme["types"]),
        stats=calc_stats(forme["baseStats"], s.evs, nature), ability=ability, item=to_id(s.item),
        weightkg=forme["weightkg"], nfe=sp.get("nfe", False),
        can_mega=not forme_name and dex.mega_forme(s.species, s.item) is not None,
        attack_stats=attack_stats,
    )


def set_to_json(s) -> dict:
    """PokemonSet -> Showdown PokemonSet JSON (for the bridge)."""
    return {"species": s.species, "item": s.item or "", "ability": s.ability or "", "moves": list(s.moves),
            "nature": s.nature, "evs": dict(zip(STATS, s.evs)), "ivs": dict(zip(STATS, s.ivs)),
            "level": s.level, "name": s.species}
