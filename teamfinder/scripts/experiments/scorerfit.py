"""Policy 'search-d1-fit': the pilot with the bring and lead picked by the weights in data/runs/randchoice/fit.json (or FIT_JSON).

Same features as randchoice_features.py (the current scorer's terms plus frag/minmem/sumoff and pair features); everything after preview is
unchanged search-d1-allystay play. Register with scorerfit.register()."""
import itertools, json, os
from pathlib import Path
from teamfinder import battle
from teamfinder.bot.forced import ForcedSearch
from teamfinder.bot.greedy import GreedyPolicy

FLOOR = 0.5
FIT = Path(os.environ.get("FIT_JSON", "data/runs/randchoice/fit.json"))


class FitSearch(ForcedSearch):
    weights = None

    def _preview_choice(self, battle_, bring):
        if self.weights is None:
            type(self).weights = json.loads(FIT.read_text())
        W = self.weights
        GreedyPolicy._preview_choice(self, battle_, bring)          # fills last_preview (the scorer's own order is discarded)
        lp = self.last_preview
        n, m = len(lp["names"]), len(lp["foes"])
        mat, dfn, off = lp["matchup"], lp["dfn"], lp["off"]
        mem_avg = [sum(mat[i]) / m for i in range(n)]
        mem_frag = [sum(max(0.0, dfn[i][j] - FLOOR) for j in range(m)) / m for i in range(n)]

        def bring_f(S):
            f = dict(lp["parts"](S))
            f["frag"] = sum(mem_frag[i] for i in S); f["minmem"] = min(mem_avg[i] for i in S)
            f["sumoff"] = sum(sum(off[i]) / m for i in S)
            return f
        # features are centred within a matchup when fitting; a constant shift does not change the argmax
        subs = list(itertools.combinations(range(n), 4))
        score = lambda S: sum(w * bring_f(S)[f] for f, w in zip(W["bring_feats"], W["bring_w"]))
        S = max(subs, key=score)

        def lead_f(pr):
            return {"lead_value": lp["lead_value"](pr, S), "pair_avg": sum(mem_avg[i] for i in pr) / 2,
                    "pair_frag": sum(mem_frag[i] for i in pr),
                    "pair_cover": sum(max(mat[pr[0]][j], mat[pr[1]][j]) for j in range(m)) / m}
        lscore = lambda pr: sum(w * lead_f(pr)[f] for f, w in zip(W["lead_feats"], W["lead_w"]))
        pr = max(itertools.combinations(S, 2), key=lscore)
        names = lp["names"]
        self.force = tuple(names[i] for i in pr) + tuple(names[i] for i in S if i not in pr)
        return ForcedSearch._preview_choice(self, battle_, bring)


def register(name="search-d1-fit"):
    battle.POLICIES[name] = lambda ctx, seed=None: FitSearch(ctx.dex, ctx.prior, seed=seed, depth=1, ally_cost=True, ally_stay=True)
    return name
