"""Pre-registered analysis of an fp_recheck run (benchmarks/preregistered/singles_recheck_protocol.md).

Per team T and opponent O: FF = mean over Foul Play-on-T games, OF = mean over our-bot-on-T games (Foul Play always on
O), main = (FF + OF) / 2, needing at least one valid game of each. Finalist F vs Takeout: paired per-opponent
differences of the main score, t over opponents, two-sided 1 - 0.05/N (N = number of finalists).
PASS: all-opponent lower end > 0 AND real-team point estimate >= 0 AND failed games <= 2%.
"""
from __future__ import annotations

import json, math, statistics
from collections import defaultdict
from pathlib import Path

from fp_overnight_report import t_ci, ci_str, pct, read_rows

OK_FF = {"team_win": 1.0, "tie": 0.5, "opp_win": 0.0}
OK_OF = {"our_win": 1.0, "tie": 0.5, "fp_win": 0.0}


def is_real(name: str) -> bool:
    return name.startswith(("pkmn-", "rbss-"))


def collect(d: Path):
    ff, of = read_rows(d / "ff.jsonl"), read_rows(d / "of.jsonl")
    cells = defaultdict(lambda: {"FF": [], "OF": []})
    failed = 0
    for r in ff:
        if r.get("outcome") not in OK_FF:
            failed += 1; continue
        cells[(r["team"], r["opp"])]["FF"].append(OK_FF[r["outcome"]])
    for r in of:
        if r.get("outcome") not in OK_OF:
            failed += 1; continue
        team, opp = r["job"].split("|")[0], r["job"].split("|")[1]
        cells[(team, opp)]["OF"].append(OK_OF[r["outcome"]])
    return cells, failed, len(ff) + len(of)


def per_opp(cells, team, kind):
    out = {}
    for (t, o), c in cells.items():
        if t != team:
            continue
        if kind == "main":
            if c["FF"] and c["OF"]:
                out[o] = (statistics.mean(c["FF"]) + statistics.mean(c["OF"])) / 2
        elif c[kind]:
            out[o] = statistics.mean(c[kind])
    return out


def subset(names, which):
    return [o for o in names if which == "all" or (which == "real") == is_real(o)]


def report(d: Path):
    m = json.loads((d / "manifest.json").read_text())
    teams = m["teams"]; base = teams[0]; finalists = teams[1:]; N = max(1, len(finalists))
    cells, failed, games = collect(d)
    fail_rate = failed / games if games else 0.0
    L = [f"# Singles re-check report ({d.name})", "",
         "Protocol: `benchmarks/preregistered/singles_recheck_protocol.md`. Foul Play (300 ms) pilots every opponent; "
         "main score = mean of the Foul Play-piloted and our-bot-piloted win rates of the team.", "",
         f"Games: {games}, failed {failed} ({100 * fail_rate:.2f}%). Opponents in the manifest: {m['opponents']} "
         f"({m['real']} real). Games per pilot per opponent: {m['games']}. Finalists: {len(finalists)} (correction N = {N}).", ""]
    res = {"games": games, "failed": failed, "teams": {}, "vs_takeout": {}}
    L += ["## Team scores (95% t over opponents)", "",
          "| team | opponents | main, all | main, real | Foul Play on team | our bot on team |", "|---|---|---|---|---|---|"]
    for t in teams:
        mo = per_opp(cells, t, "main")
        row = {}
        for w in ("all", "real"):
            xs = [mo[o] for o in subset(mo, w)]
            row[w] = t_ci(xs) if xs else (float("nan"),) * 4
        ffs = list(per_opp(cells, t, "FF").values()); ofs = list(per_opp(cells, t, "OF").values())
        cff = t_ci(ffs) if ffs else (float("nan"),) * 4; cof = t_ci(ofs) if ofs else (float("nan"),) * 4
        res["teams"][t] = {"n": len(mo), "main_all": row["all"][:3], "main_real": row["real"][:3], "ff": cff[:3], "of": cof[:3]}
        L.append(f"| {t} | {len(mo)} | {ci_str(*row['all'][:3])} | {ci_str(*row['real'][:3])} | {ci_str(*cff[:3])} | {ci_str(*cof[:3])} |")
    L += ["", f"## Finalist − Takeout (paired by opponent; main score CI two-sided {100 * (1 - 0.05 / N):.2f}%, "
          "Foul Play-only and our-bot-only columns uncorrected 95%)", "",
          "| finalist | opponents | main, all [corrected] | main, generated | main, real [corrected] | FF only, all | OF only, all | PASS |",
          "|---|---|---|---|---|---|---|---|"]
    bm = per_opp(cells, base, "main"); bff = per_opp(cells, base, "FF"); bof = per_opp(cells, base, "OF")
    for f in finalists:
        fm = per_opp(cells, f, "main"); fff = per_opp(cells, f, "FF"); fof = per_opp(cells, f, "OF")
        out = {}
        for w in ("all", "gen", "real"):
            keys = [o for o in fm if o in bm and (w == "all" or (w == "real") == is_real(o))]
            ds = [fm[o] - bm[o] for o in keys]
            out[w] = (t_ci(ds, alpha=0.05 / N) if len(ds) > 1 else (float("nan"),) * 4, len(ds))
        dff = [fff[o] - bff[o] for o in fff if o in bff]; dof = [fof[o] - bof[o] for o in fof if o in bof]
        cff = t_ci(dff) if len(dff) > 1 else (float("nan"),) * 4; cof = t_ci(dof) if len(dof) > 1 else (float("nan"),) * 4
        a_lo = out["all"][0][1]; r_m = out["real"][0][0]
        passed = (not math.isnan(a_lo)) and a_lo > 0 and (not math.isnan(r_m)) and r_m >= 0 and fail_rate <= 0.02
        res["vs_takeout"][f] = {"all": out["all"][0][:3], "gen": out["gen"][0][:3], "real": out["real"][0][:3],
                                "n_all": out["all"][1], "n_real": out["real"][1], "ff": cff[:3], "of": cof[:3], "pass": passed}
        L.append(f"| {f} | {out['all'][1]} | {ci_str(*out['all'][0][:3], signed=True)} | {ci_str(*out['gen'][0][:3], signed=True)} | "
                 f"{ci_str(*out['real'][0][:3], signed=True)} ({out['real'][1]}) | {ci_str(*cff[:3], signed=True)} | "
                 f"{ci_str(*cof[:3], signed=True)} | **{'yes' if passed else 'no'}** |")
    L += ["", "PASS = main-score difference vs Takeout on all opponents has its corrected lower end above 0, the real-team "
          "point estimate is not below 0, and at most 2% of games failed.", ""]
    (d / "report.md").write_text("\n".join(L) + "\n")
    (d / "report.json").write_text(json.dumps(res, indent=1, default=lambda x: None))
    print("\n".join(L))
    return res
