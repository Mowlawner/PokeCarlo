"""Shallow search over joint actions, built on the greedy scorer.

For each turn (doubles only; singles and forced switches stay greedy):

1. The greedy scorer ranks every joint action for us and, through a mirrored view of the same battle,
   for the opponent. Each side is pruned to its top few (default 5).
2. Every pair (ours, theirs) is simulated one turn with the damage calc: priority and speed order,
   Protect, Follow Me redirection, Helping Hand, Trick Room / Tailwind / screens / weather, setup boosts,
   healing, switches and Mega Evolution. Damage is applied as expected values; each Pokemon carries an
   alive probability so a KO'd attacker does not move.
3. The resulting position is evaluated two turns deep: the greedy scorer's best joint value for us minus
   the opponent's (both one-turn values in the same "one opposing Pokemon's HP" units), discounted.
4. Our action is picked by its expected value over the opponent's pruned replies (weighted by how highly
   the scorer rates them), or by minimax (`mode="minimax"`), with the same softmax as greedy.

Heuristic values the simulator does not model (Perish Song, status, terrain setting, recoil, ...) keep the
scorer's own value for the option, so nothing the greedy bot knew is lost.

`SearchPolicy` falls back to the greedy decision whenever it cannot search (singles, forced switches,
a single candidate, an error, or the time budget), and counts those in `stats`.
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass, field, replace
from types import SimpleNamespace

from poke_env.battle import Field, SideCondition, Weather
from poke_env.battle import DoubleBattle
from poke_env.player import DoubleBattleOrder

from ..calc import SEMI_INVULNERABLE, effective_priority, priority_blocked
from ..dex import to_id
from . import rules
from .rules import self_move_boosts
from .greedy import (TWO_TURN_DELAY, HEAL_FRAC, KO_BONUS, PROTECT_MOVES, REDIRECT, SPREAD_ALL, SPREAD_FOES, SINGLE_TARGET,
                     UNREDIRECTABLE_ABILITIES, UNREDIRECTABLE_MOVES, WEATHER_SETTERS, GreedyPolicy, Option,
                     _accuracy)
from .state import BattleView, MonView

WEATHER_MOVES = {"sunnyday": Weather.SUNNYDAY, "raindance": Weather.RAINDANCE, "sandstorm": Weather.SANDSTORM,
                 "snowscape": Weather.SNOWSCAPE, "chillyreception": Weather.SNOWSCAPE}
WEATHER_ABILITIES = {"drought": Weather.SUNNYDAY, "orichalcumpulse": Weather.SUNNYDAY, "megasol": Weather.SUNNYDAY,
                     "drizzle": Weather.RAINDANCE, "sandstream": Weather.SANDSTORM,
                     "snowwarning": Weather.SNOWSCAPE}
TERRAIN_ABILITIES = {"electricsurge": Field.ELECTRIC_TERRAIN, "hadronengine": Field.ELECTRIC_TERRAIN,
                     "psychicsurge": Field.PSYCHIC_TERRAIN, "grassysurge": Field.GRASSY_TERRAIN,
                     "mistysurge": Field.MISTY_TERRAIN}
TERRAIN_MOVES = {"electricterrain": Field.ELECTRIC_TERRAIN, "psychicterrain": Field.PSYCHIC_TERRAIN,
                 "grassyterrain": Field.GRASSY_TERRAIN, "mistyterrain": Field.MISTY_TERRAIN}
SCREEN_MOVES = {"reflect": SideCondition.REFLECT, "lightscreen": SideCondition.LIGHT_SCREEN,
                "auroraveil": SideCondition.AURORA_VEIL}
WEATHER_TURNS, TR_TURNS, TAILWIND_TURNS, SCREEN_TURNS = 5, 5, 4, 5
# status moves whose effect the simulator applies itself (their heuristic value is not added on top)
MODELED = set(PROTECT_MOVES) | set(REDIRECT) | set(WEATHER_MOVES) | set(TERRAIN_MOVES) | set(SCREEN_MOVES) | set(HEAL_FRAC) | {
    "helpinghand", "tailwind", "trickroom"}
LEAF_CAP = 2.0           # cap on a side's best one-turn value at a leaf: 'a KO is on' matters, how big the combo is does not
TERMINAL = 6.0           # value of having won / lost the battle in the simulation
# Position evaluation (leaf="position"): our features minus theirs. `r` scales the simulated turn's reward; the rest
# weight the change in position. Tuned on 6 of the 12 Battle Lab opponents, see results/2026-12-10-search-bot.md.
POS_WEIGHTS = {"r": 1.0, "hp": 0.5, "alive": 0.8, "speed": 0.4, "screen": 0.2, "boost": 0.15, "status": 0.3}
STATUS_COST = {"slp": 1.0, "frz": 1.0, "par": 0.6, "brn": 0.6, "psn": 0.4, "tox": 0.5}
BOOST_STATS = ("atk", "def", "spa", "spd", "spe")


class SimPoke:
    """The few poke-env Pokemon attributes the scorer reads, for simulated positions."""

    def __init__(self, orig, protect_counter: int = 0, first_turn: bool = False, fainted: bool = False):
        self.orig = getattr(orig, "orig", orig)
        self.species = getattr(orig, "species", "?")
        self.protect_counter = protect_counter
        self.first_turn = first_turn
        self.fainted = fainted
        self.effects = dict(getattr(orig, "effects", {}) or {})
        self.revealed = True
        self.active = True


def _orig(p):
    return getattr(p, "orig", p)


@dataclass
class Side:
    active: list                                  # two MonView | None
    bench: list
    mega_used: bool = False
    sc: dict = field(default_factory=dict)        # SideCondition -> turn it started

    def clone(self) -> "Side":
        return Side(list(self.active), list(self.bench), self.mega_used, dict(self.sc))


@dataclass
class SimState:
    a: Side                                       # us
    b: Side                                       # the opponent
    weather: dict
    fields: dict
    turn: int

    def clone(self) -> "SimState":
        return SimState(self.a.clone(), self.b.clone(), dict(self.weather), dict(self.fields), self.turn)

    @classmethod
    def from_view(cls, view: BattleView, battle) -> "SimState":
        b = view.battle
        fields = dict(b.fields) if hasattr(b.fields, "items") else {f: b.turn for f in b.fields}
        return cls(
            Side(list(view.me), list(view.my_bench), False, dict(b.side_conditions)),
            Side(list(view.opp), list(view.opp_bench), bool(getattr(b, "opponent_used_mega_evolve", False)),
                 dict(b.opponent_side_conditions)),
            dict(b.weather), fields, b.turn)

    def signature(self) -> tuple:
        def mon(m):
            if m is None:
                return None
            c = m.calc
            return (to_id(c.species), round(c.cur_hp / max(c.max_hp, 1) * 20), tuple(sorted(c.boosts.items())),
                    m.poke.protect_counter, bool(m.mega_calc))
        return (tuple(mon(m) for m in self.a.active), tuple(mon(m) for m in self.b.active),
                tuple(sorted(to_id(m.calc.species) + str(round(m.calc.cur_hp / max(m.calc.max_hp, 1) * 10))
                             for m in self.a.bench)),
                tuple(sorted(to_id(m.calc.species) + str(round(m.calc.cur_hp / max(m.calc.max_hp, 1) * 10))
                             for m in self.b.bench)),
                tuple(sorted(map(str, self.fields))), tuple(sorted(map(str, self.weather))),
                tuple(sorted(map(str, self.a.sc))), tuple(sorted(map(str, self.b.sc))), self.a.mega_used,
                self.b.mega_used, self.turn - min([*self.fields.values(), *self.a.sc.values(),
                                                   *self.b.sc.values(), *self.weather.values(), self.turn]))


class SimBattle:
    """A poke-env-battle look-alike for one side of a `SimState`, enough for the scorer to list options."""

    def __init__(self, st: SimState, side: str, dex, switches: bool = True):
        me, op = (st.a, st.b) if side == "a" else (st.b, st.a)
        self.dex = dex
        self.weather, self.fields = st.weather, st.fields
        self.side_conditions, self.opponent_side_conditions = me.sc, op.sc
        self.turn, self.battle_tag = st.turn, "sim"
        self.opponent_used_mega_evolve = op.mega_used
        self.team, self.opponent_team = {}, {}
        self.available_moves = [[SimpleNamespace(id=m) for m in x.moves] if x else [] for x in me.active]
        alive = [m.poke for m in me.bench if not m.poke.fainted]
        self.available_switches = [list(alive), list(alive)] if switches else [[], []]
        self.can_mega_evolve = [bool(x and x.mega_calc and not me.mega_used) for x in me.active]
        self.trapped = [False, False]
        self.force_switch = [False, False]
        self._pokes = [x.poke if x else None for x in me.active]
        self._opp_alive = [x is not None for x in op.active]
        self._ally_alive = [x is not None for x in me.active]

    def get_possible_showdown_targets(self, mv, poke) -> list[int]:
        i = next((k for k, p in enumerate(self._pokes) if p is poke), 0)
        kind = self.dex.moves.get(mv.id, {}).get("target", "self")
        partner = -(2 - i)          # slot 0's partner is -2, slot 1's is -1
        foes = [j + 1 for j, ok in enumerate(self._opp_alive) if ok]
        ally = [partner] if self._ally_alive[1 - i] else []
        if kind in ("normal", "any"):
            return foes + ally
        if kind == "adjacentFoe":
            return foes
        if kind == "adjacentAlly":
            return ally or [0]
        return [0]


DoubleBattle.register(SimBattle)       # the scorer branches on isinstance(battle, DoubleBattle)


@dataclass
class SearchStats:
    decisions: int = 0
    searched: int = 0
    seconds: float = 0.0
    sims: int = 0
    evals: int = 0
    cache_hits: int = 0
    fallbacks: int = 0
    iters: int = 0                 # MCTS iterations

    def line(self) -> str:
        n = max(self.decisions, 1)
        if self.iters:
            return (f"{self.decisions} decisions ({self.searched} searched, {self.fallbacks} fallbacks), "
                    f"{self.decisions / max(self.seconds, 1e-9):.2f} decisions/s ({1000 * self.seconds / n:.0f} ms each), "
                    f"{self.iters / max(self.searched, 1):.0f} iterations per search")
        return (f"{self.decisions} decisions ({self.searched} searched, {self.fallbacks} fallbacks), "
                f"{1000 * self.seconds / n:.0f} ms/decision, {self.sims / max(self.searched, 1):.0f} sims and "
                f"{self.evals / max(self.searched, 1):.1f} leaf evals ({self.cache_hits} cached) per search")


class SearchPolicy(GreedyPolicy):
    name = "search"
    TOTAL = [0.0, 0]        # class-wide [seconds, decisions] spent choosing moves (cost reporting across instances)

    def __init__(self, dex, prior, *, seed=None, top_ours: int = 5, top_theirs: int = 5, depth: int = 2,
                 gamma: float = 0.6, mode: str = "expected", reply_temp: float = 0.25, budget: float = 2.0,
                 leaf_switches: bool = True, leaf: str = "greedy", pos_weights: dict | None = None, **kw):
        super().__init__(dex, prior, seed=seed, **kw)
        assert mode in ("expected", "minimax") and depth in (1, 2) and leaf in ("greedy", "position")
        self.leaf = leaf                          # "greedy": the scorer's best joint value; "position": see _position
        self.pos_weights = {**POS_WEIGHTS, **(pos_weights or {})}
        self.top_ours, self.top_theirs, self.depth = top_ours, top_theirs, depth
        self.leaf_switches = leaf_switches        # list switch options when evaluating a leaf (slower)
        self.gamma, self.mode, self.reply_temp, self.budget = gamma, mode, reply_temp, budget
        self.stats = SearchStats()
        self._calc_memo: dict = {}
        self.history: list | None = None         # set to [] to keep every search (debugging)
        self.last: dict | None = None            # details of the latest search, for tests and logs
        self.last_mega: dict | None = None       # mega_compare: best Mega line vs best plain line of the latest search

    # ------------------------------------------------------------------ policy
    def _choose_doubles(self, battle, view):
        t0 = time.perf_counter()
        self.stats.decisions += 1
        self.last_mega = None
        try:
            if any(battle.force_switch) or sum(1 for m in view.me if m) == 0:
                raise _Skip
            order = self._search(battle, view, t0)
            self.stats.searched += 1
        except _Skip:
            self.stats.fallbacks += 1
            order = super()._choose_doubles(battle, view)
        except Exception:
            import logging
            logging.getLogger(__name__).exception("search failed; greedy fallback")
            self.stats.fallbacks += 1
            self.failures += 1
            order = super()._choose_doubles(battle, view)
        self.stats.seconds += time.perf_counter() - t0
        SearchPolicy.TOTAL[0] += time.perf_counter() - t0
        SearchPolicy.TOTAL[1] += 1
        return order

    # ------------------------------------------------------------------ search
    def _root(self, battle, view: BattleView) -> dict:
        """The pruned joint actions of both sides at the root, shared by the search and MCTS policies."""
        self._calc_memo = {}                       # per decision: stats dicts are rebuilt every turn
        view.shared_cache = self._calc_memo
        self._cmp_ok = False
        scored, per_slot, weights, threats, probs = self._joint_scored(battle, view)
        if len(scored) < 2:
            raise _Skip
        ranked = sorted(scored, key=lambda x: -x[0])
        top_a = ranked[:self.top_ours]
        if self.mega_compare and self._cmp_ok:          # the best line with the Mega and the best without it are both searched
            for want in (True, False):
                if not any((a.mega or b.mega) == want for _, (a, b) in top_a):
                    extra = next((x for x in ranked if (x[1][0].mega or x[1][1].mega) == want), None)
                    if extra is not None:
                        top_a.append(extra)
        for slot in (0, 1):                        # keep the best line that switches each slot, so a switch the scorer
            if not any(ab[slot].kind == "switch" for _, ab in top_a):   # undervalues (a predicted-hit pivot) still gets searched
                extra = next((x for x in ranked if x[1][slot].kind == "switch"), None)
                if extra is not None:
                    top_a.append(extra)
        st0 = SimState.from_view(view, battle)
        vb, sbat = self._perspective(st0, "b")
        scored_b = self._joint_scored(sbat, vb)[0]
        if not scored_b:
            raise _Skip
        top_b = sorted(scored_b, key=lambda x: -x[0])[:self.top_theirs]
        best_b = top_b[0][0]
        w = [math.exp((v - best_b) / self.reply_temp) for v, _ in top_b]
        tot = sum(w)
        return {"per_slot": per_slot, "weights": weights, "threats": threats, "probs": probs, "top_a": top_a,
                "st0": st0, "top_b": top_b, "w": [x / tot for x in w]}

    def _search(self, battle, view: BattleView, t0: float):
        root = self._root(battle, view)
        per_slot, weights, threats, probs = root["per_slot"], root["weights"], root["threats"], root["probs"]
        top_a, st0, top_b, w = root["top_a"], root["st0"], root["top_b"], root["w"]
        cache: dict = {}
        values = []
        rows = []
        pos0 = self._position(st0) if self.leaf == "position" else 0.0
        for va, (a0, a1) in top_a:
            outcomes = []
            for (vbv, (b0, b1)) in top_b:
                s1, r = self._step(st0, (a0, a1), (b0, b1))
                self.stats.sims += 1
                if self.leaf == "position":
                    term = self._terminal(s1)
                    outcomes.append(self.pos_weights["r"] * r + (term if term is not None
                                                                  else self._position(s1) - pos0))
                    continue
                v2 = 0.0
                if self.depth >= 2 and time.perf_counter() - t0 < self.budget:
                    v2 = self._leaf(s1, cache)
                outcomes.append(r + self.gamma * v2)
            rows.append(outcomes)
            if self.mode == "minimax":
                values.append(min(outcomes))
            else:
                values.append(sum(x * o for x, o in zip(w, outcomes)))
        order_idx = sorted(range(len(top_a)), key=lambda i: -values[i])
        full_idx = list(order_idx)
        self.last_mega = None
        if self.mega_compare and self._cmp_ok:
            mega_i = [i for i in order_idx if top_a[i][1][0].mega or top_a[i][1][1].mega]
            wait_i = [i for i in order_idx if i not in mega_i]
            if mega_i and wait_i:       # Mega only when its best line scores better (ties and near-ties go to the Mega)
                vm, vw = values[mega_i[0]], values[wait_i[0]]
                wait = vw > vm + self.mega_margin
                order_idx = wait_i if wait else mega_i
                self.last_mega = {"mega": vm, "wait": vw, "waited": wait}
        pick = self._pick([(values[i], top_a[i][1]) for i in order_idx])
        best_v, (a, b) = pick
        self.last = {"ours": [(values[i], top_a[i][0], top_a[i][1]) for i in (full_idx if self.mega_compare else order_idx)],
                     "replies": [(x, v, ab) for x, (v, ab) in zip(w, top_b)], "rows": rows, "st0": st0}
        if self.history is not None:
            self.history.append(self.last)
        if self.trace is not None:
            self._record(battle, view, per_slot, (a, b), best_v, weights, threats, probs)
            greedy_pick = top_a[0][1]
            if greedy_pick[0] is not a or greedy_pick[1] is not b:
                self.trace.append("    search overrode greedy's choice")
        return DoubleBattleOrder(a.order, b.order)

    def _leaf(self, s1: SimState, cache: dict) -> float:
        if self._terminal(s1) is not None:
            return self._terminal(s1)
        key = s1.signature()
        hit = cache.get(key)
        if hit is not None:
            self.stats.cache_hits += 1
            return hit
        self.stats.evals += 1
        best = []
        for side in ("a", "b"):
            v, shim = self._perspective(s1, side, switches=self.leaf_switches)
            sc = self._joint_scored(shim, v)[0]
            best.append(min(LEAF_CAP, max((x[0] for x in sc), default=0.0)))
        cache[key] = best[0] - best[1]
        return cache[key]

    def _position(self, s: SimState) -> float:
        """Static evaluation of a position for us (side a) minus them: HP fraction and Pokemon left, turns left on
        Tailwind / Trick Room (whichever favours the side) and screens, stat stages and status. No calcs, so it is
        far cheaper than the scorer-based leaf."""
        w = self.pos_weights
        tr_left = 0.0
        if Field.TRICK_ROOM in s.fields:
            tr_left = max(0.0, (TR_TURNS - (s.turn - s.fields[Field.TRICK_ROOM])) / TR_TURNS)

        def stage_spe(m) -> float:
            b = m.calc.boosts.get("spe", 0)
            return m.calc.stats["spe"] * ((2 + b) / 2 if b >= 0 else 2 / (2 - b))

        def feats(side: Side) -> dict:
            mons = [m for m in side.active if m and m.calc.cur_hp > 0]
            mons += [m for m in side.bench if not m.poke.fainted and m.calc.cur_hp > 0]
            tw = side.sc.get(SideCondition.TAILWIND)
            screens = sum(max(0.0, (SCREEN_TURNS - (s.turn - st)) / SCREEN_TURNS)
                          for c, st in side.sc.items() if c in SCREEN_MOVES.values())
            actives = [m for m in side.active if m and m.calc.cur_hp > 0]
            return {
                "hp": sum(m.calc.cur_hp / max(m.calc.max_hp, 1) for m in mons),
                "alive": float(len(mons)),
                "screen": screens,
                "tw": 0.0 if tw is None else max(0.0, (TAILWIND_TURNS - (s.turn - tw)) / TAILWIND_TURNS),
                "boost": sum(max(-6, min(6, sum(m.calc.boosts.get(k, 0) for k in BOOST_STATS))) for m in actives),
                "status": sum(STATUS_COST.get(m.calc.status, 0.0) for m in mons),
                "spe": sum(stage_spe(m) for m in actives) / len(actives) if actives else 0.0,
            }

        fa, fb = feats(s.a), feats(s.b)
        speed = fa["tw"] - fb["tw"]
        if tr_left and fa["spe"] and fb["spe"]:
            speed += tr_left * (1.0 if fa["spe"] < fb["spe"] else -1.0)       # Trick Room helps the slower side
        return (w["hp"] * (fa["hp"] - fb["hp"]) + w["alive"] * (fa["alive"] - fb["alive"]) + w["speed"] * speed
                + w["screen"] * (fa["screen"] - fb["screen"]) + w["boost"] * (fa["boost"] - fb["boost"])
                - w["status"] * (fa["status"] - fb["status"]))

    @staticmethod
    def _terminal(s: SimState) -> float | None:
        a_dead = not any(s.a.active) and not any(not m.poke.fainted for m in s.a.bench)
        b_dead = not any(s.b.active) and not any(not m.poke.fainted for m in s.b.bench)
        if a_dead and b_dead:
            return 0.0
        return -TERMINAL if a_dead else (TERMINAL if b_dead else None)

    # ------------------------------------------------------------------ views
    def _perspective(self, st: SimState, side: str, switches: bool = True):
        me, op = (st.a, st.b) if side == "a" else (st.b, st.a)
        shim = SimBattle(st, side, self.dex, switches)
        v = BattleView(shim, self.dex, self.guesser, {})
        v.shared_cache = self._calc_memo
        v.me = [replace(m, mine=True, slot=i) if m else None for i, m in enumerate(me.active)]
        v.opp = [replace(m, mine=False, slot=i) if m else None for i, m in enumerate(op.active)]
        v.my_bench = [replace(m, mine=True, slot=None) for m in me.bench if not m.poke.fainted]
        v.opp_bench = [replace(m, mine=False, slot=None) for m in op.bench if not m.poke.fainted]
        for m in [*v.me, *v.opp, *v.my_bench, *v.opp_bench]:
            if m:
                v._speeds(m, m.mine)
        return v, shim

    # ------------------------------------------------------------------ one simulated turn
    def _step(self, st: SimState, acts_a, acts_b, rng=None):
        """Apply one turn of joint actions; returns (new SimState, reward for us in HP-fraction units).

        Without `rng` damage, accuracy and Protect are expected values (probability masses). With a
        `random.Random` they are sampled (one damage roll, hit or miss, Protect works or not), so a simulation is
        one possible game, which Monte-Carlo rollouts need."""
        dex = self.dex
        s = st.clone()
        V, _ = self._perspective(s, "a")             # a-side mons mine=True, b-side mine=False
        sides = {"a": s.a, "b": s.b}
        cur = {("a", 0): V.me[0], ("a", 1): V.me[1], ("b", 0): V.opp[0], ("b", 1): V.opp[1]}
        acts = {("a", 0): acts_a[0], ("a", 1): acts_a[1], ("b", 0): acts_b[0], ("b", 1): acts_b[1]}
        hp = {k: float(m.calc.cur_hp) if m else 0.0 for k, m in cur.items()}
        hp0 = dict(hp)
        mx = {k: float(m.calc.max_hp) if m else 1.0 for k, m in cur.items()}
        alive = {k: 1.0 if m else 0.0 for k, m in cur.items()}
        boosts = {k: dict(m.calc.boosts) if m else {} for k, m in cur.items()}
        prot = {k: 0.0 for k in cur}
        popped = {k: 0.0 for k in cur}      # P(Disguise already popped this turn), for intact-Disguise Mimikyu
        helped = {k: False for k in cur}
        redirect: dict[str, tuple[int, float] | None] = {"a": None, "b": None}
        stalled = set()
        r_delta = [0.0]
        flinch = {k: 0.0 for k in cur}              # P(this slot is flinched before it moves)
        fresh = set()                                # entered this turn
        r = 0.0

        def bump(key, stat, n):
            old = boosts[key].get(stat, 0)
            boosts[key][stat] = max(-6, min(6, old + n))

        def refresh(key):
            m = cur[key]
            if m is not None:
                c = replace(m.calc, boosts={k: v for k, v in boosts[key].items() if v}, hp=max(0, round(hp[key])))
                cur[key] = replace(m, calc=c)
                V._speeds(cur[key], cur[key].mine)

        def enter(key):
            """Entry effects of the mon now in `key` (weather / terrain setters, Intimidate)."""
            m = cur[key]
            ab = m.calc.ability
            if ab in WEATHER_ABILITIES:
                s.weather = {WEATHER_ABILITIES[ab]: s.turn}
            if ab in TERRAIN_ABILITIES:
                s.fields = {f: t for f, t in s.fields.items() if f not in TERRAIN_ABILITIES.values()}
                s.fields[TERRAIN_ABILITIES[ab]] = s.turn
            if ab == "intimidate":
                other = "b" if key[0] == "a" else "a"
                for j in (0, 1):
                    ok = (other, j)
                    if cur[ok] is not None:
                        for stat, n in rules.intimidate_boosts(cur[ok].calc.ability).items():
                            bump(ok, stat, n)
                        refresh(ok)

        # ---- switches
        def swap_in(key, idx) -> None:
            side = sides[key[0]]
            out = cur[key]
            incoming = side.bench[idx]
            if out is not None:
                outc = replace(out.calc, boosts={}, hp=max(0, round(hp[key])))
                side.bench[idx] = replace(out, calc=outc, slot=None, poke=SimPoke(out.poke, 0, True))
            else:
                side.bench.pop(idx)
            cur[key] = replace(incoming, slot=key[1], mine=(key[0] == "a"), poke=SimPoke(incoming.poke, 0, True))
            hp[key], mx[key] = float(cur[key].calc.cur_hp), float(cur[key].calc.max_hp)
            hp0[key] = hp[key]
            boosts[key] = dict(cur[key].calc.boosts)
            alive[key] = 1.0
            prot[key] = 0.0
            V._speeds(cur[key], cur[key].mine)
            fresh.add(key)

        for key, o in acts.items():
            if o.kind != "switch":
                continue
            side = sides[key[0]]
            idx = next((i for i, m in enumerate(side.bench) if _orig(m.poke) is _orig(o.switch_to)), None)
            if idx is None:
                continue
            out = cur[key]
            swap_in(key, idx)
            r += (o.misc if (out is not None and getattr(out.poke, "effects", None)) else -self.switch_cost) * (1 if key[0] == "a" else -1)
        for key in list(fresh):
            enter(key)

        def pivot(key, p: float) -> None:
            """U-turn / Volt Switch / Flip Turn / Parting Shot: the user leaves for its healthiest bench mon."""
            side = sides[key[0]]
            if p < 0.5 or alive[key] < 0.5 or cur[key] is None:
                return
            cands = [(i, m) for i, m in enumerate(side.bench) if not m.poke.fainted and m.calc.cur_hp > 0]
            if not cands:
                return
            idx = max(cands, key=lambda im: im[1].calc.cur_hp / max(im[1].calc.max_hp, 1))[0]
            loss = (hp0[key] - max(hp[key], 0.0)) / mx[key] + KO_BONUS * (1 - alive[key])
            r_delta[0] += loss if key[0] == "b" else -loss
            swap_in(key, idx)
            r_delta[0] += -self.switch_cost * 0.5 * (1 if key[0] == "a" else -1)
            enter(key)

        # ---- Mega Evolution
        for key, o in acts.items():
            m = cur[key]
            if o.kind == "move" and o.mega and m is not None and m.mega_calc is not None:
                side = sides[key[0]]
                mc = replace(m.mega_calc, hp=max(0, round(hp[key])), boosts=dict(boosts[key]))
                cur[key] = replace(m, calc=mc, mega_calc=None)
                side.mega_used = True
                V._speeds(cur[key], cur[key].mine)
                for k2 in cur:
                    if k2[0] == key[0] and k2 != key and cur[k2] is not None and cur[k2].mega_calc is not None:
                        cur[k2] = replace(cur[k2], mega_calc=None)
                side.bench = [replace(b, mega_calc=None) for b in side.bench]
                enter(key)

        # ---- order the moves
        field_ = V.field_against(cur[("b", 0)] or cur[("b", 1)] or cur[("a", 0)] or cur[("a", 1)])
        queue = []
        for key, o in acts.items():
            m = cur[key]
            if o.kind != "move" or m is None:
                continue
            data = dex.moves.get(o.move)
            if data is None:
                continue
            prio = effective_priority(data, m.calc, field_)
            if data["category"] == "Status" and m.calc.ability == "prankster":
                prio += 1
            speed = m.spe
            queue.append((-prio, speed if V.trick_room else -speed, key, o, data))
        queue.sort(key=lambda x: (x[0], x[1]))

        # ---- execute
        for _, _, key, o, data in queue:
            m = cur[key]
            pa = alive[key] * (1 - flinch[key])
            if m is None or pa < 0.03:
                continue
            side_x, slot_x = key
            side_y = "b" if side_x == "a" else "a"
            sign = 1.0 if side_x == "a" else -1.0
            mid = data["id"]
            cat = data["category"]
            target = o.order.move_target if hasattr(o.order, "move_target") else 0
            mc = m.calc
            striking = bool(mc.invuln)          # the second turn of a two-turn move: it attacks now
            if mc.invuln or mc.glaive_rush:     # both end when the Pokemon moves
                cur[key] = m = replace(m, calc=replace(mc, invuln="", glaive_rush=False))
                mc = m.calc
            if mid in PROTECT_MOVES or data.get("stallingMove"):
                p_ok = pa * (1 / 3) ** getattr(m.poke, "protect_counter", 0)
                prot[key] = p_ok if rng is None else float(rng.random() < p_ok)
                stalled.add(key)
                continue
            if cat == "Status":
                self._status_effect(s, V, cur, hp, mx, boosts, helped, redirect, key, m, o, data, pa, refresh)
                if mid == "partingshot":
                    t = (side_y, target - 1) if target > 0 else next(((side_y, j) for j in (0, 1) if cur[(side_y, j)]), None)
                    if self.ally_cost and target < 0:             # aimed at the partner: its stats drop, not a foe's
                        t = (side_x, 1 - slot_x)
                    if t is not None and cur.get(t) is not None:
                        drops = {"atk": -1, "spa": -1}
                        for stat, n in {**drops, **rules.stat_drop_reaction(cur[t].calc.ability, drops)}.items():
                            bump(t, stat, n)
                        refresh(t)
                    pivot(key, pa)
                if mid not in MODELED and not (data.get("boosts") and data["target"] == "self"):
                    r += sign * o.misc
                continue
            # --- damaging move
            kind = data["target"]
            if kind in SPREAD_FOES | SPREAD_ALL:
                tgts = [(side_y, j) for j in (0, 1) if cur[(side_y, j)] is not None]
                if kind in SPREAD_ALL and cur[(side_x, 1 - slot_x)] is not None:
                    tgts.append((side_x, 1 - slot_x))
                spread = len(tgts) > 1
                weighted = [(t, 1.0) for t in tgts]
            else:
                spread = False
                if target > 0:
                    t = (side_y, target - 1)
                elif target < 0:
                    t = (side_x, -target - 1)
                else:
                    t = next(((side_y, j) for j in (0, 1) if cur[(side_y, j)] is not None), None)
                if t is None or cur.get(t) is None:
                    continue
                weighted = [(t, 1.0)]
                rd = redirect[t[0]] if t[0] == side_y else None
                if (rd and kind in SINGLE_TARGET and rd[0] != t[1] and cur[(side_y, rd[0])] is not None
                        and mid not in UNREDIRECTABLE_MOVES and mc.ability not in UNREDIRECTABLE_ABILITIES):
                    weighted = [(t, 1 - rd[1]), ((side_y, rd[0]), rd[1])]
                    if rng is not None:
                        weighted = [(rng.choices([w[0] for w in weighted], weights=[w[1] for w in weighted])[0], 1.0)]
            charge = mid in SEMI_INVULNERABLE and not striking and mc.item != "powerherb"
            if charge:      # charge turn: the hit lands next turn (expected, discounted); the user is out of reach meanwhile
                weighted = [(t, wt * TWO_TURN_DELAY) for t, wt in weighted]
            acc = _accuracy(data, mc, V)
            landed = 0.0
            for t, wt in weighted:
                tm = cur[t]
                if tm is None or alive[t] < 0.03 or wt <= 0:
                    continue
                side_abilities = [x.calc.ability for kk, x in cur.items() if x is not None and kk[0] == t[0]]
                if priority_blocked(data, mc, tm.calc, side_abilities, V.field_against(tm)):
                    continue
                disg = tm.disguise_up
                res = V.dmg(m, tm.busted() if (disg and popped[t] >= 0.5) else tm, mid, spread=spread, helping=helped[key])
                if not res.rolls:
                    continue
                p_prot = 0.0 if mid == "feint" else prot[t]
                before = max(hp[t], 1.0)
                if res.disguised:       # the first hit only pops Disguise (1/8 HP); later hits this turn land in full
                    n = res.expected_hits if res.expected_hits > 1 else 1.0
                    bres = V.dmg(m, tm.busted(), mid, spread=spread, helping=helped[key]) if n > 1 else None
                    chip = max(1.0, mx[t] / 8) + (bres.mean * (n - 1) / n if bres is not None and bres.rolls else 0.0)
                    eff = pa * acc * wt * (1 - p_prot) if rng is None else (
                        1.0 if (pa > 0.5 and rng.random() < acc * wt * (1 - p_prot)) else 0.0)
                    popped[t] = popped[t] + (1 - popped[t]) * eff
                    dmg = min(before, chip) * eff
                    hp[t] -= dmg
                    continue
                if rng is None:
                    eff = pa * acc * wt * (1 - p_prot)
                    dmg = min(before, res.mean) * eff
                    pko = res.ko_chance(max(1, round(before))) * eff
                else:                           # one sampled outcome: it lands or not, with one damage roll
                    eff = 1.0 if (pa > 0.5 and rng.random() < acc * wt * (1 - p_prot)) else 0.0
                    dmg = min(before, rng.choice(res.rolls) * res.expected_hits) * eff
                    pko = 1.0 if (eff and dmg >= before - 1e-9) else 0.0
                hp[t] -= dmg
                if res.pb_popped:       # Parental Bond: hit 1 popped Disguise, hit 2 landed
                    popped[t] = popped[t] + (1 - popped[t]) * eff
                landed = max(landed, eff)
                if (mid == "fakeout" and tm.calc.ability not in ("innerfocus", "shielddust", "steadfast")
                        and tm.calc.item != "covertcloak"):
                    flinch[t] = max(flinch[t], eff)
                alive[t] *= 1 - pko
                if data.get("drain"):
                    hp[key] = min(mx[key], hp[key] + dmg * data["drain"][0] / data["drain"][1])
            if pa >= 0.5 and (charge or mid == "glaiverush"):
                cur[key] = replace(cur[key], calc=replace(cur[key].calc, invuln=SEMI_INVULNERABLE[mid] if charge else "",
                                                          glaive_rush=(mid == "glaiverush")))
            # a Contrary user's own stat changes from its attack (Leaf Storm: +2 SpA). Other users keep the scorer's flat cost for
            # self-lowering attacks (simulating those drops for everyone would be a separate change to the bot)
            self_boosts = self_move_boosts(data, mc.ability) if mc.ability == "contrary" else {}
            if self_boosts and landed >= 0.5:
                for stat, n in self_boosts.items():
                    bump(key, stat, n)
                refresh(key)
            misc = o.misc - o.sim_dup
            extra = min(misc, 0.0) if mid == "fakeout" else misc
            if o.beatup_ally:                    # the hits land only if the partner does not Protect
                extra *= 1 - prot.get((side_x, 1 - slot_x), 0.0)
            r += sign * extra   # extras the scorer prices; the flinch is simulated
            if data.get("selfSwitch") is True:
                pivot(key, pa)

        r += r_delta[0]
        # ---- end of turn: HP lost (healing counts as negative) and KO mass, then write back
        for key, m in cur.items():
            if m is not None:
                loss = (hp0[key] - max(hp[key], 0.0)) / mx[key] + KO_BONUS * (1 - alive[key])
                r += loss if key[0] == "b" else -loss
        for key, m in cur.items():
            if m is None:
                continue
            if hp[key] < 0.5 or alive[key] < 0.5:
                hp[key] = 0.0
            hp_new = max(0, round(hp[key]))
            c = replace(m.calc, boosts={k: v for k, v in boosts[key].items() if v}, hp=hp_new)
            poke = SimPoke(m.poke, (getattr(m.poke, "protect_counter", 0) + 1) if key in stalled else 0,
                           key in fresh, hp_new <= 0)
            cur[key] = replace(m, calc=c, poke=poke, hp_frac=hp_new / max(c.max_hp, 1))
        new = {"a": [None, None], "b": [None, None]}
        for key, m in cur.items():
            if m is None:
                continue
            if m.poke.fainted:
                continue
            new[key[0]][key[1]] = m
        s.a.active, s.b.active = new["a"], new["b"]
        s.turn += 1
        self._expire(s)
        promoted = []
        for side_name, side in (("a", s.a), ("b", s.b)):
            for j in (0, 1):
                if side.active[j] is None:
                    cand = next((i for i, b in enumerate(side.bench) if not b.poke.fainted), None)
                    if cand is not None:
                        inc = side.bench.pop(cand)
                        side.active[j] = replace(inc, slot=j, mine=(side_name == "a"), poke=SimPoke(inc.poke, 0, True))
                        promoted.append((side_name, j))
        for side_name, j in promoted:         # entry abilities of the replacements (Intimidate, weather)
            side = s.a if side_name == "a" else s.b
            self._enter_simple(s, side_name, side.active[j])
        return s, r

    def _enter_simple(self, s: SimState, side_name: str, m: MonView) -> None:
        ab = m.calc.ability
        if ab in WEATHER_ABILITIES:
            s.weather = {WEATHER_ABILITIES[ab]: s.turn}
        if ab in TERRAIN_ABILITIES:
            s.fields = {f: t for f, t in s.fields.items() if f not in TERRAIN_ABILITIES.values()}
            s.fields[TERRAIN_ABILITIES[ab]] = s.turn
        if ab == "intimidate":
            foe = s.b if side_name == "a" else s.a
            for j, f in enumerate(foe.active):
                if f is not None:
                    bo = dict(f.calc.boosts)
                    for stat, n in rules.intimidate_boosts(f.calc.ability).items():
                        bo[stat] = max(-6, min(6, bo.get(stat, 0) + n))
                    foe.active[j] = replace(f, calc=replace(f.calc, boosts=bo))

    def _expire(self, s: SimState) -> None:
        t = s.turn
        s.fields = {f: st for f, st in s.fields.items() if not (f == Field.TRICK_ROOM and t >= st + TR_TURNS)}
        s.weather = {w: st for w, st in s.weather.items() if t < st + WEATHER_TURNS}
        for side in (s.a, s.b):
            side.sc = {c: st for c, st in side.sc.items()
                       if not (c == SideCondition.TAILWIND and t >= st + TAILWIND_TURNS)
                       and not (c in SCREEN_MOVES.values() and t >= st + SCREEN_TURNS)}

    def _status_effect(self, s, V, cur, hp, mx, boosts, helped, redirect, key, m, o, data, pa, refresh) -> None:
        mid = data["id"]
        side_x, slot_x = key
        side = s.a if side_x == "a" else s.b
        if mid in REDIRECT:
            redirect[side_x] = (slot_x, pa)
        elif mid == "helpinghand":
            helped[(side_x, 1 - slot_x)] = pa > 0.5
        elif mid == "tailwind":
            side.sc.setdefault(SideCondition.TAILWIND, s.turn)
        elif mid == "trickroom":
            if Field.TRICK_ROOM in s.fields:
                s.fields.pop(Field.TRICK_ROOM)
            else:
                s.fields[Field.TRICK_ROOM] = s.turn
        elif mid in SCREEN_MOVES:
            side.sc.setdefault(SCREEN_MOVES[mid], s.turn)
        elif mid in WEATHER_MOVES:
            s.weather = {WEATHER_MOVES[mid]: s.turn}
        elif mid in TERRAIN_MOVES:
            s.fields = {f: t for f, t in s.fields.items() if f not in TERRAIN_MOVES.values()}
            s.fields[TERRAIN_MOVES[mid]] = s.turn
        elif mid in HEAL_FRAC:
            hp[key] = min(mx[key], hp[key] + HEAL_FRAC[mid] * mx[key] * pa)
        elif data.get("boosts") and data.get("target") == "self":
            for stat, n in rules.contrary_boosts(data["boosts"], m.calc.ability).items():
                old = boosts[key].get(stat, 0)
                boosts[key][stat] = max(-6, min(6, old + n))
            refresh(key)


class _Skip(Exception):
    """Not a searchable decision: use the greedy choice."""
