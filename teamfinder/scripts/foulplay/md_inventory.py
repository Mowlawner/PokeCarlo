"""Inventory of our Reg M-D singles pools for the Foul Play gap audit (step 2).

Pools: training (300 usage-built teams), held-out (150 usage-built + 34 real pkmn teams = 184), and the five teams
re-scored in step 5. For each species, Mega forme (from the held stone), move, ability and item: the number of teams
holding it, per pool. Writes data/runs/foulplay/md_inventory.json.
"""
from __future__ import annotations

import json, sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "scripts" / "experiments"))
from teamfinder.dex import Dex, to_id                                           # noqa: E402
from teamfinder.teams import TeamFile                                           # noqa: E402
from md_opponents import load_pool                                              # noqa: E402

FIVE = {
    "Takeout": "Search Singles/Island 2 Top 4 (g6-42) (19-opp held-out 82%)",
    "The Last in Line": "User Singles/The Last in Line",
    "I2T1": "Search Singles/Island 2 Top 1 (g6-36) (19-opp held-out 79%)",
    "I1T5": "Search Singles/Island 1 Top 5 (g6-92) (19-opp held-out 74%)",
    "I1T2": "Search Singles/Island 1 Top 2 (g6-70) (19-opp held-out 68%)",
}


def five_teams():
    tf = TeamFile.load(str(ROOT / "my_teams.txt"))
    return {short: tf.get(full) for short, full in FIVE.items()}


def main():
    dex = Dex.load("gen9championsbssregmd")
    pools = {"train": load_pool("train", with_real=False), "heldout": load_pool("held_out", with_real=True),
             "five": list(five_teams().values())}
    inv = {k: defaultdict(Counter) for k in ("species", "mega", "move", "ability", "item")}
    for pool, teams in pools.items():
        for t in teams:
            seen = defaultdict(set)
            for s in t.sets:
                seen["species"].add(s.species)
                seen["ability"].add(s.ability)
                if s.item:
                    seen["item"].add(s.item)
                    it = dex.items.get(to_id(s.item), {})
                    mega = it.get("megaStone")
                    if isinstance(mega, dict):
                        mega = mega.get(dex.get_species(s.species)["name"]) or next(iter(mega.values()), None)
                    if mega:
                        seen["mega"].add(mega)
                for m in s.moves:
                    seen["move"].add(m)
            for k, vals in seen.items():
                for v in vals:
                    inv[k][v][pool] += 1
    out = {k: {v: dict(c) for v, c in sorted(d.items())} for k, d in inv.items()}
    out["_pools"] = {k: len(v) for k, v in pools.items()}
    path = ROOT / "data/runs/foulplay/md_inventory.json"
    path.write_text(json.dumps(out, indent=1))
    print(path, {k: len(v) for k, v in out.items() if not k.startswith("_")}, out["_pools"])


if __name__ == "__main__":
    main()
