"""Pool the item-matter diagnostic into one rate per item (benchmarks/item_matter_rates.json), used by the opt-in `item_matter_bias` mutation option.
  item_matter_rates.py results/data/2026-12-12/item-matter.json"""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from teamfinder.dex import to_id

d = json.load(open(sys.argv[1]))
agg = {}
for v in d.values():
    for m in v["members"]:
        if m["rate"] is None or not m["item"] or m["rule"] in (None, "mega"):
            continue
        a = agg.setdefault(to_id(m["item"]), {"item": m["item"], "rule": m["rule"], "p": 0.0, "n": 0})
        a["p"] += m["rate"] * m["brought"]; a["n"] += m["brought"]
out = {k: {"item": a["item"], "rule": a["rule"], "rate": round(a["p"] / a["n"], 4), "n": a["n"]} for k, a in agg.items() if a["n"] > 0}
Path("benchmarks/item_matter_rates.json").write_text(json.dumps(out, indent=1, sort_keys=True))
for k, v in sorted(out.items(), key=lambda kv: kv[1]["rate"]):
    print(f"{k:18} {v['rate']:6.1%}  n={v['n']}")
