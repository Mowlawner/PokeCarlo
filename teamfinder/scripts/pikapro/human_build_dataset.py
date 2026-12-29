"""Builds the stage (a) training data from human logs (pikapro venv, repo root; needs the engine built with the `richer` observation).

  human_build_dataset.py OUTDIR SOURCE [SOURCE ...] --games N --workers W [--obs richer] [--seed S]

SOURCE is a VGC-Bench JSON ({id: [time, log]}) or a directory of replay JSONs ({log, players, ...}). Games are sampled at random (seed), each read once per player by
human_convert.run_player. One shard per worker: npz with
  ids  int16 [n, 84]         identity tokens (species, item, ability, 4 moves per row, 12 rows; 0 = unknown), cut out of obs
  obs  float16 [n, OBS]      the observation the net reads in play (richer), built from the public record and that player's own request
  mask bool    [n, 2569]     legal joint choices (the session's mask)
  kind int8                  0 preview, 1 move, 2 replace
  acts int16 [n, 2]          the human's per-slot action (47-space; -1 unknown); for previews: lead rows
  opp  int16 [n, 2]          the opponent's per-slot action in the same turn (aux label, never an input)
  lead int8 [n, 2], app int8 [n, 4]   preview labels: the leads, and the other mons that appeared (-1 padded)
  prev_act int16 [n, 2]      the player's previous decision's actions (memory input), -1 none
  prev1, prev2 float16 [n, MEM]  compact summaries of the player's previous two decisions' observations (memory input)
  game int64 (hash of battle id), side int8, turn int16, win int8 (the player's result), src int8
Memory columns (MEM): per row of the 12 `basic` Pokemon rows: present, active, fainted, hp, status(6), boosts(7) = 17 values."""
import argparse, hashlib, json, os, sys, time
for _v in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "RAYON_NUM_THREADS"): os.environ.setdefault(_v, "1")
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent))

MON_BASIC, MEM_PER_ROW = 136, 17
ID_START, ID_N = 6819, 84          # the identity tokens of the `richer` block (see rich.rs IDS_X): kept apart as int16 so float16 observations stay exact
MEM = 12 * MEM_PER_ROW


def mem_of(obs):
    o = np.asarray(obs, np.float32)
    return np.concatenate([o[r * MON_BASIC: r * MON_BASIC + MEM_PER_ROW] for r in range(12)]).astype(np.float16)


def load_games(sources, n, seed):
    rng = np.random.default_rng(seed); games = []
    for si, s in enumerate(sources):
        p = Path(s)
        if p.is_dir():
            files = sorted(p.glob("*.json")); rng.shuffle(files)
            for f in files[: n]: d = json.loads(f.read_text(encoding="utf-8")); games.append((si, d["id"], d["log"]))
        else:
            d = json.load(open(p, encoding="utf-8")); keys = list(d); rng.shuffle(keys)
            for k in keys[:n]: games.append((si, k, d[k][1]))
    rng.shuffle(games)
    return games


def worker(args):
    wid, games, outdir, obs_kind, fmt = args
    import pikapro, pikapro.rl as rl
    import human_convert as H
    space = pikapro.ActionSpace("championsvgc")
    fac = lambda f, u: rl.ChannelSession(fmt, observation=obs_kind, masks="joint", username=u)
    rows = {k: [] for k in ("obs", "ids", "mask", "kind", "acts", "opp", "lead", "app", "prev_act", "prev1", "prev2", "game", "side", "turn", "win", "src")}
    nbad = 0; ngames = 0
    for si, gid, log in games:
        lines = log.split("\n"); names = {}; winner = None
        for x in lines:
            p = x.split("|")
            if len(p) > 3 and p[1] == "player" and p[3]: names[p[2]] = p[3]
            if len(p) > 2 and p[1] == "win": winner = p[2]
        if winner is None or len(names) < 2: continue
        gh = int(hashlib.md5(gid.encode()).hexdigest()[:15], 16)
        ok = False
        for me in ("p1", "p2"):
            try:
                chain = []                                   # this player's decisions, in order
                for s in H.run_player(lines, me, names[me], space, fac, fmt): chain.append(s)
            except Exception:
                nbad += 1; continue
            ok = True
            m1 = m2 = np.zeros(MEM, np.float16); pa = np.full(2, -1, np.int16)
            for s in chain:
                lead = (s.get("leads", []) + [-1, -1])[:2]; app = (s.get("appeared", []) + [-1] * 4)[:4]
                ob = np.asarray(s["obs"], np.float32); rows["ids"].append(ob[ID_START:ID_START + ID_N].astype(np.int16)); ob = ob.copy(); ob[ID_START:ID_START + ID_N] = 0
                rows["obs"].append(ob.astype(np.float16)); rows["mask"].append(np.asarray(s["mask"], bool))
                rows["kind"].append({"preview": 0, "move": 1, "replace": 2}[s["kind"]]); rows["acts"].append(np.asarray(s["acts"], np.int16)); rows["opp"].append(np.asarray(s["opp"], np.int16))
                rows["lead"].append(lead); rows["app"].append(app); rows["prev_act"].append(pa.copy()); rows["prev1"].append(m1); rows["prev2"].append(m2)
                rows["game"].append(gh); rows["side"].append(0 if me == "p1" else 1); rows["turn"].append(s["turn"]); rows["win"].append(1 if winner == names[me] else -1); rows["src"].append(si)
                m2, m1 = m1, mem_of(s["obs"]); pa = np.asarray(s["acts"], np.int16) if s["kind"] != "preview" else np.full(2, -1, np.int16)
        ngames += ok
    out = Path(outdir) / f"shard_{wid:03d}.npz"
    dt = dict(obs=np.float16, ids=np.int16, mask=bool, kind=np.int8, acts=np.int16, opp=np.int16, lead=np.int8, app=np.int8, prev_act=np.int16, prev1=np.float16, prev2=np.float16, game=np.int64, side=np.int8, turn=np.int16, win=np.int8, src=np.int8)
    if rows["obs"]: np.savez(out, **{k: np.asarray(v, dtype=dt[k]) for k, v in rows.items()})
    return wid, len(rows["obs"]), ngames, nbad


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("outdir"); ap.add_argument("sources", nargs="+"); ap.add_argument("--games", type=int, default=2000, help="games per source")
    ap.add_argument("--workers", type=int, default=10); ap.add_argument("--obs", default="richer"); ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--format", default="gen9championsvgc2026regmd")
    a = ap.parse_args(); Path(a.outdir).mkdir(parents=True, exist_ok=True); t0 = time.time()
    games = load_games(a.sources, a.games, a.seed); print(len(games), "games loaded", round(time.time() - t0), "s", flush=True)
    import multiprocessing as mp
    jobs = [(w, games[w::a.workers * 4], a.outdir, a.obs, a.format) for w in range(a.workers * 4)]
    tot = [0, 0, 0]
    with mp.get_context("spawn").Pool(a.workers) as p:
        for wid, n, g, bad in p.imap_unordered(worker, jobs):
            tot[0] += n; tot[1] += g; tot[2] += bad; print(f"shard {wid}: {n} decisions from {g} games (read errors {bad}); total {tot[0]} in {round(time.time() - t0)} s", flush=True)
    Path(a.outdir, "meta.json").write_text(json.dumps(dict(sources=a.sources, games_per_source=a.games, seed=a.seed, obs=a.obs, decisions=tot[0], games=tot[1], read_errors=tot[2], format=a.format)))

