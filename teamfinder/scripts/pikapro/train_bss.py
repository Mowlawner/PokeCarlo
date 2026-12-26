"""GPU/CPU PPO self-play trial on pikapro's championsbss, adapted from crates/pikapro-py/examples/cleanrl_ppo_selfplay.py.

  python work/train_bss.py --device cuda --minutes 45 --out work/run_gpu
Changes from the example: device argument, time-boxed (curriculum switches at half the time), timing split, checkpoints,
fixed teams from work/teams_singles.txt (4 of our finalists), evaluation before and after on those teams vs random and simple_heuristics.
"""
from __future__ import annotations

import argparse, copy, json, time
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn

import pikapro.rl as rl

p = argparse.ArgumentParser()
p.add_argument("--device", default="cuda"); p.add_argument("--minutes", type=float, default=45)
p.add_argument("--envs", type=int, default=512); p.add_argument("--steps", type=int, default=64)
p.add_argument("--refresh", type=int, default=10); p.add_argument("--threads", type=int, default=10)
p.add_argument("--lr", type=float, default=3e-4); p.add_argument("--eval-episodes", type=int, default=500)
p.add_argument("--seed", type=int, default=4_660_000); p.add_argument("--out", default="work/run")
p.add_argument("--hidden", type=int, default=256)
args = p.parse_args()
out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
dev = torch.device(args.device)
FORMAT = "championsbss"
texts = open("work/teams_singles.txt", encoding="utf-8").read().split("\n\n=== sep ===\n\n")
pool = rl.teams.from_export_texts(texts, FORMAT, labels=["Takeout", "I1T5", "I2T3", "I1T1"])
assert len(pool) == 4, pool.rejected
torch.manual_seed(args.seed)
if dev.type == "cpu":
    torch.set_num_threads(max(1, 12 - args.threads))
env = rl.VecEnv(FORMAT, n=args.envs, threads=args.threads, seed=args.seed, teams=pool, opponent="simple_heuristics",
                observation="basic", masks="joint", reward="ko", max_turns=100)
obs_size, n_actions, N, T = env.obs_shape[-1], env.mask_width, args.envs, args.steps


class Agent(nn.Module):
    def __init__(self):
        super().__init__()
        h = args.hidden
        self.body = nn.Sequential(nn.Linear(obs_size, h), nn.Tanh(), nn.Linear(h, h), nn.Tanh())
        self.pi = nn.Linear(h, n_actions); self.v = nn.Linear(h, 1)

    def forward(self, x, mask):
        h = self.body(x)
        return torch.distributions.Categorical(logits=self.pi(h).masked_fill(~mask, -1e9)), self.v(h).squeeze(-1)


agent = Agent().to(dev)
opt = torch.optim.Adam(agent.parameters(), lr=args.lr, eps=1e-5)
print(f"obs {obs_size}, actions {n_actions}, params {sum(x.numel() for x in agent.parameters())}, device {dev}", flush=True)


def act(net, obs, mask, greedy=False):
    mask_t = torch.as_tensor(mask).to(dev)
    asked = mask_t.any(-1)
    with torch.no_grad():
        dist, value = net(torch.as_tensor(obs).to(dev), mask_t | ~asked[:, None])
        a = dist.probs.argmax(-1) if greedy else dist.sample()
        logp = dist.log_prob(a)
    a, logp, value, asked = a.cpu().numpy(), logp.cpu().numpy(), value.cpu().numpy(), asked.cpu().numpy()
    return np.where(asked, a, -1), logp, value


def policy(step, env_):
    return act(agent, step.obs[:, 0], step.masks[:, 0], greedy=True)[0]


EVAL_KW = dict(teams=pool, observation="basic", masks="joint", seed=args.seed + 1_000_000_000, threads=args.threads, max_turns=100)


def evaluate(tag):
    res = {}
    for opp in ("random", "simple_heuristics"):
        r = rl.eval.evaluate(policy, opp, FORMAT, args.eval_episodes, **EVAL_KW)
        res[opp] = {"win_rate": r.win_rate, "wilson": list(r.wilson()), "w-l-t": [r.wins, r.losses, r.ties], "errors": r.errors, "turn_limit": r.turn_limit}
        print(f"[{tag}] vs {opp:<18} {r}", flush=True)
    return res


report = {"args": vars(args), "obs_size": obs_size, "n_actions": n_actions}
report["eval_before"] = evaluate("before")
# the pikapro built-in baselines on these teams (for context): simple_heuristics vs random
bl = rl.eval.cross_evaluate(["random", "simple_heuristics"], FORMAT, 500, teams=pool, seed=args.seed + 7, threads=args.threads)
report["baseline_simple_vs_random"] = bl.get("simple_heuristics", "random").win_rate
print("simple_heuristics vs random on these teams:", bl.get("simple_heuristics", "random"), flush=True)

obs_buf = np.zeros((T, N, obs_size), np.float32); mask_buf = np.zeros((T, N, n_actions), bool)
act_buf = np.zeros((T, N), np.int64); logp_buf = np.zeros((T, N), np.float32); val_buf = np.zeros((T, N), np.float32)
rew_buf = np.zeros((T, N), np.float32); done_buf = np.zeros((T, N), np.float32); valid_buf = np.zeros((T, N), bool)
actions = np.full((N, 2), -1, np.int64)
step = env.reset(seed=args.seed)
gamma, lam, clip = 0.99, 0.95, 0.2
frozen, phase_selfplay = None, False
t_env = t_act = t_upd = 0.0; episodes = wins = 0; total_eps = 0; total_steps = 0
log = []; t0 = time.perf_counter(); budget = args.minutes * 60; update = 0
if dev.type == "cuda":
    torch.cuda.reset_peak_memory_stats()
while time.perf_counter() - t0 < budget:
    if not phase_selfplay and time.perf_counter() - t0 > budget / 2:
        env.set_opponent("external"); phase_selfplay = True; start_update = update
    if phase_selfplay and (update - start_update) % args.refresh == 0:
        frozen = copy.deepcopy(agent).eval()
    for t in range(T):
        obs, masks = step.obs[:, 0], step.masks[:, 0]
        ta = time.perf_counter()
        a, logp, v = act(agent, obs, masks)
        a1 = -1 if frozen is None else act(frozen, step.obs[:, 1], step.masks[:, 1])[0]
        t_act += time.perf_counter() - ta
        obs_buf[t], mask_buf[t], act_buf[t], logp_buf[t], val_buf[t] = obs, masks, a, logp, v
        valid_buf[t] = step.needs_action[:, 0]
        actions[:, 0] = a; actions[:, 1] = a1
        te = time.perf_counter()
        step = env.step(actions)
        t_env += time.perf_counter() - te
        rew_buf[t] = step.reward[:, 0]
        done = step.terminated | step.truncated
        done_buf[t] = done; episodes += int(done.sum()); wins += int((step.winner[done] == 0).sum()); total_eps += int(done.sum())
        total_steps += N
    tu = time.perf_counter()
    with torch.no_grad():
        m_ = torch.as_tensor(step.masks[:, 0]).to(dev)
        _, next_v = agent(torch.as_tensor(step.obs[:, 0]).to(dev), m_ | ~m_.any(-1)[:, None])
    next_v = np.where(step.needs_action[:, 0], next_v.cpu().numpy(), 0.0)
    adv = np.zeros((T, N), np.float32); last = np.zeros(N, np.float32); acc_r = np.zeros(N, np.float32); acc_d = np.zeros(N, np.float32)
    for t in reversed(range(T)):
        acc_r += rew_buf[t]; acc_d = np.maximum(acc_d, done_buf[t]); v = valid_buf[t]
        nonterm = 1.0 - acc_d
        delta = acc_r + gamma * next_v * nonterm - val_buf[t]
        gae = delta + gamma * lam * nonterm * last
        adv[t] = np.where(v, gae, 0.0); last = np.where(v, gae, last)
        next_v = np.where(v, val_buf[t], next_v); acc_r = np.where(v, 0.0, acc_r); acc_d = np.where(v, 0.0, acc_d)
    ret = adv + val_buf
    idx = np.flatnonzero(valid_buf.reshape(-1))
    if len(idx):
        T_ = lambda arr: torch.as_tensor(arr).to(dev)
        b_obs, b_mask = T_(obs_buf.reshape(-1, obs_size)[idx]), T_(mask_buf.reshape(-1, n_actions)[idx])
        b_act, b_logp = T_(act_buf.reshape(-1)[idx]), T_(logp_buf.reshape(-1)[idx])
        b_adv, b_ret = T_(adv.reshape(-1)[idx]), T_(ret.reshape(-1)[idx])
        for _ in range(4):
            for mb in torch.randperm(len(idx), device=dev).split(max(1, len(idx) // 4)):
                dist, value = agent(b_obs[mb], b_mask[mb])
                ratio = (dist.log_prob(b_act[mb]) - b_logp[mb]).exp()
                a_ = b_adv[mb]; a_ = (a_ - a_.mean()) / (a_.std() + 1e-8) if len(mb) > 1 else a_
                pg = torch.max(-a_ * ratio, -a_ * ratio.clamp(1 - clip, 1 + clip)).mean()
                loss = pg + 0.5 * (value - b_ret[mb]).pow(2).mean() - 0.01 * dist.entropy().mean()
                opt.zero_grad(); loss.backward(); nn.utils.clip_grad_norm_(agent.parameters(), 0.5); opt.step()
        if not torch.isfinite(loss):
            raise SystemExit(f"non-finite loss at update {update}")
        loss_v = float(loss)
    if dev.type == "cuda":
        torch.cuda.synchronize()
    t_upd += time.perf_counter() - tu
    update += 1
    if update % 10 == 0:
        torch.save({"model": agent.state_dict(), "opt": opt.state_dict(), "update": update, "args": vars(args)}, out / "latest.pt")
        if update % 50 == 0:
            torch.save({"model": agent.state_dict(), "update": update}, out / f"ckpt_{update:05d}.pt")
        el = time.perf_counter() - t0
        ph = "self-play" if frozen is not None else "heuristics"
        row = {"update": update, "elapsed": el, "phase": ph, "episodes": episodes, "win_rate": wins / max(1, episodes), "loss": loss_v}
        log.append(row)
        print(f"update {update:5d} {ph:<10} eps {episodes:6d} win {wins / max(1, episodes):.3f} loss {loss_v:+.3f} {el:6.0f}s "
              f"| {total_eps / el:.0f} games/s", flush=True)
        episodes = wins = 0
elapsed = time.perf_counter() - t0
torch.save({"model": agent.state_dict(), "opt": opt.state_dict(), "update": update, "args": vars(args)}, out / "final.pt")
report.update({"updates": update, "episodes": total_eps, "env_steps": total_steps, "elapsed": elapsed, "games_per_s": total_eps / elapsed,
               "env_steps_per_s": total_steps / elapsed,
               "time_split": {"env_step_cpu_battles": t_env, "policy_inference": t_act, "learning_update": t_upd,
                              "other": elapsed - t_env - t_act - t_upd},
               "log": log})
if dev.type == "cuda":
    report["gpu_mem_peak_allocated_mib"] = torch.cuda.max_memory_allocated() / 2**20
    report["gpu_mem_peak_reserved_mib"] = torch.cuda.max_memory_reserved() / 2**20
report["eval_after"] = evaluate("after")
(out / "report.json").write_text(json.dumps(report, indent=1))
print(json.dumps({k: v for k, v in report.items() if k not in ("log", "args")}, indent=1), flush=True)
