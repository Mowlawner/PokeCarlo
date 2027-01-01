"""Build the extra real singles (BSS) held-out pool from publicly posted teams.

  import_real_bss.py [RAW_DIR]      # default data/runs/realbss (raw/*.txt + sources.jsonl, collected by hand/agent)

Steps (each rejection is recorded with its reason):
  1. parse each raw Showdown export (6 sets; classic EVs are converted to stat points, SP kept as is);
  2. completeness: each set needs item, ability, 4 moves, a nature and a spread. Teams missing any of these are kept only
     in the "filled" list, with the fields that were filled by default (neutral nature Serious, 0 stat points, the
     species' first ability, no item) and are NOT in the pool used by default. Rater suggestions that nobody played
     are rejected;
  3. legality: Showdown's validator for gen9championsbssregmd (the pinned checkout);
  4. near-duplicates: a team sharing >= 5 of 6 species with an earlier kept team, with any training-pool team, with
     the 150 generated held-out teams or with the 34 pkmn/teams real teams is dropped (exact copies included).
Output: benchmarks/real_bss/{teams.json, import_report.json}. Names are rbss-<sha1[:8]>. These teams are held-out only:
never a search prior, never a training opponent (teamfinder search never reads benchmarks/real_bss).
"""
from __future__ import annotations

import hashlib, json, re, sys, warnings
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT)]
from teamfinder import showdown                                                  # noqa: E402
from teamfinder.teams import parse_team, ScaleWarning                             # noqa: E402

FMT = "gen9championsbssregmd"
OUT = ROOT / "benchmarks" / "real_bss"


def sp_id(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def missing_fields(text: str) -> list[str]:
    miss = []
    for i, block in enumerate([b for b in re.split(r"\n\s*\n", text.strip()) if b.strip()]):
        lines = [l.strip() for l in block.splitlines() if l.strip()]
        head = lines[0]
        sp = head.split("@")[0].strip()
        if "@" not in head or not head.split("@", 1)[1].strip():
            miss.append(f"{sp}: item")
        if not any(l.lower().startswith("ability:") for l in lines):
            miss.append(f"{sp}: ability")
        if sum(l.startswith("-") for l in lines) < 4:
            miss.append(f"{sp}: moves")
        if not any(l.lower().endswith(" nature") for l in lines):
            miss.append(f"{sp}: nature")
        if not any(l.lower().startswith("evs:") for l in lines):
            miss.append(f"{sp}: spread")
    return miss


def species_set(team) -> set[str]:
    return {sp_id(s.species) for s in team.sets}


def main(raw: Path):
    from teamfinder.mdusage import load_pool
    from teamfinder import pkmnteams
    from dataclasses import replace
    from teamfinder.dex import Dex
    dex = Dex.load(FMT)
    src = {}
    if (raw / "sources.jsonl").exists():
        for line in (raw / "sources.jsonl").read_text().splitlines():
            try:
                r = json.loads(line); src[r["id"]] = r
            except (json.JSONDecodeError, KeyError):
                pass
    refs = [("training pool", t) for t in load_pool("train")]
    refs += [("generated held-out", t) for t in load_pool("held_out")]
    refs += [("pkmn/teams real", t) for _, _, t in pkmnteams.held_out("singles-md")]
    ref_sets = [(why, t.name, species_set(t)) for why, t in refs]

    rows, rejected = [], []
    for f in sorted((raw / "raw").glob("*.txt")):
        text = f.read_text(errors="replace")
        rid = f.stem
        info = src.get(rid, {})
        try:
            with warnings.catch_warnings(record=True) as w:
                warnings.simplefilter("always", ScaleWarning)
                team = parse_team(text, name="", format=FMT, folder="Real BSS")
            conv = [str(x.message) for x in w if issubclass(x.category, ScaleWarning)]
        except Exception as e:                                           # noqa: BLE001
            rejected.append({"id": rid, "reason": "parse error", "detail": str(e)[:200], "url": info.get("url")}); continue
        if len(team.sets) != 6:
            rejected.append({"id": rid, "reason": f"{len(team.sets)} sets, not 6", "url": info.get("url")}); continue
        miss = missing_fields(text)
        if "rater suggestion" in (info.get("context") or ""):
            rejected.append({"id": rid, "reason": "not a played team (rater suggestion)", "url": info.get("url")}); continue
        # A missing ability (posts often give only the Mega's ability) is filled with the species' first ability and
        # recorded in `filled`, so the team goes to the flagged list, not the default pool.
        sets = list(team.sets)
        for i, st in enumerate(sets):
            if not st.ability:
                ab = (dex.species.get(sp_id(st.species), {}).get("abilities") or [None])[0]
                abl = dex.species.get(sp_id(st.species), {}).get("abilities") or []
                if ab:
                    sets[i] = replace(st, ability=ab)
                    # a species with a single possible ability is determined, not guessed: not counted as filled
                    miss = [m for m in miss if not (m == f"{st.species}: ability" and len(abl) == 1)]
                    miss = [m if m != f"{st.species}: ability" else f"{st.species}: ability (filled: {ab})" for m in miss]
        miss = [m for m in miss if m != "Ditto: moves"]          # Ditto learns only Transform
        team = replace(team, sets=tuple(sets))
        rows.append({"id": rid, "team": team, "missing": miss, "converted": conv, "info": info})

    probs = showdown.validate_teams(FMT, [r["team"].to_showdown() for r in rows]) if rows else []
    kept, filled = [], []
    for r, p in zip(rows, probs):
        if p:
            rejected.append({"id": r["id"], "reason": "illegal", "detail": p[:4], "url": r["info"].get("url")}); continue
        ss = species_set(r["team"])
        dup = next(((why, n) for why, n, s in ref_sets if len(ss & s) >= 5), None)
        if dup is None:
            dup = next((("earlier collected team", k["id"]) for k in kept + filled if len(ss & species_set(k["team"])) >= 5), None)
        if dup:
            rejected.append({"id": r["id"], "reason": "near-duplicate", "detail": f"{dup[0]}: {dup[1]}", "url": r["info"].get("url")})
            continue
        (filled if r["missing"] else kept).append(r)

    def entry(r):
        tid = hashlib.sha1(r["team"].to_showdown().encode()).hexdigest()[:8]
        i = r["info"]
        return {"name": f"rbss-{tid}", "raw_id": r["id"], "text": r["team"].to_showdown(), "url": i.get("url"),
                "paste_url": i.get("paste_url"), "author": i.get("author"), "posted": i.get("posted"),
                "regulation": i.get("regulation"), "context": i.get("context"), "spread_units": i.get("spread_units"),
                "ev_converted": bool(r["converted"]), "filled": r["missing"]}
    OUT.mkdir(parents=True, exist_ok=True)
    data = {"format": FMT, "rule": __doc__.split("Steps")[1].split("Output")[0].strip(),
            "teams": [entry(r) for r in kept], "filled_teams": [entry(r) for r in filled]}
    (OUT / "teams.json").write_text(json.dumps(data, indent=1, ensure_ascii=False))
    rep = {"collected": len(rows) + sum(1 for x in rejected if x["reason"] in ("parse error",) or "sets" in x["reason"]),
           "kept_complete": len(kept), "kept_filled": len(filled),
           "rejected": dict(Counter(x["reason"] for x in rejected)), "rejections": rejected,
           "by_regulation": dict(Counter((r["info"].get("regulation") or "unstated") for r in kept)),
           "by_context": dict(Counter((r["info"].get("context") or "?").split()[0] for r in kept))}
    (OUT / "import_report.json").write_text(json.dumps(rep, indent=1, ensure_ascii=False))
    print(json.dumps({k: v for k, v in rep.items() if k != "rejections"}, indent=1))


def load_real_bss(include_filled: bool = False):
    """The kept teams as Team objects (held-out only)."""
    p = OUT / "teams.json"
    if not p.exists():
        return []
    d = json.loads(p.read_text())
    es = d["teams"] + (d["filled_teams"] if include_filled else [])
    return [parse_team(e["text"], name=e["name"], format=FMT, folder="Real BSS", scale="sp") for e in es]


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "data" / "runs" / "realbss")
