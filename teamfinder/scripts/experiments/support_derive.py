"""Part 1 of benchmarks/preregistered/singles_support_protocol.md: derive singles support weights from logged games.

  support_derive.py run        # 10 finalists, default bot, singles M-D pool 34 x 10, CRN 2, protocol logs kept
  support_derive.py analyse    # realized value per effect -> weights (prints + data/runs/support_derive_weights.json)

Run at low priority; 2 concurrent battles.
"""
from __future__ import annotations

import asyncio, gzip, json, sys, time
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2])); sys.path.insert(0, str(Path(__file__).resolve().parent))
from teamfinder import battle, pkmnteams, showdown                              # noqa: E402
from teamfinder.dex import to_id                                                # noqa: E402
from teamfinder.evaluate import Evaluator, OpponentPool, ResultCache            # noqa: E402
from teamfinder.formats import get_format                                       # noqa: E402
from teamfinder.teams import TeamFile                                           # noqa: E402
from singles_bring import TEAMS, short                                          # noqa: E402

DIR = Path("data/runs/support_derive")
PILOT = "search-d1-allystay"
GAMES, CRN = 10, 2
MIN_EVENTS = 30
CURRENT = {"fakeout": 0.15, "intimidate": 0.15, "auroraveil": 0.12, "trickroom": 0.15}


def run():
    showdown.ensure_server(); DIR.mkdir(parents=True, exist_ok=True)
    spec = get_format("singles-md"); ctx = battle.policy_context(spec)
    opps = [t for _, _, t in pkmnteams.held_out("singles-md")]; assert len(opps) == 34
    tf = TeamFile.load("my_teams.txt")
    for i, tn in enumerate(TEAMS):
        out = DIR / f"{i}.json.gz"
        if out.exists():
            continue

        async def go():
            ev = Evaluator(spec, ctx, OpponentPool(opps, seed=0), policy=PILOT, opponent_policy=PILOT,
                           games_per_opponent=GAMES, concurrency=2, cache=ResultCache(DIR / f"{i}.sqlite"), crn=CRN)
            runner = await ev._get_runner()
            runner.player_a.tracking.log = {}
            t0 = time.perf_counter()
            await ev.evaluate(tf.get(tn))
            data = {"team": tn, "username": runner.player_a.username, "logs": runner.player_a.tracking.log,
                    "sets": [{"species": s.species, "moves": list(s.moves), "ability": s.ability} for s in tf.get(tn).sets]}
            with gzip.open(out, "wt") as f:
                json.dump(data, f)
            print(f"{short(tn):16} {len(data['logs'])} logs  {time.perf_counter() - t0:.0f}s", flush=True)
        asyncio.run(go())


# ---- log reading ---------------------------------------------------------------------------------------------------

def _side(lg, username):
    pre = username.rsplit(" ", 1)[0]
    return next((m[2] for m in lg if len(m) > 3 and m[1] == "player" and m[3].rsplit(" ", 1)[0] == pre), "p1")


def _hp(s):
    """'123/150' or '0 fnt' or '45/100 par' -> (hp, max) ; max None for a bare faint."""
    a = s.split(" ")[0]
    if "/" not in a:
        return float(a), None
    h, mx = a.split("/")
    return float(h), float(mx.rstrip('gyr'))


def read_game(lg, username, dex, own_species, users):
    """Events of one game from our side's log.

    users: {effect: set of our species ids that have it}. Returns dict with the effects' realized values, d_us / d_foe samples,
    and Trick Room order counts. Only direct damaging hits (a -damage right after a `move` line, no [from]) are counted."""
    me = _side(lg, username)
    other = "p2" if me == "p1" else "p1"
    hp = {}                      # our mon (position id "p1a: Name") -> (hp, max)
    brought = set()
    out = {"fakeout_flinch": 0, "intim_events": 0, "intim_saved": 0.0, "veil_events": 0, "veil_saved": 0.0,
           "tr_events": 0, "d_us": [], "d_foe": [], "tr_turns": 0, "tr_first": 0, "other_turns": 0, "other_first": 0}
    last_move = None             # (actor_side, actor_name, move_id, target_side)
    intim_foes = set()           # foe pokemon names currently Intimidated by us
    veil, tr, tr_any = False, False, False
    turn_first = None            # side of the first move of the current turn
    turn_sides = set()
    first_flinch_pending = None
    foe_active = None
    for m in lg:
        if len(m) < 3:
            continue
        kind = m[1]
        if kind in ("switch", "drag"):
            pos = m[2]
            name = pos.split(": ", 1)[1]
            if pos.startswith(me):
                hp[name] = _hp(m[4]); brought.add(to_id(m[3].split(",")[0]))
            else:
                foe_active = name
                intim_foes.discard(name)
            last_move = None
        elif kind == "turn":
            if len(turn_sides) == 2:
                key = "tr" if tr else "other"
                if tr or not tr_any:
                    out[f"{key}_turns"] += 1
                    out[f"{key}_first"] += turn_first == me
            turn_first, turn_sides = None, set()
            last_move = None
        elif kind == "move":
            actor = m[2]
            side = actor[:2]
            if turn_first is None:
                turn_first = side
            turn_sides.add(side)
            mv = to_id(m[3])
            last_move = (side, actor.split(": ", 1)[1], mv)
        elif kind == "cant" and "flinch" in m[3:] and m[2].startswith(other):
            if last_move and last_move[0] == me and last_move[2] == "fakeout":
                out["fakeout_flinch"] += 1
        elif kind == "-ability" and m[2].startswith(me) and to_id(m[3]) == "intimidate":
            first_flinch_pending = "intimidate"
        elif kind == "-unboost" and m[2].startswith(other):
            if first_flinch_pending == "intimidate" and m[3] == "atk" and m[4] == "1":
                intim_foes.add(m[2].split(": ", 1)[1]); out["intim_events"] += 1
            first_flinch_pending = None
        elif kind == "-sidestart" and m[2].startswith(me) and "Aurora Veil" in m[3]:
            veil = True; out["veil_events"] += 1
        elif kind == "-sideend" and m[2].startswith(me) and "Aurora Veil" in m[3]:
            veil = False
        elif kind == "-fieldstart" and "Trick Room" in m[2]:
            tr_any = True
            tr = bool(last_move and last_move[0] == me)     # only our own Trick Rooms count (a foe's are excluded from both shares)
            out["tr_events"] += tr
        elif kind == "-fieldend" and "Trick Room" in m[2]:
            tr = tr_any = False
        elif kind == "-damage" and not any("[from]" in x for x in m[4:]):
            who = m[2]
            h, mx = _hp(m[3])
            if who.startswith(me):
                name = who.split(": ", 1)[1]
                prev = hp.get(name, (None, None))[0]
                mxh = mx or hp.get(name, (None, None))[1]
                if mx:
                    hp[name] = (h, mx)
                else:
                    hp[name] = (h, mxh)
                if prev is None or not mxh or not last_move or last_move[0] != other:
                    continue
                dmg = (prev - h) / mxh
                if dmg <= 0:
                    continue
                out["d_us"].append(dmg)
                data = dex.moves.get(last_move[2])
                if last_move[1] in intim_foes and data and data["category"] == "Physical":
                    out["intim_saved"] += dmg / 2
                if veil:
                    out["veil_saved"] += dmg
            elif last_move and last_move[0] == me:
                # the foe's percent drop: needs its previous percent
                out.setdefault("_foe_prev", {})
                name = who.split(": ", 1)[1]
                prev = out["_foe_prev"].get(name, 100.0)
                out["d_foe"].append(max(0.0, (prev - h) / 100.0))
        elif kind in ("-heal",) and m[2].startswith(other):
            out.setdefault("_foe_prev", {})[m[2].split(": ", 1)[1]] = _hp(m[3])[0]
        if kind == "-damage" and m[2].startswith(other):
            out.setdefault("_foe_prev", {})[m[2].split(": ", 1)[1]] = _hp(m[3])[0]
        elif kind in ("switch", "drag") and m[2].startswith(other):
            out.setdefault("_foe_prev", {})[m[2].split(": ", 1)[1]] = _hp(m[4])[0]
    out.pop("_foe_prev", None)
    out["brought"] = brought
    return out


def analyse():
    ctx = battle.policy_context(get_format("singles-md"))
    dex = ctx.dex
    tot = defaultdict(float)
    d_us, d_foe = [], []
    per_game = []                 # (effect, value) rows per game with a user brought
    users_games = defaultdict(int)
    tr_both = defaultdict(float)
    for i, tn in enumerate(TEAMS):
        data = json.load(gzip.open(DIR / f"{i}.json.gz", "rt"))
        users = defaultdict(set)
        for s in data["sets"]:
            sp = to_id(s["species"])
            for mv in s["moves"]:
                if to_id(mv) in ("fakeout", "auroraveil", "trickroom"):
                    users[to_id(mv)].add(sp)
            ab = {to_id(s["ability"])}
            if "intimidate" in ab:
                users["intimidate"].add(sp)
        for tag, lg in data["logs"].items():
            g = read_game(lg, data["username"], dex, None, users)
            d_us += g["d_us"]; d_foe += g["d_foe"]
            for eff in users:
                if any(b.startswith(u) or u.startswith(b) for b in g["brought"] for u in users[eff]):
                    users_games[eff] += 1
                    tot[eff + "_games"] += 1
                    for k in ("fakeout_flinch", "intim_events", "intim_saved", "veil_events", "veil_saved", "tr_events",
                              "tr_turns", "tr_first", "other_turns", "other_first"):
                        tot[f"{eff}:{k}"] += g[k]
    du = sum(d_us) / len(d_us); dfoe = sum(d_foe) / len(d_foe)
    lines = [f"d_us (mean fraction of our max HP per direct foe hit) {du:.4f} over {len(d_us)} hits; d_foe {dfoe:.4f} over {len(d_foe)} hits"]
    res = {}
    n = lambda e: tot[e + "_games"]
    v = {
        "fakeout": (tot["fakeout:fakeout_flinch"], tot["fakeout:fakeout_flinch"] * du / max(n("fakeout"), 1)),
        "intimidate": (tot["intimidate:intim_events"], tot["intimidate:intim_saved"] / max(n("intimidate"), 1)),
        "auroraveil": (tot["auroraveil:veil_events"], tot["auroraveil:veil_saved"] / max(n("auroraveil"), 1)),
    }
    f_tr = tot["trickroom:tr_first"] / max(tot["trickroom:tr_turns"], 1)
    f_0 = tot["trickroom:other_first"] / max(tot["trickroom:other_turns"], 1)
    v["trickroom"] = (tot["trickroom:tr_events"], max(0.0, f_tr - f_0) * tot["trickroom:tr_turns"] * dfoe / max(n("trickroom"), 1))
    lines.append(f"trick room: f_tr {f_tr:.3f} ({tot['trickroom:tr_turns']:.0f} turns), f_0 {f_0:.3f} ({tot['trickroom:other_turns']:.0f} turns)")
    for e, (ev, val) in v.items():
        w = min(0.30, max(0.0, round(val, 2))) if ev >= MIN_EVENTS else CURRENT[e]
        res[e] = w
        lines.append(f"{e:11} games with a user brought {n(e):.0f}, events {ev:.0f}, v {val:.4f} -> weight {w:.2f}"
                     f"{'' if ev >= MIN_EVENTS else '  (not enough events: unchanged)'}  (current {CURRENT[e]:.2f})")
    print("\n".join(lines))
    Path("data/runs/support_derive_weights.json").write_text(json.dumps(res))
    Path("data/runs/support_derive_analyse.txt").write_text("\n".join(lines))


if __name__ == "__main__":
    {"run": run, "analyse": analyse}[sys.argv[1]]()
