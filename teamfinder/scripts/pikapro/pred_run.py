"""Real-winner prediction test, step 2 (engine pilots): each set's two teams play each other with ONE pilot on both sides, half the games with X on side 0 and half on side 1.

    pred_run.py run CK SETS.json OUT.jsonl --mode plain|ots --games G [--max-sets N] [--workers 22] [--stop-file F] [--deadline-ts T]   (resumable; sets in the file's fixed random order)
Rows: {"set": index, "g": game, "win": 1 if X won (0.5 draw), "turns", "searched", "decisions", "dead"}."""
import argparse, json, sys, time
from pathlib import Path
import numpy as np, torch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import stage_b_rollout as SB
import dbl_ots_search_b as O
import lab_rank_b as R


def worker(args):
    wid, ck, jobs, seed, mode, npart = args; torch.set_num_threads(1); W, _ = SB.load_b(ck, O.DEV); out = []
    for si, g, px, py in jobs:
        swap = g % 2
        try:
            r = R.play_rank(W, *((py, px) if swap else (px, py)), (mode, mode), seed, (si, g), npart=npart)
            out.append(dict(set=si, g=g, win=(1.0 - r["win0"]) if swap else r["win0"], turns=r["turns"], searched=sum(r["searched"]), decisions=sum(r["decisions"]), dead=sum(r["dead"])))
        except Exception as e: out.append(dict(set=si, g=g, error=f"{type(e).__name__}: {e}"[:300]))
    return out


def main():
    import multiprocessing as mp
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", choices=["run"]); ap.add_argument("ck"); ap.add_argument("sets"); ap.add_argument("out"); ap.add_argument("--mode", default="plain"); ap.add_argument("--games", type=int, default=60)
    ap.add_argument("--max-sets", type=int, default=10 ** 9); ap.add_argument("--workers", type=int, default=22); ap.add_argument("--particles", type=int, default=64); ap.add_argument("--seed", type=int, default=51)
    ap.add_argument("--stop-file", default=""); ap.add_argument("--deadline-ts", type=float, default=0.0); a = ap.parse_args()
    sets = json.loads(Path(a.sets).read_text())["sets"][: a.max_sets]; out = Path(a.out); done = set()
    if out.exists():
        for l in out.read_text().splitlines():
            if l.strip():
                r = json.loads(l)
                if "error" not in r: done.add((r["set"], r["g"]))
    jobs = [(si, g, s["paste_x"], s["paste_y"]) for si, s in enumerate(sets) for g in range(a.games) if (si, g) not in done]
    print(f"{len(jobs)} games to play ({len(done)} done), mode {a.mode}, {len(sets)} sets", flush=True); t0 = time.time(); n = 0; stop = Path(a.stop_file) if a.stop_file else None; chunk = a.workers * 8
    with mp.get_context("spawn").Pool(a.workers) as pool:
        for c0 in range(0, len(jobs), chunk):
            if stop and stop.exists(): print("stop file found: stopping after the last finished chunk", flush=True); break
            if a.deadline_ts and time.time() > a.deadline_ts: print("deadline reached: stopping after the last finished chunk", flush=True); break
            part = jobs[c0:c0 + chunk]; rows = [r for rr in pool.map(worker, [(w, a.ck, part[w::a.workers], a.seed, a.mode, a.particles) for w in range(a.workers)]) for r in rr]
            with open(out, "a") as f:
                for r in rows: f.write(json.dumps(r) + "\n")
            n += len(rows)
            if (c0 // chunk) % 10 == 0: print(f"{n}/{len(jobs)} games, {time.time() - t0:.0f}s, errors {sum('error' in r for r in rows)} in last chunk", flush=True)
    print("DONE", n, "games", round(time.time() - t0), "s", flush=True)


if __name__ == "__main__":
    main()
