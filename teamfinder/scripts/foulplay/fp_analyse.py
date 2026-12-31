"""Step-4 analysis (protocol benchmarks/preregistered/foul_play_singles_protocol.md).

  fp_analyse.py RUN_100.jsonl RUN_300.jsonl RUN_1000.jsonl [--stage-log data/runs/fp_stageA.out]

Per thinking time: Foul Play's score per pair (mean over both seatings x seeds; win 1, tie 1/2), win rate = mean over pairs,
t CI clustered by pair at two-sided 1 - 0.05/3 (Bonferroni over 3 thinking times) and at 95%. A failed game drops its
partner seating. Real = pairs containing one of the 34 real pkmn teams. Speed from the stage log's start/end times.
"""
from __future__ import annotations

import json, math, re, sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "experiments"))
from noprior_judge import t_quantile, wilson                                    # noqa: E402

OK = {"fp_win", "our_win", "tie"}
JOB = re.compile(r"p(\d+)-s(\d+)-fp([XY])")


def score(o):
    return {"fp_win": 1.0, "tie": 0.5, "our_win": 0.0}[o]


def analyse(path: Path, minutes: float | None = None, m_adjust: int = 3) -> dict:
    rows = [json.loads(l) for l in path.read_text().splitlines()]
    by = defaultdict(dict)
    for r in rows:
        pi, k, side = JOB.match(r["job"]).groups()
        by[(int(pi), int(k))][side] = r
    outcomes = Counter(r["outcome"] for r in rows)
    pair_scores = defaultdict(list); pair_real = {}
    kept = dropped = 0
    for (pi, k), d in by.items():
        if len(d) < 2 or any(d[s]["outcome"] not in OK for s in d):
            dropped += len(d); continue
        kept += 2
        pair_scores[pi].append((score(d["X"]["outcome"]) + score(d["Y"]["outcome"])) / 2)
        pair_real[pi] = any(d[s]["fp_team"].startswith("pkmn-") or d[s]["our_team"].startswith("pkmn-") for s in d)

    def summary(keys):
        xs = [sum(pair_scores[p]) / len(pair_scores[p]) for p in keys]
        n = len(xs); m = sum(xs) / n
        sd = math.sqrt(sum((x - m) ** 2 for x in xs) / (n - 1)) if n > 1 else 0
        se = sd / math.sqrt(n)
        qa = t_quantile(n - 1, 1 - 0.025 / m_adjust); q = t_quantile(n - 1)
        games = [g for p in keys for g in ()]  # placeholder
        return {"pairs": n, "rate": 100 * m, "ci_adj": (100 * (m - qa * se), 100 * (m + qa * se)),
                "ci95": (100 * (m - q * se), 100 * (m + q * se))}
    allk = sorted(pair_scores); realk = [p for p in allk if pair_real[p]]
    ok_rows = [r for r in rows if r["outcome"] in OK]
    w = sum(score(r["outcome"]) for r in ok_rows)
    dec = sum(r.get("fp_decisions") or 0 for r in ok_rows); think = sum(r.get("fp_think_s") or 0 for r in ok_rows)
    our_dec = sum(r.get("our_decisions") or 0 for r in ok_rows); our_think = sum(r.get("our_think_s") or 0 for r in ok_rows)
    res = {"file": path.name, "ms": rows[0]["ms"], "games": len(rows), "outcomes": dict(outcomes),
           "failed": len(rows) - len(ok_rows), "failed_pct": 100 * (len(rows) - len(ok_rows)) / len(rows),
           "dropped_partner_games": dropped - (len(rows) - len(ok_rows)),
           "all": summary(allk), "real": summary(realk), "wilson_games": wilson(w, len(ok_rows)),
           "fp_illegal_games": sum(1 for r in rows if r.get("fp_errors")),
           "our_illegal_games": sum(1 for r in rows if r.get("our_errors")),
           "fp_error_examples": [l for r in rows for l in (r.get("fp_error_lines") or [])][:5],
           "our_error_examples": [l for r in rows for l in (r.get("our_errors") or [])][:5],
           "fp_s_per_decision": think / max(dec, 1), "fp_max_think": max((r.get("fp_max_think_s") or 0) for r in rows),
           "our_ms_per_decision": 1000 * our_think / max(our_dec, 1),
           "turns_mean": sum(r.get("turns") or 0 for r in ok_rows) / max(len(ok_rows), 1),
           "crashes": [r.get("crash", "")[-300:] for r in rows if r["outcome"] == "fp_crash"][:3]}
    if minutes:
        res["minutes"] = minutes
        res["games_per_hour"] = 60 * len(rows) / minutes
    return res


def stage_minutes(log: Path) -> dict[int, float]:
    out, start = {}, {}
    for line in log.read_text().splitlines():
        m = re.match(r"=== (\d+) ms (start|end) (.*)", line)
        if m:
            ms, what, when = int(m.group(1)), m.group(2), datetime.strptime(m.group(3).strip(), "%a %b %d %H:%M:%S %Z %Y")
            if what == "start":
                start[ms] = when
            else:
                out[ms] = (when - start[ms]).total_seconds() / 60
    return out


def verdict_rows(results):
    print("| thinking time | games | failed | FP win % (pairs) [95%] | adjusted CI (1−0.05/3) | real-team pairs: FP win % [95%] "
          "| Wilson over games | FP illegal / ours | FP s/decision | games/h | passes strength | usable speed |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for r in results:
        a, re_ = r["all"], r["real"]
        strength = a["rate"] >= 55.0 and a["ci_adj"][0] > 50.0 and r["failed_pct"] <= 2.0
        gph = r.get("games_per_hour")
        print(f"| {r['ms']} ms | {r['games']} | {r['failed']} | {a['rate']:.1f} [{a['ci95'][0]:.1f}, {a['ci95'][1]:.1f}] "
              f"| [{a['ci_adj'][0]:.1f}, {a['ci_adj'][1]:.1f}] | {re_['rate']:.1f} [{re_['ci95'][0]:.1f}, {re_['ci95'][1]:.1f}] "
              f"({re_['pairs']} pairs) | {r['wilson_games'][0]:.1f} [{r['wilson_games'][1]:.1f}, {r['wilson_games'][2]:.1f}] "
              f"| {r['fp_illegal_games']} / {r['our_illegal_games']} | {r['fp_s_per_decision']:.2f} "
              f"| {gph:.0f} | {'yes' if strength else 'no'} | {'yes' if gph and gph >= 1000 else 'no'} |")


if __name__ == "__main__":
    args = sys.argv[1:]
    log = None
    if "--stage-log" in args:
        i = args.index("--stage-log"); log = Path(args[i + 1]); args = args[:i] + args[i + 2:]
    if not args:
        sys.exit("usage: fp_analyse.py duel_MS.jsonl [...] [--stage-log LOG]  (refuses to overwrite the analysis with nothing)")
    mins = stage_minutes(log) if log else {}
    results = []
    for p in args:
        path = Path(p)
        ms = json.loads(path.read_text().splitlines()[0])["ms"]
        results.append(analyse(path, mins.get(ms)))
    verdict_rows(results)
    for r in results:
        print(json.dumps({k: v for k, v in r.items() if k not in ("all", "real")}, default=str))
    out = ROOT / "data/runs/foulplay/stageA_analysis.json"
    out.write_text(json.dumps(results, indent=1, default=str))
