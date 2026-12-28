"""Doubles pilot: two-stage curriculum self-play for pikapro's championsvgc (Reg M-D VGC, bring 4). Resumable.

Run from the repo root in the pikapro venv:   vendor/pikapro/venv/Scripts/python -I -u teamfinder/scripts/pikapro/train_doubles.py --out vendor/pikapro/work/doubles
Protocol: teamfinder/results/2026-12-26-pikapro-doubles-pilot-protocol.md. Re-running the same command resumes from <out>/state.pt;
stop with Ctrl+C (saves first) or by creating <out>/STOP; <out>/FORCE_STAGE2 forces the switch to stage 2. `--fresh` starts over.

The learner (seat 0) always plays a proven TRAIN-split team, a different random one each game.
 Stage 1: opponent = simple_heuristics piloting freshly generated legal junk teams. Gate: EMA net wins >= 80% vs that, three checks in a row (else stop at the cap).
 Stage 2: both seats play random proven train teams and BOTH SEATS LEARN (one shared net: seat-1 data of the live-net games joins the batch); half of the games
          use older checkpoints as the opponent; ~10% of the envs stay stage-1 style (junk vs simple_heuristics).
Learning rate decays (cosine to 10% over --hours); the evaluated net is an exponential moving average of the weights (EMA)."""
from __future__ import annotations
import argparse, atexit, copy, json, math, os, random, socket, subprocess, sys, time
from pathlib import Path
import numpy as np
import torch, torch.nn as nn
import pikapro.rl as rl

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import dbl_common as C, dbl_pairs as P
from agent_net import Agent

p = argparse.ArgumentParser()
p.add_argument("--out", default="vendor/pikapro/work/doubles"); p.add_argument("--device", default="cuda")
p.add_argument("--hours", type=float, default=12.0, help="training-time budget: the cap, and the span of the learning-rate decay")
p.add_argument("--minutes", type=float, default=None, help="same, in minutes (overrides --hours)")
p.add_argument("--envs", type=int, default=512); p.add_argument("--steps", type=int, default=64); p.add_argument("--refresh", type=int, default=10)
p.add_argument("--threads", type=int, default=10); p.add_argument("--hidden", type=int, default=512)
p.add_argument("--lr", type=float, default=3e-4); p.add_argument("--lr-final", type=float, default=0.1, help="final learning rate as a fraction of --lr")
p.add_argument("--ema", type=float, default=0.998); p.add_argument("--seed", type=int, default=5_100_000)
p.add_argument("--junk-share", type=float, default=0.10); p.add_argument("--junk-train", type=int, default=4000)
p.add_argument("--gate-every-minutes", type=float, default=5.0); p.add_argument("--gate-games", type=int, default=2000)
p.add_argument("--gate-threshold", type=float, default=0.80); p.add_argument("--gate-checks", type=int, default=3)
p.add_argument("--stage1-max-minutes", type=float, default=120.0, help="stop (stalled) if the gate has not passed after this many training minutes")
p.add_argument("--force-stage2-minutes", type=float, default=None, help="smoke tests: switch to stage 2 at this training minute regardless of the gate")
p.add_argument("--hourly-every-minutes", type=float, default=60.0); p.add_argument("--hourly-pairs", type=int, default=100)
p.add_argument("--heur-games", type=int, default=10, help="games per orientation per pair vs simple_heuristics at each hourly check")
p.add_argument("--bot-games", type=int, default=1, help="games per direction per orientation per pair vs our bot at each hourly check")
p.add_argument("--eval-jobs", type=int, default=8); p.add_argument("--bot-python", default="teamfinder/.venv/Scripts/python.exe")
p.add_argument("--augment", action="store_true", help="short test: the learner's and the opponent's proven teams are VARIANTS of train teams (1-2 members swapped for proven sets of other train teams, members and moves shuffled)")
p.add_argument("--aug-pool", type=int, default=200000); p.add_argument("--aug-keep", type=float, default=0.2, help="share of variants with no member swapped (order still shuffled)"); p.add_argument("--aug-swap", type=int, default=2)
p.add_argument("--plateau-metric", choices=["bot", "heur"], default="bot", help="what the plateau stop rule reads: 'bot' = unseen pairs vs our bot (the original protocol, needs bot games), 'heur' = unseen pairs vs simple_heuristics")
p.add_argument("--plateau-from", type=int, default=6, help="first check at which the plateau rule may fire (needs >= 6 checks of data)")
p.add_argument("--min-entropy", type=float, default=0.0, help="stop (not resumable) if the mean policy entropy of the last 10 logged updates falls below this (0 = off)")
p.add_argument("--no-bot", action="store_true"); p.add_argument("--fresh", action="store_true"); p.add_argument("--check-only", action="store_true")
args = p.parse_args()
cap_s = (args.minutes * 60) if args.minutes is not None else args.hours * 3600
out = (REPO / args.out).resolve(); out.mkdir(parents=True, exist_ok=True); (out / "pool").mkdir(exist_ok=True); (out / "evals").mkdir(exist_ok=True)
dev = torch.device(args.device)
torch.manual_seed(args.seed); rng = np.random.default_rng(args.seed); random.seed(args.seed)


def say(*a): print(time.strftime("%H:%M:%S"), *a, flush=True)


# ---- teams: learner always a proven TRAIN team; junk pools for stage 1 / the junk share / the gate. Hourly and final-test teams are never loaded here.
train_ids = P.split_ids("train")
if args.augment:
    import dbl_augment as A
    _txt = {t["id"]: t["text"] for t in P.load_pool()}
    _var = A.make_variants({i: _txt[i] for i in train_ids}, args.aug_pool, args.seed + 3, args.aug_keep, args.aug_swap)       # donors: train teams only
    train_pool = rl.teams.from_export_texts([t for _, t, _ in _var], C.FORMAT)
    say(f"AUGMENT: {len(train_pool)} of {len(_var)} variants accepted by pikapro (swapped members: " + ", ".join(f"{k}: {sum(1 for x in _var if x[2] == k)}" for k in (0, 1, 2)) + ")")
else:
    train_pool = C.team_pool(train_ids)
junk_train = C.junk_pool(args.junk_train, args.seed + 1)
junk_gate = C.junk_pool(1000, args.seed + 2)                 # different junk teams for the gate checks
N, T = args.envs, args.steps
nJ2 = max(1, round(N * args.junk_share))
say(f"proven train teams {len(train_pool)} (hourly {len(P.split_ids('hourly'))} and final {len(P.split_ids('final'))} never loaded); junk pools: train {len(junk_train)}, gate {len(junk_gate)}")


def vec(teams, opponent, n, record=False, threads=None):
    return rl.VecEnv(C.FORMAT, n=n, threads=threads or args.threads, seed=args.seed, teams=teams, opponent=opponent, observation=C.OBS_KIND, masks="joint",
                     reward="ko", max_turns=100, record=record)


def build_env(stage, record=False, n=N, threads=None):
    if stage == 1:
        return C.Multi([vec((train_pool, junk_train), "simple_heuristics", n, record, threads)])
    nj = max(1, round(n * args.junk_share))
    return C.Multi([vec((train_pool, train_pool), "external", n - nj, record, threads), vec((train_pool, junk_train), "simple_heuristics", nj, record, threads)])


if args.check_only:
    from collections import Counter
    tr_packed = set(train_pool.teams(packed=True)); jk_packed = set(junk_train.teams(packed=True)); rg = np.random.default_rng(0)
    pick = lambda m: np.array([rg.choice(np.flatnonzero(r)) if r.any() else -1 for r in m])
    for stage in (1, 2):
        mu = build_env(stage, record=True, n=80, threads=4); step = mu.reset(seed=args.seed); eps = {}
        for _ in range(300):
            act = np.full((mu.n, 2), -1, np.int64); act[:, 0] = pick(step.masks[:, 0]); act[:, 1] = pick(step.masks[:, 1]); step = mu.step(act)
            o = 0
            for e, n_ in zip(mu.envs, mu.sizes):
                for i in range(n_):
                    for prev in (True, False):
                        r = e.record(i, prev)
                        if r: eps[(id(e), i, r["episode"])] = r
        seat0 = [r["teams"][r["agent_side"]] for r in eps.values()]; seat1 = [r["teams"][1 - r["agent_side"]] for r in eps.values()]
        print(f"stage {stage}: {len(eps)} episodes; seat-0 teams all proven train: {all(t in tr_packed for t in seat0)}; distinct seat-0 teams {len(set(seat0))}; "
              f"seat-1 proven train {sum(t in tr_packed for t in seat1)}, junk {sum(t in jk_packed for t in seat1)}, other {sum(t not in tr_packed and t not in jk_packed for t in seat1)}")
    sys.exit(0)

agent = Agent(C.OBS, C.ACTIONS, args.hidden).to(dev); agent.obs_kind = C.OBS_KIND
ema = copy.deepcopy(agent).eval()  # (keeps obs_kind)
for q in ema.parameters(): q.requires_grad_(False)
opt = torch.optim.Adam(agent.parameters(), lr=args.lr, eps=1e-5)
ema_params = list(ema.parameters()); live_params = list(agent.parameters())


def act(net, obs, mask, greedy=False):
    m = torch.as_tensor(mask).to(dev); asked = m.any(-1)
    with torch.no_grad():
        dist, value = net(torch.as_tensor(obs).to(dev), m | ~asked[:, None])
        a = dist.probs.argmax(-1) if greedy else dist.sample(); logp = dist.log_prob(a)
    return np.where(asked.cpu().numpy(), a.cpu().numpy(), -1), logp.cpu().numpy(), value.cpu().numpy()


def load_model(path):
    a = Agent(C.OBS, C.ACTIONS, args.hidden).to(dev); a.load_state_dict(torch.load(path, map_location=dev, weights_only=False)["model"]); return a.eval()


def save_model(path, net, tag=""):
    torch.save({"model": net.state_dict(), "update": S["update"], "args": {"hidden": args.hidden, "tag": tag, "obs": C.OBS_KIND}}, path)


# ---- state (resumable)
state_path = out / "state.pt"
S = dict(stage=1, update=0, train_s=0.0, wall_s=0.0, hourly_idx=0, gate_hist=[], hist=[], pool=[], stopped=None, last_hourly_s=0.0, stage2_at_min=None, stage2_forced=False, plateau=0)
if state_path.exists() and not args.fresh:
    ck = torch.load(state_path, map_location=dev, weights_only=False)
    agent.load_state_dict(ck["model"]); ema.load_state_dict(ck["ema"]); opt.load_state_dict(ck["opt"]); S = ck["S"]
    say(f"RESUMED from {state_path}: stage {S['stage']}, update {S['update']}, train {S['train_s'] / 60:.1f} min, hourly checks {S['hourly_idx']}")
    if S.get("stopped"): say("this run already stopped:", S["stopped"]); sys.exit(0)
elif args.fresh:
    for f in list(out.glob("*.pt")) + list((out / "pool").glob("*.pt")) + list((out / "evals").glob("*")):
        if f.is_file(): f.unlink()


def save_state():
    tmp = out / "state.tmp"; torch.save({"model": agent.state_dict(), "ema": ema.state_dict(), "opt": opt.state_dict(), "S": S}, tmp); os.replace(tmp, state_path)


for f in ("STOP", "STOPPED.txt"): (out / f).unlink(missing_ok=True)
past = [x for x in S["pool"] if Path(x).exists()]

server = None


def server_up():
    with socket.socket() as s:
        s.settimeout(0.5); return s.connect_ex(("127.0.0.1", 8000)) == 0


def ensure_server():
    global server
    if server_up(): return
    server = subprocess.Popen(["node", "pokemon-showdown", "start", "--no-security", "8000"], cwd=REPO / "vendor/pokemon-showdown", stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
    for _ in range(240):
        if server_up(): return
        time.sleep(0.25)
    raise RuntimeError("Showdown server did not start")


@atexit.register
def _stop_server():
    if server is not None and server.poll() is None: subprocess.run(["taskkill", "/T", "/F", "/PID", str(server.pid)], capture_output=True)


# ---- gate: EMA net vs simple_heuristics piloting fresh junk teams (the learner on a proven train team), greedy
gate_env = None


def gate_eval():
    global gate_env
    if gate_env is None: gate_env = vec((train_pool, junk_gate), "simple_heuristics", 250, threads=args.threads)
    step = gate_env.reset(seed=args.seed + 31 * len(S["gate_hist"])); w = n = 0; g = C.greedy_fn(ema, dev)
    while n < args.gate_games:
        a = np.full((gate_env.n, 2), -1, np.int64); a[:, 0] = g(step.obs[:, 0], step.masks[:, 0]); step = gate_env.step(a)
        d = step.terminated | step.truncated; n += int(d.sum()); w += int((step.winner[d] == 0).sum())
    return w / n, n


def hourly_eval(idx):
    """EMA net on unseen (hourly-split) team pairs vs simple_heuristics and vs our bot; plus the same vs simple_heuristics on training-split pairs."""
    res = {"check": idx, "update": S["update"], "train_min": S["train_s"] / 60, "stage": S["stage"]}
    ck = out / f"eval_{idx:02d}.pt"; save_model(ck, ema, "ema")
    pairs = P.pair_set("hourly")[:args.hourly_pairs]; sd = args.seed + 10_000 * (idx + 1)
    w, ties, err = C.eval_pairs_vs_heuristics(ema, dev, pairs, args.heur_games, sd)
    m, lo, hi = P.pair_stats(w.mean(1)); res["vs_heuristics_hourly"] = {"mean": m, "ci": [lo, hi], "games": int(w.size), "ties": ties, "errors": err, "pair_rates": [float(x) for x in w.mean(1)]}
    w2, t2, e2 = C.eval_pairs_vs_heuristics(ema, dev, P.pair_set("train")[:args.hourly_pairs], args.heur_games, sd + 1)
    m2, lo2, hi2 = P.pair_stats(w2.mean(1)); res["vs_heuristics_train_pairs"] = {"mean": m2, "ci": [lo2, hi2], "games": int(w2.size), "pair_rates": [float(x) for x in w2.mean(1)]}
    if not args.no_bot:
        try:
            ensure_server(); bo = out / "evals" / f"bot_{idx:02d}.json"
            cmd = [str(REPO / args.bot_python), "-u", str(REPO / "teamfinder/scripts/pikapro/dbl_eval.py"), "--checkpoint", str(ck), "--pair-set", "hourly", "--pairs", str(args.hourly_pairs),
                   "--games", str(args.bot_games), "--jobs", str(args.eval_jobs), "--seed", str(sd), "--out", str(bo)]
            env_ = {k: v for k, v in os.environ.items() if k not in ("PYTHONHOME", "PYTHONPATH", "VIRTUAL_ENV", "__PYVENV_LAUNCHER__")}; env_["PYTHONIOENCODING"] = "utf-8"
            cp = subprocess.run(cmd, cwd=REPO, env=env_, capture_output=True, text=True, timeout=7200)
            (out / "evals" / f"bot_{idx:02d}.log").write_text(cp.stdout + "\n" + cp.stderr, encoding="utf-8")
            rows = json.loads(bo.read_text(encoding="utf-8")); per = {}
            for r in rows: a_ = per.setdefault(r["pair"], [0, 0]); a_[0] += r["wins"]; a_[1] += r["games"]
            rates = [a_[0] / a_[1] for a_ in per.values() if a_[1]]; mb, lob, hib = P.pair_stats(rates)
            res["vs_bot"] = {"mean": mb, "ci": [lob, hib], "pairs": len(rates), "games": sum(a_[1] for a_ in per.values()),
                             "problems": {k: sum(r.get(k, 0) for r in rows) for k in ("invalid", "unavailable", "fallbacks", "unfinished", "bot_errors")} | {"failed_jobs": sum("error" in r for r in rows)}}
        except Exception as e:
            res["vs_bot"] = {"error": repr(e)[:500]}
    (out / "evals" / f"eval_{idx:02d}.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    return res


def fmt(r):
    b = r.get("vs_bot", {}); h = r["vs_heuristics_hourly"]; t = r["vs_heuristics_train_pairs"]
    return (f"CHECK {r['check']} (stage {r['stage']}, update {r['update']}, train {r['train_min']:.0f} min): unseen pairs vs simple_heuristics {100*h['mean']:.1f}% [{100*h['ci'][0]:.1f},{100*h['ci'][1]:.1f}] | "
            f"train pairs vs simple_heuristics {100*t['mean']:.1f}% | vs our bot "
            + (f"{100*b['mean']:.1f}% [{100*b['ci'][0]:.1f},{100*b['ci'][1]:.1f}] ({b['pairs']} pairs, {b['games']} games) problems={b['problems']}" if "mean" in b else str(b)))


def lr_now():
    f = args.lr_final + (1 - args.lr_final) * 0.5 * (1 + math.cos(math.pi * min(1.0, S["train_s"] / cap_s))); return args.lr * f


# ---- PPO with GAE per seat, concatenated into one batch
gamma, lam, clip = 0.99, 0.95, 0.2
zeros = lambda *sh, dt=np.float32: np.zeros(sh, dt)
BUF = lambda: dict(obs=zeros(T, N, C.OBS), mask=zeros(T, N, C.ACTIONS, dt=bool), act=zeros(T, N, dt=np.int64), logp=zeros(T, N), val=zeros(T, N), rew=zeros(T, N), valid=zeros(T, N, dt=bool))
bufA, bufB = BUF(), BUF(); done_buf = zeros(T, N); actions = np.full((N, 2), -1, np.int64)


def gae_rows(b, next_obs, next_masks, next_need):
    with torch.no_grad():
        m_ = torch.as_tensor(next_masks).to(dev); _, nv = agent(torch.as_tensor(next_obs).to(dev), m_ | ~m_.any(-1)[:, None])
    nv = np.where(next_need, nv.cpu().numpy(), 0.0)
    adv = np.zeros((T, N), np.float32); last = np.zeros(N, np.float32); acc_r = np.zeros(N, np.float32); acc_d = np.zeros(N, np.float32)
    for t in reversed(range(T)):
        acc_r += b["rew"][t]; acc_d = np.maximum(acc_d, done_buf[t]); v = b["valid"][t]; nonterm = 1.0 - acc_d
        delta = acc_r + gamma * nv * nonterm - b["val"][t]; gae = delta + gamma * lam * nonterm * last
        adv[t] = np.where(v, gae, 0.0); last = np.where(v, gae, last); nv = np.where(v, b["val"][t], nv); acc_r = np.where(v, 0.0, acc_r); acc_d = np.where(v, 0.0, acc_d)
    idx = np.flatnonzero(b["valid"].reshape(-1)); ret = adv + b["val"]
    return (b["obs"].reshape(-1, C.OBS)[idx], b["mask"].reshape(-1, C.ACTIONS)[idx], b["act"].reshape(-1)[idx], b["logp"].reshape(-1)[idx], adv.reshape(-1)[idx], ret.reshape(-1)[idx])


PPO_STATS = {}; STAT_WIN = []   # latest PPO health numbers; the ones logged since the last hourly check


def ppo(rows):
    cat = [np.concatenate(x, 0) for x in zip(*rows)]
    if not len(cat[0]): return None
    T_ = lambda a: torch.as_tensor(a).to(dev); b_obs, b_mask, b_act, b_logp, b_adv, b_ret = map(T_, cat)
    st = dict(ent=0.0, vloss=0.0, kl=0.0, clipfrac=0.0, n=0)
    for _ in range(4):
        for mb in torch.randperm(len(b_obs), device=dev).split(max(1, len(b_obs) // 4)):
            dist, value = agent(b_obs[mb], b_mask[mb]); ratio = (dist.log_prob(b_act[mb]) - b_logp[mb]).exp()
            a_ = b_adv[mb]; a_ = (a_ - a_.mean()) / (a_.std() + 1e-8) if len(mb) > 1 else a_
            pg = torch.max(-a_ * ratio, -a_ * ratio.clamp(1 - clip, 1 + clip)).mean()
            loss = pg + 0.5 * (value - b_ret[mb]).pow(2).mean() - 0.01 * dist.entropy().mean()
            with torch.no_grad():   # training health: entropy, value loss, approximate KL(old || new) and the share of clipped ratios, per minibatch
                st["ent"] += float(dist.entropy().mean()); st["vloss"] += float((value - b_ret[mb]).pow(2).mean()); st["kl"] += float((b_logp[mb] - dist.log_prob(b_act[mb])).mean())
                st["clipfrac"] += float(((ratio - 1).abs() > clip).float().mean()); st["n"] += 1
            opt.zero_grad(); loss.backward(); nn.utils.clip_grad_norm_(agent.parameters(), 0.5); opt.step()
            with torch.no_grad(): torch._foreach_mul_(ema_params, args.ema ** (1 / 16)); torch._foreach_add_(ema_params, live_params, alpha=1 - args.ema ** (1 / 16))
    PPO_STATS.update({k: v / max(1, st["n"]) for k, v in st.items() if k != "n"})
    return loss.detach()


def refresh_opponents(nS):
    """Stage 2: half of the self-play envs face the live net (both seats learn), the rest up to 3 older checkpoints. Junk envs (rows >= nS) have no net opponent."""
    global opp_nets, opp_group
    k = min(3, len(past)); opp_nets = [None] + [load_model(x) for x in random.sample(past, k)]
    w = np.array([0.5] + [0.5 / k] * k) if k else np.array([1.0])
    opp_group = np.full(N, -1, np.int64); opp_group[:nS] = rng.choice(len(opp_nets), size=nS, p=w)


def start_stage(stage):
    global env, step, nS, opp_nets
    env = build_env(stage); nS = env.sizes[0] if stage == 2 else 0; opp_nets = []
    step = env.reset(seed=args.seed + S["update"])


env = step = None; nS = 0; opp_nets = []; opp_group = np.full(N, -1, np.int64)
start_stage(S["stage"])
next_hourly = (S["hourly_idx"] + 1) * args.hourly_every_minutes * 60
next_gate = S["train_s"] + args.gate_every_minutes * 60
t_run0 = time.perf_counter(); wall0 = S["wall_s"]; t_env = t_act = t_upd = 0.0; lossv = float("nan")
epsN = winsN = epsJ = winsJ = epsL = winsL = epsP = winsP = 0; games_total = 0; t_log = time.perf_counter(); games_log = 0


def run_hourly():
    S["hourly_idx"] += 1; te = time.perf_counter(); r = hourly_eval(S["hourly_idx"]); say(fmt(r), f"({time.perf_counter() - te:.0f}s)")
    b = r.get("vs_bot", {})
    S["hist"].append({"check": S["hourly_idx"], "update": S["update"], "train_min": S["train_s"] / 60, "stage": S["stage"], "bot": b.get("mean"), "heur": r["vs_heuristics_hourly"]["mean"],
                      "train_heur": r["vs_heuristics_train_pairs"]["mean"],
                      **{f"mean_{k}": float(np.mean([x[k] for x in STAT_WIN])) for k in ("ent", "vloss", "kl", "clipfrac") if STAT_WIN}})
    STAT_WIN.clear()
    S["last_hourly_s"] = S["train_s"]; S["wall_s"] = wall0 + time.perf_counter() - t_run0; save_state()


def plateau():
    """Protocol: from check 6 on, 3-check average vs our bot rising by < 1 point over the previous 3-check average, twice in a row -> stop."""
    h = [x["bot" if args.plateau_metric == "bot" else "heur"] for x in S["hist"] if x["bot" if args.plateau_metric == "bot" else "heur"] is not None]
    if len(h) < max(6, args.plateau_from): return False
    d = np.mean(h[-3:]) - np.mean(h[-6:-3]); S["plateau"] = S["plateau"] + 1 if d < 0.01 else 0
    return S["plateau"] >= 2


say(f"start: stage {S['stage']}, update {S['update']}, device {dev}, hidden {args.hidden}, budget {cap_s / 3600:.2f} training hours, past pool {len(past)}")
stop_reason = None
try:
    while True:
        if (out / "STOP").exists(): stop_reason = "STOP file"; break
        if S["train_s"] >= cap_s:
            if S["train_s"] - S["last_hourly_s"] > 120: run_hourly()
            stop_reason = f"training cap {cap_s / 3600:.2f} h"; break
        if S["stage"] == 1:
            forced = (out / "FORCE_STAGE2").exists() or (args.force_stage2_minutes is not None and S["train_s"] >= args.force_stage2_minutes * 60)
            if forced or S["train_s"] >= next_gate:
                if forced:
                    S["stage2_forced"] = True; passed = True; say(f"FORCED switch to stage 2 at train {S['train_s'] / 60:.1f} min")
                else:
                    wr, n_ = gate_eval(); S["gate_hist"].append({"train_min": S["train_s"] / 60, "update": S["update"], "win_rate": wr, "games": n_})
                    ok = len(S["gate_hist"]) >= args.gate_checks and all(x["win_rate"] >= args.gate_threshold for x in S["gate_hist"][-args.gate_checks:])
                    say(f"GATE check {len(S['gate_hist'])}: EMA vs simple_heuristics on junk {wr:.3f} (n={n_}); last {args.gate_checks}: {[round(x['win_rate'], 3) for x in S['gate_hist'][-args.gate_checks:]]} -> {'PASS' if ok else 'not yet'}")
                    passed = ok
                    next_gate = S["train_s"] + args.gate_every_minutes * 60
                if passed:
                    pth = out / "pool" / f"stage1_end_{S['update']:06d}.pt"; save_model(pth, agent, "live"); past.append(str(pth)); S["pool"].append(str(pth))
                    save_model(out / "stage1_ema.pt", ema, "ema"); S["stage"] = 2; S["stage2_at_min"] = S["train_s"] / 60; save_state(); start_stage(2)
                    say(f"STAGE 2 starts at update {S['update']}, train {S['train_s'] / 60:.1f} min"); continue
            if S["train_s"] >= args.stage1_max_minutes * 60 and not forced:
                stop_reason = f"STALLED: the stage-1 gate (>= {args.gate_threshold:.0%} x {args.gate_checks} in a row) did not pass in {args.stage1_max_minutes:.0f} training minutes"; break
        if S["train_s"] >= next_hourly and S["train_s"] < cap_s:
            run_hourly(); next_hourly += args.hourly_every_minutes * 60; step = env.reset(seed=args.seed + S["update"] + 7 * S["hourly_idx"])
            if plateau(): stop_reason = f"PLATEAU: 3-check average of the unseen-pair rate vs {'our bot' if args.plateau_metric == 'bot' else 'simple_heuristics'} rose < 1 point twice in a row"; break
            continue
        t_train0 = time.perf_counter()
        for g_ in opt.param_groups: g_["lr"] = lr_now()
        if S["stage"] == 2 and (S["update"] % args.refresh == 0 or not opp_nets): refresh_opponents(nS)
        bufB["valid"][:] = False
        for t in range(T):
            obs, masks = step.obs[:, 0], step.masks[:, 0]; ta = time.perf_counter()
            a, logp, v = act(agent, obs, masks); a1 = np.full(N, -1, np.int64)
            for g, net in enumerate(opp_nets):
                rows = np.flatnonzero((opp_group == g) & step.needs_action[:, 1])
                if not len(rows): continue
                a_, lp_, v_ = act(agent if g == 0 else net, step.obs[rows, 1], step.masks[rows, 1]); a1[rows] = a_
                if g == 0:
                    bufB["obs"][t, rows], bufB["mask"][t, rows], bufB["act"][t, rows] = step.obs[rows, 1], step.masks[rows, 1], a_
                    bufB["logp"][t, rows], bufB["val"][t, rows], bufB["valid"][t, rows] = lp_, v_, True
            t_act += time.perf_counter() - ta
            bufA["obs"][t], bufA["mask"][t], bufA["act"][t], bufA["logp"][t], bufA["val"][t] = obs, masks, a, logp, v; bufA["valid"][t] = step.needs_action[:, 0]
            actions[:, 0] = a; actions[:, 1] = a1
            te = time.perf_counter(); step = env.step(actions); t_env += time.perf_counter() - te
            bufA["rew"][t] = step.reward[:, 0]; bufB["rew"][t] = step.reward[:, 1]
            d = step.terminated | step.truncated; done_buf[t] = d; nd = int(d.sum()); games_total += nd; games_log += nd
            isJ = np.zeros(N, bool); isJ[nS:] = True
            w0 = step.winner == 0
            if S["stage"] == 1: epsJ += nd; winsJ += int((w0 & d).sum())
            else:
                epsJ += int((d & isJ).sum()); winsJ += int((d & isJ & w0).sum())
                lv = d & (opp_group == 0); pa = d & (opp_group > 0); epsL += int(lv.sum()); winsL += int((lv & w0).sum()); epsP += int(pa.sum()); winsP += int((pa & w0).sum())
        tu = time.perf_counter()
        rows_ = [gae_rows(bufA, step.obs[:, 0], step.masks[:, 0], step.needs_action[:, 0])]
        if S["stage"] == 2: rows_.append(gae_rows(bufB, step.obs[:, 1], step.masks[:, 1], step.needs_action[:, 1] & (opp_group == 0)))
        l_ = ppo(rows_)
        if l_ is not None:
            if not torch.isfinite(l_): stop_reason = f"non-finite loss at update {S['update']}"; break
            lossv = float(l_)
        if dev.type == "cuda": torch.cuda.synchronize()
        t_upd += time.perf_counter() - tu; S["update"] += 1; S["train_s"] += time.perf_counter() - t_train0
        if S["stage"] == 2 and S["update"] % 100 == 0:
            pth = out / "pool" / f"ckpt_{S['update']:06d}.pt"; save_model(pth, agent, "live"); past.append(str(pth)); S["pool"].append(str(pth))
        if S["update"] % 10 == 0:
            S["wall_s"] = wall0 + time.perf_counter() - t_run0; save_state(); dt = time.perf_counter() - t_log
            if args.min_entropy > 0 and len(STAT_WIN) >= 10 and np.mean([x["ent"] for x in STAT_WIN[-10:]]) < args.min_entropy: stop_reason = f"COLLAPSE: mean entropy of the last 10 logged updates below {args.min_entropy}"; break
            if PPO_STATS:
                STAT_WIN.append(dict(PPO_STATS)); (out / "train_stats.jsonl").open("a").write(json.dumps({"update": S["update"], "train_min": round(S["train_s"] / 60, 2), "stage": S["stage"], **{k: round(v, 5) for k, v in PPO_STATS.items()}}) + "\n")
            say(f"update {S['update']:6d} stage {S['stage']} train {S['train_s'] / 60:6.1f} min | {games_log / dt:6.0f} games/s | "
                + (f"win vs junk-heuristics {winsJ / max(1, epsJ):.3f} (n={epsJ})" if S["stage"] == 1 else
                   f"seat-0 win vs live {winsL / max(1, epsL):.3f} (n={epsL}), vs older {winsP / max(1, epsP):.3f} (n={epsP}), junk-heuristics {winsJ / max(1, epsJ):.3f} (n={epsJ})")
                + (f" | ent {PPO_STATS['ent']:.2f} vloss {PPO_STATS['vloss']:.3f} kl {PPO_STATS['kl']:+.4f}" if PPO_STATS else "") + f" | loss {lossv:+.3f} lr {lr_now():.2e} | env {t_env:.0f}s act {t_act:.0f}s learn {t_upd:.0f}s")
            epsJ = winsJ = epsL = winsL = epsP = winsP = 0; games_log = 0; t_log = time.perf_counter()
except KeyboardInterrupt:
    stop_reason = "Ctrl+C (resumable)"
S["wall_s"] = wall0 + time.perf_counter() - t_run0
resumable = stop_reason is None or stop_reason.startswith(("STOP", "Ctrl+C", "training cap"))
S["stopped"] = None if resumable else stop_reason
save_state(); save_model(out / "final.pt", agent, "live"); save_model(out / "final_ema.pt", ema, "ema")
(out / "STOPPED.txt").write_text(f"{stop_reason}\nstage {S['stage']} update {S['update']} train_min {S['train_s'] / 60:.1f} hourly checks {S['hourly_idx']} games {games_total}\n", encoding="utf-8")
say("stopped:", stop_reason, f"| stage {S['stage']}, update {S['update']}, checks {S['hourly_idx']}, final EMA checkpoint {out / 'final_ema.pt'}")
