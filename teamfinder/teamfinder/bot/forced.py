"""A search policy whose team preview can be forced to one bring and lead pair (lead regret experiments).

`force` is (lead1, lead2, back1, back2) as species names of our team. Everything after preview (moves, switches, the designated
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

    def _preview_choice(self, battle, bring):
        order = super()._preview_choice(battle, bring)
        if not self.force and not self.force_bring:
            return order
        mine = list(battle.team.values())[:self.dex.format.team_size]
        idx = []
        for name in (self.force or self.force_bring):
            hit = next((i for i, p in enumerate(mine) if _same(name, p.species) and i not in idx), None)
            if hit is None:
                return order
            idx.append(hit)
        if not self.force and getattr(self, "last_preview", None):      # the scorer's best lead pair for this bring
            lp = self.last_preview
            pair = max(itertools.combinations(idx, lp.get("lead_size", 2)), key=lambda pr: lp["lead_value"](pr, tuple(idx)))
            idx = list(pair) + [i for i in idx if i not in pair]
        info = self.preview.get(battle.battle_tag)
        if info is not None:
            brought = {to_id(mine[i].species) for i in idx}
            live = {k: v for k, v in info.mega_value.items() if any(k.startswith(b) or b.startswith(k) for b in brought)}
            self.preview[battle.battle_tag] = PreviewInfo(info.mega_value, max(live, key=live.get) if live else None)
        return [i + 1 for i in idx]
