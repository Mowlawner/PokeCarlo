"""Diagnosis 2026-12-27 (pikapro venv): re-run every hourly check from its saved weights and original seed, keeping per-game results.

  dbl_diag_recheck.py OUT_DIR   (run from the repo root)

For check i the trainer used seed = 5_100_000 + 10_000*(i+1) (hourly pairs) and +1 (train pairs). This script reproduces both evaluations with eval_NN.pt,
saves wins[pair, game] to OUT_DIR/recheck_NN.npz, fingerprints the weights (is each check really a different net?), and compares check 2 with check 10
under one shared seed, game by game."""
import hashlib, json, sys
from pathlib import Path
import numpy as np, torch
sys.path.insert(0, str(Path(__file__).resolve().parent))
import dbl_common as C, dbl_pairs as P

REPO = Path(__file__).resolve().parents[3]
W = REPO / "vendor/pikapro/work/doubles"
out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
dev = "cuda" if torch.cuda.is_available() else "cpu"
HP, TP = P.pair_set("hourly")[:100], P.pair_set("train")[:100]


def fp(net):
    b = b"".join(p.detach().cpu().numpy().tobytes() for p in net.parameters())
    return hashlib.sha1(b).hexdigest()[:12]


def flat(net): return torch.cat([p.detach().cpu().flatten() for p in net.parameters()])


rep = []; prev = None
for i in range(1, 11):
    ck = torch.load(W / f"eval_{i:02d}.pt", map_location="cpu", weights_only=False); net = C.load_net(W / f"eval_{i:02d}.pt", dev)
    logged = json.loads((W / "evals" / f"eval_{i:02d}.json").read_text())
    sd = 5_100_000 + 10_000 * (i + 1)
    wh, th, eh = C.eval_pairs_vs_heuristics(net, dev, HP, 10, sd); wt, tt, et = C.eval_pairs_vs_heuristics(net, dev, TP, 10, sd + 1)
    np.savez(out / f"recheck_{i:02d}.npz", hourly=wh, train=wt)
    f = flat(net); d = float((f - prev).norm() / prev.norm()) if prev is not None else float("nan"); prev = f
    r = dict(check=i, ckpt_update=ck.get("update"), logged_update=logged["update"], sha=fp(net), rel_dist_to_prev=d,
             logged_hourly=logged["vs_heuristics_hourly"]["mean"], redo_hourly=float(wh.mean()), logged_train=logged["vs_heuristics_train_pairs"]["mean"], redo_train=float(wt.mean()))
    rep.append(r); print(json.dumps(r), flush=True)

# check 2 vs check 10 under ONE shared seed (identical battles, different nets)
a, b = C.load_net(W / "eval_02.pt", dev), C.load_net(W / "eval_10.pt", dev)
SEED = 777
w2, _, _ = C.eval_pairs_vs_heuristics(a, dev, HP, 10, SEED); w10, _, _ = C.eval_pairs_vs_heuristics(b, dev, HP, 10, SEED)
same = float((w2 == w10).mean()); both_win = float(((w2 == 1) & (w10 == 1)).mean()); both_lose = float(((w2 == 0) & (w10 == 0)).mean())
pr2, pr10 = w2.mean(1), w10.mean(1); corr = float(np.corrcoef(pr2, pr10)[0, 1])
cmp_ = dict(shared_seed=SEED, mean_check2=float(w2.mean()), mean_check10=float(w10.mean()), games=int(w2.size), games_identical_outcome=same, both_win=both_win, both_lose=both_lose,
            per_pair_corr=corr, pairs_with_different_rate=int((pr2 != pr10).sum()))
print(json.dumps(cmp_), flush=True)
# same weights, two different seeds: the noise floor of the test itself
w10b, _, _ = C.eval_pairs_vs_heuristics(b, dev, HP, 10, SEED + 1)
cmp_["same_net_two_seeds"] = dict(mean_a=float(w10.mean()), mean_b=float(w10b.mean()), games_identical_outcome=float((w10 == w10b).mean()))
print(json.dumps(cmp_["same_net_two_seeds"]), flush=True)
(out / "recheck_report.json").write_text(json.dumps(dict(checks=rep, check2_vs_check10=cmp_), indent=1))
