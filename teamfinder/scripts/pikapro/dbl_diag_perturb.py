"""Diagnosis 2026-12-27 (pikapro venv, run from the repo root): does the final net depend on the exact training teams?

  dbl_diag_perturb.py CK.pt OUT.json [games_per_orientation=10]

Final EMA vs simple_heuristics (engine, greedy), 100 pairs per condition, both orientations of each pair (so team strength cancels):
  train_exact          the 100 'train' pairs as in the hourly checks
  train_member_order   the same teams, only the order of the six members shuffled
  train_move_order     the same teams, only the order of each set's four moves shuffled
  train_swap1 / swap2  1 or 2 members replaced by whole proven sets from OTHER train teams, members and moves shuffled
  unseen_exact         the 100 hourly pairs (unseen)
  unseen_member_order  unseen teams with the member order shuffled
Only train and hourly teams are used; final-test teams are never loaded."""
import json, random, sys
from pathlib import Path
import numpy as np, torch
import pikapro.rl as rl
sys.path.insert(0, str(Path(__file__).resolve().parent))
import dbl_common as C, dbl_pairs as P, dbl_augment as A

ck, outp = sys.argv[1], Path(sys.argv[2]); G = int(sys.argv[3]) if len(sys.argv) > 3 else 10
dev = "cuda" if torch.cuda.is_available() else "cpu"; net = C.load_net(ck, dev)
pool = {t["id"]: t["text"] for t in P.load_pool()}
tr_ids = P.split_ids("train"); tr_blocks = {i: A.split_blocks(pool[i]) for i in tr_ids}
TP, HP = P.pair_set("train")[:100], P.pair_set("hourly")[:100]


def make(text_id, mode, rng):
    blocks = list(A.split_blocks(pool[text_id]))
    if mode == "exact": return pool[text_id]
    if mode == "member_order": rng.shuffle(blocks); return "\n\n".join(blocks) + "\n"
    if mode == "move_order": return "\n\n".join(A.shuffle_moves(b, rng) for b in blocks) + "\n"
    k = int(mode[-1]); donors = [b for o in rng.sample(tr_ids, 8) if o != text_id for b in tr_blocks[o]]
    # exactly k swaps (variant() draws k itself, so loop the swap here)
    for _ in range(k):
        i = rng.randrange(6); rest = blocks[:i] + blocks[i + 1:]; sp = {A.species(b) for b in rest}; its = {A.item(b) for b in rest}
        for _t in range(40):
            d = rng.choice(donors)
            if A.species(d) not in sp and (not A.item(d) or A.item(d) not in its): blocks[i] = d; break
    rng.shuffle(blocks); return "\n\n".join(A.shuffle_moves(b, rng) for b in blocks) + "\n"


def run(pairs, mode, seed):
    rng = random.Random(seed); entries = []
    for a, b in pairs:
        ta, tb = make(a, mode, rng), make(b, mode, rng); entries += [(ta, tb), (tb, ta)]
    ok = rl.teams.from_export_texts([t for e in entries for t in e], C.FORMAT)
    env = rl.VecEnv(C.FORMAT, n=len(entries), threads=10, seed=seed, teams=entries, opponent="simple_heuristics", observation=getattr(net, "obs_kind", "basic"), masks="joint", reward="terminal", max_turns=100)
    step = env.reset(seed=seed); act = C.greedy_fn(net, dev); wins = np.zeros((len(entries), G), np.float32); dn = np.zeros(len(entries), int); guard = 0
    while dn.min() < G and guard < 5000:
        guard += 1; a = np.full((len(entries), 2), -1, np.int64); a[:, 0] = act(step.obs[:, 0], step.masks[:, 0]); step = env.step(a); d = step.terminated | step.truncated
        for i in np.flatnonzero(d & (dn < G)): wins[i, dn[i]] = 1.0 if step.winner[i] == 0 else 0.0; dn[i] += 1
    pr = wins.reshape(len(pairs), 2 * G).mean(1); m, lo, hi = P.pair_stats(pr)
    return dict(mean=m, ci=[lo, hi], games=int(wins.size), pair_rates=[float(x) for x in pr], rejected_by_pikapro=len(entries) * 2 - len(ok))


res = {}
for name, pairs, mode in [("train_exact", TP, "exact"), ("train_member_order", TP, "member_order"), ("train_move_order", TP, "move_order"), ("train_swap1", TP, "swap1"),
                          ("train_swap2", TP, "swap2"), ("unseen_exact", HP, "exact"), ("unseen_member_order", HP, "member_order")]:
    res[name] = run(pairs, mode, 8800 + len(res)); r = res[name]
    print(f"{name:22} {100 * r['mean']:5.1f}% [{100 * r['ci'][0]:.1f},{100 * r['ci'][1]:.1f}] ({r['games']} games; pikapro rejected {r['rejected_by_pikapro']})", flush=True)
outp.write_text(json.dumps(res, indent=1))
