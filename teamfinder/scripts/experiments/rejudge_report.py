"""Step 5 of the 2026-12-26 bot fixes: old (2026-12-25 judge) vs new (kept fixes on both sides) on the same 184 held-out
opponents and shared seeds. A correction of the 2026-12-25 numbers, not a fresh test.

  rejudge_report.py OLD_DIR NEW_DIR REF TEAM [TEAM ...]     # REF = Takeout; TEAM as in noprior_judge.py
"""
from __future__ import annotations

import json, math, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2])); sys.path.insert(0, str(Path(__file__).resolve().parent))
import noprior_judge as nj                                            # noqa: E402

M = 12


def load(d: Path, name: str) -> dict:
    return json.loads((d / f"{nj.slug(name)}.json").read_text())


def paired_ci(a: dict, b: dict, level: float) -> tuple[float, float, float, int]:
    m, se, n = nj.paired(a, b)
    t = nj.t_quantile(n - 1, 1 - level / 2)
    return m, m - t * se, m + t * se, n


def label(lo: float, hi: float) -> str:
    return "beats Takeout" if lo > 0 else ("worse than Takeout" if hi < 0 else "level with Takeout")


def main(old_dir: str, new_dir: str, ref: str, names: list[str]):
    od, nd = Path(old_dir), Path(new_dir)
    ref_o, ref_n = load(od, ref), load(nd, ref)
    print("| team | old win % | new win % | new − old, same seeds [95%] | vs Takeout new, adj. CI (Bonferroni 12) | label "
          "| old vs Takeout, adj. | real 34: old % → new % | vs Takeout on real 34, new [95%, unadj.] |")
    print("|---|---|---|---|---|---|---|---|---|")
    for name in [ref] + names:
        o, n = load(od, name), load(nd, name)
        wo, wn = nj.rate(o)[0], nj.rate(n)
        d_on = paired_ci(n, o, 0.05)
        ro, rn = nj.subset(o, True), nj.subset(n, True)
        real_o, real_n = nj.rate(ro)[0], nj.rate(rn)[0]
        if name == ref:
            cells = ["–", "–", "–", "–"]
        else:
            vt = paired_ci(n, ref_n, 0.05 / M)
            vt_old = paired_ci(o, ref_o, 0.05 / M)
            vr = paired_ci(rn, nj.subset(ref_n, True), 0.05)
            cells = [f"{vt[0]:+.1f} [{vt[1]:+.1f}, {vt[2]:+.1f}]", label(vt[1], vt[2]),
                     f"{vt_old[0]:+.1f} [{vt_old[1]:+.1f}, {vt_old[2]:+.1f}]", f"{vr[0]:+.1f} [{vr[1]:+.1f}, {vr[2]:+.1f}]"]
        print(f"| {n['name']} | {wo:.1f} | {wn[0]:.1f} [{wn[1]:.1f}, {wn[2]:.1f}] | {d_on[0]:+.1f} [{d_on[1]:+.1f}, {d_on[2]:+.1f}] "
              f"| {cells[0]} | {cells[1]} | {cells[2]} | {real_o:.1f} → {real_n:.1f} | {cells[3]} |")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4:])
