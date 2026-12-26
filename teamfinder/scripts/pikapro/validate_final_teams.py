"""pikapro venv: which exported final-test teams does pikapro championsbss reject? Writes teams/final_rejected.json."""
import json
from pathlib import Path
import pikapro.rl as rl
T = Path("teamfinder/data/runs/pikapro_bridge/teams")
names = sorted(json.loads((T / "final_teams.json").read_text()))
rej = {}
for n in names:
    pool = rl.teams.from_export_texts([(T / f"{n}.txt").read_text(encoding="utf-8")], "championsbss", labels=[n])
    if len(pool) != 1: rej[n] = str(pool.rejected)[:300]
(T / "final_rejected.json").write_text(json.dumps(rej))
print(len(names), "validated;", len(rej), "rejected", rej)
