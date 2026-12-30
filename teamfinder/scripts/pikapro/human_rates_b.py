"""Human rates with the SAME definitions the stage (b) checks use (dbl_seat_eval.game_stats): voluntary switches per player-game, repeated-Protect rate, partner-attack rates, from the Reg M-D replays.
  human_rates_b.py [REPLAY_DIR] [OUT.json]      (pikapro venv, repo root)"""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import dbl_seat_eval as DS
d = Path(sys.argv[1] if len(sys.argv) > 1 else "vendor/pikapro/work/human/regmd_bo3/replays"); out = sys.argv[2] if len(sys.argv) > 2 else "teamfinder/results/data/2026-12-30-parity/human_rates_b.json"
tot = None; ng = 0; games = 0
for f in sorted(d.glob("*.json")):
    j = json.loads(f.read_text(encoding="utf-8")); lines = j["log"].split("\n")
    if not any(x.startswith("|start") for x in lines): continue
    games += 1
    for me in ("p1", "p2"):
        s = DS.game_stats(lines, me); tot = s if tot is None else {k: tot[k] + s[k] for k in s}; ng += 1
r = dict(player_games=ng, games=games, vol_switches_per_game=tot["vol_switches"] / ng, repeated_protect=tot["protect_repeats"] / max(tot["protects"], 1), partner_single=tot["ally_single"] / tot["moves"],
         partner_spread=tot["ally_spread"] / tot["moves"], protects_per_game=tot["protects"] / ng, moves_per_game=tot["moves"] / ng, source=str(d))
Path(out).write_text(json.dumps(r, indent=1)); print(json.dumps(r, indent=1))
