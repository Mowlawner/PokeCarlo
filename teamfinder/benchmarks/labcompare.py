"""Real Battle Lab reports vs our copy: lineup table, bring/lead rates, per-Pokemon KOs.

    python benchmarks/labcompare.py build            # derive benchmarks/lab_lineups.json from benchmarks/lab_reports/*.md
    python benchmarks/labcompare.py audit            # do the lab's counts really come from 2-3 fixed lineups?
"""

from __future__ import annotations

import argparse
import collections
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from teamfinder import labreport as L          # noqa: E402

REPORTS = sorted((HERE / "lab_reports").glob("*.md"))
TABLE = HERE / "lab_lineups.json"


def load():
    return {p.stem: L.parse_file(p) for p in REPORTS}


def build():
    entries, stats = [], []
    for stem, rep in load().items():
        for oname, o in rep["opponents"].items():
            for role, roster, foe in (("opp", o["roster"], rep["roster"]), ("ours", rep["roster"], o["roster"])):
                sols = L.derive_lineups(o[role], roster)
                stats.append((stem, oname, role, len(sols), len(sols[0]) if sols else 0))
                if sols:
                    entries.append({"report": stem, "opponent": oname, "role": role, "own": roster, "foe": foe,
                                    "k": len(sols[0]), "solutions": [[[list(ld), list(bk)] for ld, bk in s] for s in sols]})
    TABLE.write_text(json.dumps({"note": "derived from the real Battle Lab reports; see teamfinder/labreport.py", "entries": entries}, indent=1),
                     encoding="utf-8")
    print(f"{len(entries)} entries ({sum(1 for s in stats if s[3] == 0)} matchup-sides unexplained) -> {TABLE}")


def audit():
    rows = collections.Counter()
    for stem, rep in load().items():
        for oname, o in rep["opponents"].items():
            for role, roster in (("opp", o["roster"]), ("ours", rep["roster"])):
                sols = L.derive_lineups(o[role], roster)
                rows[(role, len(sols[0]) if sols else 0)] += 1
                if not sols:
                    print("UNEXPLAINED", stem, oname, role, {k: (v["brought"], v["led"]) for k, v in o[role].items()})
    print("matchup-sides explained by K fixed lineups (K=0: not explained):", dict(rows))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["build", "audit"])
    a = ap.parse_args()
    {"build": build, "audit": audit}[a.cmd]()
