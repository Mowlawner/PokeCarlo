"""Resumable PPO self-play training for pikapro's championsbss (Reg M-D singles), the 'real run' of the pikapro trial.

Run from the repo root in the pikapro venv:
  vendor/pikapro/venv/Scripts/python -u teamfinder/scripts/pikapro/train_real.py --out vendor/pikapro/work/real
Protocol: teamfinder/results/2026-12-25-pikapro-real-run-protocol.md. Re-running the same command resumes from <out>/state.pt;
stop with Ctrl+C (saves first) or by creating <out>/STOP. `--fresh` starts over.
"""
from __future__ import annotations

import argparse, atexit, copy, json, math, os, random, socket, subprocess, sys, time
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn

import pikapro.rl as rl

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from agent_net import Agent                                      # noqa: E402

FORMAT = "championsbss"
OURS = ["Takeout", "I1T5", "I2T3", "I1T1", "TheLastInLine"]      # trained on (repeated in the pool)
MIRROR = OURS + ["I1T2"]                                         # evaluated on; I1T2 is never trained on
TEAMS = REPO / "teamfinder/data/runs/pikapro_bridge/teams"

p = argparse.ArgumentParser()
p.add_argument("--out", default="vendor/pikapro/work/real")
p.add_argument("--device", default="cuda")
p.add_argument("--minutes", type=float, default=None, help="wall-clock cap in minutes (training + evaluation, cumulative over resumes)")
p.add_argument("--hours", type=float, default=8.0, help="same, in hours (ignored when --minutes is given)")
p.add_argument("--eval-every-minutes", type=float, default=60.0, help="training minutes between evaluations")
p.add_argument("--envs", type=int, default=512); p.add_argument("--steps", type=int, default=64)
p.add_argument("--refresh", type=int, default=10); p.add_argument("--threads", type=int, default=10)
p.add_argument("--lr", type=float, default=3e-4); p.add_argument("--hidden", type=int, default=256)
p.add_argument("--selfplay-share", type=float, default=0.9)
p.add_argument("--our-copies", type=int, default=20)
p.add_argument("--seed", type=int, default=4_700_000)
p.add_argument("--anchor", default="vendor/pikapro/work/run_gpu/final.pt")
p.add_argument("--eval-games", type=int, default=600, help="per direction per evaluation vs heuristics and each past checkpoint (x2 mirrored)")
p.add_argument("--bot-games", type=int, default=25, help="games per direction per team against our bot at each evaluation")
p.add_argument("--bot-python", default="teamfinder/.venv/Scripts/python.exe")
p.add_argument("--no-bot", action="store_true"); p.add_argument("--fresh", action="store_true")
args = p.parse_args()
cap_s = (args.minutes * 60) if args.minutes is not None else args.hours * 3600
out = (REPO / args.out).resolve(); out.mkdir(parents=True, exist_ok=True)
(out / "pool").mkdir(exist_ok=True); (out / "evals").mkdir(exist_ok=True)
dev = torch.device(args.device)
torch.manual_seed(args.seed); rng = np.random.default_rng(args.seed); random.seed(args.seed)


def say(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


# ---- teams: 300 pool teams (the 'train' list only) + our 5 teams repeated; never the held-out list
def read(name): return (TEAMS / f"{name}.txt").read_text(encoding="utf-8")
pool_json = json.loads((TEAMS / "pool_train.json").read_text(encoding="utf-8"))
assert len(pool_json) == 300 and all(t["name"].startswith("md-train-") for t in pool_json)
texts = [t["team"] for t in pool_json] + [read(n) for n in OURS for _ in range(args.our_copies)]
labels = [t["name"] for t in pool_json] + [n for n in OURS for _ in range(args.our_copies)]
pool = rl.teams.from_export_texts(texts, FORMAT, labels=labels)
assert len(pool) == len(texts), f"pikapro rejected {len(texts) - len(pool)} teams: {pool.rejected}"
mirror_pairs = [(read(n), read(n)) for n in MIRROR]
say(f"training pool {len(pool)} teams (300 pool + {len(OURS)} x {args.our_copies} ours); eval teams {MIRROR}")

N, T = args.envs, args.steps
env = rl.VecEnv(FORMAT, n=N, threads=args.threads, seed=args.seed, teams=pool,
                opponent={"external": args.selfplay_share, "simple_heuristics": 1 - args.selfplay_share},
                observation="basic", masks="joint", reward="ko", max_turns=100)
obs_size, n_actions = env.obs_shape[-1], env.mask_width
agent = Agent(obs_size, n_actions, args.hidden).to(dev)
opt = torch.optim.Adam(agent.parameters(), lr=args.lr, eps=1e-5)


def load_model(path):
    a = Agent(obs_size, n_actions, args.hidden).to(dev)
    a.load_state_dict(torch.load(path, map_location=dev, weights_only=False)["model"])
    return a.eval()


def act(net, obs, mask, greedy=False):
    mask_t = torch.as_tensor(mask).to(dev)
    asked = mask_t.any(-1)
    with torch.no_grad():
        dist, value = net(torch.as_tensor(obs).to(dev), mask_t | ~asked[:, None])
        a = dist.probs.argmax(-1) if greedy else dist.sample()
        logp = dist.log_prob(a)
    return np.where(asked.cpu().numpy(), a.cpu().numpy(), -1), logp.cpu().numpy(), value.cpu().numpy()


# ---- state (resumable)
state_path = out / "state.pt"
S = dict(update=0, train_s=0.0, wall_s=0.0, eval_idx=0, history=[], pool=[], stopped=None)
if state_path.exists() and not args.fresh:
    ck = torch.load(state_path, map_location=dev, weights_only=False)
    agent.load_state_dict(ck["model"]); opt.load_state_dict(ck["opt"]); S = ck["S"]
    say(f"RESUMED from {state_path}: update {S['update']}, train {S['train_s'] / 60:.1f} min, evals {S['eval_idx']}")
    if S.get("stopped"):
        say("this run already stopped:", S["stopped"]); sys.exit(0)
elif args.fresh:
    for f in list(out.glob("*.pt")) + list((out / "pool").glob("*.pt")) + list((out / "evals").glob("*")):
        f.unlink()


def save_state():
    tmp = out / "state.tmp"
    torch.save({"model": agent.state_dict(), "opt": opt.state_dict(), "S": S}, tmp)
    os.replace(tmp, state_path)


def save_model(path):
    torch.save({"model": agent.state_dict(), "update": S["update"], "args": vars(args)}, path)


for f in ("STOP", "STOPPED.txt"):
    (out / f).unlink(missing_ok=True)
anchor = REPO / args.anchor
past = [str(anchor)] if anchor.exists() else []                  # past-checkpoint pool: the anchor + every 50 updates
past += [x for x in S["pool"] if Path(x).exists()]


# ---- Showdown server for the bot evaluation (started here only if none is listening; stopped on exit)
server = None


def server_up():
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", 8000)) == 0


def ensure_server():
    global server
    if server_up():
        return
    server = subprocess.Popen(["node", "pokemon-showdown", "start", "--no-security", "8000"], cwd=REPO / "vendor/pokemon-showdown",
                              stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
    for _ in range(240):
        if server_up(): return
        time.sleep(0.25)
    raise RuntimeError("Showdown server did not start")


@atexit.register
def _stop_server():
    if server is not None and server.poll() is None:
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(server.pid)], capture_output=True)


def wilson(w, n, z=1.96):
    if n == 0: return (0.0, 1.0)
    pr = w / n; d = 1 + z * z / n; c = pr + z * z / (2 * n); h = z * math.sqrt(pr * (1 - pr) / n + z * z / (4 * n * n))
    return ((c - h) / d, (c + h) / d)


def policy_of(net):
    return lambda step, e: act(net, step.obs[:, 0], step.masks[:, 0], greedy=True)[0]


EVAL_KW = dict(teams=mirror_pairs, observation="basic", masks="joint", threads=args.threads, max_turns=100)


def play(net, opp, seed):
    r = rl.eval.evaluate(policy_of(net), opp, FORMAT, args.eval_games, seed=seed, **EVAL_KW)
    lo, hi = r.wilson()
    return {"win_rate": r.win_rate, "wilson": [lo, hi], "w-l-t": [r.wins, r.losses, r.ties], "errors": r.errors, "turn_limit": r.turn_limit}


def evaluate(idx, ckpt_path):
    """Evaluate the checkpoint on the six mirror teams: vs simple_heuristics, vs past checkpoints, vs our bot (bridge)."""
    net = load_model(ckpt_path); res = {"eval": idx, "update": S["update"], "train_min": S["train_s"] / 60}
    sd = args.seed + 10_000 * (idx + 1)
    res["vs_simple_heuristics"] = play(net, "simple_heuristics", sd)
    refs = {"anchor": str(anchor)} if anchor.exists() else {}
    for back in (1, 3):
        if idx - back >= 1: refs[f"eval_{idx - back:02d}"] = str(out / f"eval_{idx - back:02d}.pt")
    res["vs_past"] = {}
    for name, path in refs.items():
        res["vs_past"][name] = play(net, policy_of(load_model(path)), sd + 1)
    if not args.no_bot:
        try:
            ensure_server()
            bo = out / "evals" / f"bot_{idx:02d}.json"
            cmd = [str(REPO / args.bot_python), "-u", str(REPO / "teamfinder/scripts/pikapro/bridge_run.py"), "--checkpoint", str(ckpt_path),
                   "--team", ",".join(MIRROR), "--games", str(args.bot_games), "--concurrent", "4", "--seed", str(sd + 2), "--out", str(bo)]
            env_ = {k: v for k, v in os.environ.items() if k not in ("PYTHONHOME", "PYTHONPATH", "VIRTUAL_ENV", "__PYVENV_LAUNCHER__")}
            env_["PYTHONIOENCODING"] = "utf-8"
            cp = subprocess.run(cmd, cwd=REPO, env=env_, capture_output=True, text=True, timeout=1800)
            (out / "evals" / f"bot_{idx:02d}.log").write_text(cp.stdout + "\n" + cp.stderr, encoding="utf-8")
            rows = json.loads(bo.read_text(encoding="utf-8"))
            games = [g for r in rows for g in r["net"]["games"]]
            w = sum(bool(g["won"]) for g in games); n = len(games)
            bad = {k: sum(g[k] for g in games) for k in ("invalid", "unavailable", "fallbacks")}; bad["unfinished"] = sum(not g["finished"] for g in games)
            per = {}
            for r in rows:
                gs = r["net"]["games"]; per.setdefault(r["team"], [0, 0]); per[r["team"]][0] += sum(bool(g["won"]) for g in gs); per[r["team"]][1] += len(gs)
            res["vs_bot"] = {"win_rate": w / max(1, n), "wilson": list(wilson(w, n)), "wins": w, "games": n, "bridge_problems": bad,
                             "per_team": {t: v[0] / v[1] for t, v in per.items()}}
        except Exception as e:                                    # an evaluation problem must not lose the training run
            res["vs_bot"] = {"error": repr(e)[:500]}
    (out / "evals" / f"eval_{idx:02d}.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    return res


def flat_now(hist):
    """Protocol early stop: for the last 3 evaluations both 'bot flat' and 'past flat'."""
    if len(hist) < 5: return False
    ok = 0
    for k in range(len(hist) - 3, len(hist)):
        h = hist[k]
        bot_rates = [x.get("bot") for x in hist[:k] if x.get("bot") is not None]
        if h.get("bot") is None or not bot_rates: return False
        bot_flat = h["bot"] < max(bot_rates) + 0.03
        pl = h.get("past3_ci")
        past_flat = pl is not None and pl[0] <= 0.5
        ok += bool(bot_flat and past_flat)
    return ok == 3


def summarize(res):
    b = res.get("vs_bot", {}); sh = res["vs_simple_heuristics"]
    vp = {k: round(v["win_rate"], 3) for k, v in res["vs_past"].items()}
    return (f"EVAL {res['eval']} (update {res['update']}, train {res['train_min']:.0f} min): heuristics {sh['win_rate']:.3f} "
            f"[{sh['wilson'][0]:.3f},{sh['wilson'][1]:.3f}] | past {vp} | bot "
            + (f"{b['win_rate']:.3f} [{b['wilson'][0]:.3f},{b['wilson'][1]:.3f}] n={b['games']} problems={b['bridge_problems']}" if "win_rate" in b else str(b)))


# ---- training loop
obs_buf = np.zeros((T, N, obs_size), np.float32); mask_buf = np.zeros((T, N, n_actions), bool)
act_buf = np.zeros((T, N), np.int64); logp_buf = np.zeros((T, N), np.float32); val_buf = np.zeros((T, N), np.float32)
rew_buf = np.zeros((T, N), np.float32); done_buf = np.zeros((T, N), np.float32); valid_buf = np.zeros((T, N), bool)
actions = np.full((N, 2), -1, np.int64)
step = env.reset(seed=args.seed + S["update"])
gamma, lam, clip = 0.99, 0.95, 0.2
opp_nets, opp_group = [], np.zeros(N, np.int64)
episodes = wins = 0; t_env = t_act = t_upd = 0.0; loss_v = float("nan")
next_eval = (S["eval_idx"] + 1) * args.eval_every_minutes * 60
t_run0 = time.perf_counter(); wall0 = S["wall_s"]


def refresh_opponents():
    """Opponent nets for external episodes: half the envs face the current learner (frozen copy), the rest past checkpoints."""
    global opp_nets, opp_group
    opp_nets = [copy.deepcopy(agent).eval()]
    k = min(3, len(past))
    for path in random.sample(past, k): opp_nets.append(load_model(path))
    w = np.array([0.5] + [0.5 / k] * k) if k else np.array([1.0])
    opp_group = rng.choice(len(opp_nets), size=N, p=w)


say(f"start: update {S['update']}, device {dev}, obs {obs_size}, actions {n_actions}, past-checkpoint pool {len(past)}, cap {cap_s / 3600:.2f} h")
stop_reason = None
try:
    while True:
        wall = wall0 + time.perf_counter() - t_run0
        if (out / "STOP").exists(): stop_reason = "STOP file"; break
        if wall >= cap_s: stop_reason = f"wall-clock cap {cap_s / 3600:.2f} h"; break
        if S["train_s"] >= next_eval:
            S["eval_idx"] += 1; idx = S["eval_idx"]
            ck = out / f"eval_{idx:02d}.pt"; save_model(ck)
            te = time.perf_counter(); res = evaluate(idx, ck); say(summarize(res), f"({time.perf_counter() - te:.0f}s)")
            b = res.get("vs_bot", {}); p3 = res["vs_past"].get(f"eval_{idx - 3:02d}")
            S["history"].append({"eval": idx, "update": S["update"], "bot": b.get("win_rate"), "heur": res["vs_simple_heuristics"]["win_rate"],
                                 "past3_ci": p3["wilson"] if p3 else None, "bridge_problems": b.get("bridge_problems")})
            next_eval += args.eval_every_minutes * 60
            S["wall_s"] = wall0 + time.perf_counter() - t_run0; save_state()
            if flat_now(S["history"]): stop_reason = "early stop: bot flat and past flat for 3 evaluations"; break
            step = env.reset(seed=args.seed + S["update"] + 7 * idx)
            continue
        t_train0 = time.perf_counter()
        if S["update"] % args.refresh == 0 or not opp_nets: refresh_opponents()
        for t in range(T):
            obs, masks = step.obs[:, 0], step.masks[:, 0]
            ta = time.perf_counter()
            a, logp, v = act(agent, obs, masks)
            a1 = np.full(N, -1, np.int64)
            for g, net in enumerate(opp_nets):
                rows = np.flatnonzero((opp_group == g) & step.needs_action[:, 1])
                if len(rows): a1[rows] = act(net, step.obs[rows, 1], step.masks[rows, 1])[0]
            t_act += time.perf_counter() - ta
            obs_buf[t], mask_buf[t], act_buf[t], logp_buf[t], val_buf[t] = obs, masks, a, logp, v
            valid_buf[t] = step.needs_action[:, 0]
            actions[:, 0] = a; actions[:, 1] = a1
            te = time.perf_counter(); step = env.step(actions); t_env += time.perf_counter() - te
            rew_buf[t] = step.reward[:, 0]
            done = step.terminated | step.truncated
            done_buf[t] = done; episodes += int(done.sum()); wins += int((step.winner[done] == 0).sum())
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
        idx_ = np.flatnonzero(valid_buf.reshape(-1))
        if len(idx_):
            T_ = lambda arr: torch.as_tensor(arr).to(dev)
            b_obs, b_mask = T_(obs_buf.reshape(-1, obs_size)[idx_]), T_(mask_buf.reshape(-1, n_actions)[idx_])
            b_act, b_logp = T_(act_buf.reshape(-1)[idx_]), T_(logp_buf.reshape(-1)[idx_])
            b_adv, b_ret = T_(adv.reshape(-1)[idx_]), T_(ret.reshape(-1)[idx_])
            for _ in range(4):
                for mb in torch.randperm(len(idx_), device=dev).split(max(1, len(idx_) // 4)):
                    dist, value = agent(b_obs[mb], b_mask[mb])
                    ratio = (dist.log_prob(b_act[mb]) - b_logp[mb]).exp()
                    a_ = b_adv[mb]; a_ = (a_ - a_.mean()) / (a_.std() + 1e-8) if len(mb) > 1 else a_
                    pg = torch.max(-a_ * ratio, -a_ * ratio.clamp(1 - clip, 1 + clip)).mean()
                    loss = pg + 0.5 * (value - b_ret[mb]).pow(2).mean() - 0.01 * dist.entropy().mean()
                    opt.zero_grad(); loss.backward(); nn.utils.clip_grad_norm_(agent.parameters(), 0.5); opt.step()
            if not torch.isfinite(loss):
                stop_reason = f"non-finite loss at update {S['update']}"; break
            loss_v = float(loss.detach())
        if dev.type == "cuda": torch.cuda.synchronize()
        t_upd += time.perf_counter() - tu
        S["update"] += 1; S["train_s"] += time.perf_counter() - t_train0
        if S["update"] % 50 == 0:
            pth = out / "pool" / f"ckpt_{S['update']:06d}.pt"; save_model(pth); past.append(str(pth)); S["pool"].append(str(pth))
        if S["update"] % 10 == 0:
            S["wall_s"] = wall0 + time.perf_counter() - t_run0; save_state()
            say(f"update {S['update']:6d} train {S['train_s'] / 60:6.1f} min | win {wins / max(1, episodes):.3f} ({episodes} eps, all opponents) | loss {loss_v:+.3f} "
                f"| env {t_env:.0f}s act {t_act:.0f}s learn {t_upd:.0f}s")
            episodes = wins = 0
except KeyboardInterrupt:
    stop_reason = "Ctrl+C (resumable)"
S["wall_s"] = wall0 + time.perf_counter() - t_run0
resumable = stop_reason is None or stop_reason.startswith(("STOP", "Ctrl+C", "wall-clock"))
S["stopped"] = None if resumable else stop_reason
save_state(); save_model(out / "final.pt")
(out / "STOPPED.txt").write_text(f"{stop_reason}\nupdate {S['update']} train_min {S['train_s'] / 60:.1f} evals {S['eval_idx']}\n", encoding="utf-8")
say("stopped:", stop_reason, f"| update {S['update']}, evals {S['eval_idx']}, final checkpoint {out / 'final.pt'}")
