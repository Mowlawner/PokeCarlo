"""A search policy whose team preview can be forced to one bring and lead pair (lead regret experiments).

`force` is (lead1, lead2, back1, back2) as species names of our team. `force_include` names members the bring must contain:
the scorer picks its best bring among those (by its own bring value) and its own lead. Everything after preview (moves, switches, the designated
Mega among the brought) is the normal search-d1 play."""

from __future__ import annotations

import itertools

from ..dex import to_id
from .greedy import PreviewInfo
from .lablineup import _same
from .search import SearchPolicy


class ForcedSearch(SearchPolicy):
    force: tuple[str, ...] | None = None
    force_bring: tuple[str, ...] | None = None      # four species: the bring is forced, the lead pair is the scorer's own
    force_include: tuple[str, ...] | None = None    # these species are always brought; the rest of the bring and the lead are the scorer's

    def _preview_choice(self, battle, bring):
        order = super()._preview_choice(battle, bring)
        if not self.force and not self.force_bring and not self.force_include:
            return order
        mine = list(battle.team.values())[:self.dex.format.team_size]
        lp = getattr(self, "last_preview", None)
        if self.force_include and not self.force and not self.force_bring:
            must = [next((i for i, p in enumerate(mine) if _same(name, p.species)), None) for name in self.force_include]
            if None in must or not lp or len(lp["names"]) != len(mine):
                return order
            subs = [sb for sb in itertools.combinations(range(len(mine)), min(bring, len(mine))) if all(i in sb for i in must)]
            best = max(subs, key=lambda sb: sum(lp["parts"](sb).values()))
            idx = list(best)
            return self._finish(battle, mine, idx, lp)
        idx = []
        for name in (self.force or self.force_bring):
            hit = next((i for i, p in enumerate(mine) if _same(name, p.species) and i not in idx), None)
            if hit is None:
                return order
            idx.append(hit)
        if self.force:
            return self._finish(battle, mine, idx, None)
        return self._finish(battle, mine, idx, lp)

    def _finish(self, battle, mine, idx, lp):
        """Order a forced bring (the scorer's best lead first when `lp` is given) and designate its Mega."""
        if lp:      # the scorer's best lead pair (singles: lead) for this bring
            pair = max(itertools.combinations(idx, lp.get("lead_size", 2)), key=lambda pr: lp["lead_value"](pr, tuple(idx)))
            idx = list(pair) + [i for i in idx if i not in pair]
        info = self.preview.get(battle.battle_tag)
        if info is not None:
            brought = {to_id(mine[i].species) for i in idx}
            live = {k: v for k, v in info.mega_value.items() if any(k.startswith(b) or b.startswith(k) for b in brought)}
            self.preview[battle.battle_tag] = PreviewInfo(info.mega_value, max(live, key=live.get) if live else None)
        return [i + 1 for i in idx]
