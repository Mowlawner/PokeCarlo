"""Open-team-sheet lookahead (pikapro venv, repo root). A one-turn lookahead that knows only what a player knows at an official event.

It knows: its own team, the opponent's open sheet (species, item, ability, moves; the stat points and the nature are STRIPPED, and which four are brought is unknown), the public battle log
(Battle.log(side)) and the submitted choices of past turns. It samples the rest with a particle filter over (opponent's bring order, stat points and natures, random seeds): a particle is an engine
battle advanced with the real past choices; it survives a turn only if its log for our side is IDENTICAL to the real one (so damage percentages, speed order, revealed Pokemon and items all condition the
sample, exactly like a player's damage-calc inference), with a fresh random seed for every try (the real seed and rolls are never used).
Known residual leak: the opponent's submitted choice TEXT of past turns is replayed, so a choice that did not execute (flinch, full paralysis, sleep) is known. The choice of the turn being decided is never known.

  dbl_ots_search_b.py test  WINNER.pt OUT.json  [--positions 40]                 the invariance test
  dbl_ots_search_b.py games WINNER.pt OUT.json  [--pairs 100 --games 2 --workers 22 --k 4 --worlds 8 --particles 64]   OTS lookahead vs plain net vs simple_heuristics on the hourly pairs
"""
import argparse, json, os, re, sys, time
for _v in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "RAYON_NUM_THREADS", "OPENBLAS_NUM_THREADS"): os.environ.setdefault(_v, "1")
from pathlib import Path
import numpy as np, torch
sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault("PIKAPRO_USAGE", str(Path(__file__).resolve().parents[3] / "vendor/pikapro/work/usage/doubles_md_usage.txt"))
import pikapro
import dbl_pairs as P, dbl_playout as D, stage_b_rollout as SB, dbl_probe_b as PB, dbl_switch_test as T, dbl_seat_eval as DS

SLOT, SW0 = T.SLOT, T.SW0
DEV = os.environ.get("SEARCH_DEVICE", "cuda" if torch.cuda.is_available() else "cpu")


def split_blocks(text): return [b.strip("\n") for b in text.strip().split("\n\n") if b.strip()]
def species_key(block): return re.sub(r"\s*\((?:M|F)\)\s*", " ", block.split("\n")[0].split(" @")[0]).strip()
def strip_block(block): return "\n".join(l for l in block.split("\n") if not l.startswith(("EVs:", "IVs:")) and not l.endswith(" Nature"))
def spread_lines(block): return [l for l in block.split("\n") if l.startswith(("EVs:", "IVs:")) or l.endswith(" Nature")]
def with_spread(sheet_block, spread):
    ls = sheet_block.split("\n"); k = next((i for i, l in enumerate(ls) if l.startswith("Level:")), 2); return "\n".join(ls[:k + 1] + spread + ls[k + 1:])


def open_sheet(team_text):
    """what the opponent's open sheet shows: the blocks without stat points/IVs/nature, in a canonical order (so the order of the real team file cannot leak)"""
    return sorted((strip_block(b) for b in split_blocks(team_text)), key=lambda b: (species_key(b), b))


_PRIOR = {}
def prior():
    if not _PRIOR:
        for t in P.load_pool():
            for b in split_blocks(t["text"]): _PRIOR.setdefault(species_key(b), []).append(spread_lines(b))
    return _PRIOR


NATURES = ["Hardy", "Lonely", "Brave", "Adamant", "Naughty", "Bold", "Docile", "Relaxed", "Impish", "Lax", "Timid", "Hasty", "Serious", "Jolly", "Naive", "Modest", "Mild", "Quiet", "Bashful", "Rash", "Calm", "Gentle", "Sassy", "Careful", "Quirky"]
GENERIC_SHARE = 0.4          # share of spread draws that ignore the pool's spreads: the real opponent's spread need not be one the pool has (or the species may not be in the pool at all)


def generic_spread(rng):
    """a random legal Champions spread: 66 stat points over the six stats (each at most 32, Dirichlet-shaped so that most points go to two or three stats) and a random nature"""
    w = rng.dirichlet(np.full(6, 0.6)) * 66; pts = np.minimum(np.floor(w).astype(int), 32)
    while pts.sum() < 66:
        k = int(rng.choice(np.flatnonzero(pts < 32), p=None)) if (pts < 32).any() else 0; pts[k] += 1
    lab = ["HP", "Atk", "Def", "SpA", "SpD", "Spe"]
    return ["EVs: " + " / ".join(f"{int(v)} {n}" for v, n in zip(pts, lab) if v), NATURES[int(rng.integers(len(NATURES)))] + " Nature"]


_FR = re.compile(r"(\d+)/(\d+)")
DROP = {"", "t:", "request", "player", "gen", "tier", "rule", "clearpoke", "poke", "teamsize", "gametype", "start", "upkeep", "c", "c:", "chat", "j", "J", "l", "L", "n", "N", "raw", "html", "inactive", "inactiveoff", "rated", "title", "split", "uhtml",
        "uhtmlchange", "error", "debug", "win", "tie", "teampreview", "showteam", "init", "updatesearch", "queryresponse", "deinit", "popup", "bigerror", "formats", "-message", "message", "turn_timer", "-hint", "-anim", "-center", "-notarget"}


def norm_lines(lines):
    """the events of a log that a player sees, in comparable form (timestamps, chat, team-preview listings and request lines dropped)"""
    out = []
    for l in lines:
        q = l.split("|")
        if len(q) < 2 or q[1] in DROP: continue
        l = l.rstrip()
        if q[1] in ("-sidestart", "-sideend", "-sidestart\n") and len(q) > 2:
            l = re.sub(r"\|(p[12]): [^|]*\|", r"|\1|", l, count=1)
        if q[1] == "move" and len(q) >= 6 and q[-1].startswith("[spread]"):        # the target shown for a spread move is display only (Showdown shows the chosen one, the engine another)
            l = "|".join(q[:4] + [""] + q[5:])
        out.append(l)
    return out


def flip(line): return re.sub(r"\bp([12])(?=[ab]?:)", lambda m: "p" + ("2" if m.group(1) == "1" else "1"), line)


def lines_match(true, cand, tol):
    """None if the events differ; else the summed hit-point difference in percentage points (every hit point shown may differ by up to `tol`). Exact matching accepts about 1 in 5000 one-turn replays, 10 points about 1 in 30."""
    if len(true) != len(cand): return None
    err = 0.0
    for x, y in zip(true, cand):
        if x == y: continue
        fx = _FR.findall(x)
        if not fx: return None
        fy = _FR.findall(y)
        if len(fx) != len(fy) or _FR.sub("#", x) != _FR.sub("#", y): return None
        for (a, b), (c, d) in zip(fx, fy):
            e = abs(int(a) / int(b) - int(c) / int(d)) * 100
            if e > tol: return None
            err += e
    return err


def to_id(s): return "".join(c for c in s.lower() if c.isalnum())
TARGETED = ("normal", "any", "adjacentFoe", "adjacentAlly", "adjacentAllyOrSelf")


def observed(chunk, opp="p2"):
    """The opponent's (p2's) public actions in a chunk of our-perspective lines (we are p1): per slot the moves used (name, target, mega) and the switches (species), in order, and where its Pokemon fainted."""
    items = [[], []]; faints = [[], []]; mega = {}; mega_slot = {}
    for pos, l in enumerate(chunk):
        q = l.split("|")
        if len(q) < 3 or not q[2].startswith(opp): continue
        slot = 0 if q[2][2] == "a" else 1; t = q[1]
        if t == "-mega" or t == "detailschange" and "-Mega" in (q[3] if len(q) > 3 else ""): mega[slot] = True; mega_slot[slot] = True
        elif t == "move" and len(q) > 3 and not any(x.startswith("[from]") for x in q[5:]): items[slot].append(dict(pos=pos, kind="move", name=to_id(q[3]), target=q[4] if len(q) > 4 else "", mega=bool(mega.pop(slot, False))))
        elif t == "switch": items[slot].append(dict(pos=pos, kind="switch", species=q[3].split(",")[0].split("-")[0]))
        elif t == "faint": faints[slot].append(pos)
    return dict(items=items, faints=faints, mega_slot=mega_slot)


def target_text(tgt, slot, opp="p2"):
    if len(tgt) < 3 or tgt[2] not in "ab": return None                              # no position shown ("p2: Kingambit", a notarget): random
    if tgt.startswith(opp):
        if (0 if tgt[2] == "a" else 1) == slot: return None                         # itself: not a legal target for a targeted move
        return "-1" if tgt[2] == "a" else "-2"                                      # its ally
    if tgt[:1] == "p": return "1" if tgt[2] == "a" else "2"
    return None


def move_text(a_req, mi, tgt, slot, mega, rng, opp="p2"):
    m = a_req["moves"][mi]; txt = f"move {mi + 1}"; kind = m.get("target")
    if kind in TARGETED:
        tt = target_text(tgt, slot, opp) if tgt else None
        if kind == "adjacentAlly": tt = "-2" if slot == 0 else "-1"
        txt += " " + (tt if tt is not None else str(int(rng.integers(1, 3))))
    return txt + (" mega" if mega else "")


def derive_opp(b, rng, obs, ptr, oside=1):
    """The opponent's choice text in the fork `b`, built from what a player saw it do (obs, ptr = per-slot position in its action lists), with a random legal action where nothing was seen (flinch, sleep...). None if the fork cannot be made to match."""
    req = json.loads(b.request_json(oside)); opp = "p%d" % (oside + 1); side = req.get("side", {}).get("pokemon", []); fainted = lambda mon: str(mon.get("condition", "")).endswith(" fnt")
    def bench_index(species):
        for i, mon in enumerate(side):
            if mon.get("details", "").split(",")[0].split("-")[0] == species and not mon.get("active") and not fainted(mon): return i
        return None
    parts = []; tags = []
    if "forceSwitch" in req:
        for j, flag in enumerate(req["forceSwitch"]):
            if not flag: parts.append("pass"); tags.append("pass"); continue
            it = next((x for x in obs["items"][j][ptr[j]:] if x["kind"] == "switch"), None)
            if it is None: parts.append("pass"); tags.append("pass"); continue                            # no replacement was seen (none left to send): pass; a particle that should have had one fails the log match
            bi = bench_index(it["species"])
            if bi is None: derive_opp.why = "forced switch: species not on the particle's bench"; return None
            ptr[j] = obs["items"][j].index(it) + 1; parts.append(f"switch {bi + 1}"); tags.append(f"switch @{it['species']}")
        derive_opp.tagged = ", ".join(tags); return ", ".join(parts)
    for j, a in enumerate(req.get("active", [])):
        mon = side[j] if j < len(side) else {}
        if fainted(mon) or a.get("commanding"): parts.append("pass"); tags.append("pass"); continue
        it = obs["items"][j][ptr[j]] if ptr[j] < len(obs["items"][j]) else None
        if it is not None and it["kind"] == "switch" and any(f < it["pos"] for f in obs["faints"][j]): it = None       # a replacement after a faint, not this turn's choice
        if it is None:
            opts = [i for i, m in enumerate(a.get("moves", [])) if not m.get("disabled")]
            if not opts: parts.append("default"); tags.append("default"); continue
            t_ = move_text(a, opts[int(rng.integers(len(opts)))], "", j, bool(obs["mega_slot"].get(j)) and bool(a.get("canMegaEvo")), rng, opp); parts.append(t_); tags.append(t_); continue
        ptr[j] += 1
        if it["kind"] == "switch":
            bi = bench_index(it["species"])
            if bi is None: derive_opp.why = "turn switch: species not on the particle's bench"; return None
            parts.append(f"switch {bi + 1}"); tags.append(f"switch @{it['species']}")
        else:
            mi = next((i for i, m in enumerate(a.get("moves", [])) if (m.get("id") or to_id(m.get("move", ""))) == it["name"]), None)
            if mi is None: derive_opp.why = "move %s not among the particle's active moves" % it["name"]; return None
            t_ = move_text(a, mi, it["target"], j, it["mega"], rng, opp); parts.append(t_); tags.append(t_)
    derive_opp.tagged = ", ".join(tags) if tags else "default"; return ", ".join(parts) if parts else "default"


def resolve_tags(b, k, txt):
    """a stored opponent choice with `switch @Species` tokens -> the text for this particle's bench (the bench order differs between particles: the unseen Pokemon are re-drawn)"""
    if "@" not in txt: return txt
    side = json.loads(b.request_json(k)).get("side", {}).get("pokemon", []); out = []
    for part in txt.split(", "):
        if part.startswith("switch @"):
            sp = part[8:]; bi = next((i for i, mon in enumerate(side) if mon.get("details", "").split(",")[0].split("-")[0] == sp and not mon.get("active") and not str(mon.get("condition", "")).endswith(" fnt")), None)
            if bi is None: raise ValueError("species not on the bench: " + sp)
            part = f"switch {bi + 1}"
        out.append(part)
    return ", ".join(out)


def advance(b, ours, obs, rng, me=0):
    """plays the fork forward: our past choice texts and the opponent's choices derived from the public log, until our next decision is due. Returns the list of (side, text) submitted, or None."""
    ours = list(ours); ptr = [0, 0]; steps = []
    try:
        while not b.over:
            need0 = b.request_kind(me) != "wait"; need1 = b.request_kind(1 - me) != "wait"
            if (need0 and not ours) or (not need0 and not need1): break
            step = []
            if need0: step.append((me, ours.pop(0)))
            if need1:
                t = derive_opp(b, rng, obs, ptr, 1 - me)
                if t is None: advance.last = "derive None: " + getattr(derive_opp, "why", "?"); return None
                step.append((1 - me, t)); tagged = derive_opp.tagged
            for k, t in step: b.submit(k, b.parse_choice(k, t))
            steps += [(k, (tagged if k == 1 - me else t)) for k, t in step]
    except Exception as e: advance.last = f"{type(e).__name__}: {e} | step {step}"; return None
    advance.last = "ended: ours left %d, request %s" % (len(ours), b.request_kind(me)); return steps if (not ours and b.request_kind(me) != "wait") else None


class Belief:
    """N particles over the opponent's hidden set-up, conditioned only on the public log and our own past choices. A particle = (six blocks with sampled stat points/natures, the bring order, a script of seeds and submitted texts). update(ours, chunk)
    advances every particle through the new public events with fresh random seeds and keeps it only if the events our side saw are reproduced (hit points within `tol` points). After each update the Pokemon that have not been seen are
    re-drawn (other unseen species in the back slots, other stat points) and the particle is rebuilt from its script; it is kept only if its log is identical to the old one, which keeps the back line diverse."""
    def __init__(self, ta, sheet, seed, n=64, tries=300, init_tries=4000, tol=10.0, budget=12000, me=0):
        self.me = me; self.ta, self.sheet, self.n, self.tries, self.init_tries, self.tol, self.budget = ta, sheet, n, tries, init_tries, tol, budget; self.rng = np.random.default_rng(seed); self.P = []; self.alive = True; self.started = False; self.seen = set(); self.history = []; self._reviving = False
        self.pr = prior(); self.generic = True; self.stat = dict(updates=0, tries=0, accepted=0, unique_spreads=[], dead_at=None, rejuv_ok=0, rejuv_try=0, deaths=[])

    def _draw(self, key):
        lst = self.pr.get(key)
        if self.generic and (not lst or self.rng.random() < GENERIC_SHARE): return generic_spread(self.rng)
        lst = lst or [[]]; return lst[int(self.rng.integers(len(lst)))]

    def _blocks(self):
        return [with_spread(b, self._draw(species_key(b))) for b in self.sheet]

    def _build(self, blocks, order, seed0, ours0, script):
        me = self.me; b = pikapro.Battle(D.FMT, [self.ta, "\n\n".join(blocks)] if me == 0 else ["\n\n".join(blocks), self.ta], seed0, log=True)
        try:
            b.submit(me, b.parse_choice(me, ours0)); b.submit(1 - me, b.parse_choice(1 - me, "team " + "".join(str(int(i) + 1) for i in order)))
            for sd, steps in script:
                b = b.fork(sd)
                for k, txt in steps: b.submit(k, b.parse_choice(k, resolve_tags(b, k, txt)))
        except Exception: return None
        return b

    def _note(self, chunk):
        for l in chunk:
            m = re.match(r"\|(?:switch|drag|replace)\|p%d[ab]: [^|]*\|([^,|]+)" % (2 - self.me), l)
            if m: self.seen.add(m.group(1))

    def _init(self, ours, chunk):
        self.ours0 = ours[0]; true = norm_lines(chunk); out = []; tries = 0
        while len(out) < self.n and tries < self.init_tries:
            tries += 1; order = [int(i) for i in self.rng.permutation(len(self.sheet))[:4]]; blocks = self._blocks(); s0 = int(self.rng.integers(1 << 30)); b = self._build(blocks, order, s0, self.ours0, [])
            if b is not None and norm_lines(list(b.log(self.me))) == true: out.append(dict(b=b, blocks=blocks, order=order, seed0=s0, script=[], w=1.0, raw=len(list(b.log(self.me)))))       # the preview has no hit points: exact
        self.stat["tries"] += tries; self.stat["accepted"] += len(out); self.P = out; self.started = True; self._note(chunk); self.true_all = list(true)
        if not out:
            self.alive = False; self.stat["dead_at"] = "init"
            if os.environ.get("OTS_DEBUG_DIR") and b is not None:
                Path(os.environ["OTS_DEBUG_DIR"]).mkdir(parents=True, exist_ok=True); (Path(os.environ["OTS_DEBUG_DIR"]) / f"init_{os.getpid()}_{int(time.time())}.json").write_text(json.dumps(dict(true=true, particle=norm_lines(list(b.log(self.me))), ours=ours)))

    def _rejuvenate(self):
        base = lambda s: s.split("-")[0]; seen = {base(s) for s in self.seen}; isrev = lambda blk: base(species_key(blk)) in seen; new = []
        for p in self.P:
            q = p
            for _ in range(3):
                self.stat["rejuv_try"] += 1; blocks = list(p["blocks"]); order = list(p["order"]); unrev_blocks = [i for i in range(len(blocks)) if not isrev(blocks[i])]; slots = [s for s, i in enumerate(order) if i in unrev_blocks]
                pick = [int(i) for i in self.rng.permutation(unrev_blocks)]
                for s, i in zip(slots, pick): order[s] = i
                for i in unrev_blocks:
                    blocks[i] = with_spread(self.sheet[i], self._draw(species_key(blocks[i])))
                b = self._build(blocks, order, p["seed0"], self.ours0, p["script"])
                if b is not None and list(b.log(self.me)) == list(p["b"].log(self.me)): q = dict(p, b=b, blocks=blocks, order=order); self.stat["rejuv_ok"] += 1; break
            if self.rng.random() < 0.5:                                 # a seen Pokemon gets another stat spread from the prior; kept only if the whole public log is still reproduced (same seeds), within the tolerance
                revd = [i for i in range(len(q["blocks"])) if isrev(q["blocks"][i])]
                if revd:
                    i = revd[int(self.rng.integers(len(revd)))]; blocks = list(q["blocks"]); blocks[i] = with_spread(self.sheet[i], self._draw(species_key(q["blocks"][i])))
                    b = self._build(blocks, q["order"], q["seed0"], self.ours0, q["script"]); self.stat["rejuv_try"] += 1
                    if b is not None and lines_match(self.true_all, norm_lines(list(b.log(self.me))), self.tol) is not None: q = dict(q, b=b, blocks=blocks); self.stat["rejuv_ok"] += 1
            new.append(q)
        self.P = new

    def update(self, ours, chunk):
        """ours: our submitted texts not yet consumed (the preview only, the very first time); chunk: the public lines (our perspective: we are p1) since the last update (everything the first time)."""
        if not self.alive: return
        if not self._reviving: self.history.append((list(ours), list(chunk)))
        if not self.started:
            if len(ours) != 1: self.alive = False; self.stat["dead_at"] = "late-init"; return
            self._init(ours, chunk); return
        if not ours: return
        obs = observed(chunk, "p%d" % (2 - self.me)); tail = norm_lines(chunk); out = []; self.true_all = self.true_all + tail; todo = list(self.P); need = max(4, self.n // 8); spent = 0; self._note(chunk)
        for mult in (1, 6, 40):                    # a pass over the particles that have not matched yet; longer passes only if fewer than `need` matched (rare events in the turn: a critical hit, a secondary effect)
            nxt = []
            for p in todo:
                if len(out) >= self.n or (mult > 1 and (spent > self.budget or len(out) >= need)): break
                for t in range(1, self.tries * mult + 1):
                    sd = int(self.rng.integers(1 << 30)); b = p["b"].fork(sd); steps = advance(b, ours, obs, self.rng, self.me)
                    m = lines_match(tail, norm_lines(list(b.log(self.me))[p["raw"]:]), self.tol * (1.0, 1.6, 2.6)[(1, 6, 40).index(mult)]) if steps is not None else None
                    if m is not None:
                        out.append(dict(p, b=b, script=p["script"] + [(sd, steps)], raw=len(list(b.log(self.me))), w=np.exp(-m / 4.0) / (t + (self.tries * (mult // 6 if mult > 1 else 0))))); self.stat["tries"] += t; self.stat["accepted"] += 1; break
                else: self.stat["tries"] += self.tries * mult; nxt.append(p)
                spent += t if mult > 1 else 0
            todo = nxt
            if len(out) >= need or not todo: break
        self.stat["updates"] += 1
        if not out:
            if not self._reviving and self.stat.get("revived", 0) < 2 and self._revive(): return
            self.alive = False; self.stat["dead_at"] = self.stat["updates"]; self.stat["deaths"].append(dict(ours=list(ours), tail=tail[:40], obs=obs))
            if os.environ.get("OTS_DEBUG_DIR") and self.P:
              try:
                cands = []
                for p_ in self.P[:8]:
                    b = p_["b"].fork(5); st = advance(b, ours, obs, self.rng, self.me); 
                    try: bench = [(m["details"][:24], bool(m.get("active")), m["condition"][:12]) for m in json.loads(b.request_json(1 - self.me))["side"]["pokemon"]]
                    except Exception: bench = None
                    cands.append(dict(why=str(advance.last)[:300], lines=norm_lines(list(b.log(self.me))[p_["raw"]:]) if st is not None else None, bench=bench, order=[int(i) for i in p_["order"]], species=[species_key(x) for x in p_["blocks"]]))
                pop = {}
                for p_ in self.P:                    # what stops the WHOLE population: the first failure of every particle over a few tries
                    for t_ in range(3):
                        b = p_["b"].fork(int(self.rng.integers(1 << 30))); st = advance(b, ours, obs, self.rng, self.me)
                        if st is None: k = re.sub(r"\d+", "N", str(advance.last).split("|")[0])[:80]
                        else:
                            cl = norm_lines(list(b.log(self.me))[p_["raw"]:]); k = "length differs" if len(cl) != len(tail) else "lines differ"
                            for x_, y_ in zip(tail, cl):
                                if x_ != y_:
                                    qa, qb = x_.split("|"), y_.split("|"); k = "hp differs" if (qa[1] == qb[1] == "-damage" and _FR.sub("#", x_) == _FR.sub("#", y_)) else f"first diff {qa[1]} vs {qb[1]}"; break
                        pop[k] = pop.get(k, 0) + 1
                Path(os.environ["OTS_DEBUG_DIR"]).mkdir(parents=True, exist_ok=True); (Path(os.environ["OTS_DEBUG_DIR"]) / f"death_{os.getpid()}_{int(time.time())}.json").write_text(json.dumps(dict(ours=ours, tail=tail, obs=obs, cands=cands, me=self.me, population=pop)))
              except Exception as e: print("debug dump failed", repr(e), flush=True)
            return
        w = np.array([q["w"] for q in out]); w /= w.sum(); idx = self.rng.choice(len(out), size=self.n, p=w); self.P = [out[i] for i in idx]
        self._rejuvenate(); self.stat["unique_spreads"].append(len({"".join(q["blocks"]) + str(q["order"]) for q in self.P}))

    def _revive(self):
        """the belief died: rebuild it from the public history (the preview, the leads and every update) with a 2.5x looser hit-point tolerance; public inputs only"""
        self._reviving = True; tol0 = self.tol; self.tol = tol0 * 2.5; self.P = []; self.alive = True; self.started = False; self.seen = set(); ok = True
        try:
            for o, c in self.history:
                self.update(o, c)
                if not self.alive: ok = False; break
        finally: self._reviving = False
        if ok: self.stat["revived"] = self.stat.get("revived", 0) + 1
        else: self.tol = tol0; self.alive = False
        return ok

    def sample(self, k):
        idx = self.rng.choice(len(self.P), size=k, replace=True); return [self.P[i] for i in idx]


class Tracker:
    """what the pilot has seen and done since the last belief update: its own submitted texts and the raw public lines of its battle. The particles put us on side p1: set `flip` when the real battle has us as p2."""
    def __init__(self, flip_sides=False): self.ours = []; self.lines = []; self.flip = flip_sides
    def add_ours(self, txt): self.ours.append(txt)
    def add_lines(self, ls): self.lines += list(ls)
    def take(self): o, c = self.ours, self.lines; self.ours, self.lines = [], []; return o, c


def decide_core(obs, mask, res, win_lines, is_move, belief, trk, pil, W, rng, K, worlds, plain=False):
    """one decision: returns (joint idx, info). The search uses only public inputs: the session's observation, the belief (public log + own choices) and the sheet."""
    pr, v = pil.peek(np.array([0]), obs, mask, res); pr = pr[0]; chosen = int(pr.argmax()); info = dict(searched=False, changed=False)
    if plain or not is_move or not mask[0, :SLOT * SLOT].any(): return chosen, info
    o, c = trk.take(); belief.update(o, c); info["belief_alive"] = belief.alive                  # every move decision: a one-turn update is much easier to match than several turns at once
    if not belief.alive: return chosen, info
    j = np.flatnonzero(mask[0, :SLOT * SLOT]); top = [int(i) for i in j[np.argsort(-pr[j])][:K]]
    try: _, alts, _, _ = PB.alts_for("switch", None, "p1", pr, mask[0]); sw = [i for _, i in sorted(alts, key=lambda a: -pr[a[1]])[:2]]
    except Exception: sw = []
    cands = list(dict.fromkeys(top + sw))
    if len(cands) < 2: return chosen, info
    ws = belief.sample(worlds); mem = PB.snap_mem(pil, 0)
    me = belief.me; snap = dict(bases=[(w["b"], (belief.ta, "\n\n".join(w["blocks"])) if me == 0 else ("\n\n".join(w["blocks"]), belief.ta), (list(win_lines), []) if me == 0 else ([], list(win_lines))) for w in ws], side=me, mem=[mem, mem], turn=0)
    sc = PB.rollouts(snap, [(str(c), c) for c in cands], 1, int(rng.integers(1 << 30)), "Ws", W, None, v1_only=True); best = max(cands, key=lambda c: (sc[str(c)]["val"], c == chosen))
    info.update(searched=True, changed=best != chosen, scores={str(c): round(sc[str(c)]["val"], 6) for c in cands}, cands=cands); return best, info


def play_one(W, job, seed, mode, K, worlds, npart):
    pi, swap, g, ta, tb = job; bs = int(np.random.default_rng([seed, pi, swap, g]).integers(1 << 30)); bt = pikapro.Battle(D.FMT, [ta, tb], bs, log=True)
    seats = [D.Seat(bt, 0, "richer", ta, view="real"), D.Seat(bt, 1, "richer", tb, view="real")]; pil = PB.Pilot(W, 1, True, seed); rng = np.random.default_rng(bs + 1)
    belief = Belief(ta, open_sheet(tb), bs + 2, n=npart); trk = Tracker(); nl = 0; rounds = 0; ns = nc = nd = 0; ts = 0.0; ndec = 0
    while not bt.over and bt.turn <= 100 and rounds < 400:
        rounds += 1
        if seats[0].needs():
            ls = list(bt.log(0)); trk.add_lines(ls[nl:]); nl = len(ls); t0 = time.time(); s0 = seats[0]; is_move = str(s0.s.request_kind) == "move"
            chosen, info = decide_core(s0.s.obs[None], s0.s.mask[None], s0.res[None], s0.win_lines, is_move, belief, trk, pil, W, rng, K, worlds, plain=(mode == "plain"))
            if is_move: ndec += 1
            if info.get("searched"): ns += 1; nc += int(info["changed"]); ts += time.time() - t0
            elif info.get("belief_alive") is False: nd += 1
            pil.commit(np.array([0]), s0.s.obs[None], np.array([chosen])); s0.act(chosen); trk.add_ours(s0.last_txt)
        if seats[1].needs(): seats[1].act(seats[1].s.choose_builtin("simple_heuristics", bs + rounds))
        if not bt.over and bt.turn <= 100:
            for s_ in seats: s_.sync()
    w = bt.winner; st = DS.game_stats(list(bt.log("spectator")))
    return dict(pair=pi, swap=swap, g=g, win=(0.5 if (w is None or not bt.over) else float(w == 0)), vol_switches=st["vol_switches"], move_decisions=ndec, n_search=ns, n_changed=nc, n_dead=nd, search_seconds=ts, turns=bt.turn,
                belief=dict(tries=belief.stat["tries"], accepted=belief.stat["accepted"], updates=belief.stat["updates"], dead_at=belief.stat["dead_at"], unique=float(np.mean(belief.stat["unique_spreads"])) if belief.stat["unique_spreads"] else None))


def worker(args):
    wid, ck, jobs, seed, mode, K, worlds, npart = args; torch.set_num_threads(1); W, _ = SB.load_b(ck, DEV); out = []
    for k, job in enumerate(jobs):
        try: out.append(play_one(W, job, seed, mode, K, worlds, npart))
        except Exception as e:
            import traceback; out.append(dict(pair=job[0], swap=job[1], g=job[2], error=f"{type(e).__name__}: {e}", tb=traceback.format_exc()[-600:]))
        if k % 5 == 0: print(f"worker {wid}: {k + 1}/{len(jobs)}", flush=True)
    return out


def jobs_for(pairs_set, n_pairs, games):
    pairs = P.pair_set(pairs_set)[:n_pairs]; pool = {t["id"]: t["text"] for t in P.load_pool()}; jobs = []
    for pi, (x, y) in enumerate(pairs):
        for swap in (0, 1):
            ta, tb = (pool[x], pool[y]) if swap == 0 else (pool[y], pool[x])
            for g in range(games): jobs.append((pi, swap, g, ta, tb))
    return jobs


def cmd_games(a):
    import multiprocessing as mp; jobs = jobs_for(a.set, a.pairs, a.games); t0 = time.time(); res = {}
    for mode in a.modes:
        with mp.get_context("spawn").Pool(a.workers) as p:
            rows = [r for part in p.imap_unordered(worker, [(w, a.ck, jobs[w::a.workers], a.seed, mode, a.k, a.worlds, a.particles) for w in range(a.workers)]) for r in part]
        res[mode] = rows; print(mode, len(rows), "games", round(time.time() - t0), "s", flush=True)
        Path(a.out).write_text(json.dumps(dict(rows=res), indent=1))
    def per_pair(rows):
        d = {}
        for r in rows:
            if "error" not in r: d.setdefault(r["pair"], []).append(r["win"])
        return d
    summ = dict(errors=sum("error" in r for m in res for r in res[m]), wall_seconds=time.time() - t0, workers=a.workers)
    if "plain" in res and "ots" in res:
        ps, pp = per_pair(res["ots"]), per_pair(res["plain"]); ks = sorted(set(ps) & set(pp)); xs = np.array([np.mean(ps[k]) for k in ks]); yp = np.array([np.mean(pp[k]) for k in ks])
        summ.update(ots=P.pair_stats(xs), plain=P.pair_stats(yp), paired=P.pair_stats(xs - yp), pairs=len(ks))
    for nm in res:
        rr = [r for r in res[nm] if "error" not in r]; summ[nm + "_switches_per_game"] = float(np.mean([r["vol_switches"] for r in rr])); summ[nm + "_games"] = len(rr)
    rr = [r for r in res.get("ots", []) if "error" not in r]
    if rr:
        ns = sum(r["n_search"] for r in rr); nd = sum(r["n_dead"] for r in rr); md = sum(r["move_decisions"] for r in rr)
        summ.update(searched=ns, dead_belief_decisions=nd, move_decisions=md, alive_share=ns / max(ns + nd, 1), changed_share=sum(r["n_changed"] for r in rr) / max(ns, 1), seconds_per_searched_decision=sum(r["search_seconds"] for r in rr) / max(ns, 1),
                    belief_tries_per_accept=sum(r["belief"]["tries"] for r in rr) / max(sum(r["belief"]["accepted"] for r in rr), 1), games_dead=sum(r["belief"]["dead_at"] is not None for r in rr))
    Path(a.out).write_text(json.dumps(dict(summary=summ, rows=res), indent=1)); print(json.dumps(summ, indent=1))


# ---- invariance test -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------

def revealed_species(log, opp="p2"):
    return {m.group(1) for l in log for m in [re.match(r"\|(?:switch|drag|replace)\|" + opp + r"[ab]: [^|]*\|([^,|]+)", l)] if m}


def cmd_test(a):
    """Constructs pairs of worlds that differ only in what the opponent's sheet does not show and that produce the IDENTICAL public log, then runs the search on both with the same seeds. The search gets only the public log and our own choices."""
    me = a.me; W, _ = SB.load_b(a.ck, DEV); mk = lambda tX, seed: pikapro.Battle(D.FMT, [ta, tX] if me == 0 else [tX, ta], seed, log=True); jobs = jobs_for("hourly", 100, 1); rng = np.random.default_rng(5); pr_ = prior(); results = []; tried = 0; t0 = time.time()
    while len(results) < a.positions and tried < a.positions * 12:
        tried += 1; job = jobs[int(rng.integers(len(jobs)))]; pi, swap, g, ta, tb = job; bs = int(rng.integers(1 << 30)); stop_turn = int(rng.integers(2, 5))
        bt = mk(tb, bs); seats = [D.Seat(bt, 0, "richer", ta, view="real"), D.Seat(bt, 1, "richer", tb, view="real")]; hist = []; r = 0       # the real game, recording the submitted texts (the harness needs them to build world B)
        while not bt.over and bt.turn < stop_turn and r < 100:
            r += 1; cur = []
            for k in (0, 1):
                if seats[k].needs(): seats[k].act(seats[k].s.choose_builtin("simple_heuristics", bs + (7 * r if k == me else r))); cur.append((k, seats[k].last_txt))
            hist.append(cur)
            if not bt.over:
                for s_ in seats: s_.sync()
        if bt.over or not seats[me].needs() or str(seats[me].s.request_kind) != "move": continue
        truelog = list(bt.log(me)); rev = revealed_species(truelog, "p%d" % (2 - me)); blocks = split_blocks(tb)
        for attempt in range(60):            # world B: every opponent Pokemon gets another spread from the prior; Pokemon not revealed in the log swap places with each other (so the back slots hold other species)
            nb = []
            for b in blocks:
                sp = pr_.get(species_key(b)); nb.append(with_spread(strip_block(b), sp[int(rng.integers(len(sp)))] if sp else spread_lines(b)))
            unrev = [i for i, b in enumerate(blocks) if not any(species_key(b).startswith(s.split("-")[0]) or s.startswith(species_key(b).split("-")[0]) for s in rev)]
            if len(unrev) >= 2 and attempt % 2 == 0:
                x, y = rng.choice(unrev, 2, replace=False); nb[x], nb[y] = nb[y], nb[x]
            tbB = "\n\n".join(nb); bB = mk(tbB, bs); ok = True
            try:
                for rnd in hist:
                    for k, txt in rnd: bB.submit(k, bB.parse_choice(k, txt))
            except Exception: ok = False
            if ok and list(bB.log(me)) == truelog and tbB != tb: break
        else: continue
        outs = []; dbg = []
        for tbX, leaky in ((tb, False), (tbB, False), (tb, True), (tbB, True)):           # the last two are the NEGATIVE CONTROL: the same search given each world's true stat points as its prior (a leak); they must differ
            btX = mk(tbX, bs); belief = Belief(ta, open_sheet(tbX), 99, n=a.particles, me=me); pil = PB.Pilot(W, 1, True, 1); trk = Tracker(); nl = 0
            if leaky: belief.pr = {species_key(b_): [spread_lines(b_)] for b_ in split_blocks(tbX)}; belief.generic = False
            for ri, rnd in enumerate(hist):           # replayed from the start round by round; the belief sees only our texts and the public lines
                for k, txt in rnd: btX.submit(k, btX.parse_choice(k, txt))
                ls = list(btX.log(me)); trk.add_lines(ls[nl:]); nl = len(ls); trk.ours += [t for k, t in rnd if k == me]
                if ri + 1 < len(hist) and str(btX.request_kind(me)) == "move": o, c = trk.take(); belief.update(o, c)
            sX = D.Seat(btX, me, "richer", ta, view="real"); r2 = np.random.default_rng(123)
            ch, info = decide_core(sX.s.obs[None], sX.s.mask[None], sX.res[None], sX.win_lines, True, belief, trk, pil, W, r2, a.k, a.worlds); outs.append((ch, info.get("scores"), info.get("searched"), belief.alive)); dbg.append((info.get('searched'), belief.stat['dead_at'], len(belief.P)))
        same = outs[0][0] == outs[1][0] and outs[0][1] == outs[1][1] and outs[0][3] == outs[1][3]; leak_same = outs[2][0] == outs[3][0] and outs[2][1] == outs[3][1]
        results.append(dict(turn=bt.turn, same=bool(same), leak_control_same=bool(leak_same), searched=bool(outs[0][2]), a=outs[0][:2], b=outs[1][:2], alive=outs[0][3], differing_spreads=sum(x != y for x, y in zip(split_blocks(tb), split_blocks(tbB))), differing_sheet_order=(open_sheet(tb) != open_sheet(tbB)))); print(len(results), results[-1]["same"], results[-1]["searched"], dbg, flush=True)
    summ = dict(pairs=len(results), identical=sum(r["same"] for r in results), searched_pairs=sum(r["searched"] for r in results), identical_among_searched=sum(r["same"] for r in results if r["searched"]), leak_control_identical=sum(r["leak_control_same"] for r in results), seconds=time.time() - t0)
    Path(a.out).write_text(json.dumps(dict(summary=summ, results=results), indent=1)); print(json.dumps(summ))



if __name__ == "__main__":
    ap = argparse.ArgumentParser(); sp = ap.add_subparsers(dest="cmd", required=True)
    for nm in ("test", "games"):
        q = sp.add_parser(nm); q.add_argument("ck"); q.add_argument("out"); q.add_argument("--k", type=int, default=4); q.add_argument("--worlds", type=int, default=8); q.add_argument("--particles", type=int, default=64); q.add_argument("--seed", type=int, default=31)
        if nm == "test": q.add_argument("--positions", type=int, default=40); q.add_argument("--me", type=int, default=0, choices=[0, 1], help="our side in the test game")
        else: q.add_argument("--pairs", type=int, default=100); q.add_argument("--games", type=int, default=2); q.add_argument("--workers", type=int, default=22); q.add_argument("--set", default="hourly"); q.add_argument("--modes", nargs="+", default=["ots", "plain"])
    a = ap.parse_args(); {"test": cmd_test, "games": cmd_games}[a.cmd](a)
