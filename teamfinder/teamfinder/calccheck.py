"""Roll-for-roll comparison of `calc.damage` against Showdown's own damage function.

Scenarios are usage-weighted: attacker/defender sets are sampled from the usage-stats
pool, moves from the attacker's set, and battle state (Mega, weather, terrain, boosts,
status, HP, spread, crit, screens, Helping Hand) is randomised.
"""

from __future__ import annotations

import random
from collections import Counter
from dataclasses import dataclass, field

from . import showdown
from .calc import CalcField, damage, mon_from_set, set_to_json
from .dex import Dex, to_id
from .generator import sample_set
from .pool import CandidatePool

SPREAD_TARGETS = {"allAdjacentFoes", "allAdjacent"}
WEATHERS = ["", "", "", "sunnyday", "raindance", "sandstorm", "snowscape"]
TERRAINS = ["", "", "", "electricterrain", "grassyterrain", "psychicterrain", "mistyterrain"]
SKIP_SPECIES = {"ditto"}          # Imposter transforms at battle start
AURA_ABILITIES = {"fairyaura", "darkaura", "aurabreak"}


@dataclass
class Scenario:
    req: dict
    attacker_set: object
    defender_set: object

    def describe(self) -> str:
        r = self.req
        bits = [f"{'Mega ' if r['mega_attacker'] else ''}{r['attacker']['species']} @ {r['attacker']['item']} "
                f"[{r['attacker']['ability']}] {r['move']} -> "
                f"{'Mega ' if r['mega_defender'] else ''}{r['defender']['species']} @ {r['defender']['item']} "
                f"[{r['defender']['ability']}]"]
        for k in ("weather", "terrain", "atk_boosts", "def_boosts", "atk_status", "def_status", "spread", "crit",
                  "def_screens", "helping_hand"):
            if r.get(k):
                bits.append(f"{k}={r[k]}")
        if r.get("def_hp", 1) < 1:
            bits.append(f"def_hp={r['def_hp']:.2f}")
        if r.get("atk_hp", 1) < 1:
            bits.append(f"atk_hp={r['atk_hp']:.2f}")
        return " ".join(bits)


def parental_bond_formes(pool: CandidatePool) -> list[str]:
    """Pool formes (keys) that are a Parental Bond Mega (Kangaskhan-Mega)."""
    return [f for f in pool.usage_weights() if pool[f].is_mega
            and any(to_id(a) == "parentalbond" for a in pool.dex.get_species(f).get("abilities", []))]


def make_scenarios(pool: CandidatePool, n: int, seed: int = 0, parental_bond: bool = False) -> list[Scenario]:
    """`parental_bond`: every attacker is a Parental Bond Mega (always Mega Evolved), to check two-hit totals."""
    dex, rng = pool.dex, random.Random(seed)
    usage = pool.usage_weights()
    formes, weights = list(usage), list(usage.values())
    pb_formes = parental_bond_formes(pool) if parental_bond else []
    if parental_bond and not pb_formes:
        raise ValueError("no Parental Bond Mega in this pool")
    out: list[Scenario] = []
    while len(out) < n:
        ca, cd = (pool[f] for f in rng.choices(formes, weights=weights, k=2))
        if parental_bond:
            ca = pool[rng.choice(pb_formes)]
        if to_id(ca.species) in SKIP_SPECIES or to_id(cd.species) in SKIP_SPECIES:
            continue
        sa, sd = sample_set(ca, dex, rng), sample_set(cd, dex, rng)
        damaging = [m for m in sa.moves if dex.moves[to_id(m)]["category"] != "Status"]
        if not damaging:
            continue
        move = to_id(rng.choice(damaging))
        mv = dex.moves[move]
        req = {
            "format": dex.format.id, "attacker": set_to_json(sa), "defender": set_to_json(sd), "move": move,
            "mega_attacker": ca.is_mega and (parental_bond or rng.random() < 0.8),
            "mega_defender": cd.is_mega and rng.random() < 0.8,
            "weather": rng.choice(WEATHERS), "terrain": rng.choice(TERRAINS),
            "spread": dex.format.doubles and mv["target"] in SPREAD_TARGETS and rng.random() < 0.8,
            "crit": rng.random() < 0.1, "helping_hand": dex.format.doubles and rng.random() < 0.1,
            "def_screens": rng.choice([[], [], [], [], ["reflect"], ["lightscreen"], ["auroraveil"]]),
        }
        if rng.random() < 0.25:
            req["atk_boosts"] = {rng.choice(["atk", "spa"]): rng.choice([-2, -1, 1, 2])}
        if rng.random() < 0.25:
            req["def_boosts"] = {rng.choice(["def", "spd"]): rng.choice([-1, 1, 2])}
        if rng.random() < 0.08:
            req["atk_status"] = rng.choice(["brn", "par", "psn"])
        if rng.random() < 0.08:
            req["def_status"] = rng.choice(["brn", "par", "psn", "slp"])
        if rng.random() < 0.3:
            req["def_hp"] = round(rng.uniform(0.05, 0.99), 2)
        if rng.random() < 0.15:
            req["atk_hp"] = round(rng.uniform(0.05, 0.99), 2)
        out.append(Scenario(req, sa, sd))
    return out


def python_rolls(dex: Dex, sc: Scenario, ref: dict) -> list[int]:
    r = sc.req
    a = mon_from_set(dex, sc.attacker_set, mega=r["mega_attacker"])
    d = mon_from_set(dex, sc.defender_set, mega=r["mega_defender"])
    # the simulator is authoritative for state changed during setup (consumed items, Trace, ...)
    for mon, side in ((a, ref["attacker"]), (d, ref["defender"])):
        mon.ability, mon.item = side["ability"], side["item"]
        mon.types = tuple(side["types"])
        mon.hp = side["hp"]
        mon.can_mega = mon.can_mega and not r["mega_attacker" if mon is a else "mega_defender"]
    a.boosts = dict(r.get("atk_boosts") or {})
    d.boosts = dict(r.get("def_boosts") or {})
    a.status, d.status = r.get("atk_status") or "", r.get("def_status") or ""
    a.helping_hand = bool(r.get("helping_hand"))
    actives = {a.ability, d.ability, "gluttony"}
    f = CalcField(doubles=dex.format.doubles, weather=r["weather"], terrain=r["terrain"],
                  weather_suppressed=bool(actives & {"cloudnine", "airlock"}),
                  defender_screens=frozenset(r["def_screens"]), auras=frozenset(actives & AURA_ABILITIES))
    return damage(dex, a, d, r["move"], f, spread=r["spread"], crit=r["crit"])


@dataclass
class CheckReport:
    n: int = 0
    exact: int = 0
    mismatches: list[tuple[Scenario, list, list]] = field(default_factory=list)
    stats_mismatch: int = 0
    stats_examples: list[str] = field(default_factory=list)
    errors: list[tuple[Scenario, str]] = field(default_factory=list)
    unmodeled: Counter = field(default_factory=Counter)   # skipped: calc says it can't be exact
    parental_bond: int = 0      # scenarios compared as two-hit Parental Bond totals

    @property
    def rate(self) -> float:
        return self.exact / self.n if self.n else 0.0

    def signature_counts(self) -> Counter:
        c: Counter = Counter()
        for sc, _, _ in self.mismatches:
            r = sc.req
            c[f"move:{r['move']}"] += 1
            c[f"atk-ability:{to_id(r['attacker']['ability'])}"] += 1
            c[f"def-ability:{to_id(r['defender']['ability'])}"] += 1
            c[f"atk-item:{to_id(r['attacker']['item'])}"] += 1
            c[f"def-item:{to_id(r['defender']['item'])}"] += 1
        return c


def run_check(pool: CandidatePool, n: int = 1000, seed: int = 0, batch: int = 200, parental_bond: bool = False) -> CheckReport:
    dex = pool.dex
    scenarios = make_scenarios(pool, n, seed, parental_bond=parental_bond)
    rep = CheckReport()
    for i in range(0, len(scenarios), batch):
        chunk = scenarios[i:i + batch]
        refs = showdown.bridge().call("calc", batch=[s.req for s in chunk])
        for sc, ref in zip(chunk, refs):
            if "error" in ref:
                rep.errors.append((sc, ref["error"]))
                continue
            res = python_rolls(dex, sc, ref)
            if res.pb_popped:       # Disguise pops in onDamage, outside the simulator's getDamage: covered by unit tests
                res.unmodeled += ("parentalbond-into-disguise",)
            if res.pb is not None or ref.get("parental_bond"):
                rep.parental_bond += 1
            if res.unmodeled:
                rep.unmodeled.update(res.unmodeled)
                continue
            rep.n += 1
            mine = res.rolls if any(res.rolls) else []
            theirs = ref["rolls"] if ref["rolls"] and any(ref["rolls"]) else []
            a = mon_from_set(dex, sc.attacker_set, mega=sc.req["mega_attacker"])
            same_forme = a.species == ref["attacker"]["species"]   # Stance Change etc. swap formes mid-calc
            if same_forme and (a.stats["hp"] != ref["attacker"]["maxhp"] or any(
                    a.stats[k] != ref["attacker"]["stats"][k] for k in ("atk", "def", "spa", "spd", "spe"))):
                rep.stats_mismatch += 1
                rep.stats_examples.append(f"{a.species}: py {a.stats} sim hp={ref['attacker']['maxhp']} "
                                          f"{ref['attacker']['stats']} ({ref['attacker']['species']})")
            if mine == theirs:
                rep.exact += 1
            else:
                rep.mismatches.append((sc, mine, theirs))
    return rep
