"""Stage (b): self-play PPO that starts from the human-trained net (pikapro venv, repo root). Resumable. NOT started by the assistant (long run).

  vendor/pikapro/venv/Scripts/python -I -u teamfinder/scripts/pikapro/train_doubles_b.py --init vendor/pikapro/work/stage_a/stage_a.pt --out vendor/pikapro/work/stage_b --hours 8

Differences from train_doubles.py (the 8 h run): no junk-team stage and no junk games; the net is Net2 (identity embeddings, memory of the last two decisions, opponent-action heads whose
softmax feeds the policy and value; the heads are trained on what the opponent really did, which is never an input); identities are randomly hidden during training; and a penalty
beta(t) * KL(pi || pi_human) pulls the policy toward the frozen human-trained net, fading linearly to 0 at --kl-fade-minutes. There is NO reward for switching (or for anything but the `ko`
reward: terminal +-1 plus 0.1 per KO margin). gamma 0.99, GAE lambda 0.95 per decision step.
Opponent mix per refresh: live net (both seats learn) --share-live, frozen human-trained net --share-human, older checkpoints --share-past, and a share of envs run by the built-in
simple_heuristics (proven train teams both sides). Our team-finder bot cannot run inside the engine's batched environment (it needs a Showdown server), so it is an evaluation-only opponent.
Learner teams: always proven TRAIN-split teams. Hourly-split pairs are used only to evaluate; the final split is never loaded.
Stop with Ctrl+C (saves first) or by creating <out>/STOP. Re-running the same command resumes; --fresh starts over."""
from __future__ import annotations
import argparse, copy, json, math, os, random, sys, time
from pathlib import Path
import numpy as np
import torch, torch.nn as nn, torch.nn.functional as F
import pikapro.rl as rl

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault("PIKAPRO_USAGE", str(REPO / "vendor/pikapro/work/usage/doubles_md_usage.txt"))
import dbl_common as C, dbl_pairs as P, dbl_net2 as N, net2_runtime as R

p = argparse.ArgumentParser()
p.add_argument("--out", default="vendor/pikapro/work/stage_b"); p.add_argument("--init", required=True, help="stage (a) checkpoint (stage_a.pt)"); p.add_argument("--device", default="cuda")
p.add_argument("--hours", type=float, default=8.0); p.add_argument("--minutes", type=float, default=None)
p.add_argument("--envs", type=int, default=384); p.add_argument("--steps", type=int, default=48); p.add_argument("--refresh", type=int, default=10); p.add_argument("--threads", type=int, default=10)
p.add_argument("--lr", type=float, default=1e-4); p.add_argument("--lr-final", type=float, default=0.1); p.add_argument("--ema", type=float, default=0.998); p.add_argument("--seed", type=int, default=5_300_000)
p.add_argument("--share-live", type=float, default=0.35); p.add_argument("--share-human", type=float, default=0.15); p.add_argument("--share-past", type=float, default=0.25); p.add_argument("--share-heur", type=float, default=0.25)
p.add_argument("--kl-beta", type=float, default=0.3); p.add_argument("--kl-fade-minutes", type=float, default=None, help="default: half the budget")
p.add_argument("--aux-w", type=float, default=0.3); p.add_argument("--ent", type=float, default=0.01)
p.add_argument("--hourly-every-minutes", type=float, default=60.0); p.add_argument("--hourly-pairs", type=int, default=100); p.add_argument("--heur-games", type=int, default=10); p.add_argument("--bot-games", type=int, default=1)
p.add_argument("--eval-jobs", type=int, default=8); p.add_argument("--no-bot", action="store_true"); p.add_argument("--fresh", action="store_true")
args = p.parse_args()
cap_s = (args.minutes * 60) if args.minutes is not None else args.hours * 3600
fade_s = (args.kl_fade_minutes * 60) if args.kl_fade_minutes is not None else cap_s / 2
out = (REPO / args.out).resolve(); out.mkdir(parents=True, exist_ok=True); (out / "pool").mkdir(exist_ok=True); (out / "evals").mkdir(exist_ok=True)
dev = torch.device(args.device); torch.manual_seed(args.seed); rng = np.random.default_rng(args.seed); random.seed(args.seed)
say = lambda *a: print(time.strftime("%H:%M:%S"), *a, flush=True)
OBS_K = "richer"; N_, T_ = args.envs, args.steps
train_ids = P.split_ids("train"); train_pool = C.team_pool(train_ids)
say(f"proven train teams {len(train_pool)} (hourly {len(P.split_ids('hourly'))} and final {len(P.split_ids('final'))} not loaded for training)")


def vec(opponent, n, threads=None):
    return rl.VecEnv(C.FORMAT, n=n, threads=threads or args.threads, seed=args.seed, teams=(train_pool, train_pool), opponent=opponent, observation=OBS_K, masks="joint", reward="ko", max_turns=100)


n_heur = max(1, round(N_ * args.share_heur)); n_self = N_ - n_heur
env = C.Multi([vec("external", n_self), vec("simple_heuristics", n_heur)]); obs_dim = int(env.obs_shape[-1]) if hasattr(env, "obs_shape") else None


def load(path):
    ck = torch.load(path, map_location=dev, weights_only=False); net = N.Net2(ck["obs_size"], ck.get("args", {}).get("hidden", 768), use_sheet=ck.get("args", {}).get("sheet", False)).to(dev); net.load_state_dict(ck["model"]); return net.eval(), ck


agent, ck0 = load(args.init); human, _ = load(args.init)
for q in human.parameters(): q.requires_grad_(False)
ema = copy.deepcopy(agent).eval()
for q in ema.parameters(): q.requires_grad_(False)
opt = torch.optim.Adam(agent.parameters(), lr=args.lr, eps=1e-5); ema_params, live_params = list(ema.parameters()), list(agent.parameters())
OBS = ck0["obs_size"]; assert OBS == obs_dim, f"checkpoint observation {OBS} != environment {obs_dim}"


def save_model(path, net, tag=""):
    torch.save({"model": net.state_dict(), "obs_size": OBS, "args": {"hidden": net.hidden, "tag": tag, "obs": OBS_K, "net": "net2"}, "update": S["update"]}, path)


S = dict(update=0, train_s=0.0, wall_s=0.0, hourly_idx=0, hist=[], pool=[], stopped=None, last_hourly_s=0.0); state_path = out / "state.pt"
if state_path.exists() and not args.fresh:
    ck = torch.load(state_path, map_location=dev, weights_only=False); agent.load_state_dict(ck["model"]); ema.load_state_dict(ck["ema"]); opt.load_state_dict(ck["opt"]); S = ck["S"]
    say(f"RESUMED: update {S['update']}, train {S['train_s'] / 60:.1f} min")
    if S.get("stopped"): say("this run already stopped:", S["stopped"]); sys.exit(0)
elif args.fresh:
    for f in list(out.glob("*.pt")) + list((out / "pool").glob("*.pt")): f.unlink()
for f in ("STOP", "STOPPED.txt"): (out / f).unlink(missing_ok=True)
past = [x for x in S["pool"] if Path(x).exists()]


def save_state():
    tmp = out / "state.tmp"; torch.save({"model": agent.state_dict(), "ema": ema.state_dict(), "opt": opt.state_dict(), "S": S}, tmp); os.replace(tmp, out / "state.pt")


# ---- rollout buffers (float16 observations: 7.7 k values per row)
zeros = lambda *sh, dt=np.float32: np.zeros(sh, dt)
def BUF():
    return dict(x=zeros(T_, N_, OBS, dt=np.float16), ids=zeros(T_, N_, 84, dt=np.int16), mem=zeros(T_, N_, 2 * R.MEM, dt=np.float16), prev=zeros(T_, N_, 2, dt=np.int16), mask=zeros(T_, N_, C.ACTIONS, dt=bool),
                act=zeros(T_, N_, dt=np.int64), logp=zeros(T_, N_), val=zeros(T_, N_), rew=zeros(T_, N_), valid=zeros(T_, N_, dt=bool), opp=np.full((T_, N_, 2), -1, np.int16))
bufA, bufB = BUF(), BUF(); done_buf = zeros(T_, N_); gamma, lam, clip = 0.99, 0.95, 0.2


def fill(buf, t, rows, mask_rows, r):
    buf["x"][t, rows] = r["x"]; buf["ids"][t, rows] = r["ids"]; buf["mem"][t, rows] = r["mem"]; buf["prev"][t, rows] = r["prev"]; buf["mask"][t, rows] = mask_rows
    buf["act"][t, rows] = r["a"]; buf["logp"][t, rows] = r["logp"]; buf["val"][t, rows] = r["value"]; buf["valid"][t, rows] = True


def value_of(actor, step_obs, step_masks, need):
    rows = np.flatnonzero(need); nv = np.zeros(N_, np.float32)
    if not len(rows): return nv
    x, ids = R.split_ids(step_obs[rows]); mem, prev = actor.mem.inputs(rows); T = lambda z, dt=None: torch.as_tensor(z, dtype=dt).to(dev); m = T(step_masks[rows], torch.bool); m = m | ~m.any(-1, keepdim=True)
    with torch.no_grad(): _, v = agent(T(x), T(ids, torch.long), T(mem), T(prev, torch.long), m)
    nv[rows] = v.cpu().numpy(); return nv


def gae_rows(b, actor, nobs, nmasks, nneed, sel):
    """GAE per env column; only columns in `sel` (bool [N]) contribute. Rewards between a seat's decisions accumulate onto its next decision."""
    nv = np.where(sel, value_of(actor, nobs, nmasks, nneed & sel), 0.0)
    adv = np.zeros((T_, N_), np.float32); last = np.zeros(N_, np.float32); acc_r = np.zeros(N_, np.float32); acc_d = np.zeros(N_, np.float32)
    for t in reversed(range(T_)):
        acc_r += b["rew"][t]; acc_d = np.maximum(acc_d, done_buf[t]); v = b["valid"][t] & sel; nonterm = 1.0 - acc_d
        delta = acc_r + gamma * nv * nonterm - b["val"][t]; gae = delta + gamma * lam * nonterm * last
        adv[t] = np.where(v, gae, 0.0); last = np.where(v, gae, last); nv = np.where(v, b["val"][t], nv); acc_r = np.where(v, 0.0, acc_r); acc_d = np.where(v, 0.0, acc_d)
    m = b["valid"] & sel[None, :]; ret = adv + b["val"]; f = lambda k: b[k][m]
    return dict(x=f("x"), ids=f("ids"), mem=f("mem"), prev=f("prev"), mask=f("mask"), act=f("act"), logp=f("logp"), adv=adv[m], ret=ret[m], opp=f("opp"))


STAT = {}; STAT_WIN = []


def beta_now(): return args.kl_beta * max(0.0, 1.0 - S["train_s"] / fade_s) if fade_s > 0 else 0.0
def lr_now(): return args.lr * (args.lr_final + (1 - args.lr_final) * 0.5 * (1 + math.cos(math.pi * min(1.0, S["train_s"] / cap_s))))


def ppo(parts):
    parts = [q for q in parts if len(q["act"])]
    if not parts: return None
    cat = {k: np.concatenate([q[k] for q in parts], 0) for k in parts[0]}; n = len(cat["act"]); beta = beta_now()
    T = lambda z, dt=None: torch.as_tensor(z, dtype=dt).to(dev)
    st = dict(ent=0.0, vloss=0.0, kl=0.0, clipfrac=0.0, kl_human=0.0, aux=0.0, aux_acc=0.0, n=0)
    for _ in range(4):
        for mb in torch.randperm(n, device=dev).split(max(1, n // 4)):
            mb = mb.cpu().numpy(); g = {k: v[mb] for k, v in cat.items()}
            x, ids, mem, prev, mask = T(g["x"], torch.float32), T(g["ids"], torch.long), T(g["mem"], torch.float32), T(g["prev"], torch.long), T(g["mask"], torch.bool)
            act, logp0, adv, ret, opp = T(g["act"]), T(g["logp"]), T(g["adv"]), T(g["ret"]), T(g["opp"], torch.long)
            dist, value, ol = agent(x, ids, mem, prev, mask, with_opp=True)
            ratio = (dist.log_prob(act) - logp0).exp(); a_ = (adv - adv.mean()) / (adv.std() + 1e-8) if len(mb) > 1 else adv
            pg = torch.max(-a_ * ratio, -a_ * ratio.clamp(1 - clip, 1 + clip)).mean(); ent = dist.entropy().mean()
            aux = x.new_zeros(()); acc = 0.0; k_ = 0
            for k in (0, 1):
                ok = opp[:, k] >= 0
                if ok.any(): aux = aux + F.cross_entropy(ol[ok, k], opp[ok, k]); acc += float((ol[ok, k].argmax(-1) == opp[ok, k]).float().mean()); k_ += 1
            aux = aux / max(k_, 1)
            klh = x.new_zeros(())
            if beta > 0:
                with torch.no_grad(): hl = human(x, ids, mem, prev, mask)[0].logits
                lp = F.log_softmax(dist.logits, -1); lh = F.log_softmax(hl, -1); klh = (lp.exp() * (lp - lh) * mask).sum(-1).mean()
            loss = pg + 0.5 * (value - ret).pow(2).mean() - args.ent * ent + args.aux_w * aux + beta * klh
            with torch.no_grad():
                st["ent"] += float(ent); st["vloss"] += float((value - ret).pow(2).mean()); st["kl"] += float((logp0 - dist.log_prob(act)).mean()); st["clipfrac"] += float(((ratio - 1).abs() > clip).float().mean())
                st["kl_human"] += float(klh); st["aux"] += float(aux); st["aux_acc"] += acc / max(k_, 1); st["n"] += 1
            opt.zero_grad(); loss.backward(); nn.utils.clip_grad_norm_(agent.parameters(), 0.5); opt.step()
            with torch.no_grad(): torch._foreach_mul_(ema_params, args.ema ** (1 / 16)); torch._foreach_add_(ema_params, live_params, alpha=1 - args.ema ** (1 / 16))
    STAT.update({k: v / max(1, st["n"]) for k, v in st.items() if k != "n"}); return loss.detach()


# ---- opponents: group 0 live net, 1 human-trained net, 2.. older checkpoints; heuristics envs (rows >= n_self) have no net opponent
shares = np.array([args.share_live, args.share_human, args.share_past]); shares = shares / shares.sum()
actA = R.Actor(agent, N_, dev, hide_ids=True, seed=args.seed + 1); actB = R.Actor(agent, N_, dev, hide_ids=True, seed=args.seed + 2)   # live seats (identities randomly hidden)
opp_actors = {}; opp_group = np.full(N_, -1, np.int64)


def load_past(path):
    net, _ = load(path); return net


def refresh_opponents():
    global opp_group
    k = min(3, len(past)); chosen = random.sample(past, k) if k else []
    opp_actors.clear(); opp_actors[1] = R.Actor(human, N_, dev, seed=args.seed + 3)
    for i, pth in enumerate(chosen): opp_actors[2 + i] = R.Actor(load_past(pth), N_, dev, seed=args.seed + 4 + i)
    w = np.array([shares[0], shares[1]] + [shares[2] / max(k, 1)] * k); w = w / w.sum(); ids_ = [0, 1] + [2 + i for i in range(k)]
    opp_group = np.full(N_, -1, np.int64); opp_group[:n_self] = rng.choice(ids_, size=n_self, p=w)
    for a_ in opp_actors.values(): a_.reset(np.arange(N_))
    actB.reset(np.arange(N_))


def hourly_eval(idx):
    res = {"check": idx, "update": S["update"], "train_min": S["train_s"] / 60}; ck = out / f"eval_{idx:02d}.pt"; save_model(ck, ema, "ema")
    pairs = P.pair_set("hourly")[:args.hourly_pairs]; sd = args.seed + 10_000 * (idx + 1)
    w, ties, err = R.eval_vs_heuristics(ema, dev, pairs, args.heur_games, sd); m, lo, hi = P.pair_stats(w.mean(1))
    res["vs_heuristics_hourly"] = {"mean": m, "ci": [lo, hi], "games": int(w.size), "ties": ties, "errors": err}
    w2, _, _ = R.eval_vs_heuristics(ema, dev, P.pair_set("train")[:args.hourly_pairs], args.heur_games, sd + 1); m2, lo2, hi2 = P.pair_stats(w2.mean(1)); res["vs_heuristics_train_pairs"] = {"mean": m2, "ci": [lo2, hi2]}
    if not args.no_bot:
        import subprocess, socket
        try:
            with socket.socket() as s_:
                s_.settimeout(0.5); up = s_.connect_ex(("127.0.0.1", 8000)) == 0
            if not up: raise RuntimeError("no Showdown server on :8000 (start it: node pokemon-showdown start --no-security 8000 in vendor/pokemon-showdown)")
            bo = out / "evals" / f"bot_{idx:02d}.json"
            cmd = [str(REPO / "teamfinder/.venv/Scripts/python.exe"), "-u", str(REPO / "teamfinder/scripts/pikapro/dbl_eval.py"), "--checkpoint", str(ck), "--pair-set", "hourly", "--pairs", str(args.hourly_pairs),
                   "--games", str(args.bot_games), "--jobs", str(args.eval_jobs), "--seed", str(sd), "--out", str(bo)]
            env_ = {k: v for k, v in os.environ.items() if k not in ("PYTHONHOME", "PYTHONPATH", "VIRTUAL_ENV", "__PYVENV_LAUNCHER__")}; env_["PYTHONIOENCODING"] = "utf-8"
            cp = subprocess.run(cmd, cwd=REPO, env=env_, capture_output=True, text=True, timeout=7200); (out / "evals" / f"bot_{idx:02d}.log").write_text(cp.stdout + "\n" + cp.stderr, encoding="utf-8")
            rows = json.loads(bo.read_text(encoding="utf-8")); per = {}
            for r in rows: a_ = per.setdefault(r["pair"], [0, 0]); a_[0] += r["wins"]; a_[1] += r["games"]
            rates = [a_[0] / a_[1] for a_ in per.values() if a_[1]]; mb, lob, hib = P.pair_stats(rates); res["vs_bot"] = {"mean": mb, "ci": [lob, hib], "pairs": len(rates), "games": sum(a_[1] for a_ in per.values())}
        except Exception as e: res["vs_bot"] = {"error": repr(e)[:500]}
    (out / "evals" / f"eval_{idx:02d}.json").write_text(json.dumps(res, indent=1), encoding="utf-8"); return res


def run_hourly():
    S["hourly_idx"] += 1; te = time.perf_counter(); r = hourly_eval(S["hourly_idx"]); h = r["vs_heuristics_hourly"]; b = r.get("vs_bot", {})
    say(f"CHECK {r['check']} (update {r['update']}, train {r['train_min']:.0f} min): unseen pairs vs simple_heuristics {100 * h['mean']:.1f}% [{100 * h['ci'][0]:.1f},{100 * h['ci'][1]:.1f}] | vs our bot "
        + (f"{100 * b['mean']:.1f}% [{100 * b['ci'][0]:.1f},{100 * b['ci'][1]:.1f}] ({b['pairs']} pairs)" if "mean" in b else str(b)) + f" ({time.perf_counter() - te:.0f}s)")
    S["hist"].append({"check": S["hourly_idx"], "update": S["update"], "train_min": S["train_s"] / 60, "bot": b.get("mean"), "heur": h["mean"], **{f"mean_{k}": float(np.mean([x[k] for x in STAT_WIN])) for k in ("ent", "vloss", "kl", "clipfrac", "kl_human", "aux_acc") if STAT_WIN}})
    STAT_WIN.clear(); S["last_hourly_s"] = S["train_s"]; save_state()


step = env.reset(seed=args.seed + S["update"]); refresh_opponents(); actions = np.full((N_, 2), -1, np.int64)
next_hourly = (S["hourly_idx"] + 1) * args.hourly_every_minutes * 60; t_run0 = time.perf_counter(); wall0 = S["wall_s"]; lossv = float("nan")
games_log = wL = nL = wH = nH = wP = nP = wR = nR = 0; t_log = time.perf_counter(); stop_reason = None
say(f"start: update {S['update']}, device {dev}, budget {cap_s / 3600:.2f} h, KL-to-human beta {args.kl_beta} fading to 0 at {fade_s / 60:.0f} min, mix live/human/past/heuristics {shares.round(2)}*{n_self / N_:.2f} + heur {n_heur / N_:.2f}")
try:
    while True:
        if (out / "STOP").exists(): stop_reason = "STOP file"; break
        if S["train_s"] >= cap_s:
            if S["train_s"] - S["last_hourly_s"] > 120: run_hourly()
            stop_reason = f"training cap {cap_s / 3600:.2f} h"; break
        if S["train_s"] >= next_hourly and S["train_s"] < cap_s:
            run_hourly(); next_hourly += args.hourly_every_minutes * 60; step = env.reset(seed=args.seed + S["update"] + 7 * S["hourly_idx"]); actA.reset(np.arange(N_)); refresh_opponents(); continue
        t0 = time.perf_counter()
        for g_ in opt.param_groups: g_["lr"] = lr_now()
        if S["update"] % args.refresh == 0 and S["update"] > 0: refresh_opponents()
        bufA["valid"][:] = False; bufB["valid"][:] = False; bufA["opp"][:] = -1; bufB["opp"][:] = -1
        for t in range(T_):
            actions[:] = -1; rowsA = np.flatnonzero(step.needs_action[:, 0])
            if len(rowsA):
                r = actA.act(rowsA, step.obs[rowsA, 0], step.masks[rowsA, 0]); fill(bufA, t, rowsA, step.masks[rowsA, 0], r); actions[rowsA, 0] = r["a"]
            for g, actor in opp_actors.items():
                rows = np.flatnonzero((opp_group == g) & step.needs_action[:, 1])
                if not len(rows): continue
                r = actor.act(rows, step.obs[rows, 1], step.masks[rows, 1]); actions[rows, 1] = r["a"]
            live = np.flatnonzero((opp_group == 0) & step.needs_action[:, 1])
            if len(live):
                r = actB.act(live, step.obs[live, 1], step.masks[live, 1]); fill(bufB, t, live, step.masks[live, 1], r); actions[live, 1] = r["a"]
            # the opponent's real choice this step: aux label only (never an input). Only for envs where both seats are nets.
            s0, s1 = R.slots_of(actions[:, 0]), R.slots_of(actions[:, 1]); both = (actions[:, 0] >= 0) & (actions[:, 1] >= 0) & (opp_group >= 0)
            bufA["opp"][t, both, 0], bufA["opp"][t, both, 1] = s1[0][both], s1[1][both]; bufB["opp"][t, both, 0], bufB["opp"][t, both, 1] = s0[0][both], s0[1][both]
            step = env.step(actions); bufA["rew"][t] = step.reward[:, 0]; bufB["rew"][t] = step.reward[:, 1]
            d = step.terminated | step.truncated; done_buf[t] = d; games_log += int(d.sum()); w0 = step.winner == 0
            m_ = d & (opp_group == 0); wL += int((m_ & w0).sum()); nL += int(m_.sum()); m_ = d & (opp_group == 1); wH += int((m_ & w0).sum()); nH += int(m_.sum())
            m_ = d & (opp_group >= 2); wP += int((m_ & w0).sum()); nP += int(m_.sum()); m_ = d & (np.arange(N_) >= n_self); wR += int((m_ & w0).sum()); nR += int(m_.sum())
            if d.any():
                rr = np.flatnonzero(d); actA.reset(rr); actB.reset(rr)
                for a_ in opp_actors.values(): a_.reset(rr)
        tu = time.perf_counter(); selA = np.ones(N_, bool); selB = (opp_group == 0)
        parts = [gae_rows(bufA, actA, step.obs[:, 0], step.masks[:, 0], step.needs_action[:, 0], selA), gae_rows(bufB, actB, step.obs[:, 1], step.masks[:, 1], step.needs_action[:, 1], selB)]
        l_ = ppo(parts)
        if l_ is not None:
            if not torch.isfinite(l_): stop_reason = f"non-finite loss at update {S['update']}"; break
            lossv = float(l_)
        torch.cuda.synchronize() if dev.type == "cuda" else None
        S["update"] += 1; S["train_s"] += time.perf_counter() - t0
        if S["update"] % 100 == 0:
            pth = out / "pool" / f"ckpt_{S['update']:06d}.pt"; save_model(pth, agent, "live"); past.append(str(pth)); S["pool"].append(str(pth))
        if S["update"] % 10 == 0:
            save_state(); dt = time.perf_counter() - t_log
            if STAT:
                STAT_WIN.append(dict(STAT)); (out / "train_stats.jsonl").open("a").write(json.dumps({"update": S["update"], "train_min": round(S["train_s"] / 60, 2), "beta": round(beta_now(), 4), **{k: round(v, 5) for k, v in STAT.items()}}) + "\n")
            say(f"update {S['update']:6d} train {S['train_s'] / 60:6.1f} min | {games_log / dt:5.0f} games/s | seat-0 win vs live {wL / max(1, nL):.2f} (n={nL}), human-net {wH / max(1, nH):.2f} (n={nH}), older {wP / max(1, nP):.2f} (n={nP}), heuristics {wR / max(1, nR):.2f} (n={nR})"
                + (f" | ent {STAT['ent']:.2f} vloss {STAT['vloss']:.3f} kl {STAT['kl']:+.4f} klHuman {STAT['kl_human']:.3f} beta {beta_now():.3f} oppAcc {STAT['aux_acc']:.3f}" if STAT else "") + f" | lr {lr_now():.2e}")
            games_log = wL = nL = wH = nH = wP = nP = wR = nR = 0; t_log = time.perf_counter()
except KeyboardInterrupt:
    stop_reason = "Ctrl+C (resumable)"
S["wall_s"] = wall0 + time.perf_counter() - t_run0; S["stopped"] = None if (stop_reason is None or stop_reason.startswith(("STOP", "Ctrl+C", "training cap"))) else stop_reason
save_state(); save_model(out / "final.pt", agent, "live"); save_model(out / "final_ema.pt", ema, "ema")
(out / "STOPPED.txt").write_text(f"{stop_reason}\nupdate {S['update']} train_min {S['train_s'] / 60:.1f} hourly checks {S['hourly_idx']}\n", encoding="utf-8"); say("stopped:", stop_reason)
