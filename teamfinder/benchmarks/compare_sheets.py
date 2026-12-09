"""How much do win rates and rankings change from open to closed team sheets, per team and policy pair?

    python benchmarks/compare_sheets.py [matrix_open.json matrix_closed.json]

For every (team, our policy | their policy) cell: the change in overall win rate, the rank correlation between the
open and the closed per-opponent profiles (1 = same ordering), the opponents that moved by more than 2 standard errors,
and the Blastoise Salamence rate. Also the change of each team's rank among the three teams.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from teamfinder import benchmark                         # noqa: E402


def main() -> None:
    a = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "calibration" / "matrix_open.json"
    b = Path(sys.argv[2]) if len(sys.argv) > 2 else HERE / "calibration" / "matrix_closed.json"
    op, cl = json.loads(a.read_text(encoding="utf-8")), json.loads(b.read_text(encoding="utf-8"))
    games = op["games_per_opponent"]
    print(f"{'team':22} {'ours|theirs':22} {'open':>6} {'closed':>7} {'delta':>6} {'rank corr':>10} "
          f"{'Blast. Sal. open->closed':>26}  moved by >2 SE")
    ranks: dict[str, dict[str, float]] = {"open": {}, "closed": {}}
    for team in op["teams"]:
        for key, cell in op["teams"][team]["cells"].items():
            o = {n: v / 100 for n, v in cell["by_opponent"].items()}
            c = {n: v / 100 for n, v in cl["teams"][team]["cells"][key]["by_opponent"].items()}
            ch = benchmark.sheets_change(o, c, games)
            moved = ", ".join(f"{n.split()[0]} {d:+.0f}" for n, d in ch["moved"])
            bs = f"{o['Blastoise Salamence']:.0%} -> {c['Blastoise Salamence']:.0%}"
            print(f"{team:22} {key:22} {cell['overall']:5.1f}% {cl['teams'][team]['cells'][key]['overall']:6.1f}% "
                  f"{ch['overall']:+6.1f} {ch['rank_corr']:+10.2f} {bs:>26}  {moved}")
            ranks["open"].setdefault(key, {})[team] = cell["overall"]
            ranks["closed"].setdefault(key, {})[team] = cl["teams"][team]["cells"][key]["overall"]
    print("\nTeam order (best first) per policy pair:")
    for key in ranks["open"]:
        for mode in ("open", "closed"):
            order = sorted(ranks[mode][key], key=lambda t: -ranks[mode][key][t])
            print(f"  {key:22} {mode:7} " + " > ".join(f"{t.split('/')[-1]} {ranks[mode][key][t]:.1f}" for t in order))


if __name__ == "__main__":
    main()
