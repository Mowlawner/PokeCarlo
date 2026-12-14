"""pkmn/teams (https://github.com/pkmn/teams) as an opponent source.

The repo is cloned to `vendor/pkmn-teams` (gitignored); `scripts/import_pkmn_teams.py` reads the folders it finds there (never the README table),
validates every team against the target regulation with Showdown's own validator, dedupes across regulations, tags each team with the
regulation folder it came from, and writes the accepted teams (`benchmarks/pkmn_teams/teams.json.gz`), the per-folder counts, source commit and
fetch date (`import_report.json`) and the frozen held-out pool definitions (`pools.json`).

Cumulative pools, because Regulation changes so far were purely additive:
  doubles-md: VGC Reg M-A, M-B, M-C, M-D   (target gen9championsvgc2026regmd)
  doubles-mc: VGC Reg M-A, M-B, M-C        (target gen9championsvgc2026regmc; the Battle Lab is M-C)
  singles-md: BSS Reg M-A, M-B, M-C (+ M-D if present)  (target gen9championsbssregmd)
Folders that are neither VGC nor BSS (the Smogon OU / UU / National Dex ladders) are imported and validated against their own format, reported, and not pooled.
These teams are opponents only: nothing here is a search prior.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import random
import re
import subprocess
import warnings
from pathlib import Path

from . import showdown
from .teams import ScaleWarning, Team, parse_team

VENDOR = showdown.PACKAGE_ROOT.parent / "vendor" / "pkmn-teams"
OUT = showdown.PACKAGE_ROOT / "benchmarks" / "pkmn_teams"
TEAMS_JSON = OUT / "teams.json.gz"
REPORT_JSON = OUT / "import_report.json"
POOLS_JSON = OUT / "pools.json"

NON_TEAM_FILES = {"README.md"}      # each folder has one: a table of its teams (date, source, rating), not a team
REG_ORDER = ["regma", "regmb", "regmc", "regmd"]
# pool key -> (target Showdown format id, folder prefix, regulations that feed it, held-out sample seed)
POOLS = {
    "doubles-md": ("gen9championsvgc2026regmd", "gen9championsvgc2026", ["regma", "regmb", "regmc", "regmd"], 20261217),
    "doubles-mc": ("gen9championsvgc2026regmc", "gen9championsvgc2026", ["regma", "regmb", "regmc"], 20261218),
    "singles-md": ("gen9championsbssregmd", "gen9championsbss", ["regma", "regmb", "regmc", "regmd"], 20261219),
}
HELD_OUT_N = 180
# other Champions folders: validated against their own format and reported, not pooled
OWN_FORMAT = {"gen9championsou": "gen9championsou", "gen9championsuu": "gen9championsuu", "gen9championsnationaldex": "gen9championsnationaldex"}


def team_id(team: Team) -> str:
    return hashlib.sha1(json.dumps(team.key(), sort_keys=True).encode()).hexdigest()[:16]


def source_info(root: Path = VENDOR) -> dict:
    commit = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    date = subprocess.run(["git", "-C", str(root), "log", "-1", "--format=%cI"], capture_output=True, text=True).stdout.strip()
    return {"repo": "https://github.com/pkmn/teams", "commit": commit, "commit_date": date}


def champions_folders(root: Path = VENDOR) -> list[str]:
    """Every directory whose name starts with gen9champions, listed from the checkout itself."""
    return sorted(p.name for p in root.iterdir() if p.is_dir() and p.name.startswith("gen9champions"))


def load_folder(root: Path, folder: str) -> list[dict]:
    rows = []
    for f in sorted((root / folder).iterdir()):
        if not f.is_file() or f.name in NON_TEAM_FILES:
            continue
        text = f.read_text(encoding="utf-8")
        row = {"file": f.name, "folder": folder, "text": text}
        try:
            with warnings.catch_warnings(record=True) as w:
                warnings.simplefilter("always", ScaleWarning)
                team = parse_team(text, name=f.name, format=None)
            row["team"] = team
            row["ev_scale_warning"] = any(issubclass(x.category, ScaleWarning) for x in w)
            row["n_sets"] = len(team.sets)
        except Exception as e:                      # reported, never dropped silently
            row["parse_error"] = f"{type(e).__name__}: {e}"
        rows.append(row)
    return rows


def validate(fmt: str, rows: list[dict], batch: int = 100) -> None:
    """Fill row['problems'][fmt] with Showdown's problems (empty list = legal) for every parsed row."""
    ok = [r for r in rows if "team" in r]
    for i in range(0, len(ok), batch):
        chunk = ok[i:i + batch]
        res = showdown.validate_teams(fmt, [r["team"].to_showdown() for r in chunk])
        for r, probs in zip(chunk, res):
            r.setdefault("problems", {})[fmt] = probs


def reg_of(folder: str) -> str:
    m = re.search(r"(reg[a-z]+)$", folder)
    return m.group(1) if m else folder


def import_all(root: Path = VENDOR) -> tuple[dict, dict]:
    """Returns (teams by id, report). Pools are built separately by `build_pools`."""
    folders = champions_folders(root)
    report = {"source": source_info(root), "fetch_date": "2026-12-14", "folders": {}, "pools": {}, "unpooled_folders": []}
    rows_by_folder = {f: load_folder(root, f) for f in folders}
    teams: dict[str, dict] = {}
    for fol, rows in rows_by_folder.items():
        info = {"files": len(rows), "parse_errors": [{"file": r["file"], "error": r["parse_error"]} for r in rows if "parse_error" in r],
                "ev_scale_warnings": sum(1 for r in rows if r.get("ev_scale_warning")), "not_6_sets": sum(1 for r in rows if r.get("n_sets", 6) != 6),
                "non_team_files_skipped": sorted(n for n in NON_TEAM_FILES if (root / fol / n).exists())}
        report["folders"][fol] = info
        if fol in OWN_FORMAT:
            validate(OWN_FORMAT[fol], rows)
            info["validated_against"] = OWN_FORMAT[fol]
            info["valid"] = sum(1 for r in rows if "team" in r and not r["problems"][OWN_FORMAT[fol]])
            info["invalid"] = [{"file": r["file"], "problems": r["problems"][OWN_FORMAT[fol]]} for r in rows if "team" in r and r["problems"][OWN_FORMAT[fol]]]
            import collections
            info["top_problems"] = collections.Counter(re.sub(r"[A-Z][\w' .-]*?(?= can't| is | has | does)", "<mon>", m)[:90] for x in info["invalid"] for m in x["problems"]).most_common(8)
            report["unpooled_folders"].append(fol)
    # pooled folders: validate under every pool that uses them
    for pool, (fmt, prefix, regs, _) in POOLS.items():
        for reg in regs:
            fol = prefix + reg
            if fol in rows_by_folder:
                validate(fmt, rows_by_folder[fol])
    for pool, (fmt, prefix, regs, seed) in POOLS.items():
        pool_ids, failures, dupes, present = [], [], 0, []
        for reg in regs:
            fol = prefix + reg
            if fol not in rows_by_folder:
                continue
            present.append(fol)
            n_valid = n_new = n_dup = 0
            for r in rows_by_folder[fol]:
                if "team" not in r:
                    continue
                probs = r["problems"][fmt]
                if probs:
                    failures.append({"folder": fol, "file": r["file"], "problems": probs})
                    continue
                n_valid += 1
                tid = team_id(r["team"])
                e = teams.setdefault(tid, {"text": r["team"].to_showdown(), "source": fol, "files": [], "pools": {}})
                if tid in pool_ids:
                    n_dup += 1
                    if e["source"] != fol and fol not in e.setdefault("also_in", []):
                        e["also_in"].append(fol)
                    e["files"].append(f"{fol}/{r['file']}")
                    continue
                pool_ids.append(tid); n_new += 1
                e["files"].append(f"{fol}/{r['file']}")
                e["pools"][pool] = True
                if e["source"] != fol:                  # first seen in an earlier pool/regulation: source stays the earliest folder
                    e.setdefault("also_in", []).append(fol)
            report["pools"].setdefault(pool, {"target": fmt, "per_folder": {}})["per_folder"][fol] = {"valid": n_valid, "new_unique": n_new, "duplicate_of_earlier": n_dup}
        pr = report["pools"][pool]
        pr.update({"folders_present": present, "unique_valid": len(pool_ids), "failures": failures, "failure_count": len(failures)})
        pr["ids"] = sorted(pool_ids)
    return teams, report


def build_pools(teams: dict, report: dict) -> dict:
    """Frozen held-out sample per pool: random.Random(seed).sample over the sorted unique valid ids, 180 or all."""
    out = {}
    for pool, (fmt, prefix, regs, seed) in POOLS.items():
        ids = report["pools"][pool]["ids"]
        k = min(HELD_OUT_N, len(ids))
        chosen = sorted(random.Random(seed).sample(ids, k))
        by_reg = {}
        for t in chosen:
            by_reg[reg_of(teams[t]["source"])] = by_reg.get(reg_of(teams[t]["source"]), 0) + 1
        out[pool] = {"target_format": fmt, "seed": seed, "rule": "random.Random(seed).sample(sorted unique valid ids, min(180, n))", "size": k,
                     "full_pool_size": len(ids), "held_out_by_source_regulation": by_reg, "held_out_ids": chosen}
    return out


def save(teams: dict, report: dict, pools: dict) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for e in teams.values():
        e["files"] = sorted(set(e["files"]))
    with gzip.open(TEAMS_JSON, "wt", encoding="utf-8") as f:
        json.dump(teams, f, separators=(",", ":"), sort_keys=True)
    slim = json.loads(json.dumps(report))
    for p in slim["pools"].values():
        p.pop("ids", None)
    REPORT_JSON.write_text(json.dumps(slim, indent=1, sort_keys=True), encoding="utf-8")
    POOLS_JSON.write_text(json.dumps(pools, indent=1, sort_keys=True), encoding="utf-8")


def load_teams() -> dict:
    with gzip.open(TEAMS_JSON, "rt", encoding="utf-8") as f:
        return json.load(f)


def held_out(pool: str) -> list[tuple[str, str, Team]]:
    """(id, source folder, Team) of the frozen held-out pool, in id order."""
    teams = load_teams()
    spec = json.loads(POOLS_JSON.read_text(encoding="utf-8"))[pool]
    out = []
    for tid in spec["held_out_ids"]:
        t = parse_team(teams[tid]["text"], name=f"pkmn-{tid[:8]}", format=spec["target_format"], folder="pkmn/teams")
        out.append((tid, teams[tid]["source"], t))
    return out
