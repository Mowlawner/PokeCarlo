"""Item 3 experiments: preview variants of our no-prior team (Search No Species Prior/Top 1) vs Battle Lab opponents.

Variants are search-d1-allystay (the robust-check pilot) with the team preview edited after the scorer chose:
  base     unchanged
  mamo     Mamoswine takes Empoleon's place in the bring (and lead, if Empoleon led)
  lead-ty  Charizard stays back: it is replaced in the lead by the next-listed brought mon (Tyranitar for the scorer's bring)
  lead-emp Charizard stays back, Empoleon takes its lead slot (if Empoleon is brought)
  mt       the pilot with timed Mega (search-d1-mt)
python scripts/experiments/item3.py --variants base mamo --opps Sand --games 200 --out data/runs/item3.json
"""
from __future__ import annotations

import argparse, json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from teamfinder import battle, benchmark, showdown                              # noqa: E402
from teamfinder.bot.search import SearchPolicy                                  # noqa: E402
from teamfinder.evaluate import Evaluator, OpponentPool, ResultCache            # noqa: E402
from teamfinder.formats import get_format                                       # noqa: E402
from teamfinder.teams import TeamFile                                           # noqa: E402

TEAM = "Search No Species Prior/Top 1 (g7-17) (91.0%)"


def _slot(mine, name):
    return next((i + 1 for i, p in enumerate(mine) if p.species.lower().startswith(name)), None)


class Edited(SearchPolicy):
    edit = "base"

    def _sandy_foe(self, battle_) -> bool:
        """Rule fixed before testing: some foe species can set Sand (Sand Stream / Sand Spit), or two or more foes are Rock-type."""
        foes = [self.dex.get_species(p.species) for p in battle_.teampreview_opponent_team]
        setter = any({"Sand Stream", "Sand Spit"} & set(f.get("abilities", ())) for f in foes)
        rocks = sum("Rock" in f.get("types", ()) for f in foes)
        return setter or rocks >= 2

    def _preview_choice(self, battle_, bring):
        order = list(super()._preview_choice(battle_, bring))
        mine = list(battle_.team.values())[:self.dex.format.team_size]
        emp, mam, chz = _slot(mine, "empoleon"), _slot(mine, "mamoswine"), _slot(mine, "charizard")
        e = self.edit
        if e == "cond-mamo":     # pre-specified rule: Mamoswine for Empoleon only vs sand / Rock-heavy foes
            e = "mamo" if self._sandy_foe(battle_) else "base"
        if e in ("mamo", "mamo-lead-ty", "mamo-lead-emp") and emp in order and mam is not None and mam not in order:
            order[order.index(emp)] = mam
        if e.endswith("lead-ty") and chz in order[:2]:
            order[order.index(chz)], order[2] = order[2], order[order.index(chz)]
        if e.endswith("lead-emp"):
            repl = mam if e.startswith("mamo") else emp
            if chz in order[:2] and repl in order:
                i, j = order.index(chz), order.index(repl)
                order[i], order[j] = order[j], order[i]
        return order


def register(edit: str):
    name = f"x-{edit}"
    dp, kw = 0.0, {}
    if edit.startswith("frag"):         # fragN: lead fragility weight N/10
        kw, edit = {"lead_fragility": int(edit[4:]) / 10}, "base"
    if edit.startswith("punish"):       # punishN: Competitive/Intimidate bring weight N/10 (default 6)
        kw, edit = {"bring_punish": int(edit[6:]) / 10}, "base"
    if edit.startswith("dis"):          # disN: Disguise share N/100 in the preview matchups, no forced edit
        dp, edit = int(edit[3:]) / 100, "base"
    cls = type("E_" + edit.replace("-", "_"), (Edited,), {"edit": edit})
    battle.POLICIES[name] = lambda ctx, seed=None, cls=cls: cls(ctx.dex, ctx.prior, seed=seed, depth=1, ally_cost=True, ally_stay=True,
                                                                disguise_preview=dp, **kw)
    return name


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--variants", nargs="+", required=True)
    ap.add_argument("--opps", nargs="+", required=True)
    ap.add_argument("--games", type=int, default=200)
    ap.add_argument("--opp-policy", default="greedy")
    ap.add_argument("--team", default=TEAM)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--concurrency", type=int, default=8)
    a = ap.parse_args()
    spec = get_format("doubles-md")
    ctx = battle.policy_context(spec)
    team = TeamFile.load("my_teams.txt").get(a.team)
    pool = {t.name: t for t in benchmark.load_pool()[0]}
    from teamfinder import mdpool
    pool.update({'M-D: ' + t.name: t for t in mdpool.load(spec.sim_format).teams})
    showdown.ensure_server()
    if a.opps == ["md"]:
        a.opps = [n for n in pool if n.startswith("M-D")]
    elif a.opps == ["all"]:
        a.opps = [n for n in pool if not n.startswith("M-D")]
    if a.opps == ["md"]:
        a.opps = [n for n in pool if n.startswith("M-D")]
    res = json.loads(a.out.read_text()) if a.out.exists() else {}
    cache = ResultCache(a.out.with_suffix(".sqlite"))
    for v in a.variants:
        pol = {"base": "search-d1-allystay", "mt": "search-d1-mt"}.get(v) or register(v)
        for o in a.opps:
            key = f"{v}|{o}|{a.opp_policy}|{a.team}"
            if key in res and res[key]["games"] >= a.games:
                continue
            ev = Evaluator(spec, ctx, OpponentPool([pool[o]], seed=0), policy=pol, opponent_policy=a.opp_policy,
                           games_per_opponent=a.games, concurrency=a.concurrency, cache=cache, crn=1)
            m = ev.evaluate_sync([team])[0].matchups[0]
            res[key] = {"wins": m.wins, "games": m.games}
            print(f"{v:14} {o:22} {a.opp_policy:8} {100 * m.wins / max(m.games, 1):5.1f}%  ({m.wins:.0f}/{m.games})", flush=True)
            a.out.write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
