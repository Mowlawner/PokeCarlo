"""Side-by-side: sim (cell_measure.py output) vs the real report, per 100 battles: bring and credited KOs per Pokemon,
uses per move (summed over the side), for both sides.     cell_compare.py data/runs/lab_md_cells.json > out.txt"""
import json, re, sys
from collections import defaultdict
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(Path(__file__).resolve().parent))
from teamfinder import labreport          # noqa: E402
from teamfinder.dex import to_id          # noqa: E402
import lab_md_check as C                  # noqa: E402

MOVE_ALL = re.compile(r"^- (Your team|Opponent) recurring move · (?P<move>[^:]+): (?P<uses>\d+) uses")


def report_moves(path, opp):
    txt = Path(path).read_text(encoding="utf-8")
    blk = [b for b in re.split(r"\n(?=## Opponent \d+ · )", txt) if b.split("\n", 1)[0].endswith("· " + opp)][0]
    out = {"ours": {}, "opp": {}}
    for line in blk.split("\n"):
        if m := MOVE_ALL.match(line):
            out["ours" if m.group(1) == "Your team" else "opp"][m["move"]] = int(m["uses"])
    return out


def key(name):
    return to_id(name.split("-")[0])


def main(path):
    res = json.loads(Path(path).read_text())
    for cell, d in res.items():
        tk, opp = cell.split(":", 1)
        rp = ROOT / "data" / "lab-md" / f"{C.REPORT[tk]}.md"
        rep = labreport.parse_file(rp)["opponents"][opp]
        rm = report_moves(rp, opp)
        n = d["games"]
        print(f"\n### {tk} vs {opp}: sim {100 * d['wins'] / n:.1f}% ({n} games, blend) | real {rep['wins']}-{rep['losses']}")
        for side, rside in (("ours", "ours"), ("opp", "opp")):
            print(f"  {'our team' if side == 'ours' else 'opponent'}: per Pokemon  brought sim/real   KOs per 100 sim/real")
            sim_b = {key(k): v for k, v in d[side]["brought"].items()}
            sim_k = defaultdict(int)
            for k, v in d[side]["ko"].items():
                sim_k[key(k)] += v
            for mon, c in sorted(rep[rside].items(), key=lambda kv: -kv[1]["brought"]):
                k = key(mon)
                print(f"     {mon:18} {100 * sim_b.get(k, 0) / n:5.0f} / {c['brought']:3d}    {100 * sim_k.get(k, 0) / n:5.0f} / {c['ko']:3d}")
            sim_m = defaultdict(int)
            for mon, mv in d[side]["moves"].items():
                for m, u in mv.items():
                    sim_m[m] += u
            allm = sorted(set(sim_m) | set(rm[side]), key=lambda m: -(rm[side].get(m, 0) + 100 * sim_m.get(m, 0) / n))
            print("     moves (uses per 100 battles) sim / real:")
            print("       " + "; ".join(f"{m} {100 * sim_m.get(m, 0) / n:.0f}/{rm[side].get(m, 0)}" for m in allm[:16]))


if __name__ == "__main__":
    main(sys.argv[1])
