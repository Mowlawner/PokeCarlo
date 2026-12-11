"""Parse the real Battle Lab "Local Simulation results" reports (per opponent Pokemon: brought, led, KOs, moves).

The reports are exported by the user from the PokeSynergy Battle Lab. Parsed output is what we compare our copy's opponent
piloting against (`benchmarks/labcompare.py`). Counts are per 100 battles.
"""

from __future__ import annotations

import re
from pathlib import Path

_CONTRIB = re.compile(r"^- (Your team|Opponent) contribution · (?P<mon>[^:]+): (?P<brought>\d+)/(?P<n>\d+) battles brought, "
                      r"(?P<led>\d+)/\d+ led, (?:(?P<surv>\d+)/\d+|survival unavailable) survived, (?P<ko>\d+) credited KOs")
_MOVE = re.compile(r"^- (Your team|Opponent) recurring move · (?P<move>[^:]+): (?P<uses>\d+) uses, (?P<app>\d+) Pok.*?, "
                   r"(?P<dmg>[\d.]+)% HP direct damage, (?P<ko>\d+) credited KOs")
_REC = re.compile(r"(\d+) wins, (\d+) draws, (\d+) losses / (\d+) battles")


def parse_report(text: str) -> dict:
    head, *blocks = re.split(r"\n(?=## Opponent \d+ · )", text)
    out = {"team": re.search(r"^- Your team: (.+)$", head, re.M).group(1).strip(),
           "roster": [s.strip() for s in re.search(r"^- Roster: (.+)$", head, re.M).group(1).split(",")], "opponents": {}}
    for blk in blocks:
        title = blk.split("\n", 1)[0]
        name = re.sub(r"^## Opponent \d+ · ", "", title).strip()
        d = {"roster": [], "opp": {}, "ours": {}, "opp_moves": {}, "lead": None, "lineup": None}
        for line in blk.split("\n"):
            if m := re.match(r"^- Your matchup record: " + _REC.pattern, line):
                d["wins"], d["draws"], d["losses"], d["battles"] = map(int, m.groups())
            elif line.startswith("- Opponent roster: "):
                d["roster"] = [s.strip() for s in line.split(": ", 1)[1].split(",")]
            elif m := _CONTRIB.match(line):
                side = "ours" if m.group(1) == "Your team" else "opp"
                d[side][m["mon"].strip()] = {"brought": int(m["brought"]), "led": int(m["led"]), "n": int(m["n"]),
                                             "ko": int(m["ko"])}
            elif m := _MOVE.match(line):
                if m.group(1) == "Opponent":
                    d["opp_moves"][m["move"].strip()] = {"uses": int(m["uses"]), "appearances": int(m["app"]),
                                                          "dmg": float(m["dmg"]), "ko": int(m["ko"])}
            elif line.startswith("- Best recorded lead: "):
                d["lead"] = line.split(": ", 1)[1].split(" · ")[0].split(", ")
            elif line.startswith("- Best recorded lineup: "):
                d["lineup"] = line.split(": ", 1)[1].split(" · ")[0].split(", ")
        out["opponents"][name] = d
    return out


def parse_file(path: str | Path) -> dict:
    return parse_report(Path(path).read_text(encoding="utf-8"))


def lineups(opp: dict) -> list[str]:
    """The distinct bring patterns the counts allow, as a readable summary: share of battles each mon was brought."""
    n = max((m["n"] for m in opp["opp"].values()), default=100)
    return [f"{k} {v['brought'] * 100 // n}%/{v['led'] * 100 // n}%" for k, v in sorted(opp["opp"].items(), key=lambda kv: -kv[1]["brought"])]


# ---------------------------------------------------------------------------------------------- fixed lineups
def _near(count: int, k: int, n: int, tol: int = 2) -> bool:
    return abs(count - k * n / 3.0) <= tol or abs(count - k * n / 2.0) <= tol


def derive_lineups(contrib: dict[str, dict], roster: list[str], *, bring: int = 4, lead: int = 2, tol: int = 2):
    """Lineup sets (K = 1, 2 or 3 equally weighted lineups of `bring` mons with `lead` leads) whose per-mon brought and
    led counts reproduce the report's, within `tol` battles. Returns a list of solutions, each a list of (lead, back) tuples.
    Counts only fix the multiset of lineups up to how leads pair with benches, so more than one solution can exist."""
    import itertools
    n = max((c["n"] for c in contrib.values()), default=100)
    names = [r for r in roster]
    got_b = {r: contrib.get(r, {}).get("brought", 0) for r in names}
    got_l = {r: contrib.get(r, {}).get("led", 0) for r in names}
    options = [(ld, tuple(sorted(set(b) - set(ld)))) for b in itertools.combinations(names, bring)
               for ld in itertools.combinations(b, lead)]
    sols = []
    for K in (1, 2, 3):
        for combo in itertools.combinations_with_replacement(range(len(options)), K):
            if K == 1 and len(sols):
                break
            bc = {r: 0 for r in names}
            lc = {r: 0 for r in names}
            for ix in combo:
                ld, back = options[ix]
                for r in ld + back:
                    bc[r] += 1
                for r in ld:
                    lc[r] += 1
            if all(abs(bc[r] * n / K - got_b[r]) <= tol and abs(lc[r] * n / K - got_l[r]) <= tol for r in names):
                sols.append([options[ix] for ix in combo])
        if sols:
            break                          # the fewest lineups that explain the counts
    return sols
