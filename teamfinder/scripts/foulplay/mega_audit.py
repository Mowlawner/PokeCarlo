"""Mega audit (1): per pilot and per Mega, from battle logs.

  mega_audit.py table RUN.jsonl [RUN.jsonl ...]    # brought / evolves-when-it-could / turn, per pilot and Mega
  mega_audit.py decisions DECISIONS.jsonl           # Foul Play's own decision log (fp_worker FP_DECISION_LOG)

Runs understood: fp_match duels (FP vs ours; `fp_team` / `our_team` / `our_side`) and fp_rescore runs (`team_side`,
pilot both sides; FP for rows with `ms` > 0, ours for `ms` == 0) including the mixed-pilot rows (`team_pilot` /
`opp_pilot`).

Definitions, per side and game:
- holder: a team member holding its Mega Stone (from the team file, so this is exact, not inferred);
- brought: the holder was sent out at least once (a holder brought but never sent out is invisible in the public log);
- chance: the start of a turn (`|turn|`) with the holder active, not yet Mega Evolved, and no Mega used by that side yet.
  Showdown offers Mega Evolution at exactly these decisions. Forced switches inside a turn are not chances.
- evolved: a `-mega` by that side before the next `|turn|`; "turn" is the battle turn it happened on.
"""
from __future__ import annotations

import gzip, json, statistics, sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(Path(__file__).parent))


def load(run: Path):
    rows = {}
    for line in run.read_text().splitlines():
        try:
            r = json.loads(line)
        except json.JSONDecodeError:
            continue
        rows[r["job"]] = r
    logs = {}
    lp = Path(str(run) + ".logs.gz")
    if lp.exists():
        try:
            with gzip.open(lp, "rt") as fh:
                for line in fh:
                    try:
                        d = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    logs[d["job"]] = [l[1:] if l.startswith("|") else l for l in d["log"]]
        except (EOFError, OSError):
            pass                                        # a run stopped mid-write: keep what was read
    return rows, logs


def side_info(r):
    """[(side, team_name, pilot)] for both sides of a row."""
    if "fp_team" in r:
        ours = r["our_side"]; fp = "p2" if ours == "p1" else "p1"
        return [(fp, r["fp_team"], "fp"), (ours, r["our_team"], "ours")]
    ts = r["team_side"]; os_ = "p2" if ts == "p1" else "p1"
    tp = r.get("team_pilot") or ("fp" if r.get("ms", 0) else "ours")
    op = r.get("opp_pilot") or tp
    return [(ts, r["team_full"] if "team_full" in r else r["team"], tp), (os_, r["opp"], op)]


def teams():
    from fp_logs import teams_by_name
    from md_inventory import five_teams
    T = teams_by_name()
    for short, t in five_teams().items():
        T[short] = t
    return T


def holder_map(team):
    from fp_match import is_stone
    return {s.species: s.item for s in team.sets if is_stone(s.item)}


def base_of(species: str) -> str:
    return species.split("-Mega")[0]


def game_events(log, side, holders):
    """Yield per-holder dicts: brought, chances, evolved_turn, chances_before_evolving."""
    ident_species = {}; active = None; megad = False; turn = 0
    out = {h: {"brought": False, "chances": 0, "evolved_turn": None, "passed": 0, "chance_turns": []} for h in holders}
    pending = None                                     # holder with a chance this turn
    for m in log:
        p = m.split("|")
        if p[0] in ("switch", "drag", "replace") and p[1].startswith(side):
            name = p[1].split(": ", 1)[1]; sp = p[2].split(",")[0]
            ident_species.setdefault(name, sp)
            active = ident_species[name]
            for h in holders:
                if base_of(active) == base_of(h) or active == h:
                    out[h]["brought"] = True
        elif p[0] == "turn":
            if pending is not None and out[pending]["evolved_turn"] is None:
                out[pending]["passed"] += 1
            pending = None
            turn = int(p[1])
            if not megad and active is not None:
                for h in holders:
                    if active == h and out[h]["evolved_turn"] is None:
                        out[h]["chances"] += 1; out[h]["chance_turns"].append(turn); pending = h
        elif p[0] == "-mega" and p[1].startswith(side):
            megad = True
            for h in holders:
                if h.split("-")[0] == p[2].split("-")[0]:          # -mega names the base species (Floette, not Floette-Eternal)
                    out[h]["evolved_turn"] = turn
            pending = None
        elif p[0] == "detailschange" and p[1].startswith(side) and "-Mega" in p[2]:
            name = p[1].split(": ", 1)[1]
            ident_species[name] = ident_species.get(name, p[2].split(",")[0])
    return out


def table(runs):
    T = teams()
    agg = defaultdict(lambda: defaultdict(list))       # (pilot, mega stone holder species) -> lists
    for run in runs:
        rows, logs = load(Path(run))
        for job, r in rows.items():
            if job not in logs or r.get("outcome") in (None, "harness_error", "fp_crash", "timeout"):
                continue
            for side, tname, pilot in side_info(r):
                team = T.get(tname)
                if team is None:
                    continue
                hm = holder_map(team)
                if not hm:
                    continue
                ev = game_events(logs[job], side, list(hm))
                for h, e in ev.items():
                    a = agg[(pilot, h)]
                    a["on_team"].append(1)
                    a["brought"].append(int(e["brought"]))
                    if e["chances"]:
                        a["had_chance"].append(1)
                        a["evolved"].append(int(e["evolved_turn"] is not None))
                        a["first_chance"].append(int(e["evolved_turn"] is not None and e["passed"] == 0))
                        a["passed"].append(e["passed"])
                        a["chances"].append(e["chances"])
                        if e["evolved_turn"] is not None:
                            a["turn"].append(e["evolved_turn"])
    return agg


def print_table(agg, min_games=0):
    megas = sorted({h for _, h in agg}, key=lambda h: -sum(len(agg[(p, h)]["on_team"]) for p in ("fp", "ours")))
    pct = lambda xs: f"{100 * sum(xs) / len(xs):.0f}" if xs else "–"
    print("| Mega holder | pilot | games on team | brought % | games with a chance | evolved % | at first chance % | chances passed (mean) | evolve turn (median) |")
    print("|---|---|---|---|---|---|---|---|---|")
    tot = {p: defaultdict(list) for p in ("fp", "ours")}
    for h in megas:
        for p in ("fp", "ours"):
            a = agg.get((p, h))
            if not a or len(a["on_team"]) < min_games:
                continue
            for k, v in a.items():
                tot[p][k] += v
            print(f"| {h} | {p} | {len(a['on_team'])} | {pct(a['brought'])} | {len(a['had_chance'])} | {pct(a['evolved'])} "
                  f"| {pct(a['first_chance'])} | {statistics.mean(a['passed']) if a['passed'] else 0:.2f} "
                  f"| {statistics.median(a['turn']) if a['turn'] else '–'} |")
    for p in ("fp", "ours"):
        a = tot[p]
        if a["on_team"]:
            print(f"| **all** | {p} | {len(a['on_team'])} | {pct(a['brought'])} | {len(a['had_chance'])} | {pct(a['evolved'])} "
                  f"| {pct(a['first_chance'])} | {statistics.mean(a['passed']):.2f} | {statistics.median(a['turn']) if a['turn'] else '–'} |")



# ---------------------------------------------------------------------------------------------------------------------
# Foul Play's own decisions (fp_worker.py with FP_DECISION_LOG=<dir>)

def pooled(samples):
    """Foul Play's final policy: sum over sampled searches of chance * visits / total (fp/search/main.py)."""
    pol = {}
    for s in samples or []:
        for k, (v, _) in s["opts"].items():
            pol[k] = pol.get(k, 0.0) + s["chance"] * v / max(1, s["total"])
    return pol


def mean_score(samples, opt):
    num = den = 0.0
    for s in samples or []:
        v, sc = s["opts"].get(opt, (0, None))
        if v and sc is not None:
            num += v * sc; den += v
    return num / den if den else None


def load_decisions(paths):
    recs = []
    for p in paths:
        pp = Path(p)
        files = sorted(pp.glob("*.jsonl")) if pp.is_dir() else [pp]
        for f in files:
            for line in f.read_text().splitlines():
                try:
                    recs.append(json.loads(line))
                except json.JSONDecodeError:
                    pass
    return recs


def is_stone_id(item):
    return bool(item) and item != "eviolite" and item.endswith(("ite", "itex", "itey", "itez"))


def classify(r):
    """Sort a 'could Mega Evolve and didn't' decision. Returns (category, cause, detail).

    Categories (fixed before reading the results):
    - good reason to wait: the search clearly prefers the non-Mega option (>= 1.33x its Mega twin's share and a mean
      score at least 0.02 higher), or it switches out with the switch ahead of every move family, or a second Mega
      Stone holder is alive in the back (saving the Mega is a real option);
    - no real difference: the game is decided (best option's mean score >= 0.95 or <= 0.05);
    - mistake: otherwise, i.e. the Mega twin scored at least as well (within 0.02) but lost the pick, through the
      75%-of-best random pick between near-equal twins ("tie pick") or through visits split between a move and its Mega
      twin so another option came out on top ("split").
    """
    pol = pooled(r["samples"]); ch = r["choice"]
    best = max(pol.values()) if pol else 0
    fam = {}
    for k, v in pol.items():
        fam[k.removesuffix("-mega")] = fam.get(k.removesuffix("-mega"), 0) + v
    top_score = mean_score(r["samples"], max(pol, key=pol.get)) if pol else None
    second_holder = any(is_stone_id(p.get("item")) and p.get("hp", 0) > 0 for p in r.get("reserve") or [])
    detail = {"choice": ch, "p_choice": round(pol.get(ch, 0), 3), "p_mega_twin": round(pol.get(ch + "-mega", 0), 3),
              "s_choice": mean_score(r["samples"], ch), "s_mega_twin": mean_score(r["samples"], ch + "-mega"),
              "best_family": max(fam, key=fam.get) if fam else None, "p_best_family": round(max(fam.values()), 3) if fam else 0,
              "top_score": top_score, "second_holder": second_holder}
    if ch.startswith("switch "):
        best_move_fam = max((v for k, v in fam.items() if not k.startswith("switch ")), default=0)
        if pol.get(ch, 0) >= best_move_fam:
            return "good reason to wait", "switch ahead of every move", detail
        if top_score is not None and (top_score >= 0.95 or top_score <= 0.05):
            return "no real difference", "game decided", detail
        if second_holder:
            return "good reason to wait", "second holder in the back", detail
        return "mistake", "split", detail
    pc, pm = pol.get(ch, 0), pol.get(ch + "-mega", 0)
    sc, sm = detail["s_choice"], detail["s_mega_twin"]
    if sc is not None and sm is not None and pc >= 1.33 * pm and sc >= sm + 0.02:
        return "good reason to wait", "search prefers waiting", detail
    if top_score is not None and (top_score >= 0.95 or top_score <= 0.05):
        return "no real difference", "game decided", detail
    if second_holder:
        return "good reason to wait", "second holder in the back", detail
    cause = "tie pick" if pm >= 0.75 * best or pc + pm > best + 1e-9 and pm < pc else "split"
    if fam.get(ch, 0) < max(fam.values()) - 1e-9:
        cause = "split"
    return "mistake", cause, detail


def decisions(paths, show=0):
    from collections import Counter
    recs = load_decisions(paths)
    mv = [r for r in recs if r["kind"] == "move"]
    could = [r for r in mv if r["can_mega_req"]]
    didnt = [r for r in could if not (r["choice"] or "").endswith("-mega")]
    lost = [r for r in could if (r["choice"] or "").endswith("-mega") and " mega" not in (r["message"] or "")]
    no_opt = [r for r in could if not any(k.endswith("-mega") for s in r["samples"] or [] for k in s["opts"])]
    print(f"{len(mv)} move decisions; Mega available in {len(could)}; chose Mega {len(could) - len(didnt)}; "
          f"didn't {len(didnt)}; Mega chosen but missing from the command: {len(lost)}; "
          f"Mega available but no Mega option in the search: {len(no_opt)}")
    cats = Counter(); causes = Counter(); rows = []
    for r in didnt:
        cat, cause, d = classify(r)
        cats[cat] += 1; causes[(cat, cause)] += 1
        rows.append((cat, cause, r, d))
    for k, v in cats.most_common():
        print(f"  {k}: {v}")
    for (k, c), v in sorted(causes.items()):
        print(f"    {k} / {c}: {v}")
    for cat, cause, r, d in rows[:show]:
        fmt = lambda x: "–" if x is None else f"{x:.3f}"
        print(f"- [{cat} / {cause}] {r['tag']} t{r['turn']} {r['active']['name']} vs {r['opp_active']['name']} "
              f"({r['active']['hp']}/{r['active']['maxhp']} vs {r['opp_active']['hp']}/{r['opp_active']['maxhp']}): "
              f"chose {d['choice']} p={d['p_choice']} s={fmt(d['s_choice'])}; Mega twin p={d['p_mega_twin']} "
              f"s={fmt(d['s_mega_twin'])}; best family {d['best_family']} p={d['p_best_family']}; top score {fmt(d['top_score'])}")
    return rows


def end_to_end(decision_dir, run):
    """Every decision where Foul Play chose a Mega move: did Showdown show a -mega for its side on that turn?"""
    recs = [r for r in load_decisions([decision_dir]) if r["kind"] == "move" and (r["choice"] or "").endswith("-mega")]
    rows, logs = load(Path(run))
    by_tag = {r.get("tag"): (r, logs.get(j)) for j, r in rows.items()}
    ok = missing = unknown = 0
    for d in recs:
        r, log = by_tag.get(d["tag"], (None, None))
        if not log:
            unknown += 1; continue
        fp = "p2" if r["our_side"] == "p1" else "p1"
        turn = None; seen = False
        for m in log:
            if m.startswith("turn|"):
                turn = int(m.split("|")[1])
            elif turn == d["turn"] and m.startswith("-mega|" + fp):
                seen = True
        ok += seen; missing += not seen
    print(f"Mega chosen: {len(recs)}; -mega in Showdown that turn: {ok}; missing: {missing}; game not found: {unknown}")

if __name__ == "__main__":
    if sys.argv[1] == "table":
        args = [a for a in sys.argv[2:] if not a.startswith("--")]
        print_table(table(args), int(next((a.split("=")[1] for a in sys.argv if a.startswith("--min=")), 0)))
    elif sys.argv[1] == "decisions":
        args = [a for a in sys.argv[2:] if not a.startswith("--")]
        decisions(args, int(next((a.split("=")[1] for a in sys.argv if a.startswith("--show=")), 0)))
    elif sys.argv[1] == "e2e":
        end_to_end(sys.argv[2], sys.argv[3])
