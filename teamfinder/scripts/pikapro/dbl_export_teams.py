"""Write teams/<id>.txt for every proven team in pool.json (the bridge reads team files). Run from the repo root with any python."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import dbl_pairs as P
P.TEAM_DIR.mkdir(parents=True, exist_ok=True)
pool = P.load_pool()
for t in pool: (P.TEAM_DIR / f"{t['id']}.txt").write_text(t["text"], encoding="utf-8")
print(len(pool), "team files in", P.TEAM_DIR)
