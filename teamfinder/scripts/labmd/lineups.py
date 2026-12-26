"""Derive the real lab's fixed lineups from the three Reg M-D reports (data/lab-md/) into benchmarks/lab_lineups_md.json,
for both sides: "ours" (our team's bring and leads per opponent) and "opp" (each opponent's against our team). Used by the
`greedy-mt-labmd-ours` / `greedy-mt-labmd-opp` policies (bot/lablineup.py) to force the lab's bring frequencies.

    lineups.py      # writes the table, prints which matchup-sides the counts could not explain
"""
import json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from teamfinder import labreport as L          # noqa: E402

REPORTS = sorted((ROOT / "data" / "lab-md").glob("*.md"))
TABLE = ROOT / "benchmarks" / "lab_lineups_md.json"


def main():
    entries, bad = [], []
    for p in REPORTS:
        rep = L.parse_file(p)
        for oname, o in rep["opponents"].items():
            for role, roster, foe in (("opp", o["roster"], rep["roster"]), ("ours", rep["roster"], o["roster"])):
                sols = L.derive_lineups(o[role], roster)
                if not sols:
                    bad.append((p.stem, oname, role, {k: (v["brought"], v["led"]) for k, v in o[role].items()}))
                    continue
                entries.append({"report": p.stem, "opponent": oname, "role": role, "own": roster, "foe": foe,
                                "k": len(sols[0]), "solutions": [[[list(ld), list(bk)] for ld, bk in s] for s in sols]})
    TABLE.write_text(json.dumps({"note": "derived from the real Reg M-D Battle Lab reports (data/lab-md, 2026-12-26)",
                                 "entries": entries}, indent=1), encoding="utf-8")
    print(f"{len(entries)} entries, {len(bad)} matchup-sides unexplained -> {TABLE}")
    for b in bad:
        print("UNEXPLAINED", *b)


if __name__ == "__main__":
    main()
