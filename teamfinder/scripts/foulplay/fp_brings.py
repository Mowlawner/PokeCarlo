"""Bring/lead comparison between pilots for the five singles teams, from the saved overnight games only.

  fp_brings.py [RUN_DIR] [--out OUT_DIR]      # default data/runs/overnight

Sources (no new games):
  - our bot on the team: the team side's own |request| lines in the saved Showdown log give the exact 3 brought
    (b_ours: team vs our bot; c "ourT": team vs Foul Play).
  - Foul Play on the team: its preview pick ("fp.search.bss Choice: a,b,c", lead first) from the worker log
    (data/runs/foulplay/<worker>.log), matched to the game by worker name (from |player|) and start time
    (worker "Initialized" time vs the log's first |t:|). Every match is checked: the 3 picked must contain every
    species the team side showed in the game (b_fp: team vs Foul Play; c "fpT": team vs our bot).
  - lead = the team side's first |switch| in the game log (all games).

Cells that hold the opponent pilot fixed (the clean comparison of the team pilot):
  vs our bot:    FP on team = c fpT    | ours on team = b_ours
  vs Foul Play:  FP on team = b_fp     | ours on team = c ourT
Brings are chosen per opponent, so per-bring win rates are confounded with the matchup: hints, not proof.
"""
from __future__ import annotations

import gzip, json, math, re, sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts" / "experiments"), str(Path(__file__).parent)]
WLOGS = ROOT / "data" / "runs" / "foulplay"


def tid(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def wilson(k, n, z=1.96):
    if n == 0:
        return (float("nan"),) * 3
    p = k / n; d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d; h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return 100 * p, 100 * (c - h), 100 * (c + h)


def species_of(details: str) -> str:
    """Out-of-battle species id: drops in-battle forme suffixes (Mega, Mimikyu-Busted, Aegislash-Blade)."""
    name = details.split(",")[0]
    name = re.sub(r"-(Mega(-[XYZ])?|Busted|Blade)$", "", name)
    return tid(name)


def worker_index(name: str) -> list[tuple[float, str, list[str]]]:
    """(epoch, tag, choice) per battle this worker started."""
    out, cur = [], None
    p = WLOGS / f"{name}.log"
    if not p.exists():
        return out
    with p.open(errors="replace") as fh:
        for line in fh:
            if "Initialized battle-" in line:
                ts = datetime.strptime(line[:19], "%Y-%m-%d %H:%M:%S").timestamp()
                cur = [ts, line.split("Initialized ")[1].split()[0], None]
                out.append(cur)
            elif "fp.search.bss Choice:" in line and cur is not None and cur[2] is None:
                cur[2] = [tid(x) for x in line.rsplit("Choice:", 1)[1].strip().split(",")]
    return [tuple(x) for x in out if x[2]]


def parse_log(log: list[str]):
    players, t0, req_bring, leads, shown = {}, None, {}, {}, defaultdict(set)
    for x in log:
        if x.startswith("|player|"):
            f = x.split("|"); players[f[2]] = f[3]
        elif x.startswith("|t:|") and t0 is None:
            t0 = int(x.split("|")[2])
        elif x.startswith("|request|") and not req_bring.get("done"):
            try:
                r = json.loads(x[len("|request|"):])
            except Exception:                                           # noqa: BLE001
                continue
            if r.get("teamPreview") or "side" not in r:
                continue
            req_bring["side"] = r["side"]["id"]
            req_bring["mons"] = [species_of(p["details"]) for p in r["side"]["pokemon"]]
            req_bring["done"] = True
        elif x.startswith(("|switch|", "|drag|")):
            f = x.split("|"); side = f[2][:2]; sp = species_of(f[3])
            leads.setdefault(side, sp); shown[side].add(sp)
    return players, t0, req_bring, leads, shown


def load(run: Path):
    from md_inventory import five_teams
    five = five_teams()
    full2short = {t.name: k for k, t in five.items()}
    holders = {k: {tid(s.species) for s in t.sets if s.item and (s.item.endswith("ite") or re.search(r"ite [XYZ]$", s.item))}
               for k, t in five.items()}
    games, unmatched = [], Counter()
    windex, used = {}, set()

    def fp_pick(name, t0, shown):
        if name not in windex:
            windex[name] = worker_index(name)
        best = None
        for ts, tag, ch in windex[name]:
            d = abs(ts - t0)
            if d <= 20 and tag not in used and shown <= set(ch) and (best is None or d < best[0]):
                best = (d, ch, tag)
        if best:
            used.add(best[2])
        return best[1] if best else None

    specs = [("b_fp", "fp", "fp"), ("b_ours", "ours", "ours"), ("c_mixed", None, None)]
    for part, tp, op in specs:
        rows = {}
        for line in open(run / f"{part}.jsonl"):
            try:
                r = json.loads(line)
            except Exception:                                           # noqa: BLE001
                continue
            rows[r["job"]] = r
        with gzip.open(run / f"{part}.jsonl.logs.gz", "rt") as g:
            for line in g:
                try:
                    e = json.loads(line)
                except Exception:                                       # noqa: BLE001
                    continue
                r = rows.get(e["job"])
                if r is None:
                    continue
                players, t0, req, leads, shown = parse_log(e["log"])
                if part == "c_mixed":
                    short, opp, k, kind = e["job"].split("|")
                    team_pilot, opp_pilot = ("fp", "ours") if kind == "fpT" else ("ours", "fp")
                    our_side = r["our_side"]
                    side = ("p2" if our_side == "p1" else "p1") if kind == "fpT" else our_side
                    won = (r["outcome"] == "fp_win") if kind == "fpT" else (r["outcome"] == "our_win")
                else:
                    short, opp, k = e["job"].split("|")
                    team_pilot, opp_pilot = tp, op
                    side = r["team_side"]
                    if r["outcome"] not in ("team_win", "opp_win"):
                        continue
                    won = r["outcome"] == "team_win"
                bring = None
                if team_pilot == "ours":
                    if req.get("side") == side:
                        bring = req["mons"]
                else:
                    ch = fp_pick(players.get(side, ""), t0, shown[side])
                    if ch:
                        bring = ch
                if bring is None:
                    unmatched[(part, team_pilot)] += 1
                    continue
                lead = leads.get(side, bring[0])
                games.append(dict(part=part, team=short, opp=opp, k=k, team_pilot=team_pilot, opp_pilot=opp_pilot,
                                  bring=tuple(sorted(bring)), lead=lead, won=won,
                                  n_holders=len(set(bring) & holders[short]),
                                  holders=tuple(sorted(set(bring) & holders[short]))))
    return games, unmatched, holders, five


def fmt(p):
    return f"{p[0]:.1f} [{p[1]:.0f}, {p[2]:.0f}]"


def report(run: Path, out: Path):
    games, unmatched, holders, five = load(run)
    out.mkdir(parents=True, exist_ok=True)
    with gzip.open(out / "brings_games.jsonl.gz", "wt") as fh:
        for g in games:
            fh.write(json.dumps(g) + "\n")
    L = ["# Brings and leads by pilot (saved overnight games only)", "",
         "Opponent pilot held fixed: *vs ours* compares FP on the team (part c) with our bot on the team (part b);",
         "*vs FP* compares FP on the team (part b) with our bot on the team (part c). Brings are picked per opponent,",
         "so a bring's win rate mixes bring quality with matchup: treat everything here as a hint.", "",
         f"Games without a recovered bring (dropped): {dict(unmatched) or 'none'}", ""]
    summary = {}
    for short in five:
        L += [f"## {short}", "", f"Mega holders: {', '.join(sorted(holders[short])) or 'none'}", ""]
        for opp_pilot in ("ours", "fp"):
            cell = {tp: [g for g in games if g["team"] == short and g["opp_pilot"] == opp_pilot and g["team_pilot"] == tp]
                    for tp in ("fp", "ours")}
            L += [f"### vs {'our bot' if opp_pilot == 'ours' else 'Foul Play'}: FP on team n={len(cell['fp'])}, "
                  f"ours on team n={len(cell['ours'])}", ""]
            # holders
            L += ["| pilot | win % [Wilson] | 0 holders | 1 holder | 2 holders | win% with ≥1 holder | win% with 0 |", "|---|---|---|---|---|---|---|"]
            for tp in ("fp", "ours"):
                gs = cell[tp]; n = len(gs) or 1
                hc = Counter(min(g["n_holders"], 2) for g in gs)
                w1 = [g for g in gs if g["n_holders"] >= 1]; w0 = [g for g in gs if g["n_holders"] == 0]
                L.append(f"| {tp} | {fmt(wilson(sum(g['won'] for g in gs), len(gs)))} | {100*hc[0]/n:.0f}% | {100*hc[1]/n:.0f}% | "
                         f"{100*hc[2]/n:.0f}% | {fmt(wilson(sum(g['won'] for g in w1), len(w1)))} (n={len(w1)}) | "
                         f"{fmt(wilson(sum(g['won'] for g in w0), len(w0)))} (n={len(w0)}) |")
            L.append("")
            # common brings
            bc = Counter(); [bc.update([g["bring"]]) for tp in cell for g in cell[tp]]
            L += ["| bring | FP: share, win % (n) | ours: share, win % (n) |", "|---|---|---|"]
            for b, _ in bc.most_common(8):
                cols = []
                for tp in ("fp", "ours"):
                    gs = [g for g in cell[tp] if g["bring"] == b]
                    cols.append(f"{100*len(gs)/max(1,len(cell[tp])):.0f}%, {fmt(wilson(sum(g['won'] for g in gs), len(gs)))} ({len(gs)})")
                L.append(f"| {' / '.join(b)} | {cols[0]} | {cols[1]} |")
            L.append("")
            lc = Counter(); [lc.update([g["lead"]]) for tp in cell for g in cell[tp]]
            L += ["| lead | FP: share, win % (n) | ours: share, win % (n) |", "|---|---|---|"]
            for ld, _ in lc.most_common(6):
                cols = []
                for tp in ("fp", "ours"):
                    gs = [g for g in cell[tp] if g["lead"] == ld]
                    cols.append(f"{100*len(gs)/max(1,len(cell[tp])):.0f}%, {fmt(wilson(sum(g['won'] for g in gs), len(gs)))} ({len(gs)})")
                L.append(f"| {ld} | {cols[0]} | {cols[1]} |")
            L.append("")
            # decomposition: gap = mix + play, and the same-opponent-same-bring paired play gap
            def rates(gs, key):
                d = defaultdict(list)
                for g in gs:
                    d[g[key]].append(g["won"])
                return {b: (len(v), sum(v) / len(v)) for b, v in d.items()}
            F, O = cell["fp"], cell["ours"]
            if F and O:
                wf = sum(g["won"] for g in F) / len(F); wo = sum(g["won"] for g in O) / len(O)
                rf, ro = rates(F, "bring"), rates(O, "bring")
                # play gap on O's bring mix, over brings both pilots used (O's share renormalised)
                common = [b for b in ro if b in rf]
                wt = sum(ro[b][0] for b in common)
                play = sum(ro[b][0] * (rf[b][1] - ro[b][1]) for b in common) / wt if wt else float("nan")
                # same opponent, same bring: paired
                by = defaultdict(lambda: {"fp": [], "ours": []})
                for g in F + O:
                    by[(g["opp"], g["bring"])][g["team_pilot"]].append(g["won"])
                diffs = [sum(v["fp"]) / len(v["fp"]) - sum(v["ours"]) / len(v["ours"]) for v in by.values() if v["fp"] and v["ours"]]
                m = sum(diffs) / len(diffs) if diffs else float("nan")
                sd = math.sqrt(sum((d - m) ** 2 for d in diffs) / (len(diffs) - 1)) if len(diffs) > 1 else float("nan")
                se = sd / math.sqrt(len(diffs)) if diffs else float("nan")
                cover = 100 * wt / len(O)
                L += [f"Gap FP − ours on team: {100*(wf-wo):+.1f}. Same bring, reweighted to our bot's bring mix "
                      f"(brings both used, {cover:.0f}% of our bot's games): play gap {100*play:+.1f}, so bring mix ≈ "
                      f"{100*((wf-wo)-play):+.1f}. Same opponent and same bring ({len(diffs)} matched cells): "
                      f"{100*m:+.1f} [{100*(m-1.96*se):+.1f}, {100*(m+1.96*se):+.1f}].", ""]
                summary[(short, opp_pilot)] = dict(gap=100 * (wf - wo), play=100 * play, mix=100 * ((wf - wo) - play),
                                                   matched=len(diffs), matched_gap=100 * m, matched_se=100 * se,
                                                   cover=cover)
    L += ["## Summary: how much of the FP − ours gap (team pilot, opponent pilot fixed) is bring mix", "",
          "| team | vs | gap | play gap, same bring | bring mix | same opp + bring: gap [95%] (cells) |", "|---|---|---|---|---|---|"]
    for (short, op), s in summary.items():
        L.append(f"| {short} | {op} | {s['gap']:+.1f} | {s['play']:+.1f} | {s['mix']:+.1f} | "
                 f"{s['matched_gap']:+.1f} [{s['matched_gap']-1.96*s['matched_se']:+.1f}, {s['matched_gap']+1.96*s['matched_se']:+.1f}] ({s['matched']}) |")
    # Takeout vs Foul Play, all Takeout games against FP opponents (either team pilot)
    tk = [g for g in games if g["team"] == "Takeout" and g["opp_pilot"] == "fp"]
    L += ["", "## Takeout against Foul Play opponents (both team pilots pooled; n = %d)" % len(tk), "",
          "| bring | n | win % [Wilson] | FP pilot n, win % | ours pilot n, win % |", "|---|---|---|---|---|"]
    bc = Counter(g["bring"] for g in tk)
    for b, n in bc.most_common(10):
        gs = [g for g in tk if g["bring"] == b]
        f_ = [g for g in gs if g["team_pilot"] == "fp"]; o_ = [g for g in gs if g["team_pilot"] == "ours"]
        L.append(f"| {' / '.join(b)} | {n} | {fmt(wilson(sum(g['won'] for g in gs), n))} | {len(f_)}, "
                 f"{100*sum(g['won'] for g in f_)/max(1,len(f_)):.0f} | {len(o_)}, {100*sum(g['won'] for g in o_)/max(1,len(o_)):.0f} |")
    L += ["", "| lead | n | win % [Wilson] | FP pilot n, win % | ours pilot n, win % |", "|---|---|---|---|---|"]
    for ld, n in Counter(g["lead"] for g in tk).most_common(6):
        gs = [g for g in tk if g["lead"] == ld]
        f_ = [g for g in gs if g["team_pilot"] == "fp"]; o_ = [g for g in gs if g["team_pilot"] == "ours"]
        L.append(f"| {ld} | {n} | {fmt(wilson(sum(g['won'] for g in gs), n))} | {len(f_)}, "
                 f"{100*sum(g['won'] for g in f_)/max(1,len(f_)):.0f} | {len(o_)}, {100*sum(g['won'] for g in o_)/max(1,len(o_)):.0f} |")
    (out / "brings.md").write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    argv = sys.argv[1:]
    if "--out" in argv:
        i = argv.index("--out"); argv = argv[:i] + argv[i + 2:]
    a = [x for x in argv if not x.startswith("--")]
    run = Path(a[0]) if a else ROOT / "data" / "runs" / "overnight"
    out = Path(sys.argv[sys.argv.index("--out") + 1]) if "--out" in sys.argv else run / "brings"
    report(run, out)
