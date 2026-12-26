"""FINAL TEST ONLY: export 100 held-out Reg M-D singles teams (fixed sample, seed 9001) as teams/HO_000..099.txt for bridge_run.py.
Reads the 'held_out' list of benchmarks/singles_md_usage.json on origin/feature/singles-md-noprior (git show; the branch is not touched).
Never run before training has stopped: the training script does not read this list."""
import json, random, subprocess
from pathlib import Path
OUT = Path("teamfinder/data/runs/pikapro_bridge/teams")
ho = json.loads(subprocess.check_output(["git", "show", "origin/feature/singles-md-noprior:teamfinder/benchmarks/singles_md_usage.json"], text=True, encoding="utf-8"))["held_out"]
pick = random.Random(9001).sample(ho, 100)
for i, t in enumerate(pick): (OUT / f"HO_{i:03d}.txt").write_text(t["team"], encoding="utf-8")
print("exported", len(pick), "of", len(ho), "held-out teams")
