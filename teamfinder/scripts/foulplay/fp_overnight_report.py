"""Pre-registered analysis of the overnight run (protocol addendum 2). Called by `fp_overnight.py report [--dir DIR]`.

Writes DIR/report.md and DIR/report.json. Works on partial runs too (reports what is there and says how much).
"""
from __future__ import annotations

import json, math, statistics
from collections import defaultdict
from itertools import combinations
from pathlib import Path

SHORTS = ["Takeout", "The Last in Line", "I2T1", "I1T5", "I1T2"]
SEARCH = ["Takeout", "I2T1", "I1T5", "I1T2"]
FAILED = {"fp_crash", "timeout", "worker_died", "harness_error"}


# ------------------------------------------------------------------------------------------------ statistics
def _betacf(a, b, x):
    qab, qap, qam = a + b, a + 1, a - 1
    c, d = 1.0, 1 - qab * x / qap
    d = 1 / (d if abs(d) > 1e-30 else 1e-30); h = d
    for m in range(1, 300):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1 + aa * d; d = 1 / (d if abs(d) > 1e-30 else 1e-30)
        c = 1 + aa / c if abs(1 + aa / c) > 1e-30 else 1e-30
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1 + aa * d; d = 1 / (d if abs(d) > 1e-30 else 1e-30)
        c = 1 + aa / c if abs(1 + aa / c) > 1e-30 else 1e-30
        de = d * c; h *= de
        if abs(de - 1) < 1e-12:
            break
    return h


def _ibeta(a, b, x):
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    bt = math.exp(math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log(1 - x))
    if x < (a + 1) / (a + b + 2):
        return bt * _betacf(a, b, x) / a
    return 1 - bt * _betacf(b, a, 1 - x) / b


def t_cdf(t, df):
    x = df / (df + t * t)
    p = 0.5 * _ibeta(df / 2, 0.5, x)
    return 1 - p if t > 0 else p


def t_quantile(p, df):
    lo, hi = 0.0, 50.0
    for _ in range(200):
        mid = (lo + hi) / 2
        if t_cdf(mid, df) < p:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def t_ci(xs, alpha=0.05):
    n = len(xs)
    if n < 2:
        return (statistics.mean(xs) if xs else float("nan"), float("nan"), float("nan"), float("nan"))
    m = statistics.mean(xs); se = statistics.stdev(xs) / math.sqrt(n)
    q = t_quantile(1 - alpha / 2, n - 1)
    return m, m - q * se, m + q * se, se


def wilson(k, n, z=1.959964):
    if n == 0:
        return float("nan"), float("nan"), float("nan")
    p = k / n; den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den; h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return p, c - h, c + h


def pct(x):
    return "–" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{100 * x:.1f}"


def ci_str(m, lo, hi, signed=False):
    f = (lambda v: f"{100 * v:+.1f}") if signed else (lambda v: f"{100 * v:.1f}")
    if any(isinstance(v, float) and math.isnan(v) for v in (m, lo, hi)):
        return f(m) if not (isinstance(m, float) and math.isnan(m)) else "–"
    return f"{f(m)} [{f(lo)}, {f(hi)}]"


def read_rows(path: Path) -> list[dict]:
    rows = []
    if path.exists():
        for line in path.read_text().splitlines():
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                pass
    return rows


def part_hours(d: Path):
    out = {}
    for e in read_rows(d / "events.jsonl"):
        if e.get("event") == "part_end":
            out.setdefault(e["part"], [0, 0])
            out[e["part"]][0] += e["played"]; out[e["part"]][1] += e["seconds"]
    return {k: (v[0], v[1] / 3600) for k, v in out.items()}


# ------------------------------------------------------------------------------------------------------ part a
def score_fp(r):
    return {"fp_win": 1.0, "our_win": 0.0, "tie": 0.5}.get(r["outcome"])


def analyse_a(rows, hours):
    games = len(rows)
    failed = [r for r in rows if r["outcome"] in FAILED]
    bad_keys = {r["job"].rsplit("-", 1)[0] for r in failed}          # p{pi}-s{k}: drop the partner seating too
    by_pair = defaultdict(list); real_pairs = set(); wins = n = 0
    for r in rows:
        key = r["job"].rsplit("-", 1)[0]
        if key in bad_keys or r["outcome"] in FAILED:
            continue
        pi = key.split("-")[0]
        s = score_fp(r)
        by_pair[pi].append(s); wins += s; n += 1
        if r["fp_team"].startswith("pkmn-") or r["our_team"].startswith("pkmn-"):
            real_pairs.add(pi)
    xs = [statistics.mean(v) for v in by_pair.values()]
    m, lo, hi, se = t_ci(xs) if xs else (float("nan"),) * 4
    rm = t_ci([statistics.mean(by_pair[p]) for p in real_pairs]) if real_pairs else (float("nan"),) * 4
    w = wilson(wins, n)
    gph = hours[0] / hours[1] if hours and hours[1] > 0 else None
    fail_rate = len(failed) / games if games else float("nan")
    passes = bool(xs) and m >= 0.55 and lo > 0.50 and fail_rate <= 0.02
    return {"games": games, "failed": len(failed), "fail_rate": fail_rate, "pairs": len(xs), "fp_win": m, "lo": lo,
            "hi": hi, "se": se, "real_pairs": len(real_pairs), "real": rm[:3], "wilson": w,
            "fp_illegal_games": sum(1 for r in rows if r.get("fp_errors")),
            "our_illegal_games": sum(1 for r in rows if r.get("our_errors")),
            "games_per_hour": gph, "strength_passes": bool(xs) and m >= 0.55 and lo > 0.50,
            "passes": passes and (gph is None or gph >= 1000), "speed_usable": None if gph is None else gph >= 1000,
            "failures": [{k: r.get(k) for k in ("job", "outcome", "crash", "error")} for r in failed][:10]}


# ------------------------------------------------------------------------------------------------------ part b
def team_scores(rows):
    """{team: {opp: [scores]}} for fp_rescore rows (team_win / opp_win / tie)."""
    out = defaultdict(lambda: defaultdict(list))
    for r in rows:
        s = {"team_win": 1.0, "opp_win": 0.0, "tie": 0.5}.get(r["outcome"])
        if s is not None:
            out[r["team"]][r["opp"]].append(s)
    return out


def analyse_b(fp_rows, our_rows):
    F, O = team_scores(fp_rows), team_scores(our_rows)
    res = {"games_fp": len(fp_rows), "games_ours": len(our_rows),
           "failed_fp": sum(1 for r in fp_rows if r["outcome"] in FAILED), "teams": {}, "pairs": {}, "pairs_real": {}}
    for t in SHORTS:
        allf = [s for v in F[t].values() for s in v]; allo = [s for v in O[t].values() for s in v]
        common = sorted(set(F[t]) & set(O[t]))
        d = [statistics.mean(F[t][o]) - statistics.mean(O[t][o]) for o in common]
        real = [o for o in common if o.startswith("pkmn-")]
        dr = [statistics.mean(F[t][o]) - statistics.mean(O[t][o]) for o in real]
        res["teams"][t] = {"fp": wilson(sum(allf), len(allf)), "n_fp": len(allf), "ours": wilson(sum(allo), len(allo)),
                           "n_ours": len(allo), "fp_minus_ours": t_ci(d)[:3] if d else None,
                           "real_fp": statistics.mean([s for o in real for s in F[t][o]]) if real else None,
                           "real_ours": statistics.mean([s for o in real for s in O[t][o]]) if real else None,
                           "real_fp_minus_ours": t_ci(dr)[:3] if len(dr) > 1 else None}
    alpha = 0.05 / 10                                   # Bonferroni over the 10 team pairs
    for pilot, S in (("fp", F), ("ours", O)):
        for t1, t2 in combinations(SHORTS, 2):
            for real_only, key in ((False, "pairs"), (True, "pairs_real")):
                opps = sorted(o for o in set(S[t1]) & set(S[t2]) if (o.startswith("pkmn-") or not real_only))
                d = [statistics.mean(S[t1][o]) - statistics.mean(S[t2][o]) for o in opps]
                if len(d) > 1:
                    m, lo, hi, _ = t_ci(d, alpha)
                    res[key][f"{pilot}|{t1}|{t2}"] = {"diff": m, "lo": lo, "hi": hi, "n_opp": len(d),
                                                      "excludes_0": lo > 0 or hi < 0}
    for pilot, S in (("fp", F), ("ours", O)):
        rates = {t: statistics.mean([s for v in S[t].values() for s in v]) for t in SHORTS if S[t]}
        res[f"rank_{pilot}"] = sorted(rates, key=rates.get, reverse=True)
    return res, F, O


# ------------------------------------------------------------------------------------------------------ part c
def analyse_c(c_rows, F, O, a_res):
    """2x2 per (team, opponent): who pilots the team x who pilots the opponent."""
    FO, OF = defaultdict(lambda: defaultdict(list)), defaultdict(lambda: defaultdict(list))
    for r in c_rows:
        if r["outcome"] in FAILED:
            continue
        short, opp, k, kind = r["job"].split("|")
        fp_s = score_fp(r)
        if kind == "fpT":
            FO[short][opp].append(fp_s)          # Foul Play on the team: team score = Foul Play's score
        else:
            OF[short][opp].append(1 - fp_s)      # our bot on the team: team score = our score
    e = a_res["fp_win"] - 0.5 if a_res and a_res["pairs"] else float("nan")
    se_e = a_res["se"] if a_res and a_res["pairs"] else float("nan")
    out = {"games": len(c_rows), "failed": sum(1 for r in c_rows if r["outcome"] in FAILED), "edge_a": e, "se_edge_a": se_e,
           "teams": {}}

    def contrasts(teams):
        opps = sorted(set.intersection(*[set(F[t]) & set(O[t]) & set(FO[t]) & set(OF[t]) for t in teams])) if teams else []
        cells = {k: [] for k in ("ff", "oo", "fo", "of")}
        oe, pe = [], []
        for o in opps:
            o_t, p_t = [], []
            for t in teams:
                ff, oo = statistics.mean(F[t][o]), statistics.mean(O[t][o])
                fo, of = statistics.mean(FO[t][o]), statistics.mean(OF[t][o])
                for k, v in (("ff", ff), ("oo", oo), ("fo", fo), ("of", of)):
                    cells[k].append(v)
                o_t.append(((fo - ff) + (oo - of)) / 2)       # gain when the opponent is our bot instead of Foul Play
                p_t.append(((fo - oo) + (ff - of)) / 2)       # gain when Foul Play pilots the team instead of our bot
            oe.append(statistics.mean(o_t)); pe.append(statistics.mean(p_t))
        if len(oe) < 2:
            return {"n_opp": len(oe)}
        res = {"n_opp": len(oe), "cells": {k: statistics.mean(v) for k, v in cells.items()}}
        for name, xs in (("opp_pilot", oe), ("team_pilot", pe)):
            m, lo, hi, se = t_ci(xs)
            ex = m - e; se_ex = math.sqrt(se ** 2 + se_e ** 2) if not math.isnan(se_e) else float("nan")
            res[name] = {"effect": m, "lo": lo, "hi": hi, "excess": ex, "excess_lo": ex - 1.959964 * se_ex,
                         "excess_hi": ex + 1.959964 * se_ex}
        return res
    out["search_pooled"] = contrasts(SEARCH)
    for t in SHORTS:
        out["teams"][t] = contrasts([t])
    sp = out["search_pooled"]
    out["tuned_to_our_bot"] = bool(sp.get("opp_pilot")) and sp["opp_pilot"]["excess_lo"] > 0
    out["fp_cannot_play_them"] = bool(sp.get("team_pilot")) and sp["team_pilot"]["excess_hi"] < 0
    return out


# ------------------------------------------------------------------------------------------------------ report
def report(d: Path):
    hours = part_hours(d)
    a_rows = read_rows(d / "a_duel.jsonl")
    b_fp, b_ours, c_rows = read_rows(d / "b_fp.jsonl"), read_rows(d / "b_ours.jsonl"), read_rows(d / "c_mixed.jsonl")
    A = analyse_a(a_rows, hours.get("a")) if a_rows else None
    B, F, O = analyse_b(b_fp, b_ours)
    C = analyse_c(c_rows, F, O, A) if c_rows else None
    L = [f"# Overnight run report ({d.name})", "", "Protocol: `benchmarks/preregistered/foul_play_singles_protocol.md`, addendum 2.", ""]
    L += ["## a. Foul Play (300 ms) vs our bot, seeds 1-4", ""]
    if A:
        L += ["| games | failed | pairs | Foul Play win % [95%] | real-team pairs | Wilson over games | illegal: FP / ours (games) | games/h | passes |",
              "|---|---|---|---|---|---|---|---|---|",
              f"| {A['games']} | {A['failed']} ({pct(A['fail_rate'])}%) | {A['pairs']} | {ci_str(A['fp_win'], A['lo'], A['hi'])} "
              f"| {ci_str(*A['real'])} ({A['real_pairs']}) | {ci_str(*A['wilson'])} | {A['fp_illegal_games']} / {A['our_illegal_games']} "
              f"| {A['games_per_hour']:.0f} | {'**yes**' if A['passes'] else 'no'} |" if A['games_per_hour'] else
              f"| {A['games']} | {A['failed']} | {A['pairs']} | {ci_str(A['fp_win'], A['lo'], A['hi'])} | {ci_str(*A['real'])} "
              f"| {ci_str(*A['wilson'])} | {A['fp_illegal_games']} / {A['our_illegal_games']} | – | {'yes' if A['passes'] else 'no'} |", ""]
        L += ["Pass rule: win rate >= 55% and lower 95% CI end > 50%, at most 2% failed games, >= 1,000 games/h.", ""]
    else:
        L += ["(no games)", ""]
    L += ["## b. Foul Play on both sides: the five teams", "",
          "| team | Foul Play both sides [Wilson] | our bot both sides | FP − ours, paired [95%] | real 34: FP / ours | real 34: FP − ours |",
          "|---|---|---|---|---|---|"]
    for t in SHORTS:
        x = B["teams"][t]
        L.append(f"| {t} | {ci_str(*x['fp'])} (n={x['n_fp']}) | {ci_str(*x['ours'])} (n={x['n_ours']}) "
                 f"| {ci_str(*x['fp_minus_ours'], signed=True) if x['fp_minus_ours'] else '–'} "
                 f"| {pct(x['real_fp'])} / {pct(x['real_ours'])} | {ci_str(*x['real_fp_minus_ours'], signed=True) if x['real_fp_minus_ours'] else '–'} |")
    L += ["", f"Rank, Foul Play: {' > '.join(B.get('rank_fp', []))}", f"Rank, ours: {' > '.join(B.get('rank_ours', []))}", "",
          "Paired differences between teams (row − column team), t over opponents, Bonferroni over 10 pairs (two-sided 99.5%):", "",
          "| pilot | pair | all opponents | excl. 0 | real 34 | excl. 0 |", "|---|---|---|---|---|---|"]
    for key, v in B["pairs"].items():
        pilot, t1, t2 = key.split("|")
        rv = B["pairs_real"].get(key)
        L.append(f"| {pilot} | {t1} − {t2} | {ci_str(v['diff'], v['lo'], v['hi'], True)} | {'yes' if v['excludes_0'] else ''} "
                 f"| {ci_str(rv['diff'], rv['lo'], rv['hi'], True) if rv else '–'} | {'yes' if rv and rv['excludes_0'] else ''} |")
    L += ["", "## c. Mixed pilots", ""]
    if C and any(x.get("opp_pilot") for x in [C["search_pooled"], *C["teams"].values()]):
        L += [f"Generic edge from part a (Foul Play win % − 50): {100 * C['edge_a']:+.1f} (se {100 * C['se_edge_a']:.1f}). "
              "For a generic team, both effects below would equal this edge; the excess is effect − edge.", "",
              "| teams | opponents | cells FF / OO / FO / OF | opponent-pilot effect [95%] | excess [95%] | team-pilot effect [95%] | excess [95%] |",
              "|---|---|---|---|---|---|---|"]
        for label, x in [("4 search teams", C["search_pooled"])] + [(t, C["teams"][t]) for t in SHORTS]:
            if not x.get("opp_pilot"):
                continue
            c = x["cells"]; op, tp = x["opp_pilot"], x["team_pilot"]
            L.append(f"| {label} | {x['n_opp']} | {pct(c['ff'])} / {pct(c['oo'])} / {pct(c['fo'])} / {pct(c['of'])} "
                     f"| {ci_str(op['effect'], op['lo'], op['hi'], True)} | {ci_str(op['excess'], op['excess_lo'], op['excess_hi'], True)} "
                     f"| {ci_str(tp['effect'], tp['lo'], tp['hi'], True)} | {ci_str(tp['excess'], tp['excess_lo'], tp['excess_hi'], True)} |")
        L += ["", "FF: Foul Play pilots both; OO: our bot both; FO: Foul Play on the team vs our bot; OF: our bot on the team vs Foul Play.",
              f"- Tuned to beat our bot (search teams' opponent-pilot excess > 0, CI excludes 0): **{'yes' if C['tuned_to_our_bot'] else 'no'}**",
              f"- Foul Play doesn't know how to play them (team-pilot excess < 0, CI excludes 0): **{'yes' if C['fp_cannot_play_them'] else 'no'}**", ""]
    else:
        L += ["(not enough games)", ""]
    L += ["## Games and time", "", "| part | games | hours | games/h |", "|---|---|---|---|"]
    for k, (n, h) in hours.items():
        L.append(f"| {k} | {n} | {h:.2f} | {n / h:.0f} |" if h else f"| {k} | {n} | – | – |")
    (d / "report.md").write_text("\n".join(L) + "\n")
    (d / "report.json").write_text(json.dumps({"a": A, "b": B, "c": C, "hours": hours}, indent=1, default=str))
    print("\n".join(L))
