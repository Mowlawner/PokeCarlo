"""The M-D smoke-test pool: the user's own Reg M-D teams as held-out opponents.

Put team files in `md_opponents/` (folder configurable as `paths.md_opponents_dir` in local.toml). A file is either a single
Showdown paste (the team is named after the file) or several teams in the multi-team format with
`=== [gen9championsvgc2026regmd] Folder/Name ===` headers. `EVs:` lines are Champions stat points (0-32 per stat, 66 total).
Every team is validated against the M-D format on load; illegal teams are reported and left out.

HELD OUT: nothing in the search, generator or tuning code reads this pool. It is only used to score finished teams
(`eval --pool md`, `shard run --pool md|both`), so its numbers are never optimized against.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from pathlib import Path

from . import localconfig, showdown
from .teams import SP_MAX, SP_TOTAL, Team, parse_team_file

HELD_OUT = True
EV_LINE = re.compile(r"^\s*EVs:\s*(.+)$", re.IGNORECASE | re.MULTILINE)


def pool_dir() -> Path:
    return localconfig.path("paths", "md_opponents_dir")


@dataclass
class Loaded:
    teams: list[Team] = field(default_factory=list)
    rejected: list[tuple[str, str, list[str]]] = field(default_factory=list)    # (file, team, problems)
    files: int = 0
    directory: Path | None = None

    def lines(self) -> list[str]:
        out = [f"M-D opponent pool: {len(self.teams)} legal team(s) from {self.files} file(s) in {self.directory}"]
        for t in self.teams:
            out.append(f"  ok   {t.name}: {', '.join(s.species for s in t.sets)}")
        for f, n, probs in self.rejected:
            out.append(f"  ILLEGAL {n} ({f}):")
            out += [f"      {p}" for p in probs]
        if not self.teams and not self.rejected:
            out.append(f"  (empty: put .txt team files in {self.directory})")
        return out


def _scale_problems(text: str) -> list[str]:
    """Classic-EV pastes (252 ...) are not stat points; say so instead of failing obscurely."""
    out = []
    for m in EV_LINE.finditer(text):
        vals = [int(x) for x in re.findall(r"(\d+)\s*/?\s*[A-Za-z]", m.group(1))]
        if vals and (max(vals) > SP_MAX or sum(vals) > SP_TOTAL):
            out.append(f"EVs line {m.group(1).strip()!r} is not stat points (max {SP_MAX} per stat, {SP_TOTAL} total); "
                       f"use Champions stat points")
    return out


def load(format_id: str, directory: Path | None = None, validate: bool = True) -> Loaded:
    directory = Path(directory) if directory else pool_dir()
    res = Loaded(directory=directory)
    if not directory.exists():
        return res
    taken: set[str] = set()
    candidates: list[tuple[str, Team]] = []
    for path in sorted(directory.glob("*.txt")):
        res.files += 1
        text = path.read_text(encoding="utf-8")
        blocks = re.split(r"(?m)^(?==== \[)", text) if "=== [" in text else [text]
        for block in blocks:
            if not block.strip():
                continue
            bad = _scale_problems(block)
            try:
                teams = parse_team_file(block, scale="sp")
            except Exception as e:                          # a paste the parser can't read
                res.rejected.append((path.name, path.stem, [f"cannot parse: {e}"]))
                continue
            for t in teams:
                name = t.name or path.stem
                base, k = name, 2
                while name in taken:
                    name, k = f"{base}#{k}", k + 1
                taken.add(name)
                if bad:
                    res.rejected.append((path.name, name, bad))
                else:
                    candidates.append((path.name, replace(t, name=name, folder=None, format=format_id)))
    if candidates and validate:
        problems = showdown.validate_teams(format_id, [t.to_showdown() for _, t in candidates])
        for (f, t), probs in zip(candidates, problems):
            (res.rejected.append((f, t.name, probs)) if probs else res.teams.append(t))
    else:
        res.teams = [t for _, t in candidates]
    return res
