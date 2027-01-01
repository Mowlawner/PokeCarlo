"""Lab-ranking check with OUR BOT on both sides (Showdown, teamfinder venv). Same teams, opponents and output rows as lab_rank_b.py.

    lab_rank_bot.py run OUT.jsonl --games N [--workers 4] [--policy search-d1-allystay] [--stop-file F]   (resumable)

Run from teamfinder/ with teamfinder/.venv. Rows: {"team": i, "opp": j, "g0": first game index, "games": n, "wins": w, "ties": t}.
"""
import argparse, json, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from teamfinder import benchmark, showdown                      # noqa: E402
from teamfinder.battlepool import Job, ProcessBattlePool       # noqa: E402
from teamfinder.formats import get_format                      # noqa: E402
from teamfinder.teams import TeamFile                          # noqa: E402

BEN = ROOT / "benchmarks" / "lab_md"
STEP = 10


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", choices=["run", "list"]); ap.add_argument("out", nargs="?", default="")
    ap.add_argument("--games", type=int, default=20); ap.add_argument("--workers", type=int, default=6); ap.add_argument("--policy", default="search-d1-allystay")
    ap.add_argument("--stop-file", default=""); ap.add_argument("--seed", type=int, default=1); a = ap.parse_args()
    spec = get_format("doubles-md"); tf = TeamFile.load(str(ROOT / "my_teams.txt")); meta = json.loads((BEN / "lab_ranking_teams.json").read_text(encoding="utf8"))["teams"]
    lab = json.loads((BEN / "battle_lab_md.json").read_text(encoding="utf8"))["teams"]; pool, _ = benchmark.load_pool(BEN / "battle_lab_md.json")
    by_name = {t.name: t for t in pool}; opps = [by_name.get(o["name"]) for o in lab]
    teams = []
    for m in meta:
        try: teams.append(tf.get(m["header"]) if m.get("header") else None)
        except Exception: teams.append(None)
    if a.cmd == "list":
        for i, t in enumerate(teams): print(i, meta[i]["label"], "runnable" if t is not None else "missing")
        print("opponents found:", sum(o is not None for o in opps), "of", len(lab)); return
    out = Path(a.out); done = {}
    if out.exists():
        for l in out.read_text().splitlines():
            if l.strip(): r = json.loads(l); done[(r["team"], r["opp"], r["g0"])] = r
    jobs, tags = [], []
    for g0 in range(0, a.games, STEP):
        n = min(STEP, a.games - g0)
        for ti, t in enumerate(teams):
            if t is None: continue
            for oi, o in enumerate(opps):
                if o is not None and (ti, oi, g0) not in done: jobs.append(Job(t, o, n, tag=(ti, oi, g0))); tags.append((ti, oi, g0))
    print(f"{len(jobs)} jobs of up to {STEP} games to play ({len(done)} done)", flush=True); showdown.ensure_server(); t0 = time.time(); n_games = 0; stop = Path(a.stop_file) if a.stop_file else None
    with ProcessBattlePool(spec, workers=a.workers, pairs=6, policy=a.policy, opponent_policy=a.policy, seed=a.seed) as bp:
        chunk = a.workers * 6
        for c0 in range(0, len(jobs), chunk):
            if stop and stop.exists(): print("stop file found: stopping after the last finished chunk", flush=True); break
            part = jobs[c0:c0 + chunk]; res = bp.run(part)
            with open(out, "a") as f:
                for j, z in zip(part, res):
                    ti, oi, g0 = j.tag; f.write(json.dumps(dict(team=ti, opp=oi, g0=g0, games=z.games, wins=z.wins, ties=z.ties)) + "\n"); n_games += z.games
            print(f"{c0 + len(part)}/{len(jobs)} jobs, {n_games} games, {time.time() - t0:.0f}s", flush=True)
    print("DONE", n_games, "games", round(time.time() - t0), "s", flush=True)


if __name__ == "__main__":
    main()
