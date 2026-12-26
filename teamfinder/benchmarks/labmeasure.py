"""Our copy's bring/lead/Mega rates and per-Pokemon credited KOs per matchup, in the same terms as the real lab report.

For each of our two reported teams and each Battle Lab opponent, play `--games` games (search-d1 as our side) against each
opponent policy and write, per Pokemon, the share of games it was brought / led (from team preview), how often it Mega
Evolved, and credited KOs per 100 games (parsed from the battle log: the fainted Pokemon's last attacker on the other side;
an approximation, since the lab's own crediting rules are not published).

    python benchmarks/labmeasure.py --games 100 --opp-policies search-d1 search-d1-labopp --out data/runs/lab_measure.json
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from teamfinder import battle, benchmark, labreport, showdown          # noqa: E402
from teamfinder.bot.lablineup import _find, _same                       # noqa: E402

TEAMS = {"anti25-top2-repaired": "Anti25 Top 2 fixed", "top7-glimmora": "Top 7 Glimmora"}

_MOVE = re.compile(r"^\s+(US|OPP)\s+([^:]+): (.+?) -> (US|OPP)\s+(.+?)\s*$")
_FNT = re.compile(r"^\s+(US|OPP)\s+(.+?) -> 0 fnt")
_MEGA = re.compile(r"^\s+(US|OPP)\s+(.+?) MEGA EVOLVED")


def lab_name(roster: list[str], shown: str) -> str | None:
    base = shown.replace("-Mega", "").replace("-Mega-X", "").replace("-Mega-Y", "")
    hits = [r for r in roster if _same(r, base) or _same(base, r)]
    return hits[0] if len(hits) == 1 else None


def credit_kos(raw: list[str]) -> tuple[dict, dict]:
    """(KOs credited per side/mon, Mega Evolutions per side/mon) for one game's log lines."""
    ko, mega = defaultdict(int), defaultdict(int)
    mover: tuple[str, str] | None = None
    last: dict = {}
    for line in raw:
        if m := _MOVE.match(line):
            s, a, mv, ts, t = m.groups()
            mover = (s, a.strip())
            last[(ts, t.strip())] = mover
        elif m := _MEGA.match(line):
            mega[(m.group(1), m.group(2).strip())] += 1
        elif m := _FNT.match(line):
            key = (m.group(1), m.group(2).strip())
            att = mover if mover and mover[0] != key[0] else last.get(key)
            if att and att[0] != key[0]:
                ko[att] += 1
    return ko, mega


def main():
    from teamfinder.battle import policy_context
    from teamfinder.cli import DEFAULT_TEAMS, _spec
    from teamfinder.exploitcheck import collect_logs
    from teamfinder.teams import TeamFile
    ap = argparse.ArgumentParser()
    ap.add_argument("--games", type=int, default=100)
    ap.add_argument("--opp-policies", nargs="+", default=["search-d1"])
    ap.add_argument("--our-policy", default="search-d1")
    ap.add_argument("--seed", type=int, default=33)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    spec = _spec(SimpleNamespace(config=None, format="doubles-md", month=None, cutoff=None, stats_format=None, stats_source=None))
    ctx = policy_context(spec)
    tf = TeamFile.load(DEFAULT_TEAMS)
    pool = benchmark.load_pool()[0]
    reports = {p.stem: labreport.parse_file(p) for p in sorted((HERE / "lab_reports").glob("*.md"))}

    previews: list[tuple[list[str], list[int]]] = []
    orig = battle.preview_order

    def spy(b, order):
        previews.append(([p.species for p in b.team.values()], [i - 1 for i in order]))
        return orig(b, order)
    battle.preview_order = spy
    showdown.ensure_server()
    out = json.loads(a.out.read_text()) if a.out.exists() else {}
    for stem, tname in TEAMS.items():
        team = tf.get(tname)
        rep = reports[stem]
        for lab_opp_name, lab in rep["opponents"].items():
            opp = next(t for t in pool if _find(lab["roster"], [x.species for x in t.sets]) is not None
                       and len(t.sets) == len(lab["roster"]))
            for pol in a.opp_policies:
                key = f"{stem}|{lab_opp_name}|{pol}"
                if key in out:
                    continue
                previews.clear()
                logs = collect_logs(spec, ctx, team, [opp], games=a.games, seed=a.seed, policy=a.our_policy, opponent_policy=pol)
                n = len(logs)
                res = {"games": n, "wins": sum(g.won for g in logs), "opp": {}, "ours": {}}
                roster_opp, roster_us = lab["roster"], rep["roster"]
                brought = {"opp": defaultdict(int), "ours": defaultdict(int)}
                led = {"opp": defaultdict(int), "ours": defaultdict(int)}
                for species, order in previews:
                    side = "opp" if _find(roster_opp, list(dict.fromkeys(species))) is not None else "ours"
                    ros = roster_opp if side == "opp" else roster_us
                    for k, idx in enumerate(order):
                        nm = lab_name(ros, species[idx])
                        if nm:
                            brought[side][nm] += 1
                            if k < 2:
                                led[side][nm] += 1
                ko_tot, mega_tot = defaultdict(float), defaultdict(float)
                for g in logs:
                    ko, mega = credit_kos(g.text().split(chr(10)))
                    for (s, nm), v in ko.items():
                        who = lab_name(roster_us if s == "US" else roster_opp, nm)
                        if who:
                            ko_tot[("ours" if s == "US" else "opp", who)] += v
                    for (s, nm), v in mega.items():
                        who = lab_name(roster_us if s == "US" else roster_opp, nm)
                        if who:
                            mega_tot[("ours" if s == "US" else "opp", who)] += v
                for side, ros in (("opp", roster_opp), ("ours", roster_us)):
                    for nm in ros:
                        res[side][nm] = {"brought": round(100 * brought[side][nm] / n), "led": round(100 * led[side][nm] / n),
                                         "ko": round(100 * ko_tot[(side, nm)] / n), "mega": round(100 * mega_tot[(side, nm)] / n)}
                out[key] = res
                a.out.write_text(json.dumps(out, indent=1), encoding="utf-8")
                print(f"{key}: {res['wins']}/{n}", flush=True)


if __name__ == "__main__":
    main()
