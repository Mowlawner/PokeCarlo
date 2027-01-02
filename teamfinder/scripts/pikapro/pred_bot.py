"""Real-winner prediction test, step 2 (our bot, Showdown, teamfinder venv, run from the repo root): each set's teams play each other with OUR BOT on both sides; half of the games
have X as the challenger (side p1) and half Y.

    pred_bot.py run SETS.json OUT.jsonl --games G [--max-sets N] [--workers 6] [--policy search-d1-allystay] [--stop-file F]   (resumable)
Rows: {"set": index, "dir": "xy"|"yx", "games", "x_wins", "ties"}."""
import argparse, json, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from teamfinder import showdown                              # noqa: E402
from teamfinder.battlepool import Job, ProcessBattlePool     # noqa: E402
from teamfinder.formats import get_format                    # noqa: E402
from teamfinder.teams import parse_team                      # noqa: E402


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", choices=["run"]); ap.add_argument("sets"); ap.add_argument("out"); ap.add_argument("--games", type=int, default=40); ap.add_argument("--max-sets", type=int, default=10 ** 9)
    ap.add_argument("--workers", type=int, default=6); ap.add_argument("--policy", default="search-d1-allystay"); ap.add_argument("--stop-file", default=""); ap.add_argument("--seed", type=int, default=1); a = ap.parse_args()
    sets = json.loads(Path(a.sets).read_text())["sets"][: a.max_sets]; out = Path(a.out); done = set(); spec = get_format("doubles-md")
    if out.exists():
        for l in out.read_text().splitlines():
            if l.strip(): r = json.loads(l); done.add((r["set"], r["dir"]))
    half = a.games // 2; jobs, tags = [], []
    for si, s in enumerate(sets):
        for d in ("xy", "yx"):
            if (si, d) in done: continue
            try: tx = parse_team(s["paste_x"], name=f"x{si}", format="gen9championsvgc2026regmd", scale="sp"); ty = parse_team(s["paste_y"], name=f"y{si}", format="gen9championsvgc2026regmd", scale="sp")
            except Exception as e: print("cannot parse set", si, e); continue
            jobs.append(Job(tx, ty, half, tag=(si, "xy")) if d == "xy" else Job(ty, tx, half, tag=(si, "yx")))
    print(f"{len(jobs)} jobs of {half} games ({len(done)} done)", flush=True); showdown.ensure_server(); t0 = time.time(); n = 0; stop = Path(a.stop_file) if a.stop_file else None
    with ProcessBattlePool(spec, workers=a.workers, pairs=6, policy=a.policy, opponent_policy=a.policy, seed=a.seed) as bp:
        chunk = a.workers * 8
        for c0 in range(0, len(jobs), chunk):
            if stop and stop.exists(): print("stop file found: stopping after the last finished chunk", flush=True); break
            part = jobs[c0:c0 + chunk]; res = bp.run(part)
            with open(out, "a") as f:
                for j, z in zip(part, res):
                    si, d = j.tag; xw = z.wins if d == "xy" else z.losses; f.write(json.dumps(dict(set=si, dir=d, games=z.games, x_wins=xw, ties=z.ties)) + "\n"); n += z.games
            if (c0 // chunk) % 10 == 0: print(f"{c0 + len(part)}/{len(jobs)} jobs, {n} games, {time.time() - t0:.0f}s", flush=True)
    print("DONE", n, "games", round(time.time() - t0), "s", flush=True)


if __name__ == "__main__":
    main()
