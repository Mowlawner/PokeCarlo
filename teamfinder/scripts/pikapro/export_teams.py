"""Export the teams the pikapro trial uses to text files (run in teamfinder's venv, from the repo root).

Our six mirror teams (Takeout, I1T5, I2T3, I1T1 = the four training teams; I1T2 and The Last in Line = unseen) come from
teamfinder/my_teams.txt and, for The Last in Line, from origin/feature/singles-md-noprior (read with `git show`, that branch is not
touched). The 300-team Reg M-D training pool is read from benchmarks/singles_md_usage.json on that branch ("train"; the "held_out" list is
never read). Output: teamfinder/data/runs/pikapro_bridge/teams/ (gitignored).
"""
import json, subprocess, sys
from pathlib import Path

sys.path.insert(0, "teamfinder"); sys.path.insert(0, "teamfinder/scripts/experiments")
from teamfinder.teams import TeamFile                       # noqa: E402
from singles_bring import TEAMS                              # noqa: E402

OUT = Path("teamfinder/data/runs/pikapro_bridge/teams"); OUT.mkdir(parents=True, exist_ok=True)
B = "origin/feature/singles-md-noprior"
tf = TeamFile.load("teamfinder/my_teams.txt")
(OUT / "noprior_my_teams.txt").write_text(subprocess.check_output(["git", "show", f"{B}:teamfinder/my_teams.txt"], text=True, encoding="utf-8"), encoding="utf-8")
tf2 = TeamFile.load(str(OUT / "noprior_my_teams.txt"))
mirror = {"Takeout": tf.get(TEAMS[8]), "I1T5": tf.get(TEAMS[4]), "I2T3": tf.get(TEAMS[7]), "I1T1": tf.get(TEAMS[0]),
          "I1T2": tf.get(TEAMS[1]), "TheLastInLine": tf2.get("User Singles/The Last in Line")}
for k, t in mirror.items():
    (OUT / f"{k}.txt").write_text(t.to_showdown(), encoding="utf-8")
pool = json.loads(subprocess.check_output(["git", "show", f"{B}:teamfinder/benchmarks/singles_md_usage.json"], text=True, encoding="utf-8"))["train"]
(OUT / "pool_train.json").write_text(json.dumps([{"name": p["name"], "team": p["team"]} for p in pool]), encoding="utf-8")
print("mirror teams:", list(mirror), "| training pool:", len(pool))
