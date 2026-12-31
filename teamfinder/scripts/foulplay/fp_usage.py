"""Feed Foul Play our Reg M-D singles usage (results/2026-12-31-foul-play-singles.md, step 3).

Foul Play guesses unrevealed opponent sets from a Smogon chaos file for the battle's format. None exists for
gen9championsbssregmd (Smogon, Showdown's set files and data.foulplay.cc all 404), so it crashes at team preview.

We give it the same information our bot has: our bot's opponent prior is Smogon gen9championsbssregmc 2026-11 @1630
(formats.py, data/cache/stats/2026-11/gen9championsbssregmc-1630.json). That file's per-species sets (abilities, items,
moves, spreads, teammates, checks) are copied unchanged. Only each species' "Raw count" is rescaled so species usage
follows our Reg M-D weights (benchmarks/singles_md_usage.json, the pokemon-zone M-D ranks on the M-C curve), keeping the
file's total. Foul Play uses Raw count for Mega sampling and as the denominator of every per-species share, so all
per-species counts are scaled by the same factor and the shares stay exactly the M-C ones.

Writes vendor/fp/foul-play/fp/data/smogon_stats_cache/gen9championsbssregmd-0.json (the name Foul Play looks up: the
basename of its previous-month URL) and prints coverage of the held-out pool and the five re-scored teams.
"""
from __future__ import annotations

import json, sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "scripts" / "experiments"))
from teamfinder.dex import to_id                                                # noqa: E402

SRC = ROOT / "data/cache/stats/2026-11/gen9championsbssregmc-1630.json"
MD = ROOT / "benchmarks/singles_md_usage.json"
OUT = ROOT.parent / "vendor/fp/foul-play/fp/data/smogon_stats_cache/gen9championsbssregmd-0.json"


def scale(entry: dict, f: float) -> dict:
    out = {}
    for k, v in entry.items():
        if k in ("Raw count",):
            out[k] = v * f
        elif k in ("Abilities", "Items", "Moves", "Spreads", "Tera Types", "Happiness", "Teammates"):
            out[k] = {kk: vv * f for kk, vv in v.items()}
        else:
            out[k] = v
    return out


def main():
    raw = json.loads(SRC.read_text())
    data = raw.get("data", raw)
    md = json.loads(MD.read_text())
    w = {to_id(e["species"]): e["weight"] for e in md["weights"]}
    # species key in Smogon -> base id (Megas keyed by Mega forme are merged into their base in the M-D weights)
    def base(name):
        i = to_id(name)
        for suf in ("megax", "megay", "megaz", "mega"):
            if i.endswith(suf) and i[: -len(suf)] in w:
                return i[: -len(suf)]
        return i
    total = sum(v["Raw count"] for v in data.values())
    groups = Counter(base(k) for k in data)
    group_raw = Counter()
    for k, v in data.items():
        group_raw[base(k)] += v["Raw count"]
    wsum = sum(w.get(b, 0) for b in groups)
    new = {}
    for k, v in data.items():
        b = base(k)
        if b in w and wsum > 0:
            target = total * w[b] / wsum                    # this species group's M-D share of the total
            f = target / group_raw[b] if group_raw[b] else 1.0
        else:
            f = 0.05                                        # outside the M-D weight list: kept, but rare
        new[k] = scale(v, f)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(new))
    print(f"wrote {OUT} ({len(new)} species; source {SRC.name}; M-D weights for {sum(1 for b in groups if b in w)} groups)")

    from md_opponents import heldout_all
    from teamfinder.teams import TeamFile
    keys = {to_id(k) for k in data}
    teams = heldout_all()
    tf = TeamFile.load(str(ROOT / "my_teams.txt"))
    for n in ("Search Singles/Island 2 Top 4 (g6-42) (19-opp held-out 82%)", "User Singles/The Last in Line",
              "Search Singles/Island 2 Top 1 (g6-36) (19-opp held-out 79%)", "Search Singles/Island 1 Top 5 (g6-92) (19-opp held-out 74%)",
              "Search Singles/Island 1 Top 2 (g6-70) (19-opp held-out 68%)"):
        teams.append(tf.get(n))
    miss = Counter()
    for t in teams:
        for s in t.sets:
            if to_id(s.species) not in keys:
                miss[s.species] += 1
    print("species in held-out + 5 teams with no entry in the file (Foul Play then has no set data for them):",
          dict(miss) or "none")


if __name__ == "__main__":
    main()
