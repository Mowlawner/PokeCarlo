"""Rebuild the 12 Reg M-D Battle Lab opponents (2026-12-26) from the three real lab reports in data/lab-md/.

Evaluation only: this pool must never be used by a search (it is not wired into any search default).

For each opponent:
  * candidate real teams = pkmn/teams VGC pastes (vendor/pkmn-teams-new, commit in the output) with the same six species;
    the one whose moves best match the moves the reports show for that opponent (union over the 3 reports) is used whole.
  * no same-roster team: each member separately takes the pkmn set of that species whose moves best match the report
    (ties: a team sharing more of the roster, then M-D over older regulations, then the newest paste).
Every field is labelled: moves `seen` (in a report) or `unseen`; item / ability / nature / spread `matched` (from a real
team with the same six) or `guessed` (from another team's set of that species).

    build_copy.py   -> benchmarks/battle_lab_md.json (+ a readable summary on stdout)
"""
from __future__ import annotations

import json, re, subprocess, sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from teamfinder import labreport, showdown                     # noqa: E402
from teamfinder.dex import to_id                               # noqa: E402
from teamfinder.teams import Team, parse_team                  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
PKMN = ROOT.parent / "vendor" / "pkmn-teams-new"
REPORTS = sorted((ROOT / "data" / "lab-md").glob("*.md"))
OUT = ROOT / "benchmarks" / "battle_lab_md.json"
FORMAT = "gen9championsvgc2026regmd"
REG_RANK = {"regmd": 3, "regmc": 2, "regmb": 1, "regma": 0}
ALIAS = {"indeedeefemale": "indeedeef", "basculegionmale": "basculegion"}


def norm(s: str) -> str:
    s = to_id(s)
    return ALIAS.get(s, s)


def same(a: str, b: str) -> bool:
    a, b = norm(a), norm(b)
    return a == b or (a.startswith(b) and len(b) > 4) or (b.startswith(a) and len(a) > 4)


def readme_rows() -> dict:
    out = {}
    for folder in PKMN.iterdir():
        if not folder.name.startswith("gen9championsvgc"):
            continue
        for line in (folder / "README.md").read_text().splitlines():
            m = re.match(r"\| (\d{4}-\d\d-\d\d) \|.*\]\(([0-9a-f]+)\) \| \[([^\]]+)\]\(([^)]+)\)", line)
            if m:
                out[(folder.name, m.group(2))] = {"date": m.group(1), "source": m.group(3), "url": m.group(4)}
    return out


def pkmn_teams() -> list[dict]:
    rows, meta = [], readme_rows()
    for folder in sorted(PKMN.iterdir()):
        if not folder.name.startswith("gen9championsvgc"):
            continue
        reg = folder.name.replace("gen9championsvgc2026", "")
        for f in sorted(folder.iterdir()):
            if f.name == "README.md":
                continue
            try:
                t = parse_team(f.read_text(encoding="utf-8"), name=f.name, format=FORMAT)
            except Exception:
                continue
            if len(t.sets) != 6:
                continue
            rows.append({"team": t, "folder": folder.name, "file": f.name, "reg": reg,
                         **meta.get((folder.name, f.name), {"date": "", "source": "", "url": ""})})
    return rows


def report_moves() -> dict[str, dict[str, int]]:
    """opponent -> move id -> uses summed over the three reports."""
    out: dict = defaultdict(lambda: defaultdict(int))
    for p in REPORTS:
        for name, o in labreport.parse_file(p)["opponents"].items():
            for mv, d in o["opp_moves"].items():
                out[name][to_id(mv)] += d["uses"]
    return out


def rosters() -> dict[str, dict]:
    rep = labreport.parse_file(REPORTS[0])
    return {n: {"roster": o["roster"], "player": None} for n, o in rep["opponents"].items()}


def set_moves(s) -> set[str]:
    return {to_id(m) for m in s.moves}


def species_move_freq(teams) -> dict:
    """species id -> move id -> number of pkmn VGC sets of that species with the move."""
    out: dict = defaultdict(lambda: defaultdict(int))
    for row in teams:
        for st in row["team"].sets:
            for m in st.moves:
                out[norm(st.species)][to_id(m)] += 1
    return out


_FREQ = None


def fill_missing(name, roster, sets, seen, teams) -> set:
    """Put each reported move that no member carries onto the member that (a) has a move the reports never show, (b) was
    brought at least as often as the move appeared in every report, and (c) carries the move most often in pkmn sets.
    Returns {(lab name, move id)} filled. Mutates `sets` (replaces the first unseen move)."""
    global _FREQ
    from dataclasses import replace
    if _FREQ is None:
        _FREQ = species_move_freq(teams)
    ops = [labreport.parse_file(p)["opponents"][name] for p in REPORTS]
    names = {}
    for p in REPORTS:
        for mv in labreport.parse_file(p)["opponents"][name]["opp_moves"]:
            names[to_id(mv)] = mv
    filled = set()
    allmv = set().union(*(set_moves(x) for x in sets))
    for mid in sorted(set(seen) - allmv, key=lambda m: -seen[m]):
        app = [o["opp_moves"].get(names[mid], {}).get("appearances") for o in ops]
        best = None
        for evidence in (True, False):          # first: species seen with the move in pkmn sets; then: validator-legal
            for i, (r, st) in enumerate(zip(roster, sets)):
                others = set().union(*(set_moves(x) for j, x in enumerate(sets) if j != i))
                spare = ([m for m in st.moves if to_id(m) not in seen] or
                         [m for m in st.moves if to_id(m) in others and to_id(m) != "protect"])   # duplicated elsewhere
                if not spare:
                    continue
                if any(a is not None and o["opp"].get(r, {}).get("brought", 0) + 1 < a for o, a in zip(ops, app)):
                    continue
                f = _FREQ[norm(st.species)].get(mid, 0)
                if evidence and not f:
                    continue
                if not evidence:
                    trial = replace(st, moves=tuple(names[mid] if m == spare[0] else m for m in st.moves))
                    t = Team((trial,), name="x", format=FORMAT)
                    if showdown.validate_teams(FORMAT, [t.to_showdown()])[0]:
                        continue
                if best is None or f > best[0]:
                    best = (f, i, spare[0])
            if best is not None:
                break
        if best is None:
            continue
        _, i, old = best
        sets[i] = replace(sets[i], moves=tuple(names[mid] if m == old else m for m in sets[i].moves))
        filled.add((roster[i], mid))
        allmv = set().union(*(set_moves(x) for x in sets))
    # last resort: swap one member's whole set for a real pkmn set of that species that carries a still-missing move and
    # loses no move the reports show (e.g. Assault Vest Archaludon: Electro Shot / Flash Cannon / Dragon Pulse / Snarl)
    for mid in sorted(set(seen) - allmv, key=lambda m: -seen[m]):
        covered = len(allmv & set(seen))
        best = None
        for i, st in enumerate(sets):
            items = {to_id(x.item or "") for j, x in enumerate(sets) if j != i}
            for row in teams:
                for cand in row["team"].sets:
                    if norm(cand.species) != norm(st.species) or mid not in set_moves(cand) or to_id(cand.item or "") in items:
                        continue
                    trial = set().union(*(set_moves(x) for j, x in enumerate(sets) if j != i)) | set_moves(cand)
                    gain = len(trial & set(seen)) - covered
                    key = (gain, REG_RANK.get(row["reg"], 0), row["date"])
                    if gain > 0 and (best is None or key > best[0]):
                        best = (key, i, cand, row)
        if best is None:
            continue
        _, i, cand, row = best
        sets[i] = cand
        filled.add((roster[i], "*set*", f"{row['folder']}/{row['file']}"))
        allmv = set().union(*(set_moves(x) for x in sets))
    return filled


def main():
    teams = pkmn_teams()
    moves = report_moves()
    head = {}
    for p in REPORTS:
        txt = p.read_text(encoding="utf-8")
        for blk in re.split(r"\n(?=## Opponent \d+ · )", txt)[1:]:
            name = re.sub(r"^## Opponent \d+ · ", "", blk.split("\n", 1)[0]).strip()
            pl = re.search(r"^- Opponent player: (.+)$", blk, re.M)
            head.setdefault(name, pl.group(1).strip() if pl else "")
    out_teams = []
    for num, (name, info) in enumerate(rosters().items(), 1):
        roster = info["roster"]
        seen = moves[name]

        def member(t, r):
            hits = [s for s in t.sets if same(r, s.species)]
            return hits[0] if len(hits) == 1 else None

        exact = [row for row in teams if all(member(row["team"], r) is not None for r in roster)]
        sets, prov = [], []
        if exact:
            def score(row):
                mv = set().union(*(set_moves(s) for s in row["team"].sets))
                return (len(mv & set(seen)), -len(set(seen) - mv), REG_RANK.get(row["reg"], 0), row["date"])
            best = max(exact, key=score)
            for r in roster:
                s = member(best["team"], r)
                sets.append(s)
                prov.append({"lab_name": r, "source": f"{best['folder']}/{best['file']}", "url": best["url"],
                             "date": best["date"], "fields": "matched"})
            how = f"same-roster team ({len(exact)} candidates; best move match)"
        else:
            used_items: set = set()
            for r in roster:
                cands = []
                for row in teams:
                    s = member(row["team"], r)
                    if s is None:
                        continue
                    shared = sum(any(same(x, y.species) for y in row["team"].sets) for x in roster)
                    cands.append((len(set_moves(s) & set(seen)), shared, REG_RANK.get(row["reg"], 0), row["date"], row, s))
                cands = [c for c in cands if to_id(c[5].item or "") not in used_items]     # Item Clause
                if not cands:
                    raise SystemExit(f"no pkmn set for {r} ({name})")
                best_c = max(cands, key=lambda c: c[:4])
                *_, row, s = best_c
                used_items.add(to_id(s.item or ""))
                sets.append(s)
                prov.append({"lab_name": r, "source": f"{row['folder']}/{row['file']}", "url": row["url"],
                             "date": row["date"], "fields": "guessed", "shared_roster": best_c[1]})
            how = "per-member sets (no same-roster team)"
        filled = fill_missing(name, roster, sets, seen, teams)
        for f in [f for f in filled if len(f) == 3]:          # whole set swapped: record its source
            k = roster.index(f[0])
            prov[k] = {**prov[k], "source": f[2], "fields": "guessed", "note": "set swapped to carry a reported move"}
        team = Team(tuple(sets), name=name, format=FORMAT, folder="Battle Lab M-D")
        allmv = set().union(*(set_moves(s) for s in sets))
        missing = sorted(set(seen) - allmv, key=lambda m: -seen[m])
        detail = []
        for s, pv in zip(sets, prov):
            mv = [{"move": m, "status": ("filled from report" if (pv["lab_name"], to_id(m)) in filled else
                                         "seen" if to_id(m) in seen else "unseen")} for m in s.moves]
            detail.append({**pv, "species": s.species, "item": s.item, "ability": s.ability, "nature": s.nature,
                           "evs": list(s.evs) if s.evs else None,
                           "status": {"item": pv["fields"], "ability": pv["fields"], "spread": pv["fields"],
                                      "nature": pv["fields"]}, "moves": mv})
        out_teams.append({"number": num, "name": name, "player": head.get(name, ""), "how": how,
                          "report_moves_missing": [(m, seen[m]) for m in missing],
                          "showdown": team.to_showdown(), "sets": detail})
    probs = showdown.validate_teams(FORMAT, [t["showdown"] for t in out_teams])
    for t, p in zip(out_teams, probs):
        t["validator"] = p
    commit = subprocess.run(["git", "-C", str(PKMN), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    OUT.write_text(json.dumps({"format": FORMAT, "built": "2026-12-26", "use": "evaluation only, never search",
                               "pkmn_teams_commit": commit, "reports": [p.name for p in REPORTS],
                               "teams": out_teams}, indent=1), encoding="utf-8")
    for t in out_teams:
        print(f"\n## {t['number']}. {t['name']} ({t['player']}) - {t['how']}; validator: {t['validator'] or 'ok'}")
        print(f"   report moves missing from the copy: {t['report_moves_missing']}")
        for s in t["sets"]:
            mv = ", ".join(m["move"] + ("" if m["status"] == "seen" else "*") for m in s["moves"])
            print(f"   {s['species']:18} @ {s['item'] or '-':16} {s['ability'] or '-':16} {s['fields']:8} {s['source']}  [{mv}]")


if __name__ == "__main__":
    main()
