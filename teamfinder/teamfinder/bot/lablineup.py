"""Preview policies that replay the real Battle Lab's lineups.

The real lab does not pick its bring-4 and leads per game: its brought/led counts per Pokemon are always multiples of 1/3 or 1/2
(2 or 3 fixed lineups per matchup, cycled), and which lineups it uses depends on the team it faces. `benchmarks/labcompare.py build`
derives those lineups from the exported reports (`teamfinder.labreport.derive_lineups`) into `benchmarks/lab_lineups.json`; this
mixin forces them at team preview. Where the table has no entry for the matchup, the base policy's own preview is kept.

Counts do not fix how leads pair with benches, so a matchup can have several consistent solutions; the policy draws one uniformly,
then one of its lineups uniformly, from the battle's own seeded generator (deterministic under CRN)."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from ..dex import to_id
from .greedy import PreviewInfo

TABLE = Path(__file__).resolve().parents[2] / "benchmarks" / "lab_lineups.json"
TABLE_MD = TABLE.with_name("lab_lineups_md.json")      # the Reg M-D lab reports (2026-12-26, scripts/labmd/lineups.py)


def _base(name: str) -> str:
    return to_id(name.split("-")[0])


def _same(lab_name: str, species: str) -> bool:
    b, s = _base(lab_name), to_id(species)
    return s.startswith(b) or b.startswith(s)


def _match(names: list[str], species: list[str]) -> list[int] | None:
    """For each lab name the index of the species it denotes (None unless the sets denote each other)."""
    if len(names) != len(species):
        return None
    out = []
    for nm in names:
        hits = [i for i, sp in enumerate(species) if _same(nm, sp)]
        if len(hits) != 1:
            return None
        out.append(hits[0])
    return out if len(set(out)) == len(out) else None


def _find(names: list[str], species: list[str]) -> list[int] | None:
    out = []
    for nm in names:
        hits = [i for i, sp in enumerate(species) if _same(nm, sp)]
        if len(hits) != 1:
            return None
        out.append(hits[0])
    return out if len(set(out)) == len(out) else None


@lru_cache(maxsize=1)
def load_table(path: str = str(TABLE)) -> list[dict]:
    p = Path(path)
    return json.loads(p.read_text(encoding="utf-8"))["entries"] if p.exists() else []


class LabLineupMixin:
    """Mix in before a GreedyPolicy subclass: `class X(LabLineupMixin, SearchPolicy)`."""
    lab_roles: tuple[str, ...] = ("opp", "ours")      # which sides of the table this policy replays
    lab_table: str = str(TABLE)

    def _preview_choice(self, battle, bring):
        base = super()._preview_choice(battle, bring)
        mine = list(battle.team.values())
        # poke-env can list one species twice (e.g. Samurott-Hisui on our side): match on the first occurrence of each
        pos, own = [], []
        for i, p in enumerate(mine):
            if p.species not in own:
                own.append(p.species)
                pos.append(i)
        foe = list(dict.fromkeys(p.species for p in battle.teampreview_opponent_team))
        for e in load_table(self.lab_table):
            if e["role"] not in self.lab_roles or _match(e["own"], own) is None or _match(e["foe"], foe) is None:
                continue
            sol = e["solutions"][self.rng.randrange(len(e["solutions"]))]
            lead, back = sol[self.rng.randrange(len(sol))]
            idx = _find(list(lead) + list(back), own)
            if idx is None:
                continue
            order = [pos[i] + 1 for i in idx][:bring]
            info = self.preview.get(battle.battle_tag)
            if info is not None:                                  # the Mega designated among the mons actually brought
                brought = {to_id(mine[i - 1].species) for i in order}
                live = {k: v for k, v in info.mega_value.items() if any(k.startswith(b) or b.startswith(k) for b in brought)}
                best = max(live, key=live.get) if live else None
                self.preview[battle.battle_tag] = PreviewInfo(info.mega_value, best)
            return order
        return base


def _make(cls_name, roles, base="search", table=None, **kw):
    """`base="greedy"` replays the lineups on the plain greedy bot (to isolate lineups from pilot strength); `table` picks
    another lineup table (default benchmarks/lab_lineups.json)."""
    if base == "greedy":
        from .greedy import GreedyPolicy as Base
    else:
        from .search import SearchPolicy as Base
    cls = type(cls_name, (LabLineupMixin, Base), {"lab_roles": roles, "lab_table": str(TABLE_MD if table == "md" else table or TABLE)})

    def make(ctx, seed=None):
        return cls(ctx.dex, ctx.prior, seed=seed, **kw)
    return make
