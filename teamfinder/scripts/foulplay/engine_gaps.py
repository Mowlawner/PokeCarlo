"""Audit: which parts of our Reg M-D singles pools poke-engine (pinned v0.0.48, built with `bss` => `champions`)
and Foul Play's data don't model, or model differently from our Showdown (59d1ddf, Champions dex).

Mechanical parts only:
  * inventory parse (data/runs/foulplay/md_inventory.json)
  * Showdown queries through a node subprocess (Dex.forFormat('gen9championsbssregmd'))
  * engine source parsing at v0.0.48 and at the latest commit (read with `git show`, no checkout):
    enums, the MOVES data table with `cfg!` branches resolved for features {champions, bss},
    apply_champions_modifiers, mega_evolve_target, base_stats, item_is_permanent, and a grep of every
    `Choices::X` / `Abilities::X` / `Items::X` reference outside the data table
  * Foul Play pokedex.json / moves.json (+ gen9champions move mods) vs Showdown
Hand-checked verdicts (callbacks that a grep can't judge) live in MANUAL below, each with file:line evidence.

Run:  python scripts/foulplay/engine_gaps.py      (from teamfinder/; plain python3 is enough)
Writes data/runs/foulplay/engine_gaps.json (gap records) and prints a summary.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]                    # teamfinder/
REPO = ROOT.parent
ENGINE = REPO / "vendor/fp/poke-engine"
FP = REPO / "vendor/fp/foul-play"
SHOWDOWN = REPO / "vendor/pokemon-showdown"
INVENTORY = ROOT / "data/runs/foulplay/md_inventory.json"
OUT = ROOT / "data/runs/foulplay/engine_gaps.json"
PINNED, LATEST = "v0.0.48", "61a305a"
FEATURES = {"champions", "bss"}
ENGINE_CODE_FILES = ["src/genx/choice_effects.rs", "src/genx/generate_instructions.rs", "src/genx/damage_calc.rs",
                     "src/genx/abilities.rs", "src/genx/items.rs", "src/genx/state.rs", "src/state.rs",
                     "src/choices.rs", "src/genx/evaluate.rs", "src/genx/base_stats.rs"]


def to_id(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


# ----------------------------------------------------------------------------------------------- Showdown
NODE_DUMP = r"""
const {Dex} = require(process.argv[1] + '/dist/sim');
const d = Dex.forFormat('gen9championsbssregmd');
const want = JSON.parse(require('fs').readFileSync(0, 'utf8'));
const fns = o => o ? Object.entries(o).filter(([k, v]) => typeof v === 'function').map(([k]) => k) : [];
const out = {mod: d.currentMod, species: {}, move: {}, ability: {}, item: {}};
for (const n of want.species) {
  const s = d.species.get(n);
  out.species[n] = s.exists ? {name: s.name, baseStats: s.baseStats, types: s.types, abilities: s.abilities,
    weightkg: s.weightkg, requiredItem: s.requiredItem || null, baseSpecies: s.baseSpecies,
    otherFormes: s.otherFormes || [], changesFrom: s.changesFrom || null} : null;
}
for (const n of want.move) {
  const m = d.moves.get(n);
  if (!m.exists) { out.move[n] = null; continue; }
  const sec = (m.secondaries || []).map(x => ({chance: x.chance, boosts: x.boosts || null, status: x.status || null,
    volatileStatus: x.volatileStatus || null, self: x.self ? {boosts: x.self.boosts || null} : null,
    fns: fns(x).concat(x.self ? fns(x.self).map(k => 'self.' + k) : [])}));
  out.move[n] = {name: m.name, id: m.id, basePower: m.basePower, accuracy: m.accuracy, type: m.type,
    category: m.category, priority: m.priority, target: m.target, flags: m.flags, secondaries: sec,
    self: m.self ? {boosts: m.self.boosts || null, volatileStatus: m.self.volatileStatus || null, fns: fns(m.self)} : null,
    selfBoost: m.selfBoost ? m.selfBoost.boosts : null,
    boosts: m.boosts || null, status: m.status || null, volatileStatus: m.volatileStatus || null,
    sideCondition: m.sideCondition || null, slotCondition: m.slotCondition || null, weather: m.weather || null,
    terrain: m.terrain || null, pseudoWeather: m.pseudoWeather || null,
    drain: m.drain || null, recoil: m.recoil || null, heal: m.heal || null, selfSwitch: m.selfSwitch || null,
    forceSwitch: m.forceSwitch || null, multihit: m.multihit || null, critRatio: m.critRatio,
    willCrit: m.willCrit || null, damage: m.damage || null, ohko: m.ohko || null, hasCrashDamage: !!m.hasCrashDamage,
    mindBlownRecoil: !!m.mindBlownRecoil, selfdestruct: m.selfdestruct || null, breaksProtect: !!m.breaksProtect,
    overrideOffensiveStat: m.overrideOffensiveStat || null, overrideDefensiveStat: m.overrideDefensiveStat || null,
    overrideOffensivePokemon: m.overrideOffensivePokemon || null, ignoreDefensive: !!m.ignoreDefensive,
    ignoreEvasion: !!m.ignoreEvasion, ignoreAbility: !!m.ignoreAbility,
    fns: fns(m), conditionFns: fns(m.condition)};
}
for (const n of want.ability) {
  const a = d.abilities.get(n);
  out.ability[n] = a.exists ? {name: a.name, id: a.id, fns: fns(a), conditionFns: fns(a.condition), flags: a.flags,
    desc: a.shortDesc || a.desc || ''} : null;
}
for (const n of want.item) {
  const i = d.items.get(n);
  out.item[n] = i.exists ? {name: i.name, id: i.id, fns: fns(i), megaStone: i.megaStone || null,
    isBerry: !!i.isBerry, isGem: !!i.isGem, fling: i.fling || null, desc: i.shortDesc || i.desc || ''} : null;
}
process.stdout.write(JSON.stringify(out));
"""


MEGA_ABILITY_HINT: list[str] = []     # filled in main() from the Showdown Mega formes


def showdown_dump(inv) -> dict:
    want = {"species": sorted(set(inv["species"]) | set(inv["mega"])), "move": sorted(inv["move"]),
            "ability": sorted(set(inv["ability"]) | set(MEGA_ABILITY_HINT)), "item": sorted(inv["item"])}
    r = subprocess.run(["node", "-e", NODE_DUMP, str(SHOWDOWN)], input=json.dumps(want), capture_output=True,
                       text=True, check=True)
    return json.loads(r.stdout)


# ----------------------------------------------------------------------------------------------- engine source
def git_show(rev: str, path: str) -> str:
    return subprocess.run(["git", "-C", str(ENGINE), "show", f"{rev}:{path}"], capture_output=True, text=True,
                          check=True).stdout


def strip_comments(text: str) -> str:
    return re.sub(r"//[^\n]*", lambda m: " " * len(m.group(0)), text)    # keep offsets (and line numbers)


def eval_cfg(expr: str) -> bool:
    py = re.sub(r'cfg!\(\s*feature\s*=\s*"(\w+)"\s*\)', lambda m: str(m.group(1) in FEATURES), expr)
    py = py.replace("||", " or ").replace("&&", " and ").replace("!", " not ")
    return bool(eval(" ".join(py.split())))                                                  # noqa: S307 (only True/False/or/and/not)


_COND = r'(?P<{}>(?:!?\s*cfg!\(\s*feature\s*=\s*"\w+"\s*\)\s*(?:\|\||&&)?\s*)+)'
_TOK = re.compile(r'(?P<elif>\}\s*else\s+if\s+' + _COND.format("c1") + r'\{)|(?P<if>\bif\s+' + _COND.format("c2") + r'\{)'
                  r'|(?P<else>\}\s*else\s*\{)|(?P<open>\{)|(?P<close>\})')


def resolve_cfg(text: str) -> str:
    """Drop the inactive branches of `if cfg!(..) {..} else if cfg!(..) {..} else {..}` chains.
    Inactive characters are blanked (newlines kept) so offsets/line numbers survive."""
    out = list(text)
    stack = []                     # frames: [kind, parent_active, taken, active]
    pos = 0

    def active():
        return stack[-1][3] if stack else True

    def blank(a, b):
        for k in range(a, b):
            if out[k] != "\n":
                out[k] = " "

    for m in _TOK.finditer(text):
        if not active():
            blank(pos, m.start())
        pos = m.end()
        if m.group("if"):
            c = eval_cfg(m.group("c2"))
            par = active()
            stack.append(["cond", par, c, par and c])
            blank(m.start(), m.end())
        elif m.group("elif"):
            f = stack.pop()
            c = eval_cfg(m.group("c1"))
            stack.append(["cond", f[1], f[2] or c, f[1] and not f[2] and c])
            blank(m.start(), m.end())
        elif m.group("else") and stack and stack[-1][0] == "cond":
            f = stack.pop()
            stack.append(["cond", f[1], True, f[1] and not f[2]])
            blank(m.start(), m.end())
        elif m.group("else"):                                   # `} else {` closing a plain (non-cfg) if
            if not active():
                blank(m.start(), m.end())
        elif m.group("open"):
            par = active()
            stack.append(["plain", par, True, par])
            if not par:
                blank(m.start(), m.end())
        else:
            f = stack.pop()
            if f[0] == "cond" or not f[1]:
                blank(m.start(), m.end())
    if not active():
        blank(pos, len(text))
    return "".join(out)


class P:
    """Tiny recursive-descent parser for the Rust struct literals used in choices.rs / base_stats.rs."""
    TOK = re.compile(r'\s*(?:(?P<num>-?\d+(?:\.\d+)?)|(?P<id>[A-Za-z_]\w*(?:::[A-Za-z_]\w*)*)|(?P<dots>\.\.)'
                     r'|(?P<p>[{}()\[\],:!&|]))')

    def __init__(self, s):
        self.toks = []
        i = 0
        while i < len(s):
            m = self.TOK.match(s, i)
            if not m or m.end() == i:
                if s[i:].strip() == "":
                    break
                raise ValueError(f"cannot tokenize at {s[i:i + 40]!r}")
            i = m.end()
            kind = m.lastgroup
            self.toks.append((kind, m.group(kind)))
        self.i = 0

    def peek(self, k=0):
        return self.toks[self.i + k] if self.i + k < len(self.toks) else (None, None)

    def take(self, val=None):
        t = self.toks[self.i]
        if val is not None and t[1] != val:
            raise ValueError(f"expected {val}, got {t} at {self.toks[self.i:self.i + 8]}")
        self.i += 1
        return t

    def value(self):
        kind, v = self.peek()
        if kind == "num":
            self.take()
            return float(v)
        if v == "if":                       # leftover `if cond { a } else { b }` (cfg already resolved) -> skip
            raise ValueError("unresolved if")
        if kind == "id":
            self.take()
            if v in ("true", "false"):
                return v == "true"
            if v == "None":
                return None
            if self.peek()[1] == "!":       # vec![...]
                self.take("!")
                self.take("[")
                items = []
                while self.peek()[1] != "]":
                    items.append(self.value())
                    if self.peek()[1] == ",":
                        self.take(",")
                self.take("]")
                return items
            if self.peek()[1] == "{":
                self.take("{")
                d = {"__type__": v}
                while self.peek()[1] != "}":
                    if self.peek()[0] == "dots":
                        self.take()
                        self.take()                     # Default::default
                        self.take("(")
                        self.take(")")
                    else:
                        k = self.take()[1]
                        if self.peek()[1] == ":":
                            self.take(":")
                            d[k] = self.value()
                        else:
                            d[k] = k
                    if self.peek()[1] == ",":
                        self.take(",")
                self.take("}")
                return d
            if self.peek()[1] == "(":
                self.take("(")
                args = []
                while self.peek()[1] != ")":
                    args.append(self.value())
                    if self.peek()[1] == ",":
                        self.take(",")
                self.take(")")
                if v == "Some":
                    return args[0] if args else None
                return {"__call__": v, "args": args}
            return v
        if v == "(":                                   # tuple
            self.take("(")
            items = []
            while self.peek()[1] != ")":
                items.append(self.value())
                if self.peek()[1] == ",":
                    self.take(",")
            self.take(")")
            return tuple(items)
        if v == "&":
            self.take()
            return self.value()
        raise ValueError(f"unexpected {self.peek()} near {self.toks[self.i:self.i + 8]}")


def match_brace(text: str, i: int, open_="{", close="}") -> int:
    depth = 0
    for k in range(i, len(text)):
        if text[k] == open_:
            depth += 1
        elif text[k] == close:
            depth -= 1
            if depth == 0:
                return k
    raise ValueError("unbalanced")


def lineno(text: str, off: int) -> int:
    return text.count("\n", 0, off) + 1


def enum_variants(text: str, name: str) -> list[str]:
    m = re.search(r"\b" + name + r"\s*\{", text)
    end = match_brace(text, m.end() - 1)
    body = strip_comments(text[m.end():end])
    return re.findall(r"\b([A-Z][A-Z0-9_]*)\b", body)


class Engine:
    def __init__(self, rev: str):
        self.rev = rev
        self.src = {p: git_show(rev, p) for p in ENGINE_CODE_FILES + ["src/pokemon.rs"]}
        ch = self.src["src/choices.rs"]
        self.pokemon = set(enum_variants(self.src["src/pokemon.rs"], "PokemonName"))
        self.choices_enum = set(enum_variants(ch[ch.index("define_enum_with_from_str!"):], "Choices"))
        ab = self.src["src/genx/abilities.rs"]
        self.abilities = set(enum_variants(ab[ab.index("define_enum_with_from_str!"):], "Abilities"))
        it = self.src["src/genx/items.rs"]
        self.items = set(enum_variants(it[it.index("define_enum_with_from_str!"):], "Items"))
        self._parse_moves()
        self._parse_megas()
        self._parse_permanent()
        self._index_refs()

    def _parse_moves(self):
        ch = strip_comments(self.src["src/choices.rs"])
        start = ch.index("pub static MOVES")
        end = ch.index("moves\n});", start)
        self.table_span = (lineno(ch, start), lineno(ch, end))
        body = resolve_cfg(ch[start:end])
        self.moves, self.move_line = {}, {}
        for m in re.finditer(r"moves\.insert\(\s*Choices::(\w+),\s*Choice\s*\{", body):
            b_end = match_brace(body, m.end() - 1)
            lit = "Choice " + body[m.end() - 1:b_end + 1]
            try:
                self.moves[m.group(1)] = P(lit).value()
            except ValueError as e:
                self.moves[m.group(1)] = {"__parse_error__": str(e)}
            self.move_line[m.group(1)] = lineno(ch, start + m.start())
        # champions modifiers
        self.champ_mods = defaultdict(list)
        cm = ch.find("fn apply_champions_modifiers")
        if cm >= 0:
            fb = match_brace(ch, ch.index("{", cm))
            for m in re.finditer(r"moves\.get_mut\(&Choices::(\w+)\)\.unwrap\(\)\.([\w.]+)\s*=\s*(.*?);",
                                 ch[cm:fb], re.S):
                name, field, val = m.groups()
                try:
                    v = P(val).value()
                except ValueError:
                    v = val
                self.champ_mods[name].append((field, v, lineno(ch, cm + m.start())))
                mv = self.moves.get(name)
                if mv is None:
                    continue
                if field.startswith("flags."):
                    mv.setdefault("flags", {"__type__": "Flags"})[field.split(".", 1)[1]] = v
                else:
                    mv[field] = v
        # helper tables in impl Choices
        self.multi_hit = {}
        for fn in ("multi_hit", "multi_accuracy", "increased_crit_ratio", "guaranteed_crit", "targets_special_defense"):
            mm = re.search(r"pub fn " + fn + r"\(&self\)[^{]*\{", ch)
            if not mm:
                continue
            fb = match_brace(ch, mm.end() - 1)
            seg = resolve_cfg(ch[mm.end():fb])
            for arm in re.finditer(r"((?:Choices::\w+\s*\|?\s*)+)=>\s*([^,\n]+)", seg):
                for c in re.findall(r"Choices::(\w+)", arm.group(1)):
                    self.multi_hit.setdefault(fn, {})[c] = arm.group(2).strip()

    def _parse_megas(self):
        bs = self.src["src/genx/base_stats.rs"]
        self.base_stats = {m.group(1): tuple(int(x) for x in m.group(2).split(","))
                           for m in re.finditer(r"PokemonName::(\w+)\s*=>\s*\(([\d,\s]+)\)", bs)}
        self.megas = {}
        for m in re.finditer(r"\(PokemonName::(\w+),\s*Items::(\w+)\)\s*=>\s*Some\(MegaEvolveData\s*\{", bs):
            e = match_brace(bs, m.end() - 1)
            d = P("MegaEvolveData " + bs[m.end() - 1:e + 1]).value()
            self.megas[(m.group(1), m.group(2))] = dict(d, line=lineno(bs, m.start()))

    def _parse_permanent(self):
        st = self.src["src/genx/state.rs"]
        mm = re.search(r"pub fn item_is_permanent\(&self\)[^{]*\{", st)
        fb = match_brace(st, mm.end() - 1)
        self.permanent = set(re.findall(r"Items::(\w+)", st[mm.end():fb]))
        self.permanent_line = lineno(st, mm.start())

    def _index_refs(self):
        """file:line of every `Choices::X` / `Abilities::X` / `Items::X` / `PokemonName::X` outside data tables."""
        self.refs = defaultdict(list)
        lo, hi = self.table_span
        for path, text in self.src.items():
            clean = strip_comments(text)
            skip = []                                   # (first, last) line spans that are not mechanics
            for mm in re.finditer(r"#\[cfg\(test\)\]\s*mod \w+\s*\{", clean):          # unit tests
                skip.append((lineno(clean, mm.start()), lineno(clean, match_brace(clean, mm.end() - 1))))
            for mm in re.finditer(r"fn mold_breaker_ignores\([^)]*\)[^{]*\{", clean):   # a list, not handling
                skip.append((lineno(clean, mm.start()), lineno(clean, match_brace(clean, mm.end() - 1))))
            for ln, line in enumerate(clean.split("\n"), 1):
                if path == "src/choices.rs" and lo <= ln <= hi:
                    continue
                if any(a <= ln <= b for a, b in skip):
                    continue
                if path == "src/genx/base_stats.rs":
                    continue
                for kind, name in re.findall(r"\b(Choices|Abilities|Items|PokemonName|PokemonVolatileStatus|PokemonSideCondition)::(\w+)", line):
                    self.refs[(kind, name)].append(f"{path}:{ln}")
        # enum definitions are not uses; their lines are not "Kind::X" so they are already excluded

    def ref(self, kind, name):
        return self.refs.get((kind, name), [])

    def comments_mentioning(self, words):
        hits = []
        for path, text in self.src.items():
            for ln, line in enumerate(text.split("\n"), 1):
                if "//" in line and any(w in line.lower() for w in words):
                    hits.append(f"{path}:{ln}: {line.strip()[:120]}")
        return hits


# ----------------------------------------------------------------------------------------------- comparisons
SD_FLAG_TO_ENGINE = {"contact": "contact", "sound": "sound", "punch": "punch", "bite": "bite", "slicing": "slicing",
                     "pulse": "pulse", "bullet": "bullet", "wind": "wind", "powder": "powder", "protect": "protect",
                     "reflectable": "reflectable", "heal": "heal", "charge": "charge", "recharge": "recharge"}
STAT = {"atk": "attack", "def": "defense", "spa": "special_attack", "spd": "special_defense", "spe": "speed",
        "accuracy": "accuracy"}
STATUS = {"brn": "BURN", "par": "PARALYZE", "psn": "POISON", "tox": "TOXIC", "slp": "SLEEP", "frz": "FREEZE"}


def boosts_eng(sb):
    if not sb:
        return {}
    return {k: int(v) for k, v in sb.items() if k != "__type__" and v}


def boosts_sd(b):
    return {STAT.get(k, k): v for k, v in (b or {}).items() if v}


def frac(x):
    return round(x[0] / x[1], 3) if x else None


def compare_move(sd, em) -> list[str]:
    diffs = []
    has_bp_cb = any(k in sd["fns"] for k in ("basePowerCallback",))
    bp = em.get("base_power", 0.0)
    if not has_bp_cb and sd["basePower"] != bp:
        diffs.append(f"basePower SD {sd['basePower']} vs engine {bp:g}")
    acc = 100.0 if sd["accuracy"] is True else float(sd["accuracy"])
    if acc != em.get("accuracy", 100.0):
        diffs.append(f"accuracy SD {sd['accuracy']} vs engine {em.get('accuracy', 100.0):g}")
    if sd["type"].upper() != em.get("move_type", "PokemonType::NORMAL").split("::")[-1]:
        diffs.append(f"type SD {sd['type']} vs engine {em.get('move_type', 'PokemonType::NORMAL').split('::')[-1]}")
    cat = em.get("category", "MoveCategory::Status").split("::")[-1]
    if sd["category"] != cat:
        diffs.append(f"category SD {sd['category']} vs engine {cat}")
    if sd["priority"] != int(em.get("priority", 0)):
        diffs.append(f"priority SD {sd['priority']} vs engine {int(em.get('priority', 0))}")
    ef = {k for k, v in (em.get("flags") or {}).items() if v is True}
    for sk, ek in SD_FLAG_TO_ENGINE.items():
        s_on = bool(sd["flags"].get(sk))
        if s_on != (ek in ef):
            diffs.append(f"flag {sk}: SD {int(s_on)} vs engine {int(ek in ef)}")
    sd_pivot = bool(sd["selfSwitch"]) and sd["selfSwitch"] is True
    if sd_pivot != ("pivot" in ef):
        diffs.append(f"pivot/selfSwitch: SD {sd['selfSwitch']} vs engine pivot {int('pivot' in ef)}")
    if bool(sd["forceSwitch"]) != ("drag" in ef):
        diffs.append(f"forceSwitch SD {sd['forceSwitch']} vs engine drag {int('drag' in ef)}")
    # drain / recoil / heal
    if frac(sd["drain"]) != (round(em["drain"], 3) if em.get("drain") is not None else None):
        diffs.append(f"drain SD {sd['drain']} vs engine {em.get('drain')}")
    if frac(sd["recoil"]) != (round(em["recoil"], 3) if em.get("recoil") is not None else None):
        diffs.append(f"recoil SD {sd['recoil']} vs engine {em.get('recoil')}")
    eh = em.get("heal")
    if sd["heal"] and (not eh or round(eh.get("amount", 0), 3) != frac(sd["heal"])) and "onHit" not in sd["fns"]:
        diffs.append(f"heal SD {sd['heal']} vs engine {eh and eh.get('amount')}")
    # move-level status / volatile / side condition
    es = em.get("status")
    if sd["status"] and (not es or es.get("status", "").split("::")[-1] != STATUS.get(sd["status"])):
        diffs.append(f"status SD {sd['status']} vs engine {es and es.get('status')}")
    ev = em.get("volatile_status")
    if sd["volatileStatus"] and not ev and not any(
            isinstance(x.get("effect"), dict) and x["effect"].get("__call__") == "Effect::VolatileStatus"
            for x in em.get("secondaries") or []):
        diffs.append(f"volatileStatus SD {sd['volatileStatus']} vs engine none")
    if sd["sideCondition"] and not em.get("side_condition"):
        diffs.append(f"sideCondition SD {sd['sideCondition']} vs engine none")
    # boosts: SD `boosts` (status moves, target depends on move target) and `self.boosts`
    eb = em.get("boost")
    e_boost = boosts_eng(eb.get("boosts")) if isinstance(eb, dict) else {}
    sd_boost = boosts_sd(sd["boosts"]) or boosts_sd((sd["self"] or {}).get("boosts")) or boosts_sd(sd.get("selfBoost"))
    if sd_boost != e_boost:
        diffs.append(f"boosts SD {sd_boost} vs engine {e_boost}")
    # secondaries
    sd_sec = []
    for s in sd["secondaries"]:
        if s["boosts"]:
            sd_sec.append((s["chance"], "Opponent", "Boost", tuple(sorted(boosts_sd(s["boosts"]).items()))))
        if s["self"] and s["self"]["boosts"]:
            sd_sec.append((s["chance"], "User", "Boost", tuple(sorted(boosts_sd(s["self"]["boosts"]).items()))))
        if s["status"]:
            sd_sec.append((s["chance"], "Opponent", "Status", STATUS.get(s["status"], s["status"])))
        if s["volatileStatus"]:
            sd_sec.append((s["chance"], "Opponent", "VolatileStatus", s["volatileStatus"].upper()))
    if sd["volatileStatus"] and sd["category"] != "Status":
        sd_sec.append((100, "Opponent", "VolatileStatus", sd["volatileStatus"].upper()))
    e_sec = []
    for s in em.get("secondaries") or []:
        eff = s.get("effect")
        tgt = s.get("target", "").split("::")[-1]
        if isinstance(eff, dict) and eff.get("__call__"):
            kind = eff["__call__"].split("::")[-1]
            arg = eff["args"][0] if eff["args"] else None
            if kind == "Boost":
                b = tuple(sorted(boosts_eng(arg).items()))
                if not b:
                    continue                                   # Zippy Zap style no-op placeholder
                e_sec.append((s["chance"], tgt, "Boost", b))
            elif kind == "Status":
                e_sec.append((s["chance"], tgt, "Status", str(arg).split("::")[-1]))
            elif kind == "VolatileStatus":
                e_sec.append((s["chance"], tgt, "VolatileStatus", str(arg).split("::")[-1]))
            else:
                e_sec.append((s["chance"], tgt, kind, str(arg)))
        elif eff == "Effect::RemoveItem":
            e_sec.append((s["chance"], tgt, "RemoveItem", None))
        else:
            e_sec.append((s["chance"], tgt, str(eff), None))
    evs = em.get("volatile_status")
    if isinstance(evs, dict) and evs.get("target", "").endswith("Opponent") and sd["category"] != "Status":
        e_sec.append((100.0, "Opponent", "VolatileStatus", evs["volatile_status"].split("::")[-1]))
    sd_cmp = sorted((round(c, 1), t, k, str(v)) for c, t, k, v in sd_sec)
    e_cmp = sorted((round(c, 1), t, k, str(v)) for c, t, k, v in e_sec if k != "RemoveItem")
    if sd_cmp != e_cmp:
        diffs.append(f"secondaries SD {sd_cmp} vs engine {e_cmp}")
    return diffs


# --------------------------------------------------------------------------------------------- manual verdicts
# Hand-checked verdicts (pinned v0.0.48 unless noted). Key: (kind, Showdown name).
# status None => reviewed and judged modeled / irrelevant in singles (suppresses the mechanical candidate).
# suppress_data => the mechanical data diff is an artefact of how the engine encodes the move.
GI = "src/genx/generate_instructions.rs"


def _m(status, size, detail, evidence, fixed=False, suppress_data=True):
    return {"status": status, "size": size, "detail": detail, "evidence": evidence, "fixed_in_latest": fixed,
            "suppress_data": suppress_data}


MANUAL: dict[tuple[str, str], dict] = {
    # ---- moves: modeled through code or data the comparator can't see
    ("move", "Parting Shot"): _m(None, "", "data: pivot flag + Atk/SpA -1", "src/choices.rs:11828"),
    ("move", "Baton Pass"): _m(None, "", "copyvolatile handled", f"{GI}:3646"),
    ("move", "Shed Tail"): _m(None, "", "handled with Substitute", "src/genx/choice_effects.rs:1567"),
    ("move", "Leech Seed"): _m(None, "", "engine sets powder flag to make Grass types immune (onTryImmunity)",
                               "src/choices.rs:9494"),
    ("move", "Helping Hand"): _m(None, "", "no effect in singles (fails in Showdown too)", ""),
    ("move", "Wide Guard"): _m(None, "", "no effect on single-target moves in singles", ""),
    ("move", "High Jump Kick"): _m(None, "", "crash 1/2 on miss via `crash`", "src/choices.rs:8063; " + GI + ":1216"),
    ("move", "Supercell Slam"): _m(None, "", "crash 1/2 on miss via `crash`", "src/choices.rs:16567"),
    # ---- moves: gaps
    ("move", "Curse"): _m("partly_modeled", "small",
                          "non-Ghost Curse (+1 Atk/+1 Def/-1 Spe) is modeled by data; Ghost-type Curse (lose 1/2 HP, "
                          "curse the foe for 1/4 per turn) is not: no Choices::CURSE handling and "
                          "PokemonVolatileStatus::CURSE is never read; the data also puts CURSE on the user. "
                          "Only matters for Ghost-type users (which species use it is not in the inventory)",
                          "src/choices.rs:3286; src/genx/state.rs (CURSE enum only)"),
    ("move", "Throat Chop"): _m("not_modeled", "small",
                                "damage modeled; the THROATCHOP volatile is applied but never read, so sound moves "
                                "are not blocked for 2 turns", "src/choices.rs:17463; src/genx/state.rs:260 (enum only)"),
    ("move", "Revival Blessing"): _m("not_modeled", "big", "no effect in engine (status move with no data/handler)",
                                     "src/choices.rs:13568"),
    ("move", "Minimize"): _m("not_modeled", "big", "evasion boosts don't exist in the engine (StatBoosts has no "
                             "evasion); only the MINIMIZE volatile (Stomp etc. double damage) is applied",
                             "src/choices.rs:10644; src/choices.rs StatBoosts struct"),
    ("move", "Double Team"): _m("not_modeled", "big", "evasion boosts don't exist in the engine", "src/choices.rs"),
    ("move", "Sparkling Aria"): _m("not_modeled", "small",
                                   "damage modeled; the burn-cure on the target (SPARKLINGARIA volatile) is never read. "
                                   "Low impact (only vs burned targets)",
                                   "src/choices.rs:15680; src/genx/state.rs:251 (enum only)"),
    ("move", "Steel Beam"): _m("partly_modeled", "small",
                               "1/2 max HP self-damage modeled as heal -0.5 on hit; the self-damage on a miss "
                               "(onMoveFail) is not (miss branch only applies `crash`)",
                               f"src/choices.rs:16070; {GI}:1216"),
    ("move", "Psychic Fangs"): _m("partly_modeled", "small", "damage modeled; breaking Reflect/Light Screen/Aurora "
                                  "Veil is not (no Choices::PSYCHICFANGS handling)", "src/choices.rs:12790"),
    ("move", "Brick Break"): _m("partly_modeled", "small", "damage modeled; screen breaking is not",
                                "src/choices.rs:1806"),
    ("move", "Glaive Rush"): _m("partly_modeled", "small",
                                "damage modeled; the user's 2x-damage-taken/can't-miss state is never set by the move "
                                "(damage_calc honors a GLAIVERUSH volatile only if Foul Play passes one in)",
                                "src/choices.rs:6652; src/genx/damage_calc.rs:282"),
    ("move", "King's Shield"): _m("not_modeled", "small",
                                  "applies a KINGSSHIELD volatile that nothing reads: it is not in PROTECT_VOLATILES, "
                                  "so it neither protects nor drops Atk on contact",
                                  f"src/choices.rs:9129; {GI}:150"),
    ("move", "Temper Flare"): _m("partly_modeled", "big", "fixed 75 BP; doubling after a failed move not modeled",
                                 "no Choices::TEMPERFLARE handling"),
    ("move", "Stomping Tantrum"): _m("partly_modeled", "big", "fixed BP; doubling after a failed move not modeled",
                                     "no Choices::STOMPINGTANTRUM handling"),
    ("move", "Rage Fist"): _m("partly_modeled", "big", "fixed 50 BP; +50 per hit taken not modeled",
                              "no Choices::RAGEFIST handling"),
    ("move", "Lash Out"): _m("partly_modeled", "big", "fixed BP; doubling after a stat drop this turn not modeled",
                             "no Choices::LASHOUT handling"),
    ("move", "Beat Up"): _m("partly_modeled", "big", "single fixed hit; per-teammate hits not modeled",
                            "no Choices::BEATUP handling"),
    ("move", "Soak"): _m("not_modeled", "small", "no effect (no type change)", "src/choices.rs:15569"),
    ("move", "Alluring Voice"): _m("partly_modeled", "big", "damage modeled; confusion if the target raised stats "
                                   "this turn is not", "no Choices::ALLURINGVOICE handling"),
    ("move", "Burning Jealousy"): _m("partly_modeled", "big", "damage modeled; burn if the target raised stats this "
                                     "turn is not", "no Choices::BURNINGJEALOUSY handling"),
    ("move", "Eerie Spell"): _m("partly_modeled", "small", "damage modeled; the 3 PP cut is not",
                                "no Choices::EERIESPELL handling"),
    ("move", "Last Resort"): _m("partly_modeled", "small", "usable at any time (restriction not modeled)",
                                "no Choices::LASTRESORT handling"),
    ("move", "Transform"): _m("not_modeled", "big", "no effect", "no Choices::TRANSFORM handling"),
    ("move", "Gravity"): _m("not_modeled", "big", "no effect", "no Choices::GRAVITY handling"),
    ("move", "Ingrain"): _m("not_modeled", "small", "no effect (no heal/trap)", "no Choices::INGRAIN handling"),
    ("move", "Psychic Terrain"): _m("not_modeled", "small", "the move doesn't set terrain at v0.0.48",
                                    "no Choices::PSYCHICTERRAIN handling",
                                    "true: choice_effects.rs Choices::PSYCHICTERRAIN arm added in bcaa111"),
    ("move", "Misty Terrain"): _m("not_modeled", "small", "the move doesn't set terrain at v0.0.48",
                                  "no Choices::MISTYTERRAIN handling",
                                  "true: choice_effects.rs Choices::MISTYTERRAIN arm added in bcaa111"),
    # ---- abilities
    ("ability", "Frisk"): _m(None, "", "information only; irrelevant to a full-information search", ""),
    ("ability", "Telepathy"): _m(None, "", "ally-only; no effect in singles", ""),
    ("ability", "Symbiosis"): _m(None, "", "ally-only; no effect in singles", ""),
    ("ability", "Flower Veil"): _m(None, "", "only protects Grass types; its holders here (Floette-Eternal) aren't",
                                   ""),
    ("ability", "Toxic Boost"): _m("wrong_data", "small",
                                   "Champions Toxic Boost is 2x Physical power while poisoned; engine gives 1.5x and "
                                   "to any category", "src/genx/abilities.rs:2246; Showdown data/mods/champions/"
                                   "abilities.ts toxicboost", "false: latest abilities.rs:2299 still 1.5x"),
    ("ability", "Stance Change"): _m("not_modeled", "big",
                                     "Aegislash never changes to Blade forme (no handler, no AEGISLASH base_stats), "
                                     "so it attacks with Shield-forme stats; together with King's Shield doing nothing "
                                     "Aegislash is badly mis-modeled", "src/genx/abilities.rs:280 (enum only)"),
    ("ability", "Emergency Exit"): _m("not_modeled", "big", "no switch-out at 1/2 HP (mid-turn switch needed)",
                                      "src/genx/abilities.rs (enum only)"),
    ("ability", "Cursed Body"): _m("not_modeled", "big", "no 30% Disable on being hit",
                                   "src/genx/abilities.rs (enum only)"),
    ("ability", "Mirror Armor"): _m("not_modeled", "small", "stat drops are not reflected (only listed as "
                                    "Mold-Breaker-ignorable)", "src/genx/abilities.rs:449 (mold_breaker_ignores)"),
    ("ability", "Moody"): _m("not_modeled", "big", "no random end-of-turn boosts", "src/genx/abilities.rs (enum only)"),
    ("ability", "Electromorphosis"): _m("not_modeled", "small", "no Charge on being hit (a CHARGE volatile exists)",
                                        "src/genx/abilities.rs (enum only); src/genx/state.rs:171"),
    ("ability", "Synchronize"): _m("not_modeled", "small", "status not passed back", "src/genx/abilities.rs (enum only)"),
    ("ability", "Cute Charm"): _m("not_modeled", "big", "no infatuation (genders not modeled)",
                                  "src/genx/abilities.rs (enum only)"),
    ("ability", "Illusion"): _m("not_modeled", "big", "no disguise", "src/genx/abilities.rs (enum only)"),
    ("ability", "Super Luck"): _m("not_modeled", "small", "no +1 crit stage", "src/genx/abilities.rs (enum only)"),
    ("ability", "Unnerve"): _m("not_modeled", "small", "foe can still eat berries", "src/genx/abilities.rs (enum only)"),
    ("ability", "Imposter"): _m("not_modeled", "big", "no Transform on switch-in", "src/genx/abilities.rs (enum only)"),
    ("ability", "Klutz"): _m("not_modeled", "small", "held item still works", "src/genx/abilities.rs (enum only)"),
    ("ability", "Sand Veil"): _m("not_modeled", "big", "evasion not modeled (sand immunity is generic)",
                                 "src/genx/abilities.rs (enum only)"),
    ("ability", "Light Metal"): _m("not_modeled", "small", "weight not halved (Low Kick/Heavy Slam damage)",
                                   "src/genx/abilities.rs (enum only)", "true: c3d051f (heavy|light)metal abilities"),
    # ---- Champions mechanics (records without a team count)
    ("mechanic", "Freeze duration"): _m("wrong_data", "small",
                                        "Champions freeze thaws with 25% per turn AND at the latest on the 3rd turn "
                                        "(statusState.time = 3); the engine has the 25% thaw chance but no 3-turn cap",
                                        GI + ":78 THAW_CHANCE, " + GI + ":1794; Showdown data/mods/champions/"
                                        "conditions.ts frz"),
    # ---- items (missing from the enum => parsed as Items::NONE)
    ("item", "Red Card"): _m("missing", "big", "Items::REDCARD not in enum (parses to NONE); forced switch needed",
                             "src/genx/items.rs enum"),
    ("item", "Eject Button"): _m("missing", "big", "Items::EJECTBUTTON not in enum (parses to NONE); mid-turn "
                                 "switch needed", "src/genx/items.rs enum"),
    ("item", "Quick Claw"): _m("missing", "big", "Items::QUICKCLAW not in enum (parses to NONE); random move-first "
                               "branch needed", "src/genx/items.rs enum"),
}


# callbacks that Showdown attaches for display or bookkeeping only (not mechanics)
COSMETIC_FNS = {"onPrepareHit"}       # animations; sometimes also logic, reviewed by hand where it matters


FP_STAT = {"hp": "hp", "attack": "atk", "defense": "def", "special-attack": "spa", "special-defense": "spd",
           "speed": "spe"}


def fp_stats(d):
    return {FP_STAT.get(k, k): v for k, v in d.items()}


def teams_of(inv_entry):
    t = {k: inv_entry.get(k, 0) for k in ("train", "heldout", "five")}
    t["total"] = sum(t.values())
    return t


def main():
    inv = json.loads(INVENTORY.read_text())
    sd = showdown_dump(inv)
    mega_abilities = defaultdict(lambda: defaultdict(int))     # ability -> pool -> teams (via the Mega forme)
    mega_ab_of = defaultdict(list)
    for mname, cnt in inv["mega"].items():
        ab = sd["species"][mname]["abilities"]["0"]
        mega_ab_of[ab].append(mname)
        for k, v in cnt.items():
            mega_abilities[ab][k] += v
    if set(mega_abilities) - set(sd["ability"]):
        MEGA_ABILITY_HINT.extend(sorted(mega_abilities))
        sd = showdown_dump(inv)
    assert sd["mod"] == "champions", sd["mod"]
    eng = {PINNED: Engine(PINNED), LATEST: Engine(LATEST)}
    e0, e1 = eng[PINNED], eng[LATEST]
    fp_dex = json.loads((FP / "fp/data/pokedex.json").read_text())
    fp_moves = json.loads((FP / "fp/data/moves.json").read_text())
    for mv, mod in json.loads((FP / "fp/data/mods/gen9champions_move_mods.json").read_text()).items():
        if mv in fp_moves:
            fp_moves[mv].update(mod)
    gaps, candidates = [], []

    def add(kind, name, status, detail, evidence, fixed, size, extra=None):
        rec = {"kind": kind, "name": name, "teams": teams_of(inv[kind if kind != "fp_move" else "move"].get(name, {})),
               "status": status, "detail": detail, "evidence": evidence, "fixed_in_latest": fixed, "size": size}
        if extra:
            rec.update(extra)
        gaps.append(rec)

    # ------------------------------------------------------------------ species + megas
    def mega_target(e, base_id, stone_id):
        for (pn, it), d in e.megas.items():
            if pn == base_id and it == stone_id:
                return d
        return None

    for name in sorted(inv["species"]):
        s = sd["species"][name]
        sid = to_id(name).upper()
        if sid not in e0.pokemon:
            add("species", name, "missing", f"PokemonName::{sid} not in engine enum (parses to NONE)",
                "src/pokemon.rs", sid in e1.pokemon, "small")
        fpd = fp_dex.get(to_id(name))
        if fpd is None:
            add("species", name, "missing", "not in Foul Play pokedex.json", "fp/data/pokedex.json", "n/a (Foul Play)",
                "small")
            continue
        dif = []
        bsd = s["baseStats"]
        if fp_stats(fpd["baseStats"]) != bsd:
            dif.append(f"baseStats fp {fpd['baseStats']} vs SD {bsd}")
        if [t.lower() for t in fpd["types"]] != [t.lower() for t in s["types"]]:
            dif.append(f"types fp {fpd['types']} vs SD {s['types']}")
        fa = sorted(to_id(a) for a in fpd.get("abilities", {}).values())
        sa = sorted(to_id(a) for a in s["abilities"].values())
        if fa != sa:
            dif.append(f"abilities fp {fa} vs SD {sa}")
        if abs(float(fpd.get("weightkg", 0)) - float(s["weightkg"])) > 0.01:
            dif.append(f"weight fp {fpd.get('weightkg')} vs SD {s['weightkg']}")
        if dif:
            add("species", name, "wrong_data", "; ".join(dif), "fp/data/pokedex.json", "n/a (Foul Play)", "small")

    for name in sorted(inv["mega"]):
        s = sd["species"][name]
        mid = to_id(name).upper()
        base = to_id(s["baseSpecies"] if s["baseSpecies"] != "Floette" else "Floette-Eternal").upper()
        stone = to_id(s["requiredItem"]).upper()
        issues, ev, size = [], [], "small"
        mt0, mt1 = mega_target(e0, base, stone), mega_target(e1, base, stone)

        def mega_issues(e, mt):
            out = []
            if mid not in e.pokemon:
                out.append(f"PokemonName::{mid} missing")
            if stone not in e.items:
                out.append(f"Items::{stone} missing (stone parses to Items::NONE)")
            if mt is None:
                out.append(f"no mega_evolve_target({base}, {stone}) => never Mega Evolves")
            else:
                ab = to_id(s["abilities"]["0"]).upper()
                if mt["ability"].split("::")[-1] != ab:
                    out.append(f"Mega ability engine {mt['ability'].split('::')[-1]} vs SD {ab}")
                types = [t.split("::")[-1] for t in mt["types"] if t.split("::")[-1] != "TYPELESS"]
                if types != [t.upper() for t in s["types"]]:
                    out.append(f"Mega types engine {types} vs SD {s['types']}")
                sdbs = tuple(s["baseStats"][k] for k in ("hp", "atk", "def", "spa", "spd", "spe"))
                if mt["id"].split("::")[-1] != mid:
                    out.append(f"Mega target id {mt['id']} vs {mid}")
                bs = e.base_stats.get(mid)
                if bs is None:
                    out.append(f"base_stats({mid}) missing => recalculate_stats panics on Mega Evolution")
                elif bs != sdbs:
                    out.append(f"base_stats engine {bs} vs SD {sdbs}")
            if stone in e.items and stone not in e.permanent:
                out.append(f"{stone} not in item_is_permanent => Knock Off/Trick can remove it")
            return out

        issues = mega_issues(e0, mt0)
        latest = mega_issues(e1, mt1)
        fpd = fp_dex.get(to_id(name))
        fp_issues = []
        if fpd is None:
            fp_issues.append("not in Foul Play pokedex.json")
        else:
            if fp_stats(fpd["baseStats"]) != s["baseStats"]:
                fp_issues.append(f"fp baseStats {fpd['baseStats']} vs SD {s['baseStats']}")
            if to_id(fpd["abilities"].get("0", "")) != to_id(s["abilities"]["0"]):
                fp_issues.append(f"fp ability {fpd['abilities']} vs SD {s['abilities']}")
            if [t.lower() for t in fpd["types"]] != [t.lower() for t in s["types"]]:
                fp_issues.append(f"fp types {fpd['types']} vs SD {s['types']}")
        # Foul Play only samples opposing Megas named <species>mega/megax/megay (fp/battle/state.py:661)
        if not re.search(r"mega[xy]?$", to_id(name)):
            fp_issues.append("Foul Play get_mega_pkmn_info only looks up <name>mega/megax/megay, so an unrevealed "
                             "opposing holder is never sampled as this Mega (fp/battle/state.py:668)")
        if issues:
            status = "missing" if any("missing" in i or "never Mega" in i for i in issues) else "wrong_data"
            ab_known = to_id(s["abilities"]["0"]).upper() in e0.abilities
            if not ab_known:
                issues.append(f"Mega ability {s['abilities']['0']} is not an engine Ability")
                size = "big"
            add("mega", name, status, "; ".join(issues),
                f"src/genx/base_stats.rs ({PINNED}) mega_evolve_target / base_stats; src/genx/state.rs:{e0.permanent_line}",
                (not latest) if not latest else f"false: still {'; '.join(latest)}", size,
                {"engine_latest": latest})
        if fp_issues:
            add("mega", name, "wrong_data", "Foul Play: " + "; ".join(fp_issues), "fp/data/pokedex.json",
                "n/a (Foul Play)", "small")

    # ------------------------------------------------------------------ moves
    for name in sorted(inv["move"]):
        s = sd["move"][name]
        if s is None:
            add("move", name, "missing", "not a Showdown move?!", "", "unknown", "small")
            continue
        cid = s["id"].upper()
        m0 = e0.moves.get(cid)
        m1 = e1.moves.get(cid)
        man = MANUAL.get(("move", name))
        if m0 is None:
            add("move", name, "missing",
                f"no Choices::{cid} MOVES entry active for champions (enum: {cid in e0.choices_enum}); the move id "
                "parses to NONE and does nothing", "src/choices.rs", m1 is not None, "small" if not s["fns"] else "big")
            continue
        if "__parse_error__" in m0:
            candidates.append(("move", name, "parse_error", m0["__parse_error__"]))
            continue
        diffs = compare_move(s, m0)
        diffs1 = compare_move(s, m1) if m1 and "__parse_error__" not in m1 else ["(latest unparsed)"]
        fns = sorted(set(s["fns"]) | {"condition." + k for k in s["conditionFns"]}
                     | {f"secondary.{f}" for x in s["secondaries"] for f in x["fns"]}
                     | {"self." + k for k in ((s["self"] or {}).get("fns") or [])})
        refs = e0.ref("Choices", cid)
        mh = {fn: d[cid] for fn, d in e0.multi_hit.items() if cid in d}
        if s["multihit"] and "multi_hit" not in mh and "multi_accuracy" not in mh:
            diffs.append(f"multihit {s['multihit']} not in Choices::multi_hit()")
        if (s["critRatio"] or 1) > 1 and "increased_crit_ratio" not in mh:
            diffs.append(f"critRatio {s['critRatio']} not in increased_crit_ratio()")
        if s["willCrit"] and "guaranteed_crit" not in mh:
            diffs.append("willCrit not in guaranteed_crit()")
        rec_extra = {"showdown_callbacks": fns, "engine_refs": refs[:12], "data_line": f"src/choices.rs:{e0.move_line[cid]}"}
        if man is not None:
            if man.get("status"):
                fixed = man["fixed_in_latest"]
                if fixed is False and len(e1.ref("Choices", cid)) > len(refs):
                    fixed = f"unknown: latest adds Choices::{cid} refs {e1.ref('Choices', cid)[:4]}"
                add("move", name, man["status"], man["detail"], man["evidence"], fixed, man["size"],
                    dict(rec_extra, data_diffs=diffs))
            elif diffs:
                pass  # manual says modeled; data diffs still reported below
        if diffs:
            if man is not None and man.get("suppress_data"):
                continue
            add("move", name, "wrong_data", "; ".join(diffs), f"src/choices.rs:{e0.move_line[cid]}",
                not diffs1 or f"false: {'; '.join(diffs1)}" if diffs1 != diffs else False, "small", rec_extra)
        if man is None and fns:
            real = [f for f in fns if f not in COSMETIC_FNS]
            # moves expressed through a volatile status / side condition in the data table: follow that instead
            via = []
            vs = (m0.get("volatile_status") or {}).get("volatile_status") if isinstance(m0.get("volatile_status"), dict) else None
            sc = (m0.get("side_condition") or {}).get("condition") if isinstance(m0.get("side_condition"), dict) else None
            for tag in (vs, sc):
                if tag:
                    k, v = tag.split("::")
                    via += [f"{v}: {r}" for r in e0.ref(k, v)[:4]]
            if real:
                candidates.append(("move", name, "refs" if refs else ("VIA" if via else "NOREFS"),
                                   {"fns": real, "refs": refs[:6], "via": via[:6]}))

    # ------------------------------------------------------------------ abilities
    for name in sorted(inv["ability"]):
        s = sd["ability"][name]
        aid = s["id"].upper()
        man = MANUAL.get(("ability", name))
        if aid not in e0.abilities:
            add("ability", name, "missing", f"Abilities::{aid} not in engine enum (parses to NONE)",
                "src/genx/abilities.rs", aid in e1.abilities, "big" if s["fns"] else "small")
            continue
        refs = e0.ref("Abilities", aid)
        if man is not None:
            if man.get("status"):
                fixed = man["fixed_in_latest"]
                if fixed is False and len(e1.ref("Abilities", aid)) > len(refs):
                    fixed = f"unknown: latest adds Abilities::{aid} refs {e1.ref('Abilities', aid)[:4]}"
                add("ability", name, man["status"], man["detail"], man["evidence"], fixed,
                    man["size"], {"showdown_callbacks": s["fns"], "engine_refs": refs[:12]})
            continue
        if s["fns"] or s["conditionFns"]:
            if not refs:
                add("ability", name, "not_modeled",
                    f"Showdown callbacks {s['fns'] + s['conditionFns']}; no Abilities::{aid} reference outside the enum",
                    "src/genx/abilities.rs (enum only)", bool(e1.ref("Abilities", aid)) or
                    f"false (latest refs: {e1.ref('Abilities', aid)[:3]})", "big",
                    {"showdown_callbacks": s["fns"]})
            else:
                candidates.append(("ability", name, "refs", {"fns": s["fns"], "refs": refs[:6]}))

    # ------------------------------------------------------------------ abilities that only appear on Mega formes
    for name in sorted(mega_abilities):
        s = sd["ability"][name]
        aid = s["id"].upper()
        teams = {k: mega_abilities[name].get(k, 0) for k in ("train", "heldout", "five")}
        teams["total"] = sum(teams.values())
        label = f"{name} (Mega ability: {', '.join(mega_ab_of[name])})"
        man = MANUAL.get(("ability", name))
        if man is not None and name in inv["ability"]:
            continue                                     # already reported with the base abilities
        if aid not in e0.abilities:
            gaps.append({"kind": "ability", "name": label, "teams": teams, "status": "missing",
                         "detail": f"Abilities::{aid} not in engine enum", "evidence": "src/genx/abilities.rs",
                         "fixed_in_latest": aid in e1.abilities and bool(e1.ref("Abilities", aid)), "size": "big"})
        elif (s["fns"] or s["conditionFns"]) and not e0.ref("Abilities", aid) and name not in inv["ability"]:
            gaps.append({"kind": "ability", "name": label, "teams": teams, "status": "not_modeled",
                         "detail": f"Showdown callbacks {s['fns']}; no Abilities::{aid} reference outside the enum",
                         "evidence": "src/genx/abilities.rs (enum only)",
                         "fixed_in_latest": bool(e1.ref("Abilities", aid)), "size": "big"})
        elif name not in inv["ability"] and (s["fns"] or s["conditionFns"]):
            candidates.append(("ability", label, "refs", {"fns": s["fns"], "refs": e0.ref("Abilities", aid)[:6]}))

    # ------------------------------------------------------------------ items
    for name in sorted(inv["item"]):
        s = sd["item"][name]
        iid = s["id"].upper()
        man = MANUAL.get(("item", name))
        if s["megaStone"]:
            continue                                               # handled with the Mega formes
        if iid not in e0.items and man is not None and man.get("status"):
            add("item", name, man["status"], man["detail"], man["evidence"], iid in e1.items, man["size"])
            continue
        if iid not in e0.items:
            add("item", name, "missing", f"Items::{iid} not in engine enum (parses to NONE: no effect, "
                "and Knock Off sees no item)", "src/genx/items.rs", iid in e1.items, "small")
            continue
        refs = e0.ref("Items", iid)
        if man is not None:
            if man.get("status"):
                add("item", name, man["status"], man["detail"], man["evidence"], man["fixed_in_latest"], man["size"],
                    {"showdown_callbacks": s["fns"], "engine_refs": refs[:12]})
            continue
        if s["fns"]:
            if not refs:
                add("item", name, "not_modeled",
                    f"Showdown callbacks {s['fns']}; no Items::{iid} reference outside the enum",
                    "src/genx/items.rs (enum only)", bool(e1.ref("Items", iid)) or "false", "small",
                    {"showdown_callbacks": s["fns"]})
            else:
                candidates.append(("item", name, "refs", {"fns": s["fns"], "refs": refs[:6]}))

    # ------------------------------------------------------------------ Foul Play moves.json (used for inference)
    for name in sorted(inv["move"]):
        s = sd["move"][name]
        f = fp_moves.get(s["id"])
        if f is None:
            add("fp_move", name, "missing", "not in Foul Play moves.json", "fp/data/moves.json", "n/a (Foul Play)",
                "small")
            continue
        dif = []
        if not any(k in s["fns"] for k in ("basePowerCallback",)) and f.get("basePower") != s["basePower"]:
            dif.append(f"basePower fp {f.get('basePower')} vs SD {s['basePower']}")
        if f.get("accuracy") != s["accuracy"]:
            dif.append(f"accuracy fp {f.get('accuracy')} vs SD {s['accuracy']}")
        if str(f.get("type", "")).lower() != s["type"].lower():
            dif.append(f"type fp {f.get('type')} vs SD {s['type']}")
        if str(f.get("category", "")).lower() != s["category"].lower():
            dif.append(f"category fp {f.get('category')} vs SD {s['category']}")
        if f.get("priority", 0) != s["priority"]:
            dif.append(f"priority fp {f.get('priority')} vs SD {s['priority']}")
        if dif:
            add("fp_move", name, "wrong_data", "; ".join(dif), "fp/data/moves.json (+ mods/gen9champions_move_mods.json)",
                "n/a (Foul Play)", "small")

    # ------------------------------------------------------------------ manual-only records (mechanics)
    for (kind, name), v in MANUAL.items():
        if kind == "mechanic" and v.get("status"):
            add_rec = {"kind": kind, "name": name, "teams": v.get("teams", {}), "status": v["status"],
                       "detail": v["detail"], "evidence": v["evidence"], "fixed_in_latest": v["fixed_in_latest"],
                       "size": v["size"]}
            gaps.append(add_rec)

    gaps.sort(key=lambda g: (-g["teams"].get("total", 0) if isinstance(g["teams"], dict) else 0, g["kind"], g["name"]))
    OUT.write_text(json.dumps(gaps, indent=1))
    if "--candidates" in sys.argv:                 # unreviewed callback moves/abilities/items, for hand review
        for c in candidates:
            print("CAND", json.dumps(c))
    print(f"{len(gaps)} gap records -> {OUT}")
    c = Counter((g["kind"], g["status"]) for g in gaps)
    for k, n in sorted(c.items()):
        print(f"  {k[0]:8s} {k[1]:15s} {n}")
    unrev = [c for c in candidates if c[2] == "NOREFS"]
    print(f"{len(unrev)} callback moves with no engine reference and no manual verdict")


if __name__ == "__main__":
    main()
