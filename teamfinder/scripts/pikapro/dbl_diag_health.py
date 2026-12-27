"""Diagnosis 2026-12-27 (pikapro venv, run from the repo root): training health of the finished doubles run.

  dbl_diag_health.py OUT.json

1. Rollouts of the final live net against itself on TRAIN teams (the stage-2 setting): policy entropy, how peaked it is, value-head fit (MSE and explained
   variance against GAE returns, reward 'ko'), KL(final live || older live checkpoints) and KL(final live || EMA) on the same states.
2. Final EMA vs its own older EMA checkpoints (greedy vs greedy, both orientations of each pair) on TRAIN pairs and on UNSEEN (hourly) pairs; also vs the
   stage-1 net. Plus every EMA checkpoint and the stage-1 net vs simple_heuristics on both pair sets.
Final-test teams are never touched."""
import json, sys
from pathlib import Path
import numpy as np, torch
import pikapro.rl as rl
sys.path.insert(0, str(Path(__file__).resolve().parent))
import dbl_common as C, dbl_pairs as P

REPO = Path(__file__).resolve().parents[3]; W = REPO / "vendor/pikapro/work/doubles"
dev = "cuda" if torch.cuda.is_available() else "cpu"
out = {}


def net_of(path): return C.load_net(path, dev)


def act(net, obs, mask, greedy=False):
    m = torch.as_tensor(mask).to(dev); asked = m.any(-1)
    with torch.no_grad():
        dist, v = net(torch.as_tensor(obs).to(dev), m | ~asked[:, None]); a = dist.probs.argmax(-1) if greedy else dist.sample()
    return np.where(asked.cpu().numpy(), a.cpu().numpy(), -1), v.cpu().numpy()


# ---- 1. rollouts: final live net vs itself on train teams
live = net_of(W / "final.pt"); ema = net_of(W / "final_ema.pt")
olds = {u: net_of(W / "pool" / f"ckpt_{u:06d}.pt") for u in (14400, 14000, 12000, 10000, 5000, 2000, 1000)}
N, T = 256, 64
tp = C.team_pool(P.split_ids("train"))
env = rl.VecEnv(C.FORMAT, n=N, threads=10, seed=424242, teams=(tp, tp), opponent="external", observation="basic", masks="joint", reward="ko", max_turns=100)
step = env.reset(seed=424242)
obs_b, mask_b, val_b, rew_b, done_b, valid_b = [], [], [], [], [], []
for t in range(T):
    a0, v0 = act(live, step.obs[:, 0], step.masks[:, 0]); a1, v1 = act(live, step.obs[:, 1], step.masks[:, 1])
    obs_b.append(step.obs[:, 0].copy()); mask_b.append(step.masks[:, 0].copy()); val_b.append(v0); valid_b.append(step.needs_action[:, 0].copy())
    step = env.step(np.stack([a0, a1], 1)); rew_b.append(step.reward[:, 0].copy()); done_b.append((step.terminated | step.truncated).copy())
obs_b, mask_b, val_b, rew_b, done_b, valid_b = map(np.stack, (obs_b, mask_b, val_b, rew_b, done_b, valid_b))
# GAE exactly as the trainer (decisions are sparse: rewards accumulate between a seat's own decisions)
gamma, lam = 0.99, 0.95
nv = np.zeros(N, np.float32); adv = np.zeros((T, N), np.float32); last = np.zeros(N, np.float32); acc_r = np.zeros(N, np.float32); acc_d = np.zeros(N, np.float32)
for t in reversed(range(T)):
    acc_r += rew_b[t]; acc_d = np.maximum(acc_d, done_b[t]); v = valid_b[t]; nonterm = 1.0 - acc_d
    delta = acc_r + gamma * nv * nonterm - val_b[t]; gae = delta + gamma * lam * nonterm * last
    adv[t] = np.where(v, gae, 0.0); last = np.where(v, gae, last); nv = np.where(v, val_b[t], nv); acc_r = np.where(v, 0.0, acc_r); acc_d = np.where(v, 0.0, acc_d)
idx = np.flatnonzero(valid_b.reshape(-1)); ret = (adv + val_b).reshape(-1)[idx]; val = val_b.reshape(-1)[idx]
X = torch.as_tensor(obs_b.reshape(-1, C.OBS)[idx]).to(dev); M = torch.as_tensor(mask_b.reshape(-1, C.ACTIONS)[idx]).to(dev)
with torch.no_grad():
    ent, top1, nleg, logps = [], [], [], {}
    lp_live = None; kl = {}
    for lo in range(0, len(idx), 4096):
        d, _ = live(X[lo:lo + 4096], M[lo:lo + 4096]); ent.append(d.entropy().cpu()); top1.append(d.probs.max(-1).values.cpu()); nleg.append(M[lo:lo + 4096].sum(-1).cpu())
    ent, top1, nleg = torch.cat(ent), torch.cat(top1), torch.cat(nleg).float()
    for name, other in [("ema", ema)] + [(f"ckpt_{u}", n) for u, n in olds.items()]:
        ks = []
        for lo in range(0, len(idx), 4096):
            d, _ = live(X[lo:lo + 4096], M[lo:lo + 4096]); d2, _ = other(X[lo:lo + 4096], M[lo:lo + 4096])
            ks.append((d.probs * (torch.log(d.probs + 1e-12) - torch.log(d2.probs + 1e-12))).sum(-1).cpu())
        kl[name] = float(torch.cat(ks).mean())
mse = float(((val - ret) ** 2).mean()); var = float(ret.var())
out["rollout"] = dict(decisions=int(len(idx)), mean_entropy_nats=float(ent.mean()), mean_log_legal=float(torch.log(nleg).mean()), entropy_over_max=float((ent / torch.log(nleg.clamp(min=2))).mean()),
                      mean_top1_prob=float(top1.mean()), frac_top1_over_half=float((top1 > 0.5).float().mean()), mean_legal_choices=float(nleg.mean()),
                      value_mse=mse, return_variance=var, explained_variance=1 - mse / var if var > 0 else float("nan"), mean_return=float(ret.mean()),
                      kl_final_live_to=kl)
print(json.dumps(out["rollout"], indent=1), flush=True)


# ---- 2. net vs net on pairs
def eval_pairs_vs_net(a, b, pairs, games, seed):
    pool = {t["id"]: t["text"] for t in P.load_pool()}; entries = []
    for x, y in pairs: entries += [(pool[x], pool[y]), (pool[y], pool[x])]
    e = rl.VecEnv(C.FORMAT, n=len(entries), threads=10, seed=seed, teams=entries, opponent="external", observation="basic", masks="joint", reward="terminal", max_turns=100)
    st = e.reset(seed=seed); wins = np.zeros((len(entries), games), np.float32); dn = np.zeros(len(entries), int); guard = 0
    while dn.min() < games and guard < 5000:
        guard += 1
        a0, _ = act(a, st.obs[:, 0], st.masks[:, 0], True); a1, _ = act(b, st.obs[:, 1], st.masks[:, 1], True)
        st = e.step(np.stack([a0, a1], 1)); d = st.terminated | st.truncated
        for i in np.flatnonzero(d & (dn < games)): wins[i, dn[i]] = 1.0 if st.winner[i] == 0 else 0.0; dn[i] += 1
    return wins.reshape(len(pairs), 2 * games)


HP, TP = P.pair_set("hourly")[:100], P.pair_set("train")[:100]
vs = {}
for name, path in [("stage1_ema", W / "stage1_ema.pt")] + [(f"check_{i:02d}", W / f"eval_{i:02d}.pt") for i in (1, 2, 3, 5, 7, 9)]:
    o = net_of(path); r = {}
    for ps, pairs in (("unseen", HP), ("train", TP)):
        w = eval_pairs_vs_net(ema, o, pairs, 10, 31337); m, lo, hi = P.pair_stats(w.mean(1)); r[ps] = dict(final_beats_old=m, ci=[lo, hi])
    vs[name] = r; print(name, json.dumps(r), flush=True)
out["final_ema_vs_older_ema"] = vs
heur = {}
s1 = net_of(W / "stage1_ema.pt")
for ps, pairs in (("unseen", HP), ("train", TP)):
    w, _, _ = C.eval_pairs_vs_heuristics(s1, dev, pairs, 10, 5150000); m, lo, hi = P.pair_stats(w.mean(1)); heur[ps] = dict(mean=m, ci=[lo, hi])
out["stage1_ema_vs_heuristics"] = heur; print("stage1_ema vs heuristics", json.dumps(heur), flush=True)
Path(sys.argv[1]).write_text(json.dumps(out, indent=1))
