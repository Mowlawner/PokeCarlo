"""FINAL TEST ONLY (run after training stopped). Exports, as teams/<NAME>.txt for bridge_run.py:
  HO_000..099   100 of the 150 generated held-out teams (random.Random(9001).sample, as in the protocol)
  REAL_000..033 the 34 real pkmn singles Reg M-D teams (pools.json 'singles-md' held_out_ids, text from teams.json.gz)
  POOL_000..099 100 of the 300 regular training-pool teams (random.Random(9002).sample; none of our five teams is in the 300) - diagnostic only
Reads origin/feature/singles-md-noprior with `git show`; nothing on that branch is touched. Writes teams/final_teams.json (name -> group)."""
import gzip, json, random, subprocess
from pathlib import Path
B = "origin/feature/singles-md-noprior"; OUT = Path("teamfinder/data/runs/pikapro_bridge/teams")
show = lambda path: subprocess.check_output(["git", "show", f"{B}:{path}"])
usage = json.loads(show("teamfinder/benchmarks/singles_md_usage.json"))
groups = {}
for i, t in enumerate(random.Random(9001).sample(usage["held_out"], 100)): groups[f"HO_{i:03d}"] = t["team"]
real = json.loads(gzip.decompress(show("teamfinder/benchmarks/pkmn_teams/teams.json.gz")))
ids = json.loads(show("teamfinder/benchmarks/pkmn_teams/pools.json"))["singles-md"]["held_out_ids"]
for i, tid in enumerate(ids): groups[f"REAL_{i:03d}"] = real[tid]["text"]
for i, t in enumerate(random.Random(9002).sample(usage["train"], 100)): groups[f"POOL_{i:03d}"] = t["team"]
for k, txt in groups.items(): (OUT / f"{k}.txt").write_text(txt, encoding="utf-8")
(OUT / "final_teams.json").write_text(json.dumps({k: k.split("_")[0] for k in groups}))
print({g: sum(k.startswith(g) for k in groups) for g in ("HO", "REAL", "POOL")}, "teams exported")
