"""Takeout-only pilot: resumable PPO self-play for pikapro's championsbss (Reg M-D singles). Derived from train_real.py.

The LEARNER (player 0, net A) always plays Takeout. Its opponents play from a pool of our other four trained teams x20, the 300 'train' pool
teams and Takeout mirrors x30. The opponent side is itself trained: net B (a generalist, warm-started from the 8-hour final.pt) plays
the opponent seat in half the envs and learns from those games with its own PPO updates; the other envs face past B checkpoints.
Run from the repo root in the pikapro venv:
  vendor/pikapro/venv/Scripts/python -u teamfinder/scripts/pikapro/train_takeout.py --out vendor/pikapro/work/takeout
Protocol: teamfinder/results/2026-12-26-pikapro-takeout-pilot-protocol.md. Re-running the same command resumes from <out>/state.pt;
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
LEARNER_TEAM = "Takeout"
OPP_OURS = ["I1T5", "I2T3", "I1T1", "TheLastInLine"]               # our other four trained teams, opponent side only (I1T2 is never used)
TEAMS = REPO / "teamfinder/data/runs/pikapro_bridge/teams"

p = argparse.ArgumentParser()
p.add_argument("--out", default="vendor/pikapro/work/takeout")
p.add_argument("--device", default="cuda")
p.add_argument("--minutes", type=float, default=None, help="cap in TRAINING minutes (cumulative over resumes; evaluations not counted)")
p.add_argument("--hours", type=float, default=3.0, help="same, in hours (ignored when --minutes is given)")
p.add_argument("--eval-every-minutes", type=float, default=60.0, help="training minutes between evaluations")
p.add_argument("--envs", type=int, default=512); p.add_argument("--steps", type=int, default=64)
p.add_argument("--refresh", type=int, default=10); p.add_argument("--threads", type=int, default=10)
p.add_argument("--lr", type=float, default=3e-4); p.add_argument("--hidden", type=int, default=256)
p.add_argument("--selfplay-share", type=float, default=0.9)
p.add_argument("--our-copies", type=int, default=20); p.add_argument("--mirror-copies", type=int, default=30)
p.add_argument("--seed", type=int, default=4_700_000)
p.add_argument("--init", default="vendor/pikapro/work/real/final.pt", help="warm start for the learner A and the opponent net B (the 8-hour generalist)")
p.add_argument("--fresh-learner", action="store_true", help="random-init A instead of warm-starting it (B is still warm-started)")
p.add_argument("--bot-games", type=int, default=4, help="games per direction per hourly-check team against our bot at each evaluation")
p.add_argument("--eval-jobs", type=int, default=6)
p.add_argument("--bot-python", default="teamfinder/.venv/Scripts/python.exe")
p.add_argument("--no-bot", action="store_true"); p.add_argument("--fresh", action="store_true"); p.add_argument("--check-only", action="store_true")
args = p.parse_args()
cap_s = (args.minutes * 60) if args.minutes is not None else args.hours * 3600
out = (REPO / args.out).resolve(); out.mkdir(parents=True, exist_ok=True)
(out / "pool").mkdir(exist_ok=True); (out / "evals").mkdir(exist_ok=True)
dev = torch.device(args.device)
torch.manual_seed(args.seed); rng = np.random.default_rng(args.seed); random.seed(args.seed)


def say(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


# ---- teams: learner seat = Takeout only; opponent seat = 300 pool teams + our other four x20 + Takeout x30 (never the held-out list)
def read(name): return (TEAMS / f"{name}.txt").read_text(encoding="utf-8")
pool_json = json.loads((TEAMS / "pool_train.json").read_text(encoding="utf-8"))
assert len(pool_json) == 300 and all(t["name"].startswith("md-train-") for t in pool_json)
opp_texts = [t["team"] for t in pool_json] + [read(n) for n in OPP_OURS for _ in range(args.our_copies)] + [read(LEARNER_TEAM)] * args.mirror_copies
opp_labels = [t["name"] for t in pool_json] + [n for n in OPP_OURS for _ in range(args.our_copies)] + [LEARNER_TEAM] * args.mirror_copies
opp_pool = rl.teams.from_export_texts(opp_texts, FORMAT, labels=opp_labels)
assert len(opp_pool) == len(opp_texts), f"pikapro rejected {len(opp_texts) - len(opp_pool)} teams: {opp_pool.rejected}"
learner_pool = rl.teams.from_export_texts([read(LEARNER_TEAM)], FORMAT, labels=[LEARNER_TEAM])
assert len(learner_pool) == 1
say(f"learner seat: {LEARNER_TEAM} only. opponent seat: {len(opp_pool)} teams (300 pool + {len(OPP_OURS)} x {args.our_copies} ours + {LEARNER_TEAM} x {args.mirror_copies} mirrors)")

N, T = args.envs, args.steps


def build_env(record=False, n=N, opponent=None, threads=None):
    return rl.VecEnv(FORMAT, n=n, threads=threads or args.threads, seed=args.seed, teams=(learner_pool, opp_pool),
                     opponent=opponent or {"external": args.selfplay_share, "simple_heuristics": 1 - args.selfplay_share},
                     observation="basic", masks="joint", reward="ko", max_turns=100, record=record)


if args.check_only:                                       # confirm the learner seat only ever plays Takeout (and what the opponent seat plays)
    env = build_env(record=True, n=64, opponent="simple_heuristics", threads=4)
    step = env.reset(seed=args.seed); tk = learner_pool.teams(packed=True)[0]; rg = np.random.default_rng(0)
    pick = lambda m: np.array([rg.choice(np.flatnonzero(r)) if r.any() else -1 for r in m])
    eps = {}
    for _ in range(600):
        act2 = np.full((env.n, 2), -1, np.int64); act2[:, 0] = pick(step.masks[:, 0]); act2[:, 1] = pick(step.masks[:, 1])
        step = env.step(act2)
        for i in range(env.n):
            for prev in (True, False):
                rec = env.record(i, prev)
                if rec: eps[(i, rec["episode"])] = rec
    mine = {rec["teams"][rec["agent_side"]] for rec in eps.values()}
    opp = {rec["teams"][1 - rec["agent_side"]] for rec in eps.values()}
    mirrors = sum(rec["teams"][1 - rec["agent_side"]] == tk for rec in eps.values())
    print(f"episodes inspected: {len(eps)}; distinct teams in the learner seat: {len(mine)} (must be 1); that team is Takeout: {mine == {tk}}; "
          f"distinct opponent-seat teams: {len(opp)}; Takeout mirrors: {mirrors} ({mirrors / len(eps):.3f})")
    sys.exit(0 if mine == {tk} else 1)

env = build_env()
obs_size, n_actions = env.obs_shape[-1], env.mask_width
agent = Agent(obs_size, n_actions, args.hidden).to(dev)            # A: the Takeout learner (player 0)
oppnet = Agent(obs_size, n_actions, args.hidden).to(dev)           # B: the trained opponent-seat net (generalist)
init_path = REPO / args.init
if init_path.exists():
    sd0 = torch.load(init_path, map_location=dev, weights_only=False)["model"]
    oppnet.load_state_dict(sd0)
    if not args.fresh_learner: agent.load_state_dict(sd0)
else:
    raise SystemExit(f"init checkpoint missing: {init_path}")
opt = torch.optim.Adam(agent.parameters(), lr=args.lr, eps=1e-5)
opt_b = torch.optim.Adam(oppnet.parameters(), lr=args.lr, eps=1e-5)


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
S = dict(update=0, train_s=0.0, wall_s=0.0, eval_idx=0, history=[], pool=[], stopped=None, last_eval_train_s=0.0)
if state_path.exists() and not args.fresh:
    ck = torch.load(state_path, map_location=dev, weights_only=False)
    agent.load_state_dict(ck["model"]); opt.load_state_dict(ck["opt"]); oppnet.load_state_dict(ck["model_b"]); opt_b.load_state_dict(ck["opt_b"]); S = ck["S"]
    say(f"RESUMED from {state_path}: update {S['update']}, train {S['train_s'] / 60:.1f} min, evals {S['eval_idx']}")
    if S.get("stopped"):
        say("this run already stopped:", S["stopped"]); sys.exit(0)
elif args.fresh:
    for f in list(out.glob("*.pt")) + list((out / "pool").glob("*.pt")) + list((out / "evals").glob("*")):
        f.unlink()


def save_state():
    tmp = out / "state.tmp"
    torch.save({"model": agent.state_dict(), "opt": opt.state_dict(), "model_b": oppnet.state_dict(), "opt_b": opt_b.state_dict(), "S": S}, tmp)
    os.replace(tmp, state_path)


def save_model(path, net=None):
    torch.save({"model": (net or agent).state_dict(), "update": S["update"], "args": vars(args)}, path)


for f in ("STOP", "STOPPED.txt"):
    (out / f).unlink(missing_ok=True)
past = [str(init_path)]                                          # B's past-checkpoint pool: the warm-start generalist + B every 50 updates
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


def evaluate(idx, ckpt_path):
    """Hourly check: the net's Takeout vs our bot piloting the 50 fixed hourly-check pool teams (HC_000..049), both directions. Pool teams only."""
    res = {"eval": idx, "update": S["update"], "train_min": S["train_s"] / 60}
    sd = args.seed + 10_000 * (idx + 1)
    try:
        ensure_server()
        bo = out / "evals" / f"bot_{idx:02d}.json"
        cmd = [str(REPO / args.bot_python), "-u", str(REPO / "teamfinder/scripts/pikapro/takeout_eval.py"), "--mode", "net", "--checkpoint", str(ckpt_path),
               "--opp-set", "hc", "--games", str(args.bot_games), "--jobs", str(args.eval_jobs), "--seed", str(sd), "--out", str(bo)]
        env_ = {k: v for k, v in os.environ.items() if k not in ("PYTHONHOME", "PYTHONPATH", "VIRTUAL_ENV", "__PYVENV_LAUNCHER__")}
        env_["PYTHONIOENCODING"] = "utf-8"
        cp = subprocess.run(cmd, cwd=REPO, env=env_, capture_output=True, text=True, timeout=3600)
        (out / "evals" / f"bot_{idx:02d}.log").write_text(cp.stdout + "\n" + cp.stderr, encoding="utf-8")
        rows = json.loads(bo.read_text(encoding="utf-8"))
        w = sum(r["wins"] for r in rows); n = sum(r["games"] for r in rows)
        bad = {k: sum(r.get(k, 0) for r in rows) for k in ("invalid", "unavailable", "fallbacks", "unfinished")}; bad["jobs_failed"] = sum("error" in r for r in rows)
        per = {}
        for r in rows: per.setdefault(r["opp"], [0, 0]); per[r["opp"]][0] += r["wins"]; per[r["opp"]][1] += r["games"]
        rates = [v[0] / v[1] for v in per.values() if v[1]]
        res["vs_bot"] = {"win_rate": w / max(1, n), "wilson": list(wilson(w, n)), "wins": w, "games": n, "mean_team_rate": sum(rates) / max(1, len(rates)),
                         "teams": len(rates), "bridge_problems": bad, "per_team": {t: v[0] / v[1] for t, v in per.items() if v[1]}}
    except Exception as e:                                        # an evaluation problem must not lose the training run
        res["vs_bot"] = {"error": repr(e)[:500]}
    (out / "evals" / f"eval_{idx:02d}.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    return res


def summarize(res):
    b = res.get("vs_bot", {})
    return (f"EVAL {res['eval']} (update {res['update']}, train {res['train_min']:.0f} min): Takeout net vs our bot on the 50 hourly-check teams: "
            + (f"{b['win_rate']:.3f} [{b['wilson'][0]:.3f},{b['wilson'][1]:.3f}] n={b['games']} (mean of teams {b['mean_team_rate']:.3f}) problems={b['bridge_problems']}" if "win_rate" in b else str(b)))


# ---- training loop: A (Takeout, player 0) and B (opponent seat) both learn with PPO; B learns from the envs where it is the live opponent
gamma, lam, clip = 0.99, 0.95, 0.2
zeros = lambda *sh, dt=np.float32: np.zeros(sh, dt)
BUF = lambda: dict(obs=zeros(T, N, obs_size), mask=zeros(T, N, n_actions, dt=bool), act=zeros(T, N, dt=np.int64), logp=zeros(T, N), val=zeros(T, N),
                   rew=zeros(T, N), valid=zeros(T, N, dt=bool))
bufA, bufB = BUF(), BUF(); done_buf = zeros(T, N)
actions = np.full((N, 2), -1, np.int64)
step = env.reset(seed=args.seed + S["update"])
opp_nets, opp_group = [], np.zeros(N, np.int64)
episodes = wins = ep_live = w_live = ep_past = w_past = 0; t_env = t_act = t_upd = 0.0; lossA = lossB = float("nan"); nB = 0
next_eval = (S["eval_idx"] + 1) * args.eval_every_minutes * 60
t_run0 = time.perf_counter(); wall0 = S["wall_s"]; S.setdefault("last_eval_train_s", 0.0)


def refresh_opponents():
    """Opponent-seat nets for external episodes: half the envs face the live B, the rest face up to 3 past B checkpoints (index 0 = live B)."""
    global opp_nets, opp_group
    k = min(3, len(past)); opp_nets = [None] + [load_model(path) for path in random.sample(past, k)]
    w = np.array([0.5] + [0.5 / k] * k) if k else np.array([1.0])
    opp_group = rng.choice(len(opp_nets), size=N, p=w)


def ppo_update(net, optimizer, b, next_obs, next_masks, next_need):
    """GAE over the rollout for one seat, then 4 epochs x 4 minibatches of PPO. Returns the last loss (or None when no valid step)."""
    with torch.no_grad():
        m_ = torch.as_tensor(next_masks).to(dev)
        _, next_v = net(torch.as_tensor(next_obs).to(dev), m_ | ~m_.any(-1)[:, None])
    next_v = np.where(next_need, next_v.cpu().numpy(), 0.0)
    adv = np.zeros((T, N), np.float32); last = np.zeros(N, np.float32); acc_r = np.zeros(N, np.float32); acc_d = np.zeros(N, np.float32)
    for t in reversed(range(T)):
        acc_r += b["rew"][t]; acc_d = np.maximum(acc_d, done_buf[t]); v = b["valid"][t]
        nonterm = 1.0 - acc_d
        delta = acc_r + gamma * next_v * nonterm - b["val"][t]
        gae = delta + gamma * lam * nonterm * last
        adv[t] = np.where(v, gae, 0.0); last = np.where(v, gae, last)
        next_v = np.where(v, b["val"][t], next_v); acc_r = np.where(v, 0.0, acc_r); acc_d = np.where(v, 0.0, acc_d)
    ret = adv + b["val"]
    idx_ = np.flatnonzero(b["valid"].reshape(-1))
    if not len(idx_): return None
    T_ = lambda arr: torch.as_tensor(arr).to(dev)
    b_obs, b_mask = T_(b["obs"].reshape(-1, obs_size)[idx_]), T_(b["mask"].reshape(-1, n_actions)[idx_])
    b_act, b_logp = T_(b["act"].reshape(-1)[idx_]), T_(b["logp"].reshape(-1)[idx_])
    b_adv, b_ret = T_(adv.reshape(-1)[idx_]), T_(ret.reshape(-1)[idx_])
    for _ in range(4):
        for mb in torch.randperm(len(idx_), device=dev).split(max(1, len(idx_) // 4)):
            dist, value = net(b_obs[mb], b_mask[mb])
            ratio = (dist.log_prob(b_act[mb]) - b_logp[mb]).exp()
            a_ = b_adv[mb]; a_ = (a_ - a_.mean()) / (a_.std() + 1e-8) if len(mb) > 1 else a_
            pg = torch.max(-a_ * ratio, -a_ * ratio.clamp(1 - clip, 1 + clip)).mean()
            loss = pg + 0.5 * (value - b_ret[mb]).pow(2).mean() - 0.01 * dist.entropy().mean()
            optimizer.zero_grad(); loss.backward(); nn.utils.clip_grad_norm_(net.parameters(), 0.5); optimizer.step()
    return loss.detach()


def run_eval():
    S["eval_idx"] += 1; idx = S["eval_idx"]
    ck = out / f"eval_{idx:02d}.pt"; save_model(ck)
    te = time.perf_counter(); res = evaluate(idx, ck); say(summarize(res), f"({time.perf_counter() - te:.0f}s)")
    b = res.get("vs_bot", {})
    S["history"].append({"eval": idx, "update": S["update"], "train_min": S["train_s"] / 60, "bot": b.get("win_rate"), "wilson": b.get("wilson"),
                         "mean_team_rate": b.get("mean_team_rate"), "bridge_problems": b.get("bridge_problems")})
    S["last_eval_train_s"] = S["train_s"]; S["wall_s"] = wall0 + time.perf_counter() - t_run0; save_state()


say(f"start: update {S['update']}, device {dev}, obs {obs_size}, actions {n_actions}, learner init {'FRESH' if args.fresh_learner else init_path.name}, "
    f"B init {init_path.name}, B past pool {len(past)}, cap {cap_s / 3600:.2f} training hours")
stop_reason = None
try:
    while True:
        wall = wall0 + time.perf_counter() - t_run0
        if (out / "STOP").exists(): stop_reason = "STOP file"; break
        if S["train_s"] >= next_eval and S["train_s"] < cap_s:
            run_eval(); next_eval += args.eval_every_minutes * 60
            step = env.reset(seed=args.seed + S["update"] + 7 * S["eval_idx"]); continue
        if S["train_s"] >= cap_s:
            if S["train_s"] - S["last_eval_train_s"] > 60: run_eval()          # the final checkpoint gets the same hourly check
            stop_reason = f"training cap {cap_s / 3600:.2f} h"; break
        t_train0 = time.perf_counter()
        if S["update"] % args.refresh == 0 or not opp_nets: refresh_opponents()
        for k in ("valid",): bufB[k][:] = False
        for t in range(T):
            obs, masks = step.obs[:, 0], step.masks[:, 0]
            ta = time.perf_counter()
            a, logp, v = act(agent, obs, masks)
            a1 = np.full(N, -1, np.int64)
            for g, net in enumerate(opp_nets):
                rows = np.flatnonzero((opp_group == g) & step.needs_action[:, 1])
                if not len(rows): continue
                a_, lp_, v_ = act(oppnet if g == 0 else net, step.obs[rows, 1], step.masks[rows, 1])
                a1[rows] = a_
                if g == 0:
                    bufB["obs"][t, rows], bufB["mask"][t, rows], bufB["act"][t, rows] = step.obs[rows, 1], step.masks[rows, 1], a_
                    bufB["logp"][t, rows], bufB["val"][t, rows], bufB["valid"][t, rows] = lp_, v_, True
            t_act += time.perf_counter() - ta
            bufA["obs"][t], bufA["mask"][t], bufA["act"][t], bufA["logp"][t], bufA["val"][t] = obs, masks, a, logp, v
            bufA["valid"][t] = step.needs_action[:, 0]
            actions[:, 0] = a; actions[:, 1] = a1
            te = time.perf_counter(); step = env.step(actions); t_env += time.perf_counter() - te
            bufA["rew"][t] = step.reward[:, 0]; bufB["rew"][t] = step.reward[:, 1]
            done = step.terminated | step.truncated
            done_buf[t] = done; episodes += int(done.sum()); wins += int((step.winner[done] == 0).sum())
            live = done & (opp_group == 0); past_ = done & (opp_group != 0)
            ep_live += int(live.sum()); w_live += int((step.winner[live] == 0).sum()); ep_past += int(past_.sum()); w_past += int((step.winner[past_] == 0).sum())
        tu = time.perf_counter()
        lA = ppo_update(agent, opt, bufA, step.obs[:, 0], step.masks[:, 0], step.needs_action[:, 0])
        lB = ppo_update(oppnet, opt_b, bufB, step.obs[:, 1], step.masks[:, 1], step.needs_action[:, 1] & (opp_group == 0))
        if lA is not None: lossA = float(lA)
        if lB is not None: lossB = float(lB); nB += int(bufB["valid"].sum())
        if (lA is not None and not torch.isfinite(lA)) or (lB is not None and not torch.isfinite(lB)):
            stop_reason = f"non-finite loss at update {S['update']}"; break
        if dev.type == "cuda": torch.cuda.synchronize()
        t_upd += time.perf_counter() - tu
        S["update"] += 1; S["train_s"] += time.perf_counter() - t_train0
        if S["update"] % 50 == 0:
            pth = out / "pool" / f"ckpt_{S['update']:06d}.pt"; save_model(pth, oppnet); past.append(str(pth)); S["pool"].append(str(pth))
        if S["update"] % 10 == 0:
            S["wall_s"] = wall0 + time.perf_counter() - t_run0; save_state()
            say(f"update {S['update']:6d} train {S['train_s'] / 60:6.1f} min | Takeout win {wins / max(1, episodes):.3f} ({episodes} eps; vs live B {w_live / max(1, ep_live):.3f} n={ep_live}, "
                f"vs past B {w_past / max(1, ep_past):.3f} n={ep_past}) | loss A {lossA:+.3f} B {lossB:+.3f} | env {t_env:.0f}s act {t_act:.0f}s learn {t_upd:.0f}s")
            episodes = wins = ep_live = w_live = ep_past = w_past = 0
except KeyboardInterrupt:
    stop_reason = "Ctrl+C (resumable)"
S["wall_s"] = wall0 + time.perf_counter() - t_run0
resumable = stop_reason is None or stop_reason.startswith(("STOP", "Ctrl+C", "training cap"))
S["stopped"] = None if resumable else stop_reason
save_state(); save_model(out / "final.pt"); save_model(out / "final_b.pt", oppnet)
(out / "STOPPED.txt").write_text(f"{stop_reason}\nupdate {S['update']} train_min {S['train_s'] / 60:.1f} evals {S['eval_idx']}\n", encoding="utf-8")
say("stopped:", stop_reason, f"| update {S['update']}, evals {S['eval_idx']}, final checkpoint {out / 'final.pt'}")
