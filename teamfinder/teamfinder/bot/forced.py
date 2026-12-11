"""A search policy whose team preview can be forced to one bring and lead pair (lead regret experiments).

`force` is (lead1, lead2, back1, back2) as species names of our team. Everything after preview (moves, switches, the designated
Mega among the brought) is the normal search-d1 play."""

from __future__ import annotations

from ..dex import to_id
from .greedy import PreviewInfo
from .lablineup import _same
from .search import SearchPolicy


class ForcedSearch(SearchPolicy):
    force: tuple[str, ...] | None = None

    def _preview_choice(self, battle, bring):
        order = super()._preview_choice(battle, bring)
        if not self.force:
            return order
        mine = list(battle.team.values())
        idx = []
        for name in self.force:
            hit = next((i for i, p in enumerate(mine) if _same(name, p.species) and i not in idx), None)
            if hit is None:
                return order
            idx.append(hit)
        info = self.preview.get(battle.battle_tag)
        if info is not None:
            brought = {to_id(mine[i].species) for i in idx}
            live = {k: v for k, v in info.mega_value.items() if any(k.startswith(b) or b.startswith(k) for b in brought)}
            self.preview[battle.battle_tag] = PreviewInfo(info.mega_value, max(live, key=live.get) if live else None)
        return [i + 1 for i in idx]
