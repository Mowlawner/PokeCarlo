"""Per-move usage and credited KOs of the lab's opponents in our copy vs the real lab report (opponent lineups replayed).

    python benchmarks/labmoves.py anti25-top2-repaired "Archaludon Rain" --games 100
Lab numbers are the report's `Opponent recurring move` lines (per 100 battles, whole opposing team); copy numbers are parsed from
battle logs (KO credit: the last mover on the other side when a Pokemon faints; an approximation of the lab's own rule)."""
import argparse
import collections
import re
import sys
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from teamfinder import benchmark, labreport, showdown          # noqa: E402
from teamfinder.bot.lablineup import _find                       # noqa: E402

_MOVE = re.compile(r"^\s+(US|OPP)\s+([^:]+): (.+?) -> (US|OPP)\s+(.+?)\s*$")
_FNT = re.compile(r"^\s+(US|OPP)\s+(.+?) -> 0 fnt")


def main():
    from teamfinder.battle import policy_context
    from teamfinder.cli import DEFAULT_TEAMS, _spec
    from teamfinder.exploitcheck import collect_logs
    from teamfinder.teams import TeamFile
    ap = argparse.ArgumentParser()
    ap.add_argument("report"); ap.add_argument("opponent")
    ap.add_argument("--games", type=int, default=100); ap.add_argument("--team")
    a = ap.parse_args()
    rep = labreport.parse_file(HERE / "lab_reports" / f"{a.report}.md")
    lab_name = next(n for n in rep["opponents"] if n.startswith(a.opponent))
    lab = rep["opponents"][lab_name]
    spec = _spec(SimpleNamespace(config=None, format="doubles-md", month=None, cutoff=None, stats_format=None, stats_source=None))
    ctx = policy_context(spec); showdown.ensure_server()
    team = TeamFile.load(DEFAULT_TEAMS).get(a.team or {"anti25-top2-repaired": "Anti25 Top 2 fixed", "top7-glimmora": "Top 7 Glimmora"}[a.report])
    opp = next(t for t in benchmark.load_pool()[0] if _find(lab["roster"], [x.species for x in t.sets]) is not None and len(t.sets) == 6)
    uses, kos, bymon = collections.Counter(), collections.Counter(), collections.Counter()
    switches = 0
    logs = collect_logs(spec, ctx, team, [opp], games=a.games, seed=33, policy="search-d1", opponent_policy="search-d1-labopp")
    for g in logs:
        mover = None
        for line in g.text().split("\n"):
            if m := _MOVE.match(line):
                mover = (m.group(1), m.group(2).strip(), m.group(3))
                if mover[0] == "OPP":
                    uses[mover[2]] += 1
            elif (m := _FNT.match(line)) and mover and mover[0] == "OPP" and m.group(1) == "US":
                kos[mover[2]] += 1
                bymon[(mover[1], mover[2])] += 1
    n = len(logs)
    print(f"{a.report} vs {lab_name}: copy win {sum(g.won for g in logs)}/{n}, real {lab['wins']}/{lab['battles']}")
    print(f"{'move':18} {'uses lab':>9} {'uses copy':>10} {'KO lab':>7} {'KO copy':>8}")
    for mv, v in sorted(lab["opp_moves"].items(), key=lambda kv: -kv[1]["ko"])[:12]:
        print(f"{mv:18} {v['uses']:9} {round(100 * uses[mv] / n):10} {v['ko']:7} {round(100 * kos[mv] / n):8}")
    lab_all = sum(v["uses"] for v in lab["opp_moves"].values())
    lab_prot = sum(v["uses"] for k, v in lab["opp_moves"].items() if k in ("Protect", "Detect"))
    print(f"opponent move uses per 100 games: lab {lab_all} (Protect/Detect {lab_prot}) | copy {round(100 * sum(uses.values()) / n)} "
          f"(Protect/Detect {round(100 * (uses['Protect'] + uses['Detect']) / n)}), copy switches after turn 1: {round(100 * switches / n)}")
    print("copy-only moves with KOs:", {m: round(100 * k / n) for m, k in kos.items() if m not in lab["opp_moves"]})
    print("copy KO by mon/move:", {f"{m}/{mv}": round(100 * k / n) for (m, mv), k in bymon.most_common(8)})


if __name__ == "__main__":
    main()
