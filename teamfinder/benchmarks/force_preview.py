"""Does forcing the opposing preview (which Mega, who leads, who is brought) move the Battle Lab copy toward the real lab?

For one of our teams and a few Battle Lab opponents, play search-d1 against search-d1 where the opponent's team preview is
forced: lead pair, bring, and the designated Mega. Compare with the unforced opponent. Battle Lab copies only (never the
M-D pool). Also prints how often the forced pokemon actually Mega Evolved / led, so a forcing that did not take shows.

    python benchmarks/force_preview.py "Anti25 Top 2 fixed" --games 100 --out data/runs/force_a25.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from teamfinder import battle, benchmark, showdown                    # noqa: E402
from teamfinder.bot.greedy import PreviewInfo                          # noqa: E402
from teamfinder.bot.search import SearchPolicy                         # noqa: E402
from teamfinder.dex import to_id                                        # noqa: E402

# opponent -> label -> {lead, bring (species ids, besides the lead), mega}
SCENARIOS = {
    "Raichu Salamence": {"free": None,
                         "Raichu leads, Raichu Mega": {"lead": ["raichu", "salamence"], "mega": "raichu"},
                         "Raichu leads, Salamence Mega": {"lead": ["raichu", "salamence"], "mega": "salamence"}},
    "Staraptor Raichu": {"free": None,
                         "Raichu Mega (Staraptor leads too)": {"lead": ["raichu", "staraptor"], "mega": "raichu"},
                         "Staraptor Mega": {"lead": ["raichu", "staraptor"], "mega": "staraptor"}},
    "Archaludon Rain": {"free": None,
                        "Archaludon + Politoed lead": {"lead": ["archaludon", "politoed"], "bring": ["golisopod", "charizard"]},
                        "Archaludon brought, Golisopod lead": {"lead": ["golisopod", "politoed"], "bring": ["archaludon", "charizard"]}},
}


class Forced(SearchPolicy):
    force: dict = {}

    def _preview_choice(self, battle_, bring):
        order = super()._preview_choice(battle_, bring)          # 1-based indices, lead first
        f = self.force
        if not f:
            return order
        mine = list(battle_.team.values())
        idx = {to_id(p.species).split("mega")[0]: i + 1 for i, p in enumerate(mine)}
        idx = {k: v for k, v in idx.items()}
        def find(sp):
            return next((v for k, v in idx.items() if k.startswith(sp)), None)
        lead = [x for x in (find(s) for s in f.get("lead", [])) if x]
        brought = lead + [x for x in (find(s) for s in f.get("bring", [])) if x and x not in lead]
        brought += [x for x in order if x not in brought]
        out = brought[:bring]
        if f.get("mega"):
            info = self.preview.get(battle_.battle_tag)
            sid = next(k for k in self.own_sets if k.startswith(f["mega"]))
            self.preview[battle_.battle_tag] = PreviewInfo(info.mega_value if info else {}, sid)
        return out


def register(name, force):
    cls = type(f"Forced_{abs(hash(name)) % 10**6}", (Forced,), {"force": force})
    battle.POLICIES[name] = lambda ctx, seed=None, cls=cls: cls(ctx.dex, ctx.prior, seed=seed, depth=1)


def main():
    from teamfinder.battle import policy_context
    from teamfinder.cli import _spec
    from teamfinder.evaluate import Evaluator, OpponentPool, ResultCache
    from teamfinder.teams import TeamFile
    from teamfinder.cli import DEFAULT_TEAMS
    ap = argparse.ArgumentParser()
    ap.add_argument("team")
    ap.add_argument("--games", type=int, default=100)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--only", nargs="*")
    a = ap.parse_args()
    spec = _spec(SimpleNamespace(config=None, format="doubles-md", month=None, cutoff=None, stats_format=None, stats_source=None))
    ctx = policy_context(spec)
    team = TeamFile.load(DEFAULT_TEAMS).get(a.team)
    opps = {t.name: t for t in benchmark.load_pool()[0]}
    showdown.ensure_server()
    results = {}
    for oname, scen in SCENARIOS.items():
        if a.only and oname not in a.only:
            continue
        for label, force in scen.items():
            pol = "search-d1" if force is None else f"force:{oname}:{label}"
            if force is not None:
                register(pol, force)
            cache = ResultCache(a.out.with_suffix(".sqlite"))
            ev = Evaluator(spec, ctx, OpponentPool([opps[oname]], seed=0), policy="search-d1", opponent_policy=pol,
                           games_per_opponent=a.games, concurrency=8, cache=cache, crn=1)
            res = ev.evaluate_sync([team])[0]
            m = res.matchups[0]
            rate = (m.wins / m.games) if m.games else float("nan")
            results[f"{oname} | {label}"] = {"wins": m.wins, "games": m.games, "rate": round(100 * rate, 1)}
            print(f"{oname:18} {label:38} {100 * rate:5.1f}%  ({m.wins:.0f}/{m.games})", flush=True)
            a.out.write_text(json.dumps(results, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
