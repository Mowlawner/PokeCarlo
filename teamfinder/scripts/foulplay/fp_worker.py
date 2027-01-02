"""Foul Play worker: one Foul Play bot on the LOCAL Showdown server, driven over stdin/stdout by fp_match.py.

Runs under Foul Play's own venv (vendor/fp/.venv), never the teamfinder venv:
  vendor/fp/.venv/bin/python teamfinder/scripts/foulplay/fp_worker.py USERNAME FORMAT SEARCH_MS [PREVIEW_MS] [LOGFILE]

Protocol (one JSON object per line):
  stdin : {"team": "<Showdown export>"}           -> sets the team, then waits for ONE challenge in FORMAT and plays it
          {"team": ..., "challenge": USER, "seed": S} -> sets the team, challenges USER, reseeds the battle with S, plays it
  stdout: {"ready": true}                          after /utm, before waiting for the challenge
          {"tag": ..., "winner": ..., "decisions": n, "think_s": t, "max_think_s": t, "errors": n, "error_lines": [...]}
          {"crash": "<traceback>"}                 a Python exception inside Foul Play during the battle
Login: the local server runs with --no-security, so the worker sends `/trn NAME,0,` with no assertion. Foul Play's own
login() posts to play.pokemonshowdown.com for a guest assertion; that call is skipped here so nothing touches the public
server. Only ws://localhost:8000 is used.
"""
from __future__ import annotations

import asyncio, faulthandler, hashlib, json, logging, os, signal, sys, time, traceback
from pathlib import Path

FP_DIR = Path(__file__).resolve().parents[3] / "vendor" / "fp" / "foul-play"
sys.path.insert(0, str(FP_DIR))
os.chdir(FP_DIR)

from fp.config import FoulPlayConfig, BotModes, SaveReplay           # noqa: E402
from fp.data.mods.apply_mods import apply_mods                      # noqa: E402
from fp.teams.team_converter import export_to_packed, export_to_dict  # noqa: E402
from fp.websocket_client import PSWebsocketClient                    # noqa: E402
import fp.run_battle as run_battle                                   # noqa: E402
import fp.modes.base as modes_base                                   # noqa: E402

LOCAL_WS = "ws://localhost:8000/showdown/websocket"
faulthandler.register(signal.SIGUSR1, all_threads=True)   # `kill -USR1 PID` dumps every thread's stack to stderr


def emit(obj):
    sys.stdout.write(json.dumps(obj) + "\n")
    sys.stdout.flush()


def configure(username, fmt, search_ms, preview_ms, logfile):
    c = FoulPlayConfig
    c.websocket_uri = LOCAL_WS
    c.username = username
    c.password = None
    c.avatar = None
    c.bot_mode = BotModes.accept_challenge
    c.pokemon_format = fmt
    c.smogon_stats = os.environ.get("FP_SMOGON_STATS") or None
    c.search_time_ms = search_ms
    c.parallelism = 1
    c.team_preview_search_time_ms = preview_ms
    c.team_preview_search_parallelism = 1
    c.search_threads = 1
    c.run_count = 1
    c.team_name = None
    c.team_list = None
    c.user_to_challenge = None
    c.save_replay = SaveReplay.never
    c.room_name = None
    c.log_level = os.environ.get("FP_LOG_LEVEL", "INFO")
    c.log_to_file = False
    root = logging.getLogger()
    root.handlers.clear()
    h = logging.FileHandler(logfile) if logfile else logging.StreamHandler(sys.stderr)
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
    root.addHandler(h)
    root.setLevel(c.log_level)
    for noisy in ("websockets", "urllib3"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    c.stdout_log_handler = h
    c.file_log_handler = None
    apply_mods(c.format_spec)
    apply_md_data_fixes()


def apply_md_data_fixes():
    """FIX 3-5: small Reg M-D data gaps in Foul Play's own data (step 2), checked against Showdown 59d1ddf."""
    from fp.data import pokedex, all_move_json
    from fp.battle.state import Pokemon
    # FIX 3: Heatran-Mega's ability is Water Compaction in Champions (Foul Play's pokedex: Flash Fire / Flame Body)
    if "heatranmega" in pokedex:
        pokedex["heatranmega"]["abilities"] = {"0": "Water Compaction"}
    # FIX 4: Champions Rock Slide is 95% with a 20% flinch (Foul Play: 90% / 30%)
    all_move_json["rockslide"]["accuracy"] = 95
    all_move_json["rockslide"]["secondary"] = {"chance": 20, "volatileStatus": "flinch"}
    # FIX 5: Foul Play looks up <name>mega / megax / megay only, so an unrevealed opposing Garchomp, Lucario or Absol
    # holding a Z stone was never considered as its Mega-Z. Add <name>megaz.
    orig = Pokemon.get_mega_pkmn_info

    def get_mega_pkmn_info(self):
        out = orig(self)
        z = f"{self.name}megaz"
        if z in pokedex and pokedex[z].get("requiredItem"):
            from fp.battle.helpers import normalize_name
            out.append((z, normalize_name(pokedex[z]["requiredItem"])))
        return out
    Pokemon.get_mega_pkmn_info = get_mega_pkmn_info


class Stats:
    def reset(self):
        self.decisions = 0
        self.think = 0.0
        self.max_think = 0.0
        self.errors = []
        self.log = []


STATS = Stats()
STATS.reset()
_orig_pick = modes_base.async_pick_move


async def timed_pick(battle):
    t0 = time.perf_counter()
    try:
        return await _orig_pick(battle)
    finally:
        dt = time.perf_counter() - t0
        if DECISION_LOG and not battle.team_preview:
            write_decision("move", battle, {"think_s": round(dt, 3)})
        STATS.decisions += 1
        STATS.think += dt
        STATS.max_think = max(STATS.max_think, dt)


run_battle.async_pick_move = timed_pick


# --- small fixes to the pinned Foul Play, applied at runtime so vendor/fp stays at the pinned commit -------------------
# FIX 1 (crash): a Mega forme with no entry in the usage file has raw count None; sample_mega_evolution then compares
# None with an int (TypeError at BSS team preview) and random.choices gets a None weight. Missing counts become 1.
from fp.modes.bss import BSSMode                                      # noqa: E402
from fp.modes.base import BattleMode as _BaseMode                      # noqa: E402


def _no_none_counts(fn):
    def wrapped(self, battle, smogon_sets):
        return [(p, info, 1 if c is None else c) for p, info, c in fn(self, battle, smogon_sets)]
    return wrapped


# FIX 2 (hang): sample_pokemon_moveset_with_known_pkmn_set loops `while True` over the remaining moves and accepts one
# with probability `chance`; Smogon's weighted counts include moves at rates ~1e-9, so when only such moves remain the
# loop needs ~1e9 passes (seen as a worker spinning at 100% CPU for minutes). Chances are floored at 0.001, which
# ends the loop in ~1000 passes and changes no move with a usage rate above ~0.4%.
import fp.search.standard_battles as _sb                              # noqa: E402
_orig_adjust = _sb.adjust_probabilities_for_sampling


def _adjust_floored(move_rates, num_moves=4):
    return [(m, max(r, 1e-3)) for m, r in _orig_adjust(move_rates, num_moves)]


_sb.adjust_probabilities_for_sampling = _adjust_floored

for _cls in {BSSMode, _BaseMode}:
    if "opponent_possible_mega_evolutions" in _cls.__dict__:
        _cls.opponent_possible_mega_evolutions = _no_none_counts(_cls.__dict__["opponent_possible_mega_evolutions"])


# --- decision log (Mega audit), off unless FP_DECISION_LOG=<dir>: one JSON line per decision with every sampled search's
# per-option visits and mean score, the option Foul Play picked, the command it sent, and the request's canMegaEvo.
# Team preview gets its own record (kind "preview"). Logging only: no decision changes.
import fp.search.main as _search_main                                  # noqa: E402
import fp.search.bss as _search_bss                                    # noqa: E402
import fp.modes.bss as _modes_bss                                      # noqa: E402

DECISION_LOG = os.environ.get("FP_DECISION_LOG")
_LAST: dict = {}


def _samples(mcts_results):
    out = []
    for res, chance, _ in mcts_results:
        out.append({"total": res.total_visits, "chance": round(chance, 4),
                    "opts": {o.move_choice: [o.visits, round(o.total_score / o.visits, 4) if o.visits else None]
                             for o in res.side_one}})
    return out


def _wrap_select(orig):
    def select(mcts_results):
        choice = orig(mcts_results)
        if DECISION_LOG:
            _LAST["samples"] = _samples(mcts_results)
            _LAST["choice"] = choice
        return choice
    return select


# FIX 6 (Mega audit): Foul Play's search lists "move" and "move-mega" as separate options, so near-equal twins split
# their visits: another option can come out on top although the move family had more visits, and between the twins
# Foul Play picks at random (any option within 75% of the best). Here Foul Play's own pick rule (keep options within 75%
# of the best, sample by share) is applied to move families (a move and its Mega twin) instead. Inside the chosen family
# it Mega Evolves unless the search clearly prefers waiting: the plain move has >= 1.33x the Mega twin's share and a
# mean score at least 0.02 higher (the same threshold the audit uses for "good reason to wait"). Switches and decisions
# with no Mega option are unchanged. FP_MEGA_MERGE=0 turns this off.
import random as _random                                               # noqa: E402

MEGA_MERGE = os.environ.get("FP_MEGA_MERGE", "1") != "0"
_orig_select_main = _search_main.select_move_from_mcts_results


def _mean_score(mcts_results, opt):
    num = den = 0.0
    for res, _, _ in mcts_results:
        for o in res.side_one:
            if o.move_choice == opt and o.visits:
                num += o.total_score; den += o.visits
    return num / den if den else None


def _mega_merged_select(mcts_results):
    pol = {}
    for res, chance, _ in mcts_results:
        for o in res.side_one:
            pol[o.move_choice] = pol.get(o.move_choice, 0.0) + chance * o.visits / res.total_visits
    if not MEGA_MERGE or not any(k.endswith("-mega") for k in pol):
        return _orig_select_main(mcts_results)
    fam = {}
    for k, v in pol.items():
        fam[k.removesuffix("-mega")] = fam.get(k.removesuffix("-mega"), 0.0) + v
    best = max(fam.values())
    cands = [(k, v) for k, v in fam.items() if v >= 0.75 * best]
    family = _random.choices(cands, weights=[v for _, v in cands])[0][0]
    if family + "-mega" not in pol:
        return family
    if family not in pol:
        return family + "-mega"
    p_plain, p_mega = pol[family], pol[family + "-mega"]
    s_plain, s_mega = _mean_score(mcts_results, family), _mean_score(mcts_results, family + "-mega")
    wait = p_plain >= 1.33 * p_mega and s_plain is not None and (s_mega is None or s_plain >= s_mega + 0.02)
    logging.getLogger(__name__).info(f"mega-merge: family {family} p={p_plain:.3f}/{p_mega:.3f} "
                                     f"s={s_plain}/{s_mega} -> {'wait' if wait else 'mega'}")
    return family if wait else family + "-mega"


_search_main.select_move_from_mcts_results = _wrap_select(_mega_merged_select)
_search_bss.select_move_from_mcts_results = _wrap_select(_search_bss.select_move_from_mcts_results)

# FIX 7 (overnight crash, 2 of 8,832 Foul Play games): when an opposing Zoroark's Illusion breaks while it is disguised as
# an already Mega-evolved teammate, Foul Play forgets that the opponent's Mega was revealed. It then samples a second Mega
# onto an unseen Pokemon and marks it revealed. The opponent then has more "revealed" Pokemon than a bring of 3 allows,
# and sample_pkmn_to_remove raises IndexError (random.choices on an empty list). Fallback: only when no unrevealed
# candidate is left, sample from all reserve Pokemon with the same 1/affinity weights. Otherwise Foul Play is unchanged.
# FP_ILLUSION_GUARD=0 turns this off.
_orig_sample_remove = _search_bss.sample_pkmn_to_remove


def _sample_remove_guarded(battler, affinities):
    if any(not p.revealed for p in battler.reserve):
        return _orig_sample_remove(battler, affinities)
    import random as _r
    pool = list(battler.reserve)
    logging.getLogger(__name__).warning(f"illusion-guard: no unrevealed reserve left ({[p.name for p in pool]}); "
                                        "sampling from all reserve Pokemon")
    return _r.choices(pool, weights=[1 / affinities.get(p.name, 1.0) for p in pool], k=1)[0]


if os.environ.get("FP_ILLUSION_GUARD", "1") != "0":
    _search_bss.sample_pkmn_to_remove = _sample_remove_guarded

# FIX 8 (re-check crash, 1 of 7,608 games): after the opponent's Revival Blessing, Foul Play's search for the revive choice
# returned a sample whose options all have 0 visits, and select_move_from_mcts_results divided by zero in its log line
# (avg_score = total_score / visits). Guard: only when a sample has no visited option (or no visits at all), it is left
# out of the pick; if no sample is left, one of the listed options is picked uniformly at random. Decisions where every
# sample has a visited option go to Foul Play's pick unchanged. FP_ZERO_VISIT_GUARD=0 turns this off.
def _informative(res):
    return res.total_visits > 0 and any(o.visits > 0 for o in res.side_one)


def _guard_zero_visits(select):
    def guarded(mcts_results):
        if all(_informative(r) for r, _, _ in mcts_results):
            return select(mcts_results)
        ok = [x for x in mcts_results if _informative(x[0])]
        opts = sorted({o.move_choice for r, _, _ in mcts_results for o in r.side_one})
        logging.getLogger(__name__).warning(f"zero-visit-guard: {len(mcts_results) - len(ok)} of {len(mcts_results)} "
                                            f"samples without a visited option; options {opts}")
        if ok:
            return select(ok)
        if not opts:
            return select(mcts_results)
        return _random.choice(opts)
    return guarded


if os.environ.get("FP_ZERO_VISIT_GUARD", "1") != "0":
    _search_main.select_move_from_mcts_results = _guard_zero_visits(_search_main.select_move_from_mcts_results)
    _search_bss.select_move_from_mcts_results = _guard_zero_visits(_search_bss.select_move_from_mcts_results)
_orig_format = modes_base.format_decision


def _format_logged(battle, decision):
    msg = _orig_format(battle, decision)
    _LAST["message"] = msg[0]
    return msg


modes_base.format_decision = _format_logged


def _pkmn(p):
    return {"name": p.name, "hp": p.hp, "maxhp": p.max_hp, "item": p.item, "ability": p.ability, "mega": p.is_mega,
            "moves": [m.name for m in p.moves]}


def write_decision(kind, battle, extra=None):
    if not DECISION_LOG:
        return
    try:
        req = getattr(battle, "request_json", None) or {}
        active_req = (req.get("active") or [{}])[0] if isinstance(req, dict) else {}
        rec = {"kind": kind, "tag": battle.battle_tag, "turn": battle.turn, "user": FoulPlayConfig.username,
               "can_mega_req": bool(active_req.get("canMegaEvo")), "choice": _LAST.get("choice"),
               "message": _LAST.get("message"), "samples": _LAST.get("samples"),
               "active": _pkmn(battle.user.active) if battle.user.active else None,
               "reserve": [_pkmn(p) for p in battle.user.reserve],
               "opp_active": _pkmn(battle.opponent.active) if battle.opponent.active else None,
               "opp_reserve": [_pkmn(p) for p in battle.opponent.reserve], **(extra or {})}
        with open(Path(DECISION_LOG) / f"{FoulPlayConfig.username}.jsonl", "a") as fh:
            fh.write(json.dumps(rec, default=str) + "\n")
    except Exception:                                                  # noqa: BLE001  never break a game for logging
        logging.getLogger(__name__).exception("decision log failed")
    finally:
        _LAST.clear()


_orig_bss_preview = _modes_bss.bss_team_preview
_orig_bss_state = _search_bss.battle_to_poke_engine_state


def _bss_state_logged(b):
    st = _orig_bss_state(b)
    if DECISION_LOG:
        _LAST.setdefault("preview_states", []).append(st.to_string())
    return st


_search_bss.battle_to_poke_engine_state = _bss_state_logged


def _bss_preview_logged(battle):
    out = _orig_bss_preview(battle)
    if DECISION_LOG:
        _LAST["choice"] = out[0]
        write_decision("preview", battle, {"team": [_pkmn(p) for p in battle.user.reserve],
                                           "opp_team": [p.name for p in battle.opponent.reserve],
                                           "preview_states": _LAST.get("preview_states")})
    return out


_modes_bss.bss_team_preview = _bss_preview_logged


async def main():
    username, fmt, search_ms = sys.argv[1], sys.argv[2], int(sys.argv[3])
    preview_ms = int(sys.argv[4]) if len(sys.argv) > 4 else search_ms
    logfile = sys.argv[5] if len(sys.argv) > 5 else None
    configure(username, fmt, search_ms, preview_ms, logfile)

    ws = await PSWebsocketClient.create(username, None, LOCAL_WS)
    orig_recv = ws.receive_message

    reseed = {"seed": None, "done": set()}

    async def recv():
        msg = await orig_recv()
        for line in msg.split("\n"):
            if line.startswith("|error|"):
                STATS.errors.append(line[:300])
        # Foul Play vs Foul Play (step 5): the challenging worker resets the battle PRNG on the first message of the room,
        # exactly as our poke-env player does (sha256("battle<seed>")), so the same game seed gives the same dice.
        if msg.startswith(">battle-"):
            STATS.log.extend(l for l in msg.split("\n")[1:] if l.startswith("|") and not l.startswith("|request|"))
        if reseed["seed"] is not None and msg.startswith(">battle-"):
            tag = msg.split("\n")[0][1:].strip()
            if tag not in reseed["done"]:
                reseed["done"].add(tag)
                digest = hashlib.sha256(f"battle{reseed['seed']}".encode()).hexdigest()
                await ws.send_message(tag, [f"/editbattle reseed sodium,{digest}"])
        return msg
    ws.receive_message = recv
    await ws.get_id_and_challstr()
    await ws.send_message("", [f"/trn {username},0,"])
    await asyncio.sleep(1)
    FoulPlayConfig.user_id = username
    emit({"login": username})

    loop = asyncio.get_running_loop()
    reader = asyncio.StreamReader()
    await loop.connect_read_pipe(lambda: asyncio.StreamReaderProtocol(reader), sys.stdin)
    while True:
        line = await reader.readline()
        if not line:
            break
        job = json.loads(line)
        team = job["team"]
        await ws.update_team(export_to_packed(team))
        STATS.reset()
        emit({"ready": True})
        try:
            if job.get("challenge"):
                reseed["seed"] = job.get("seed")
                await ws.challenge_user(job["challenge"], fmt)
            else:
                reseed["seed"] = None
                await ws.accept_challenge(fmt, None)
            winner = await run_battle.pokemon_battle(ws, fmt, export_to_dict(team))
            emit({"winner": winner, "decisions": STATS.decisions, "think_s": round(STATS.think, 3),
                  "max_think_s": round(STATS.max_think, 3), "errors": len(STATS.errors), "error_lines": STATS.errors[:5],
                  **({"log": STATS.log} if job.get("want_log") else {})})
        except Exception:
            emit({"crash": traceback.format_exc()[-3000:], "decisions": STATS.decisions,
                  "errors": len(STATS.errors), "error_lines": STATS.errors[:5]})
            return


if __name__ == "__main__":
    asyncio.run(main())
