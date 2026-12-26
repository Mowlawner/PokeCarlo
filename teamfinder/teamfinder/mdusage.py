"""Reg M-D singles opponents built from singles usage (the only place usage enters the 2026-12-25 no-prior study).

Sources:
  * main, Reg M-D: pokemon-zone.com ranked singles, Season 9 (ranks 1-37, copied by the user into a markdown file because the
    site is behind Cloudflare): per species, shares of moves, items, abilities, natures, spreads and the top teammates.
    The site gives ranks only, no overall usage %.
  * second, Reg M-C: Smogon chaos stats gen9championsbssregmc-1500 (2026-11), real usage % and teammate counts.
  Pikalytics is not used (its Champions BSS data is Reg M-A only).

Rank -> weight: the site gives no usage %, so rank r of M-D gets the usage % that rank r has in the M-C 1500 stats (species
merged over formes, Mega formes into their base), i.e. M-D is assumed to be as top-heavy as M-C. M-C species outside the
M-D top 37 continue the ranking at 38, 39, ... in M-C usage order (usage >= MIN_MC_USAGE), with the same curve.

A team: an anchor drawn by weight, then five members drawn by weight x teammate affinity with the members so far (geometric
mean over members of: M-C teammate lift P(t|m)/P(t), clipped to [0.2, 5], times LISTED_BONUS when the M-D page lists the
pair as teammates). Sets: item first (item clause; at most MAX_STONES Mega Stones), then ability, nature, spread (listed
spreads of that nature first) and four moves, each drawn from its share; `coherent_moves` drops status moves on Choice/AV.
Species clause and Showdown's validator are enforced; a member that fails is redrawn.
"""
from __future__ import annotations

import json
import math
import random
import re
from dataclasses import dataclass, field
from pathlib import Path

from .dex import to_id
from .generator import coherent_moves
from .teams import PokemonSet, Team

FORMAT = "gen9championsbssregmd"
MIN_MC_USAGE = 0.01
LISTED_BONUS = 2.0
LIFT_CLIP = (0.2, 5.0)
MAX_STONES = 2
NAME_FIX = {"Greninja (Battle Bond)": "Greninja"}
PHYS = {"Adamant", "Jolly", "Brave", "Naive", "Lonely", "Hasty"}
SPEC = {"Modest", "Timid", "Quiet", "Mild", "Rash"}
NATURE_PLUS = {"Adamant": "atk", "Lonely": "atk", "Brave": "atk", "Naughty": "atk", "Modest": "spa", "Mild": "spa",
               "Quiet": "spa", "Rash": "spa", "Bold": "def", "Impish": "def", "Lax": "def", "Relaxed": "def",
               "Calm": "spd", "Gentle": "spd", "Careful": "spd", "Sassy": "spd", "Timid": "spe", "Hasty": "spe",
               "Jolly": "spe", "Naive": "spe"}


STAT_IDX = {"hp": 0, "atk": 1, "def": 2, "spa": 3, "spd": 4, "spe": 5}


def _fits(nature: str, sv) -> bool:
    """A nature-less (M-D page) spread fits a nature when the raised stat has points (neutral natures fit anything)."""
    plus = NATURE_PLUS.get(nature)
    return plus is None or sv[STAT_IDX[plus]] > 0


def _default_spread(nature: str, moves: dict, dex) -> tuple[int, ...]:
    """32 points in the raised stat, plus 32 Spe for attackers (32 HP for defensive natures); 2 left over."""
    plus = NATURE_PLUS.get(nature)
    if plus in ("atk", "spa"):
        return (2, 32, 0, 0, 0, 32) if plus == "atk" else (2, 0, 0, 32, 0, 32)
    if plus in ("def", "spd"):
        sv = [32, 0, 0, 0, 0, 0]; sv[STAT_IDX[plus]] = 32; sv[4 if plus == "def" else 2] = 2
        return tuple(sv)
    phys = sum(v for m, v in moves.items() if (dex.moves.get(to_id(m)) or {}).get("category") == "Physical")
    spec = sum(v for m, v in moves.items() if (dex.moves.get(to_id(m)) or {}).get("category") == "Special")
    return (2, 32, 0, 0, 0, 32) if phys >= spec else (2, 0, 0, 32, 0, 32)


@dataclass
class SpeciesUsage:
    species: str                                   # team-sheet species
    rank: int
    weight: float
    source: str                                    # "md" | "mc"
    moves: dict[str, float] = field(default_factory=dict)
    items: dict[str, float] = field(default_factory=dict)
    abilities: dict[str, float] = field(default_factory=dict)
    natures: dict[str, float] = field(default_factory=dict)
    spreads: list[tuple[str | None, tuple[int, ...], float]] = field(default_factory=list)   # (nature or None, sp, share)
    listed: list[str] = field(default_factory=list)                                         # M-D page teammates (base names)


def _shares(cell: str) -> dict[str, float]:
    out = {}
    for part in cell.split(","):
        part = part.strip()
        m = re.match(r"(.+?)\s+([\d.]+)$", part)
        if m:
            out[m.group(1).strip()] = float(m.group(2))
    return out


def parse_md(path: Path) -> list[dict]:
    rows = []
    for line in Path(path).read_text().splitlines():
        m = re.match(r"^(\d+)\s+(.+?)\s*\|(.*)$", line)
        if not m:
            continue
        cells = [c.strip() for c in m.group(3).split("|")]
        name = NAME_FIX.get(m.group(2).strip(), m.group(2).strip())
        spreads = []
        for sp in cells[4].split(";"):
            mm = re.match(r"\s*([\d/]+)\s+([\d.]+)", sp)
            if mm:
                spreads.append((None, tuple(int(x) for x in mm.group(1).split("/")), float(mm.group(2))))
        listed = [t.strip() for t in cells[5].replace("with", "", 1).split(",") if t.strip() and t.strip() != "?"]
        rows.append({"rank": int(m.group(1)), "species": name, "moves": _shares(cells[0]), "items": _shares(cells[1]),
                     "abilities": _shares(cells[2]), "natures": _shares(cells[3]), "spreads": spreads, "listed": listed})
    return rows


def _mega_bases(dex) -> dict[str, tuple[str, str]]:
    """Mega forme id -> (base species name, stone name)."""
    out = {}
    for it in dex.items.values():
        for base, mega in (it.get("megaStone") or {}).items():
            out.setdefault(to_id(mega), (base, it["name"]))
    return out


def base_of(name: str, dex, megas) -> str:
    sid = to_id(name)
    if sid in megas:
        return megas[sid][0]
    return dex.species[sid]["name"] if sid in dex.species else name


def load_mc(path: Path, dex) -> tuple[dict, dict]:
    """M-C chaos -> (merged per base species: counts dicts + usage + weight count, teammate counts by base)."""
    data = json.loads(Path(path).read_text())["data"]
    megas = _mega_bases(dex)
    merged: dict[str, dict] = {}
    for name, d in data.items():
        b = base_of(name, dex, megas)
        e = merged.setdefault(b, {"usage": 0.0, "n": 0.0, "Moves": {}, "Items": {}, "Abilities": {}, "Spreads": {}, "Teammates": {}})
        e["usage"] += d["usage"]
        e["n"] += sum(d["Abilities"].values())
        for k in ("Moves", "Items", "Abilities", "Spreads"):
            for x, c in d[k].items():
                e[k][x] = e[k].get(x, 0.0) + c
        for t, c in d["Teammates"].items():
            tb = base_of(t, dex, megas)
            if tb != b:
                e["Teammates"][tb] = e["Teammates"].get(tb, 0.0) + c
    return merged, megas


def _name(dexmap: dict, x: str) -> str:
    e = dexmap.get(to_id(x))
    return e["name"] if e else x


def build_usage(md_path: Path, mc_path: Path, dex) -> tuple[list[SpeciesUsage], dict]:
    md = parse_md(md_path)
    mc, _ = load_mc(mc_path, dex)
    curve = sorted((e["usage"] for e in mc.values()), reverse=True)
    out: list[SpeciesUsage] = []
    seen = set()
    for r in md:
        sp = dex.species[to_id(r["species"])]["name"]
        mce = mc.get(sp)
        spreads = list(r["spreads"])
        if not spreads and mce:              # "?" on the M-D page: M-C spreads
            spreads = _mc_spreads(mce)
        natures = r["natures"]
        out.append(SpeciesUsage(sp, r["rank"], curve[r["rank"] - 1], "md", moves=r["moves"],
                                items={_name(dex.items, k): v for k, v in r["items"].items()},
                                abilities=r["abilities"], natures=natures, spreads=spreads, listed=r["listed"]))
        seen.add(sp)
    rank = len(md)
    for sp, e in sorted(mc.items(), key=lambda kv: -kv[1]["usage"]):
        if sp in seen or e["usage"] < MIN_MC_USAGE or to_id(sp) not in dex.species:
            continue
        rank += 1
        tot = e["n"] or 1.0
        nat: dict[str, float] = {}
        for k, c in e["Spreads"].items():
            nat[k.split(":")[0]] = nat.get(k.split(":")[0], 0.0) + 100 * c / tot
        out.append(SpeciesUsage(sp, rank, curve[rank - 1], "mc",
                                moves={_name(dex.moves, k): 100 * c / tot for k, c in e["Moves"].items() if k},
                                items={_name(dex.items, k): 100 * c / tot for k, c in e["Items"].items() if k and k != "nothing"},
                                abilities={_name(dex.abilities, k) if hasattr(dex, "abilities") else k: 100 * c / tot
                                           for k, c in e["Abilities"].items()},
                                natures=nat, spreads=_mc_spreads(e)))
    return out, mc


def _mc_spreads(e) -> list:
    tot = e["n"] or 1.0
    top = sorted(e["Spreads"].items(), key=lambda kv: -kv[1])[:8]
    return [(k.split(":")[0], tuple(int(x) for x in k.split(":")[1].split("/")), 100 * c / tot) for k, c in top]


class UsageTeamBuilder:
    def __init__(self, usage: list[SpeciesUsage], mc: dict, dex, seed: int):
        self.u = {s.species: s for s in usage}
        self.mc, self.dex = mc, dex
        self.rng = random.Random(seed)
        self.megas = {to_id(it["name"]) for it in dex.items.values() if it.get("megaStone")}
        self.bases = {s.species: base_of(s.species, dex, {}) for s in usage}

    # ---- affinity ---------------------------------------------------------------------------------
    def _lift(self, a: str, b: str) -> float | None:
        ea, eb = self.mc.get(a), self.mc.get(b)
        if not ea or not eb or not ea["n"]:
            return None
        p_b_given_a = ea["Teammates"].get(b, 0.0) / ea["n"]
        return min(max(p_b_given_a / max(eb["usage"], 1e-6), LIFT_CLIP[0]), LIFT_CLIP[1])

    def _listed(self, a: str, b: str) -> bool:
        ua, ub = self.u[a], self.u[b]
        short = lambda s: s.split("-")[0]                     # noqa: E731  (page lists base names: "Lucario", "Golisopod")
        return short(b) in ua.listed or short(a) in ub.listed

    def affinity(self, team: list[str], s: str) -> float:
        if not team:
            return 1.0
        logs = []
        for m in team:
            lift = self._lift(m, s)
            a = (lift if lift is not None else 1.0) * (LISTED_BONUS if self._listed(m, s) else 1.0)
            logs.append(math.log(a))
        return math.exp(sum(logs) / len(logs))

    # ---- sets ---------------------------------------------------------------------------------------
    def _draw(self, shares: dict[str, float], exclude=()) -> str | None:
        items = [(k, v) for k, v in shares.items() if k not in exclude and v > 0]
        if not items:
            return None
        tot = sum(v for _, v in items)
        x = self.rng.random() * tot
        for k, v in items:
            x -= v
            if x <= 0:
                return k
        return items[-1][0]

    def make_set(self, sp: str, used_items: set[str], stones: int) -> PokemonSet:
        u = self.u[sp]
        excl = {k for k in u.items if to_id(k) in used_items or (to_id(k) in self.megas and stones >= MAX_STONES)}
        excl |= {k for k in u.items if to_id(k) in self.megas and sp not in (self.dex.items[to_id(k)].get("megaStone") or {})}
        excl |= {k for k in u.items if self.dex.item_banned(k)}
        item = self._draw(u.items, excl)
        legal_ab = set(self.dex.species[to_id(sp)]["abilities"])
        ability = self._draw({k: v for k, v in u.abilities.items() if k in legal_ab}) or next(iter(legal_ab))
        nature = self._draw(u.natures) or "Serious"
        cands = [(sv, w) for n, sv, w in u.spreads if n == nature or (n is None and _fits(nature, sv))]
        if cands:
            evs = cands[0][0] if len(cands) == 1 else self._weighted(cands)
        else:
            evs = _default_spread(nature, u.moves, self.dex)
        legal = {k: v for k, v in u.moves.items() if self.dex.can_learn(sp, k)}
        moves = coherent_moves(self._moves(legal), self.dex, item, legal)
        return PokemonSet(species=sp, moves=tuple(moves), ability=ability, item=item, nature=nature, evs=tuple(evs), level=50)

    def _weighted(self, cands):
        tot = sum(w for _, w in cands)
        x = self.rng.random() * tot
        for sv, w in cands:
            x -= w
            if x <= 0:
                return sv
        return cands[-1][0]

    def _moves(self, shares: dict[str, float]) -> list[str]:
        """Four distinct moves, each slot drawn by share among those not yet picked (shares are inclusion rates)."""
        left = {k: v for k, v in shares.items() if v > 0}
        out = []
        while left and len(out) < 4:
            m = self._draw(left)
            out.append(m)
            left.pop(m)
        return out

    # ---- teams ----------------------------------------------------------------------------------------
    def species_team(self) -> list[str]:
        team: list[str] = []
        names = list(self.u)
        while len(team) < 6:
            bases = {self.bases[t] for t in team}
            cand = {s: self.u[s].weight * self.affinity(team, s) for s in names if s not in team and self.bases[s] not in bases}
            team.append(self._draw(cand))
        return team

    def team(self, validate, name: str, tries: int = 30) -> Team:
        for _ in range(tries):
            species = self.species_team()
            sets, used, stones = [], set(), 0
            for sp in species:
                s = self.make_set(sp, used, stones)
                sets.append(s)
                if s.item:
                    used.add(to_id(s.item))
                    stones += to_id(s.item) in self.megas
            t = Team(name=name, sets=tuple(sets), format=FORMAT)
            if not validate(t):
                return t
        raise RuntimeError("could not build a legal team")


POOL_JSON = Path(__file__).resolve().parents[1] / "benchmarks" / "singles_md_usage.json"


def load_pool(part: str, with_real: bool = False) -> list[Team]:
    """The built pools (scripts/experiments/md_opponents.py build): "train" (the only part a search may read) or
    "held_out"; with_real adds the 34 real pkmn/teams singles teams (held-out only)."""
    from .teams import parse_team
    d = json.loads(POOL_JSON.read_text())
    teams = [parse_team(e["team"], name=e["name"], format=FORMAT, scale="sp") for e in d[part]]
    if with_real:
        assert part == "held_out", "the real pkmn/teams singles teams are held-out only"
        from . import pkmnteams
        teams += [t for _, _, t in pkmnteams.held_out("singles-md")]
    return teams
