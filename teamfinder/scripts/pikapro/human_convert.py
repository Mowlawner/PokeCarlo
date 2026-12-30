"""Human Showdown logs -> (observation, human choice) samples for the pikapro doubles net (pikapro venv).

A log is read once per player. The observation is exactly the one the net reads in play: a pikapro `ChannelSession` is fed the log's own lines (the public record) and, at each
decision, a `|request|` built from what that player knew then: its own team from the Open Team Sheet (`|showteam|`), HP% from the log. Unknown to us, so not in the request:
own exact stats (the encoder then estimates them from base stats), disabled moves (Choice locks, Taunt, Disable), trapped state. Only OTS games are usable (`|showteam|` present).

A sample is one decision: team preview, a normal turn, or a forced replacement after a faint (mid-turn pivots are not decisions here).
The human's choice is read from the log: the move each active used (and its target, and a Mega Evolution before it), the switches at the start of the turn, the replacement after
upkeep. A slot whose action is not visible (fainted or flinched/asleep before moving) is left unknown: the label is then the SET of joint choices consistent with what is known.
Team preview: the leads are the first two sent out; the others are only known if they appeared, so the label is again a set.
`opp` labels (aux target for the opponent-prediction head): the opponent's per-slot action index for the same turn (move slot / target, switch row), -1 if unknown.
Nothing about the future is ever in an observation: requests and lines fed up to the decision point only."""
import json, os, re, sys
from pathlib import Path
import numpy as np

SLOT, SW0, PASS = 47, 40, 46
HERE = Path(__file__).resolve().parent
tid = lambda s: re.sub(r"[^a-z0-9]", "", s.lower())
FMT_ID = {"gen9championsvgc2026regmd": "gen9championsvgc2026regmd"}
NEEDS_TARGET = {"normal", "any", "adjacentAlly", "adjacentAllyOrSelf", "adjacentFoe"}
_TARGETS = None
_CATS = None
_DEX = None
PIVOTS = True                 # mid-turn pivot switches (U-turn, Parting Shot, Eject Button, ...) are decisions (kind replace), as they are in live play
PAD_MODE = os.environ.get("HC_PAD_MODE", "guess")   # "guess": a game where fewer than 4 of the player's Pokemon appeared lists the first unseen ones in team order as the rest of its four; "drop": lists only those that appeared
ESTIMATE_STATS = True          # the request gets estimated stats and absolute HP (the log shows percentages); False reproduces the first stage (a) dataset
CHOICE = {"choiceband", "choicespecs", "choicescarf"}
FIRST_TURN = {"fakeout", "firstimpression"}


def move_targets():
    global _TARGETS
    if _TARGETS is None:
        _TARGETS = {}
        for f in (HERE.parents[2] / "vendor/pokemon-showdown/data/moves.ts",):
            cur = None
            for l in f.read_text(encoding="utf-8").splitlines():
                m = re.match(r"^\t([a-z0-9]+): \{", l)
                if m: cur = m.group(1)
                m = re.match(r'^\t\ttarget: "(\w+)"', l)
                if m and cur: _TARGETS[cur] = m.group(1)
    return _TARGETS


def move_cats():
    global _CATS
    if _CATS is None:
        _CATS = {}; cur = None
        for l in (HERE.parents[2] / "vendor/pokemon-showdown/data/moves.ts").read_text(encoding="utf-8").splitlines():
            m = re.match(r"^\t([a-z0-9]+): \{", l)
            if m: cur = m.group(1)
            m = re.match(r'^\t\tcategory: "(\w+)"', l)
            if m and cur: _CATS[cur] = m.group(1)
    return _CATS


def dex():
    global _DEX
    if _DEX is None:
        f = HERE.parents[1] / "data/cache/dex-gen9championsvgc2026regmd-59d1ddf8aa-v3.json"
        _DEX = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {"species": {}, "natures": {}}
    return _DEX


def estimate_stats(t):
    """A Pokemon's stats as the encoder would have had them from the request, estimated from the sheet: the open team sheet shows the nature but not the stat points, so spread = 32 points in the
    attacking stat the nature favours (else the higher base), Speed 32 / 14 / 0 by the nature (raises / neutral / lowers it), the rest of the 66 into HP then Defence. Returns (max_hp, stats dict) or None."""
    sp = dex()["species"].get(tid(t["species"]))
    if not sp: return None
    b = sp["baseStats"]; nat = dex()["natures"].get(tid(t.get("nature", "")), {}); plus, minus = nat.get("plus"), nat.get("minus")
    off = plus if plus in ("atk", "spa") else (("spa" if minus == "atk" else "atk") if minus in ("atk", "spa") else ("atk" if b["atk"] >= b["spa"] else "spa"))
    spe = 32 if plus == "spe" else (0 if minus == "spe" else 14); rest = 66 - 32 - spe; hp = min(32, rest); de = rest - hp
    pts = {"hp": hp, "atk": 0, "def": de, "spa": 0, "spd": 0, "spe": spe}; pts[off] = 32
    st = {}
    for k in ("atk", "def", "spa", "spd", "spe"):
        m = 1.1 if plus == k else (0.9 if minus == k else 1.0); st[k] = int((b[k] + 20 + pts[k]) * m)
    return b["hp"] + 75 + pts["hp"], st


def parse_export(text):
    """A team in Showdown's export format -> the same dicts parse_showteam gives (species, item, ability, moves, nature)."""
    out = []
    for blk in re.split(r"\n\s*\n", text.strip()):
        ls = [l.strip() for l in blk.strip().splitlines() if l.strip()]
        if not ls: continue
        head = ls[0].split(" @ ")[0].strip(); item = ls[0].split(" @ ")[1].strip() if " @ " in ls[0] else ""
        head = re.sub(r"\s*\((M|F)\)\s*$", "", head); m = re.match(r"^.*\(([^()]+)\)$", head); species = (m.group(1) if m else head).strip()
        ab = next((l.split(":", 1)[1].strip() for l in ls if l.startswith("Ability:")), ""); nat = next((l.split()[0] for l in ls if l.endswith(" Nature")), "")
        out.append(dict(name=species, species=species, item=item, ability=ab, nature=nat, moves=[l[1:].strip() for l in ls if l.startswith("-")]))
    return out


def human_view_request(req, team):
    """The player's request as a log-built request shows it (what stage (a) trained on): estimated stats (estimate_stats) instead of the real ones, HP rounded to Showdown's percentage and rescaled to the
    estimated maximum, every move at 8/8 PP. `req` is a request dict from the engine, `team` the player's team (parse_export). Real stats and PP stay in the engine's own request (view "real")."""
    import copy, math
    r = copy.deepcopy(req); pk = r.get("side", {}).get("pokemon", [])
    if r.get("teamPreview"):
        for p in pk: p.pop("stats", None); p["condition"] = "100/100"; p["active"] = False        # as a log-built preview request (nothing has happened yet)
        r.setdefault("rqid", 1)
        return r
    by_moves = {tuple(sorted(tid(m) for m in t["moves"])): t for t in team}
    for p in pk:
        t = by_moves.get(tuple(sorted(p.get("moves", [])))); cond = p.get("condition", ""); mm = re.match(r"(\d+)/(\d+)(.*)$", cond) or (re.match(r"(0)()( fnt)$", cond) and None)
        p.pop("stats", None)
        if t is not None and cond.startswith("0 fnt"):                      # the engine's request has no stats for a fainted Pokemon; a log-built one does
            est = estimate_stats(t)
            if est: p["stats"] = est[1]; p["condition"] = "0 fnt"
            continue
        if t is None or not mm: continue
        hp, mx, rest = int(mm.group(1)), int(mm.group(2)), mm.group(3)
        pct = 0 if hp == 0 else min(100, max(1, math.ceil(hp * 100 / mx))); pct = 99 if (pct == 100 and hp < mx) else pct
        est = estimate_stats(t)
        if est: p["stats"] = est[1]; p["condition"] = f"{round(pct / 100 * est[0])}/{est[0]}{rest}"
        else: p["condition"] = f"{pct}/100{rest}"
    for a in r.get("active", []) or []:
        for m in a.get("moves", []) or []:
            if "pp" in m: m["pp"] = 8; m["maxpp"] = 8
    return r


RES_N = 14                                   # 2 slots x 7 flags
PROTECT_ACT = ("Protect", "Detect", "King's Shield", "Spiky Shield", "Baneful Bunker", "Obstruct", "Silk Trap", "Burning Bulwark", "Wide Guard", "Quick Guard", "Mat Block", "Max Guard")


def window_results(lines, me):
    """What happened to the player's own moves in a window of log lines (the lines between two of its decisions): per own slot (a, b) seven 0/1 flags
    [moved, hit a foe (a damage line against the other side), missed, failed, hit an immunity, blocked by a Protect-like move, stopped before moving (flinch, sleep, paralysis, ...)] -> int8 [14].
    A pure function of the lines, so a human log and a live game build the same input. Moves used through another effect (`[from]`) are not the slot's own choice and are skipped."""
    out = np.zeros(RES_N, np.int8); cur = None
    for x in lines:
        q = x.split("|")
        if len(q) < 3: continue
        k = q[1]
        if k in ("turn", "upkeep"): cur = None
        elif k == "move" and len(q) > 4:
            tail = "".join(q[5:])
            if "[from]" in tail: cur = None; continue
            cur = (q[2][2] == "b") if q[2][:2] == me and len(q[2]) > 2 else None
            if cur is not None:
                cur = int(cur); out[cur * 7] = 1
                if "[miss]" in tail: out[cur * 7 + 2] = 1
        elif k == "cant" and q[2][:2] == me and len(q[2]) > 2: out[(q[2][2] == "b") * 7 + 6] = 1
        elif cur is not None:
            if k == "-miss": out[cur * 7 + 2] = 1
            elif k == "-fail": out[cur * 7 + 3] = 1
            elif k == "-immune": out[cur * 7 + 4] = 1
            elif k == "-activate" and len(q) > 3 and any(q[3].endswith(pn) for pn in PROTECT_ACT): out[cur * 7 + 5] = 1
            elif k == "-damage" and len(q[2]) > 1 and q[2][:2] != me and "[from]" not in "".join(q[4:]): out[cur * 7 + 1] = 1
    return out


def parse_showteam(line):
    out = []
    for m in "|".join(line.split("|")[3:]).split("]"):
        f = m.split("|")
        if len(f) < 5: continue
        out.append(dict(name=f[0], species=f[1] or f[0], item=f[2], ability=f[3], moves=[x for x in f[4].split(",") if x], nature=f[5] if len(f) > 5 else ""))
    return out


def base(name): return re.sub(r"-(Mega(-[XYZ])?)$", "", name.split(",")[0].strip())


class Side:
    """What the player knows about its own team as the log goes by."""
    def __init__(self, side, team, details):
        self.side, self.team, self.details = side, team, list(details)       # details: `|poke|` strings in preview order
        self.order = list(range(len(team)))                                      # current team order (row indices): actives first
        self.hp = {i: "100/100" for i in range(len(team))}; self.status = {i: "" for i in range(len(team))}
        self.fainted = set(); self.commanding = set(); self.item = {}; self.abil = {}; self.locked = {}; self.acted = {}; self.slot = {}; self.mega_used = False; self.cur_details = dict(enumerate(self.details))
        self.brought = []                                                        # rows in order of first appearance
        self.names = [base(d) for d in details]; self.nick = {}                   # nickname (as in the log's `p1a: Nickname`) -> row, learned from the switch lines' details

    def row_of(self, nm):
        r = self.nick.get(tid(nm))
        if r is not None: return r
        nm = base(nm)
        for i, n in enumerate(self.names):
            if n == nm or tid(n) == tid(nm): return i
        for i, t in enumerate(self.team):
            if tid(t["name"]) == tid(nm) or tid(t["species"]) == tid(nm): return i
        return None

    def request(self, kind, username, need=None):
        pk = []
        order = [i for i in self.order if i in self.brought or kind == "teamPreview"] if kind != "teamPreview" else list(range(len(self.team)))
        for i in order:
            t = self.team[i]; mv = [tid(m) for m in t["moves"]]
            cond, stats = self.hp[i], None
            if kind != "teamPreview" and ESTIMATE_STATS:
                est = estimate_stats(t); m_ = re.match(r"(\d+)/(\d+)", self.hp[i])
                if est:
                    stats = est[1]
                    if m_: cond = f"{round(int(m_.group(1)) / max(int(m_.group(2)), 1) * est[0])}/{est[0]}"
            ab = tid(t["ability"]); base_ab = ab; it_ = tid(t["item"]) if i not in self.item else self.item[i]
            if i in self.abil: ab = self.abil[i]
            elif "Mega" in self.cur_details[i]:                                   # a Mega-evolved Pokemon has its Mega forme's ability (the player's request shows it)
                mg = dex()["species"].get(tid(self.cur_details[i].split(",")[0]))
                if mg and mg.get("abilities"): ab = tid(mg["abilities"][0])
            pk.append({"ident": f"{self.side}: {t['name']}", "details": self.cur_details[i], "condition": cond + (" " + self.status[i] if self.status[i] and i not in self.fainted else ""), **({"stats": stats} if stats else {}),
                       "active": self.slot.get(i) is not None, "moves": mv, "baseAbility": base_ab, "item": it_, "pokeball": "pokeball", "ability": ab, "commanding": i in self.commanding, "reviving": False})
        if kind == "teamPreview":
            return {"teamPreview": True, "maxChosenTeamSize": 4, "side": {"name": username, "id": self.side, "pokemon": pk}, "rqid": 1}
        side = {"name": username, "id": self.side, "pokemon": pk}
        if kind == "forceSwitch":
            sl = list(need) if need is not None else [self.slot_fainted(k) for k in (0, 1)]
            return {"forceSwitch": sl, "side": side, "rqid": 2}
        act = []
        for k in (0, 1):
            row = next((i for i, s in self.slot.items() if s == k), None)
            if row is None: act.append(None); continue
            t = self.team[row]; moves = []
            for m in t["moves"]:
                mid = tid(m); moves.append({"move": m, "id": mid, "pp": 8, "maxpp": 8, "target": move_targets().get(mid, "normal"), "disabled": self.is_disabled(row, mid, tid(t["item"]))})
            a = {"moves": moves}
            it = tid(t["item"])
            if not self.mega_used and it.endswith(("ite", "itex", "itey", "itez")) and it != "eviolite" and "Mega" not in self.cur_details[row]: a["canMegaEvo"] = True
            act.append(a)
        return {"active": [a if a else {"moves": []} for a in act], "side": side, "rqid": 2}

    def is_disabled(self, row, mid, item):
        """What the player's request would mark disabled that the log lets us rebuild: a Choice lock (the move used since the Pokemon came in), Assault Vest (no status moves).
        Other restrictions (Taunt, Encore, Disable, Torment, Imprison, PP) are not tracked."""
        lk = self.locked.get(row)
        if mid in FIRST_TURN and self.acted.get(row, 0) >= 1: return True        # Fake Out / First Impression: the engine's request shows them disabled after the first move action since switching in
        if item in CHOICE and lk and mid != lk: return True
        if item == "assaultvest" and move_cats().get(mid) == "Status": return True
        return False

    def slot_fainted(self, k):
        return not any(s == k and i not in self.fainted for i, s in self.slot.items())


def slot_of(tag): return 0 if tag[2] == "a" else 1


def run_player(lines, me, username, space, session_factory, fmt, collect_opp=True, sheet=True):
    """Yields dict(kind, obs, mask, label_set(optional), opp, turn). `space` = pikapro ActionSpace (for encoding).
    sheet=True: the session is fed the log as it is, `|showteam|` lines included, so the foe's open team sheet is public record and the encoder reads it. sheet=False blanks those lines: the observation is then what a player without the sheet sees."""
    pokes = {"p1": [], "p2": []}; teams = {}
    for x in lines:
        p = x.split("|")
        if len(p) > 3 and p[1] == "poke": pokes[p[2]].append(p[3])
        if x.startswith("|showteam|"): teams[p[2]] = parse_showteam(x)
    if me not in teams or ("p2" if me == "p1" else "p1") not in teams: return
    if not sheet: lines = [("|" if x.startswith("|showteam|") else x) for x in lines]       # the session never sees the sheet lines (its own team still comes from the request)
    opp = "p2" if me == "p1" else "p1"
    mine = Side(me, teams[me], pokes[me]); theirs = Side(opp, teams[opp], pokes[opp])
    for x in lines:                                                              # a Pokemon with a nickname appears as `p1a: Nickname` on every line but its switch-in's details: learn who is who
        p = x.split("|")
        if len(p) > 4 and p[1] in ("switch", "drag") and p[2][:2] in (me, opp) and ": " in p[2]:
            sd = mine if p[2][:2] == me else theirs; r = sd.row_of(p[3]); nk = p[2].split(": ", 1)[1]
            if r is not None and tid(nk) not in sd.nick: sd.nick[tid(nk)] = r
    ses = session_factory(fmt, username)
    sides = {me: mine, opp: theirs}
    i = 0; n = len(lines); turn = 0; samples = []; prev_i = [0]
    def win():                                                                    # the window of lines since this player's previous decision
        w = window_results(lines[prev_i[0]:i], me); prev_i[0] = i; return w
    tp = next((k for k, x in enumerate(lines) if x.startswith("|teampreview")), None)
    if tp is None: return

    def feed_until(j):
        nonlocal i
        if j > i: ses.feed_many(lines[i:j]); i = j

    def apply_state(x):
        p = x.split("|")
        if len(p) < 3: return
        k = p[1]
        if k == "move" and len(p) > 3 and p[2][:2] in sides and "[from]" not in "".join(p[5:]):
            sd = sides[p[2][:2]]; row = sd.row_of(p[2].split(": ", 1)[1]) if ":" in p[2] else None
            if row is not None: sd.acted[row] = sd.acted.get(row, 0) + 1
            if row is not None and tid(sd.team[row]["item"]) in CHOICE and tid(p[3]) in [tid(m) for m in sd.team[row]["moves"]]: sd.locked[row] = tid(p[3])
        elif k == "cant" and len(p) > 2 and p[2][:2] in sides and ":" in p[2]:
            sd = sides[p[2][:2]]; row = sd.row_of(p[2].split(": ", 1)[1])
            if row is not None: sd.acted[row] = sd.acted.get(row, 0) + 1
        elif k in ("switch", "drag") and len(p) > 4:
            s = p[2][:2]; sd = sides[s]; row = sd.row_of(p[3].split(",")[0] if False else p[2].split(": ", 1)[1]) if s in sides else None
            row = sd.row_of(p[3]) if row is None else row
            if row is None: row = sd.row_of(p[2].split(": ", 1)[1])
            if row is None: return
            for r, sl in list(sd.slot.items()):
                if sl == slot_of(p[2]) and r != row: sd.slot[r] = None
            sd.slot[row] = slot_of(p[2]); sd.cur_details[row] = p[3]; sd.locked.pop(row, None); sd.acted[row] = 0; sd.abil.pop(row, None)
            if row not in sd.brought: sd.brought.append(row)
            m = re.match(r"(\d+)/(\d+)", p[4]); sd.hp[row] = p[4].split()[0] if m else sd.hp[row]
            sd.commanding.clear()
            kk = slot_of(p[2])                                    # Showdown swaps positions: the incoming Pokemon takes the slot's position, the one it replaces takes the incoming one's old position
            if row in sd.order and kk < len(sd.order):
                j = sd.order.index(row); sd.order[kk], sd.order[j] = sd.order[j], sd.order[kk]
        elif k in ("-damage", "-heal") and len(p) > 3:
            s = p[2][:2]
            if s in sides and ":" in p[2]:
                row = sides[s].row_of(p[2].split(": ", 1)[1]); sd = sides[s]
                if row is not None:
                    m = re.match(r"(\d+)/(\d+)", p[3])
                    if m: sd.hp[row] = f"{m.group(1)}/{m.group(2)}"
                    elif p[3].startswith("0"): sd.hp[row] = "0 fnt"
                    st = p[3].split(" ")[1] if " " in p[3] else ""
                    if m: sd.status[row] = st if st in ("par", "brn", "psn", "tox", "slp", "frz") else sd.status[row]
        elif k == "-status" and len(p) > 3:
            s = p[2][:2]
            if s in sides: row = sides[s].row_of(p[2].split(": ", 1)[1]); sides[s].status[row] = p[3] if row is not None else ""
        elif k == "-curestatus" and len(p) > 2:
            s = p[2][:2]
            if s in sides: row = sides[s].row_of(p[2].split(": ", 1)[1]); sides[s].status[row] = "" if row is not None else ""
        elif k == "faint" and len(p) > 2:
            s = p[2][:2]; sd = sides[s]; row = sd.row_of(p[2].split(": ", 1)[1])
            if row is not None: sd.fainted.add(row); sd.hp[row] = "0 fnt"; sd.status[row] = ""; sd.commanding.clear()        # a fainted active Pokemon keeps its slot until it is replaced (as in Showdown's request)
        elif k == "-mega" and len(p) > 2: sides[p[2][:2]].mega_used = True
        elif k == "-enditem" and len(p) > 3 and p[2][:2] in sides and ":" in p[2]:                   # an eaten, knocked-off or used-up item: the player's request shows none
            sd = sides[p[2][:2]]; row = sd.row_of(p[2].split(": ", 1)[1])
            if row is not None: sd.item[row] = ""
        elif k == "-item" and len(p) > 3 and p[2][:2] in sides and ":" in p[2]:                     # an item received (Trick, Thief, Pickpocket, ...)
            sd = sides[p[2][:2]]; row = sd.row_of(p[2].split(": ", 1)[1])
            if row is not None: sd.item[row] = tid(p[3])
        elif k == "-ability" and len(p) > 4 and p[2][:2] in sides and ":" in p[2] and "[from]" in "".join(p[4:]):   # Trace, Skill Swap, Role Play, ...: a changed ability
            sd = sides[p[2][:2]]; row = sd.row_of(p[2].split(": ", 1)[1])
            if row is not None and not p[3].startswith("["): sd.abil[row] = tid(p[3])
        elif k == "-activate" and len(p) > 3 and p[3].startswith("ability: Commander") and p[2][:2] in sides and ":" in p[2]:
            sd = sides[p[2][:2]]; row = sd.row_of(p[2].split(": ", 1)[1])
            if row is not None: sd.commanding.add(row)
        elif k == "detailschange" and len(p) > 3:
            s = p[2][:2]; sd = sides[s]; row = sd.row_of(p[2].split(": ", 1)[1])
            if row is not None: sd.cur_details[row] = p[3]

    def choice_for(sd, ev_lines, kind):
        """Per-slot action indices (47-space) of the player `sd` from the turn's event lines; -1 unknown. Returns (acts[2], moved_rows)."""
        acts = [-1, -1]; mega = set(); tgt_lookup = move_targets()
        seen_move = False
        for x in ev_lines:
            p = x.split("|")
            if len(p) < 3: continue
            if p[1] == "-mega" and p[2][:2] == sd.side: mega.add(slot_of(p[2]))
            elif p[1] == "move" and len(p) > 4 and p[2][:2] == sd.side and "[from]" not in "".join(p[5:]) and "[still]" not in "".join(p[5:]):
                k = slot_of(p[2]); row = next((r for r, s in sd.slot.items() if s == k), None)
                if row is None: continue
                mv = [tid(m) for m in sd.team[row]["moves"]]; mid = tid(p[3])
                if mid not in mv: continue
                tt = tgt_lookup.get(mid, "normal"); target = None
                if tt in NEEDS_TARGET and p[4]:
                    ts = p[4][:2]; tslot = slot_of(p[4]); target = (1 + tslot) if ts != sd.side else (-1 - tslot)
                gim = "mega" if k in mega else None
                if acts[k] == -1:
                    try: acts[k] = space.encode_slot(SlotActionCls("move", mv.index(mid), target=target, gimmick=gim))
                    except Exception: pass
            elif p[1] == "switch" and p[2][:2] == sd.side and not seen_move_before(ev_lines, x):
                k = slot_of(p[2]); row = sd.row_of(p[2].split(": ", 1)[1])
                if row is None and len(p) > 3: row = sd.row_of(p[3])
                if row is not None and acts[k] == -1: acts[k] = SW0 + row
        for k in (0, 1):                                                          # a slot with no Pokemon in it (fainted, nothing left to send in) can only pass
            if acts[k] == -1 and sd.slot_fainted(k): acts[k] = PASS
        return acts

    def seen_move_before(ev_lines, x):
        for y in ev_lines:
            if y is x: return False
            if y.startswith("|move|"): return True
        return False

    from pikapro import SlotAction as SlotActionCls
    # ---- team preview
    feed_until(tp + 1)
    ses.feed("|request|" + json.dumps(mine.request("teamPreview", username)))
    start = next((k for k, x in enumerate(lines) if x.startswith("|start")), None)
    if start is None or not ses.needs_action: return
    leads = []; later = []
    t_first = next((k for k, x in enumerate(lines) if x.startswith("|turn|1")), len(lines))
    for x in lines[start:t_first]:
        p = x.split("|")
        if len(p) > 4 and p[1] == "switch" and p[2][:2] == me:
            r = mine.row_of(p[2].split(": ", 1)[1]);
            if r is not None and r not in leads: leads.append(r)
    seen_rows = []
    for x in lines[t_first:]:
        p = x.split("|")
        if len(p) > 4 and p[1] == "switch" and p[2][:2] == me:
            r = mine.row_of(p[2].split(": ", 1)[1])
            if r is not None and r not in seen_rows and r not in leads: seen_rows.append(r)
    for side_, sd_ in ((me, mine), (opp, theirs)):                        # the player knew its own four: every mon that appears anywhere in the log, padded to four
        app = []
        for x in lines:
            q = x.split("|")
            if len(q) > 4 and q[1] == "switch" and q[2][:2] == side_:
                r_ = sd_.row_of(q[2].split(": ", 1)[1])
                if r_ is not None and r_ not in app: app.append(r_)
        sd_.padded = len(app) < 4
        if side_ == me: appeared_me = list(app)
        sd_.brought_all = app + [r_ for r_ in range(len(sd_.team)) if r_ not in app][:max(0, 4 - len(app))]
    if PAD_MODE == "drop" and mine.padded:        # only the Pokemon that appeared are listed; the unseen ones stay 'left out' (nothing says which of them the player brought)
        mine.brought_all = mine.brought_all[:len([r_ for r_ in mine.brought_all if r_ in appeared_me])]
    mine.brought = list(mine.brought_all); theirs.brought = list(theirs.brought_all); mine.order = list(mine.brought_all); theirs.order = list(theirs.brought_all)
    obs = ses.obs.copy(); mask = ses.mask.copy()
    yield dict(kind="preview", obs=obs, mask=mask, leads=leads[:2], appeared=seen_rows, turn=0, opp=[-1, -1], acts=[-1, -1], padded=mine.padded, res=win())
    # answer the preview in the session with a consistent order so the rest of the log reads (the leads first, then the appeared, then anything left)
    brought = leads[:2] + [r for r in seen_rows if r not in leads][:2]
    rest = [r for r in range(len(mine.team)) if r not in brought]
    order = (brought + rest)[:4]
    try: ses.choice([int(next(j for j in np.flatnonzero(mask) if _preview_order(space, j) == order))])
    except Exception: pass
    # ---- turns
    j = start
    n_lines = len(lines)
    idx = start
    while idx < n_lines:
        x = lines[idx]; p = x.split("|")
        if PIVOTS and len(p) > 5 and p[1] == "switch" and p[2][:2] == me and "[from]" in "".join(p[5:]) and tp is not None and idx > start:
            # a mid-turn pivot (U-turn, Parting Shot, Eject Button, ...): the player chose the replacement before this line
            feed_until(idx); k = slot_of(p[2]); r = mine.row_of(p[2].split(": ", 1)[1]); r = mine.row_of(p[3]) if r is None else r; need = [kk == k for kk in (0, 1)]
            ses.feed("|request|" + json.dumps(mine.request("forceSwitch", username, need=need)))
            if os.environ.get("HC_DEBUG"): print("PIVOT", turn, p[2], "row", r, "needs", ses.needs_action, ses.request_kind, file=sys.stderr)
            if ses.needs_action and ses.request_kind in ("switch", "force_switch") and r is not None:
                acts = [PASS, PASS]; acts[k] = SW0 + r
                yield dict(kind="replace", obs=ses.obs.copy(), mask=ses.mask.copy(), acts=acts, opp=[-1, -1], turn=turn, padded=mine.padded, pivot=True, res=win())
                try: ses.choice([int(np.flatnonzero(ses.mask)[0])])
                except Exception: pass
        if len(p) > 1 and p[1] in ("move", "cant", "switch", "drag", "-damage", "-heal", "-status", "-curestatus", "faint", "-mega", "detailschange", "-activate", "-enditem", "-item", "-ability"): apply_state(x)
        # decision at `|turn|N`
        if len(p) > 2 and p[1] == "turn":
            turn = int(p[2]); feed_until(idx + 1)
            end = next((k for k in range(idx + 1, n_lines) if lines[k].startswith("|turn|") or lines[k].startswith("|win|") or lines[k].startswith("|upkeep")), n_lines)
            ev = lines[idx + 1:end]
            ses.feed("|request|" + json.dumps(mine.request("move", username)))
            if ses.needs_action and ses.request_kind == "move":
                acts = choice_for(mine, ev, "move"); oacts = choice_for(theirs, ev, "move") if collect_opp else [-1, -1]
                yield dict(kind="move", obs=ses.obs.copy(), mask=ses.mask.copy(), acts=acts, opp=oacts, turn=turn, padded=mine.padded, res=win())
                try: ses.choice([int(np.flatnonzero(ses.mask)[0])])
                except Exception: pass
        # forced replacement after upkeep
        if len(p) > 1 and p[1] == "upkeep":
            feed_until(idx + 1)
            nxt = next((k for k in range(idx + 1, n_lines) if lines[k].startswith("|turn|") or lines[k].startswith("|win|")), n_lines)
            ev = lines[idx + 1:nxt]
            if any(l.startswith("|switch|" + "") and l.split("|")[2][:2] == me for l in ev):
                for l in ev: apply_state(l) if False else None
                # slots needing replacement = fainted active slots
                ses.feed("|request|" + json.dumps(mine.request("forceSwitch", username)))
                if ses.needs_action and ses.request_kind in ("switch", "force_switch"):
                    acts = [-1, -1]
                    for l in ev:
                        q = l.split("|")
                        if len(q) > 3 and q[1] == "switch" and q[2][:2] == me:
                            r = mine.row_of(q[2].split(": ", 1)[1]); acts[slot_of(q[2])] = SW0 + r if r is not None else -1
                    for k in (0, 1):
                        if mine.slot_fainted(k) and acts[k] == -1: acts[k] = -1
                        if not mine.slot_fainted(k) and acts[k] == -1: acts[k] = PASS
                    yield dict(kind="replace", obs=ses.obs.copy(), mask=ses.mask.copy(), acts=acts, opp=[-1, -1], turn=turn, padded=mine.padded, res=win())
                    try: ses.choice([int(np.flatnonzero(ses.mask)[0])])
                    except Exception: pass
        idx += 1
        feed_until(min(idx, n_lines)) if not (len(p) > 2 and p[1] == "turn") else None


def _preview_order(space, j):
    try: return list(space.decode(int(j)).order)
    except Exception: return None
