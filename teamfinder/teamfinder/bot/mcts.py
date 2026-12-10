"""Determinized Monte-Carlo tree search over joint actions (doubles), as an analysis tool and a finalist checker.

Each decision runs many iterations from the current position:

1. the root actions are the greedy scorer's top ~8 joint actions per side (`SearchPolicy._root`);
2. an iteration picks one of ours by UCB1 on its win rate and samples the opponent's reply from the softmax of
   their own scorer values (`opp_model="scorer"`, a bot that plays like greedy) or by UCB against us
   (`opp_model="ucb"`, a worst-case opponent);
3. the turn is simulated with *sampled* outcomes (accuracy, one damage roll, Protect), so every iteration is one
   possible game; with `sample_sets=True` the foes' hidden sets are first drawn from the closed-sheet belief
   (determinization), a new draw each iteration;
4. both sides then play greedy (the scorer's softmax pick) for `rollout_depth` more turns, or until a side has
   no Pokemon left. A rollout that is still running at the cap is scored by the static position, squashed to a
   win probability (`win_scale`, set by judgment, not tuned).

The tree is one ply deep (a decoupled bandit at the root); the rest of the game is rollout. Our action is the one with the
best win rate. `iterations` and the wall-clock `budget` are configurable and `stats` reports decisions per second.
"""

from __future__ import annotations

import math
import random
import time
from dataclasses import replace
from types import SimpleNamespace

from poke_env.player import DoubleBattleOrder

from ..calc import mon_from_set
from ..dex import to_id
from .greedy import KO_BONUS
from .search import SearchPolicy, SimState, _Skip

IDLE = SimpleNamespace(kind="pass", move=None, mega=False, switch_to=None, misc=0.0, order=None)


class MCTSPolicy(SearchPolicy):
    name = "mcts"

    def __init__(self, dex, prior, *, seed=None, iterations: int = 100, top_ours: int = 8, top_theirs: int = 8,
                 rollout_depth: int = 4, explore: float = 0.6, opp_model: str = "scorer", budget: float = 30.0,
                 win_scale: float = 0.9, sample_sets: bool = False, rollout: str = "greedy",
                 fakeout_threat: bool = False, **kw):
        assert opp_model in ("scorer", "ucb", "search") and rollout in ("greedy", "search")
        super().__init__(dex, prior, seed=seed, top_ours=top_ours, top_theirs=top_theirs, depth=1, budget=budget, **kw)
        self.iterations, self.rollout_depth, self.explore = iterations, rollout_depth, explore
        self.opp_model, self.win_scale, self.sample_sets = opp_model, win_scale, sample_sets
        self.rollout = rollout                  # "greedy": the scorer plays the rollouts; "search": a depth-1 search does
        self.fakeout_threat = fakeout_threat    # the opponent's Fake Out goes to our biggest threat
        self.sim_rng = random.Random(None if seed is None else seed + 104729)

    # ---------------------------------------------------------------- one decision
    def _search(self, battle, view, t0: float):
        root = self._root(battle, view)
        top_a, top_b, st0, w = root["top_a"], root["top_b"], root["st0"], root["w"]
        w = self._reply_weights(root, w)
        rng = self.sim_rng
        na, nb = len(top_a), len(top_b)
        wins, visits = [0.0] * na, [0] * na
        b_wins, b_visits = [0.0] * nb, [0] * nb         # the opponent's side, for opp_model="ucb"
        done = 0
        for it in range(self.iterations):
            if done >= 4 and time.perf_counter() - t0 > self.budget:
                break
            i = self._ucb(wins, visits, it, rng)
            j = self._ucb(b_wins, b_visits, it, rng) if self.opp_model == "ucb" else \
                rng.choices(range(nb), weights=w)[0]
            s0 = self._determinize(st0, view, rng) if self.sample_sets else st0
            s1, _ = self._step(s0, top_a[i][1], top_b[j][1], rng)
            self.stats.sims += 1
            p = self._rollout(s1, rng)
            wins[i] += p
            visits[i] += 1
            b_wins[j] += 1.0 - p
            b_visits[j] += 1
            done += 1
        self.stats.iters += done
        rows = [((wins[i] + 0.5) / (visits[i] + 1), visits[i], top_a[i][0], top_a[i][1]) for i in range(na)]
        rows.sort(key=lambda r: (-r[0], -r[1]))
        best = rows[0]
        self.last = {"ours": [(wr, n, ab) for wr, n, _, ab in rows], "greedy_value": [(v, ab) for _, _, v, ab in rows],
                     "replies": [(x, v, ab) for x, (v, ab) in zip(w, top_b)], "iterations": done, "st0": st0,
                     "seconds": time.perf_counter() - t0}
        if self.history is not None:
            self.history.append(self.last)
        a, b = best[3]
        if self.trace is not None:
            self._record(battle, view, root["per_slot"], (a, b), best[0], root["weights"], root["threats"],
                         root["probs"])
        return DoubleBattleOrder(a.order, b.order)

    def _ucb(self, wins, visits, total: int, rng) -> int:
        for k, n in enumerate(visits):
            if n == 0:
                return k
        lg = math.log(total + 1)
        return max(range(len(wins)), key=lambda k: wins[k] / visits[k] + self.explore * math.sqrt(lg / visits[k]))

    # ---------------------------------------------------------------- rollouts
    def _rollout(self, s: SimState, rng) -> float:
        """P(we win) from a sampled continuation: greedy for both sides until the end or the depth cap."""
        for _ in range(self.rollout_depth):
            term = self._terminal(s)
            if term is not None:
                return 1.0 if term > 0 else 0.5 if term == 0 else 0.0
            act = self._greedy_action if self.rollout == "greedy" else self._d1_action
            s, _ = self._step(s, act(s, "a"), act(s, "b"), rng)
        term = self._terminal(s)
        if term is not None:
            return 1.0 if term > 0 else 0.5 if term == 0 else 0.0
        return 1.0 / (1.0 + math.exp(-self.win_scale * self._position(s)))

    def _greedy_action(self, s: SimState, side: str):
        v, shim = self._perspective(s, side, switches=True)
        scored = self._joint_scored(shim, v)[0]
        if not scored:
            return (IDLE, IDLE)
        return self._pick(scored)[1]

    def _d1_action(self, s: SimState, side: str):
        """A depth-1 search for `side` (the search-d1 policy's choice): the best expected one-turn value over the
        opponent's scorer-weighted top replies."""
        keep = (self.top_ours, self.top_theirs)
        self.top_ours = self.top_theirs = 5
        try:
            v, shim = self._perspective(s, side, switches=True)
            root = self._root(shim, v)
            vals = []
            for _, (a0, a1) in root["top_a"]:
                tot = 0.0
                for wj, (_, (b0, b1)) in zip(root["w"], root["top_b"]):
                    tot += wj * self._step(root["st0"], (a0, a1), (b0, b1))[1]
                vals.append(tot)
            return root["top_a"][max(range(len(vals)), key=vals.__getitem__)][1]
        except _Skip:
            return self._greedy_action(s, side)
        finally:
            self.top_ours, self.top_theirs = keep

    def _reply_weights(self, root: dict, w: list[float]) -> list[float]:
        """The opponent's reply distribution over its top actions: its scorer's softmax (`w`), or, by `opp_model`,
        the softmax of its expected one-turn value against our scorer-weighted actions (`search`); with
        `fakeout_threat` a Fake Out aimed away from our biggest threat is nearly ruled out."""
        top_a, top_b, st0 = root["top_a"], root["top_b"], root["st0"]
        if self.opp_model == "search":
            best_a = top_a[0][0]
            wa = [math.exp((v - best_a) / self.reply_temp) for v, _ in top_a]
            wa = [x / sum(wa) for x in wa]
            vals = [sum(wa[i] * -self._step(st0, a, b)[1] for i, (_, a) in enumerate(top_a)) for _, b in top_b]
            top = max(vals)
            w = [math.exp((v - top) / self.reply_temp) for v in vals]
            w = [x / sum(w) for x in w]
        if self.fakeout_threat:
            vb, _ = self._perspective(st0, "b")
            threats = self._threats(vb)                   # (j, i): our slot j's best move into their slot i
            danger = {}
            for (j, _i), tp in threats.items():
                danger[j] = danger.get(j, 0.0) + tp[0] + KO_BONUS * tp[1]
            if danger:
                worst = max(danger, key=danger.get)
                w = list(w)
                for k, (_, ab) in enumerate(top_b):
                    for o in ab:
                        if o.kind == "move" and o.move == "fakeout":
                            tgt = getattr(o.order, "move_target", 0) - 1
                            if tgt in danger and tgt != worst:
                                w[k] *= 0.05
                w = [x / sum(w) for x in w]
        return w

    # ---------------------------------------------------------------- hidden sets (closed sheets)
    def _determinize(self, st: SimState, view, rng) -> SimState:
        """A copy of the position in which each foe has a set drawn from the belief (revealed facts kept)."""
        s = st.clone()
        battle = view.battle
        tag = getattr(battle, "battle_tag", None)
        for side in (s.b,):
            side.active = [self._resample(m, tag, side.mega_used) if m else None for m in side.active]
            side.bench = [self._resample(m, tag, side.mega_used) for m in side.bench]
        return s

    def _resample(self, m, tag, mega_used=False):
        g = self.guesser
        poke = getattr(m.poke, "orig", m.poke)
        known = tuple(to_id(x) for x in getattr(poke, "moves", {}) or ())
        item = getattr(poke, "item", None)
        item = item if item not in (None, "unknown_item", "") else None
        ability = getattr(poke, "ability", None) or None
        species = m.set.species
        key = ("mcts", id(self), to_id(species))
        g._beliefs.pop(key, None)
        forme = m.calc.species
        sample = g._sampled(key, forme, species, item, ability, known, mega_used)
        g._beliefs.pop(key, None)
        if sample is None:
            return m
        is_mega = self.dex.get_species(forme)["isMega"]
        calc = mon_from_set(self.dex, sample, mega=is_mega)
        calc.hp, calc.boosts, calc.status = m.calc.cur_hp, dict(m.calc.boosts), m.calc.status
        mega_calc = None
        if m.mega_calc is not None and sample.mega_forme(self.dex):
            mega_calc = mon_from_set(self.dex, sample, mega=True)
            mega_calc.hp, mega_calc.boosts = calc.hp, dict(calc.boosts)
        return replace(m, set=sample, calc=calc, mega_calc=mega_calc,
                       moves=known or tuple(to_id(x) for x in sample.moves))
