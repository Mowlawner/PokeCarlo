"""Takeout pilot: export teams/<NAME>.txt for the evaluation scripts.
  HC_000..049   the 50 fixed HOURLY-CHECK teams: random.Random(9003).sample of the 300 'train' pool teams (never held-out)
  HOLD_000..149 all 150 generated held-out teams, in file order (FINAL TEST only; written now, played only after training stops)
  REAL_000..033 already exported by export_final_teams.py (the 34 real pkmn singles-md held-out teams); checked, not rewritten
Reads origin/feature/singles-md-noprior with `git show`; nothing on that branch is touched. Writes teams/pilot_teams.json (name -> group)."""
import json, random, subprocess
from pathlib import Path
B = "origin/feature/singles-md-noprior"; OUT = Path("teamfinder/data/runs/pikapro_bridge/teams")
usage = json.loads(subprocess.check_output(["git", "show", f"{B}:teamfinder/benchmarks/singles_md_usage.json"]))
groups = {}
for i, t in enumerate(random.Random(9003).sample(usage["train"], 50)): groups[f"HC_{i:03d}"] = t["team"]
assert len(usage["held_out"]) == 150
for i, t in enumerate(usage["held_out"]): groups[f"HOLD_{i:03d}"] = t["team"]
train_texts = {t["team"] for t in usage["train"]}; held_texts = {t["team"] for t in usage["held_out"]}
assert not (train_texts & held_texts), "train/held-out overlap"
assert all(v in train_texts for k, v in groups.items() if k.startswith("HC_")) and all(v in held_texts for k, v in groups.items() if k.startswith("HOLD_"))
for k, txt in groups.items(): (OUT / f"{k}.txt").write_text(txt, encoding="utf-8")
assert len(list(OUT.glob("REAL_*.txt"))) == 34
meta = {k: k.split("_")[0] for k in groups}; meta.update({f"REAL_{i:03d}": "REAL" for i in range(34)})
(OUT / "pilot_teams.json").write_text(json.dumps(meta))
print({g: sum(v == g for v in meta.values()) for g in ("HC", "HOLD", "REAL")}, "teams; HC and HOLD disjoint")
