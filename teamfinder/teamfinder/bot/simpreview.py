"""Team preview by simulation: the scorer proposes, quick playouts decide.

`SimPreview` takes the scorer's top `top_brings` brings (by its bring score) and, for each, its top `top_leads` lead pairs (by its lead
score), builds the opening position against the opponent's likely bring and lead, plays `sims` sampled playouts of `depth` turns from it
(both sides play the greedy scorer, `MCTSPolicy._rollout`: sampled accuracy/damage/Protect, then a static position evaluation squashed to a win
probability) and picks the candidate with the highest mean win probability. Candidates share their random draws (common random numbers), so
differences between them are not luck of the draw. Ties and the order of the rest keep the scorer's ranking.

The opponent's likely bring: the four foes that are strongest against our six (their matchup = dfn - 0.7 off, mean over our six), led by the two
that are strongest and most likely to start (Fake Out / speed control / Intimidate, `lead.foe_pressure`). All of this uses only the preview
information the scorer already has. Everything after preview is the normal search-d1 play (the policy is a SearchPolicy).

Cost is reported in `self.sim_seconds` / `self.sim_previews`. Off by default: used only by the policy name `search-d1-simprev`."""

from __future__ import annotations

import itertools
import math
import random
import time
from dataclasses import replace

from . import lead as lead_mod
from .forced import ForcedSearch
from .greedy import BattleView
from .mcts import MCTSPolicy
from .search import Side, SimState


class SimPreview(ForcedSearch):
    TOTAL = [0.0, 0]        # class-wide [seconds, previews] spent in the sim stage (cost reporting across policy instances)
    _rollout = MCTSPolicy._rollout
    _greedy_action = MCTSPolicy._greedy_action
    _d1_action = MCTSPolicy._d1_action

    def __init__(self, dex, prior, *, sims: int = 6, sim_depth: int = 5, top_brings: int = 5, top_leads: int = 3, win_scale: float = 0.9,
                 full_games: bool = False, **kw):
        super().__init__(dex, prior, **kw)
        self.full_games = full_games
        self.sims, self.sim_depth, self.top_brings, self.top_leads = sims, sim_depth, top_brings, top_leads
        self.rollout_depth, self.win_scale, self.rollout = sim_depth, win_scale, "greedy"
        self.sim_seconds = 0.0
        self.sim_previews = 0
        self.last_sim: dict | None = None

    def _preview_choice(self, battle, bring):
        order = super()._preview_choice(battle, bring)          # the scorer's pick (kept as the fallback and for the Mega designation)
        lp = getattr(self, "last_preview", None)
        if lp is None or self.sims <= 0 or not self.dex.format.doubles:
            return order
        t0 = time.perf_counter()
        try:
            names = self._sim_choice(battle, lp)
        except Exception:
            import logging
            logging.getLogger(__name__).exception("sim preview failed; scorer pick")
            self.failures += 1
            return order
        finally:
            self.sim_seconds += time.perf_counter() - t0
            SimPreview.TOTAL[0] += time.perf_counter() - t0
            SimPreview.TOTAL[1] += 1
            self.sim_previews += 1
        if names is None:
            return order
        self.force = names
        return ForcedSearch._preview_choice(self, battle, bring)

    def _full_rollout(self, s: SimState, rng) -> float:
        """Play to the end of the game (turn cap `sim_depth`, then the static evaluation): our side plays the real search-d1 policy of this
        instance (`_d1_action`: ally_stay/ally_cost as configured), the foe plays greedy. 1 / 0.5 / 0 at the end."""
        for _ in range(self.sim_depth):
            term = self._terminal(s)
            if term is not None:
                return 1.0 if term > 0 else 0.5 if term == 0 else 0.0
            s, _ = self._step(s, self._d1_action(s, "a"), self._greedy_action(s, "b"), rng)
        term = self._terminal(s)
        if term is not None:
            return 1.0 if term > 0 else 0.5 if term == 0 else 0.0
        return 1.0 / (1.0 + math.exp(-self.win_scale * self._position(s)))

    @staticmethod
    def _full_hp(m):
        """Preview views of the foes carry no HP (0): the playout starts everyone at full health."""
        mc = replace(m.mega_calc, hp=m.mega_calc.max_hp) if m.mega_calc is not None else None
        return replace(m, calc=replace(m.calc, hp=m.calc.max_hp), mega_calc=mc)

    # ------------------------------------------------------------------
    def _sim_choice(self, battle, lp):
        mine = list(battle.team.values())[:self.dex.format.team_size]
        view = BattleView(battle, self.dex, self.guesser, self.own_sets)
        my_views = [self._full_hp(view._own(p, None, can_mega=True)) for p in mine]
        foe_views = [self._full_hp(view._opp(p, None)) for p in battle.teampreview_opponent_team]
        n, m = len(my_views), len(foe_views)
        mat, off, dfn = lp["matchup"], lp["off"], lp["dfn"]
        # candidates: top brings by the scorer's bring score, top lead pairs by its lead score
        brings = sorted(itertools.combinations(range(n), 4), key=lambda S: -sum(lp["parts"](S).values()))[:self.top_brings]
        cands = []
        for S in brings:
            pairs = sorted(itertools.combinations(S, 2), key=lambda pr: -lp["lead_value"](pr, S))[:self.top_leads]
            cands += [(S, pr) for pr in pairs]
        # the opponent's likely bring and lead
        theirs = [sum(dfn[i][j] - 0.7 * off[i][j] for i in range(n)) / n for j in range(m)]
        pressure = lead_mod.foe_pressure(self.dex, foe_views)
        fb = sorted(range(m), key=lambda j: -theirs[j])[:4]
        fl = sorted(fb, key=lambda j: -(theirs[j] + 0.3 * pressure.lead_p[j]))[:2]
        fback = [j for j in fb if j not in fl]
        score, per_sim = {}, {}
        for ci, (S, pr) in enumerate(cands):
            tot, vals = 0.0, []
            for k in range(self.sims):
                rng = random.Random(k)      # the same draws for every candidate: common random numbers
                st = SimState(Side([my_views[i] for i in pr], [my_views[i] for i in S if i not in pr], False, {}),
                              Side([foe_views[j] for j in fl], [foe_views[j] for j in fback], False, {}), {}, {}, 1)
                self._enter_simple(st, "a", st.a.active[0]); self._enter_simple(st, "a", st.a.active[1])
                self._enter_simple(st, "b", st.b.active[0]); self._enter_simple(st, "b", st.b.active[1])
                self._calc_memo = {}
                if getattr(self, 'debug', False) and k == 0 and ci == 0:
                    debug_rollout(self, st.clone(), random.Random(k), self.sim_depth)
                v = self._full_rollout(st, rng) if self.full_games else self._rollout(st, rng)
                tot += v
                vals.append(v)
            score[ci] = tot / self.sims
            per_sim[ci] = vals
        best = max(range(len(cands)), key=lambda c: (round(score[c], 6), -c))     # ties keep the scorer's order (cands are in its ranking order)
        S, pr = cands[best]
        self.last_sim = {"cands": [(S, pr, score[c]) for c, (S, pr) in enumerate(cands)], "pick": cands[best], "theirs": (fl, fback), "per_sim": [per_sim[c] for c in range(len(cands))]}
        names = lp["names"]
        return tuple(names[i] for i in pr) + tuple(names[i] for i in S if i not in pr)


def debug_rollout(pol, st, rng, depth=4):
    """Print each simulated turn (debugging the sim preview)."""
    def show(s):
        f = lambda sd: [(m.set.species, round(m.calc.cur_hp / max(m.calc.max_hp, 1), 2)) if m else None for m in sd.active]
        return f(s.a), f(s.b), [(m.set.species, round(m.calc.cur_hp / max(m.calc.max_hp, 1), 2)) for m in s.a.bench], [(m.set.species, round(m.calc.cur_hp / max(m.calc.max_hp, 1), 2)) for m in s.b.bench]
    print("start", show(st))
    for t in range(depth):
        aa, ab = pol._greedy_action(st, "a"), pol._greedy_action(st, "b")
        print(" acts a", [(x.kind, x.move) for x in aa], "b", [(x.kind, x.move) for x in ab])
        st, r = pol._step(st, aa, ab, rng)
        print(" turn", t + 1, show(st))
