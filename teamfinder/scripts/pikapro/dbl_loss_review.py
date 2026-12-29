"""Plays a Net2 against simple_heuristics on the unseen pairs and reads its games (pikapro venv, repo root).

  dbl_loss_review.py CHECKPOINT.pt --out DIR [--pairs 100] [--games 4] [--sample] [--show 10] [--seed 5]

Every finished game is replayed through pikapro.Battle (record -> replay) and read from the net's side: moves used, Protect-type moves and repeated Protect, switches, Mega Evolution, KOs both ways.
Prints the habits of wins vs losses and a turn-by-turn digest of `--show` random losses (written to DIR/losses.md; habits to DIR/habits.json)."""
import json, os, re, sys
from pathlib import Path
os.environ.setdefault("PIKAPRO_USAGE", str(Path(__file__).resolve().parents[3] / "vendor/pikapro/work/usage/doubles_md_usage.txt"))
for _v in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "RAYON_NUM_THREADS"): os.environ.setdefault(_v, "1")
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np, torch
import pikapro, pikapro.rl as rl
import human_convert as HC, dbl_net2 as N, net2_runtime as R, dbl_pairs as P, dbl_common as C

PROTECT = {"Protect", "Detect", "Wide Guard", "Quick Guard", "Spiky Shield", "King's Shield", "Baneful Bunker", "Silk Trap", "Burning Bulwark", "Obstruct", "Max Guard"}


def play(net, dev, pairs, games, seed, greedy=True):
    pool = {t["id"]: t["text"] for t in P.load_pool()}; entries = []
    for a, b in pairs: entries += [(pool[a], pool[b]), (pool[b], pool[a])]
    n = len(entries)
    env = rl.VecEnv(C.FORMAT, n=n, threads=10, seed=seed, teams=entries, opponent="simple_heuristics", observation="richer", masks="joint", reward="terminal", max_turns=100, record=True)
    step = env.reset(seed=seed); actor = R.Actor(net, n, dev); done_n = np.zeros(n, int); out = []; guard = 0
    while done_n.min() < games and guard < 5000:
        guard += 1; rows = np.flatnonzero(step.needs_action[:, 0]); actions = np.full((n, 2), -1, np.int64)
        if len(rows): actions[rows, 0] = actor.act(rows, step.obs[rows, 0], step.masks[rows, 0], greedy=greedy)["a"]
        step = env.step(actions); d = step.terminated | step.truncated
        for i in np.flatnonzero(d & (done_n < games)):
            rec = env.record(i); won = bool(step.winner[i] == 0); out.append(dict(env=int(i), won=won, tie=bool(step.winner[i] < 0), rec=rec)); done_n[i] += 1
        if d.any(): actor.reset(np.flatnonzero(d))
    return out


def read(rec):
    """Habits and a digest of one game from the net's side."""
    b = rl.replay(C.FORMAT, rec); me = "p1" if rec["agent_side"] == 0 else "p2"; lines = b.log("spectator")
    H = dict(turns=0, moves=0, protect=0, protect_repeat=0, fail_after_protect=0, switches=0, mega=0, ko_for=0, ko_against=0, attacks=0, status_moves=0, ally_attacks=0); digest = []; cur = None
    last_protect = {}; pending = {}
    for x in lines:
        p = x.split("|")
        if len(p) < 3: continue
        k = p[1]
        if k == "turn": H["turns"] = int(p[2]); cur = dict(t=int(p[2]), me=[], opp=[], ev=[]); digest.append(cur)
        elif k == "move" and cur is not None and "[from]" not in x and len(p) > 3:
            side = p[2][:2]; mon = p[2].split(": ", 1)[1]; mv = p[3]; tgt = p[4].split(": ", 1)[-1] if len(p) > 4 and p[4] else ""
            (cur["me"] if side == me else cur["opp"]).append(f"{mon} {mv}" + (f" -> {tgt}" if tgt and tgt != mon else ""))
            if side == me:
                H["moves"] += 1
                if len(p) > 4 and p[4][:2] == me and p[4] != p[2] and HC.move_cats().get(HC.tid(mv)) in ("Physical", "Special"): H["ally_attacks"] += 1
                if mv in PROTECT:
                    H["protect"] += 1
                    if last_protect.get(mon) == cur["t"] - 1: H["protect_repeat"] += 1
                    last_protect[mon] = cur["t"]
        elif k == "switch" and cur is not None and p[2][:2] == me and "[from]" not in x: H["switches"] += 1; cur["me"].append(f"switch in {p[2].split(': ', 1)[1]}")
        elif k == "-mega" and p[2][:2] == me: H["mega"] += 1; cur["me"].append("MEGA") if cur else None
        elif k == "faint" and cur is not None:
            if p[2][:2] == me: H["ko_against"] += 1; cur["ev"].append(f"our {p[2].split(': ', 1)[1]} fainted")
            else: H["ko_for"] += 1; cur["ev"].append(f"their {p[2].split(': ', 1)[1]} fainted")
    return H, digest


if __name__ == "__main__":
    a = sys.argv; ck = a[1]; out = Path(a[a.index("--out") + 1]); out.mkdir(parents=True, exist_ok=True)
    npairs = int(a[a.index("--pairs") + 1]) if "--pairs" in a else 100; games = int(a[a.index("--games") + 1]) if "--games" in a else 4
    show = int(a[a.index("--show") + 1]) if "--show" in a else 10; seed = int(a[a.index("--seed") + 1]) if "--seed" in a else 5
    dev = torch.device("cuda" if torch.cuda.is_available() else "cpu"); net = N.load_net2(ck, dev)
    res = play(net, dev, P.pair_set("hourly")[:npairs], games, seed, greedy="--sample" not in a)
    agg = {"win": [], "loss": []}; per = []
    for r in res:
        H, dg = read(r["rec"]); r["H"], r["dg"] = H, dg; agg["win" if r["won"] else "loss"].append(H)
    summ = {}
    for k, v in agg.items():
        if not v: continue
        m = lambda f: float(np.mean([f(h) for h in v]))
        summ[k] = dict(games=len(v), turns=m(lambda h: h["turns"]), ko_for=m(lambda h: h["ko_for"]), ko_against=m(lambda h: h["ko_against"]), protect_per_turn=m(lambda h: h["protect"] / max(h["turns"], 1)), protect_repeat_per_game=m(lambda h: h["protect_repeat"]),
                       switches_per_game=m(lambda h: h["switches"]), mega_per_game=m(lambda h: h["mega"]), ally_attacks_per_game=m(lambda h: h["ally_attacks"]), ally_attack_share=m(lambda h: h["ally_attacks"] / max(h["moves"], 1)), games_no_ko=float(np.mean([h["ko_for"] == 0 for h in v])))
    (out / "habits.json").write_text(json.dumps(dict(summary=summ, wins=sum(r["won"] for r in res), games=len(res)), indent=1)); print(json.dumps(summ, indent=1))
    rng = np.random.default_rng(seed); losses = [r for r in res if not r["won"]]; pick = rng.choice(len(losses), min(show, len(losses)), replace=False); md = []
    for j, i in enumerate(pick):
        r = losses[i]; md.append(f"### Loss {j + 1} (env {r['env']}, {r['H']['turns']} turns; our KOs {r['H']['ko_for']}, theirs {r['H']['ko_against']}, protects {r['H']['protect']} of {r['H']['moves']} moves, switches {r['H']['switches']})")
        for t in r["dg"][:14]: md.append(f"- T{t['t']}: us [{'; '.join(t['me'])}] | them [{'; '.join(t['opp'])}] {' / '.join(t['ev'])}")
        md.append("")
    (out / "losses.md").write_text("\n".join(md), encoding="utf-8"); print("wrote", out)
