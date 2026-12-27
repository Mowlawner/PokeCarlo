"""Diagnosis 2026-12-27 (any python; run from the repo root): save 5 losses and 2 wins of the net vs our bot on UNSEEN teams as replays.

  dbl_diag_replays.py ROOMLOG_DIR OUT_DIR [seed=9301]

Picks at random (seeded) from the net client's room logs of a net-vs-bot run (R3: final EMA, greedy, 100 unseen pairs). Writes <room>.log (protocol lines, private
request lines removed), <room>.html (a Showdown replay page; it loads Showdown's replay viewer from the internet) and index.md with the teams, the result and the
mechanical counts of dbl_diag_logs for each game."""
import json, random, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import dbl_diag_logs as L

HTML = """<!DOCTYPE html>
<html><head><meta charset="utf-8" /><title>{title}</title></head><body>
<div class="wrapper replay-wrapper" style="max-width:1180px;margin:0 auto">
<div class="battle"></div><div class="battle-log"></div><div class="replay-controls"></div><div class="replay-controls-2"></div>
<script type="text/plain" class="battle-log-data">{log}</script>
</div>
<script src="https://play.pokemonshowdown.com/js/replay-embed.js"></script>
</body></html>
"""
src, out = Path(sys.argv[1]), Path(sys.argv[2]); seed = int(sys.argv[3]) if len(sys.argv) > 3 else 9301
out.mkdir(parents=True, exist_ok=True); rng = random.Random(seed)
games = []
for f in sorted(src.glob("*.log")):
    g = L.parse(f)
    if g and g["net_won"] is not None: g["file"] = f; games.append(g)
lost = [g for g in games if not g["net_won"]]; won = [g for g in games if g["net_won"]]
pick = rng.sample(lost, 5) + rng.sample(won, 2)
idx = [f"# Net (final EMA, greedy) vs our bot on UNSEEN teams: 5 losses, 2 wins (seeded random pick from {len(games)} games: {len(lost)} lost, {len(won)} won)\n",
       "| replay | result | turns | net team (preview order) | brought (slots) | net Mega turn | KOs net-bot | voluntary switches | Protect fails | moves into immunity | moves into Protect |", "|---|---|---|---|---|---|---|---|---|---|---|"]
for g in pick:
    f = g["file"]; keep = [l for l in f.read_text(encoding="utf-8", errors="replace").splitlines() if not l.startswith("|request|") and not l.startswith("|uhtml")]
    (out / f"{f.stem}.log").write_text("\n".join(keep), encoding="utf-8")
    (out / f"{f.stem}.html").write_text(HTML.format(title=f.stem, log="\n".join(keep).replace("</script>", "<\\/script>")), encoding="utf-8")
    n, b = g["sides"]["net"], g["sides"]["bot"]
    idx.append(f"| {f.stem[-7:]} | {'WIN' if g['net_won'] else 'loss'} | {g['turns']} | {', '.join(g['net_team'])} | {n['brought']} | {n['mega'] or '-'} | {n['kos']}-{b['kos']} | {n['vol_switch']} | {n['protect_fail']} | {n['immune']} | {n['into_protect']} |")
(out / "index.md").write_text("\n".join(idx) + "\n", encoding="utf-8"); print("\n".join(idx))
