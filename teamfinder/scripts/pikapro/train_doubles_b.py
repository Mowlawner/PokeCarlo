"""Stage (b): self-play PPO that starts from Net 2, the stage (a) net trained on human games (pikapro venv, repo root). Resumable. Started by the user, never by the assistant.

  vendor\\pikapro\\venv\\Scripts\\python.exe -X utf8 -u teamfinder\\scripts\\pikapro\\train_doubles_b.py --init vendor\\pikapro\\work\\net2\\stage_a.pt --out vendor\\pikapro\\work\\stage_b

How it differs from the 8-hour run (train_doubles.py) and from the first stage (b) version:
 * Games are played through the text channel (stage_b_rollout.py: every seat is a ChannelSession fed with the battle's own log, as a Showdown client would), because that is the only path that can
   give Net 2 its last-move-result input (`res`) the way it was trained. Rollout worker processes (--workers) play and send finished games; this process learns. The native VecEnv has no log.
 * Own stats: the net sees the exact stat points, as in a real game (--view real). Net 2 learned on estimated stats (stage (a) had none in the logs); measured side by side it plays the same
   (results/2026-12-30-pikapro-stage-b-ready.md), so nothing is thrown away. --view human gives the estimated-stats view.
 * Phase V (first --warmup-updates updates): the policy is frozen (the human net plays; only a new value head learns, on Monte-Carlo returns), so a bad early value estimate cannot damage the
   human start. Then PPO on policy and value.
 * Pull toward human play: loss += beta(u) * KL(pi || pi_Net2), beta = beta0 at the end of phase V, falling linearly over --fade-updates updates to beta_min (> 0, small), then constant.
 * Rewards: terminal +-1 plus 0.1 per KO margin (the first design's reward). NOTHING for switching, Protect or any other move: the net learns those from winning and losing.
 * Teams: variants of proven TRAIN teams only (1-2 members swapped for proven members of other train teams, members and moves shuffled). 1 in 20 train teams is held out as validation teams
   (never played, never a donor); hourly teams are only reported; the final-test teams are never loaded.
 * Opponents: the live net (both seats learn), the frozen Net 2, older checkpoints (saved every 300 updates, three drawn at random each time), and simple_heuristics.
Every --check-every-minutes of training time: evaluation on validation teams (checkpoint choice and the stop rules) and on the unseen hourly teams (reported): win rate vs simple_heuristics, vs our bot
(needs the Showdown server on :8000), voluntary switches per game, repeated-Protect rate, partner-attack rate. Stop rules: at --stop-check-hours, stop if the net does not beat Net 2 against
simple_heuristics on the same games (lower end of the paired 95% CI above 0); afterwards stop on a plateau (--plateau-checks checks without a new best) or at --hours.
Stop with Ctrl+C or by creating <out>\\STOP; the same command resumes; --fresh starts over."""
from __future__ import annotations
import argparse, copy, json, math, os, random, sys, time, subprocess
from pathlib import Path
import numpy as np

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault("PIKAPRO_USAGE", str(REPO / "vendor/pikapro/work/usage/doubles_md_usage.txt"))
import torch, torch.nn as nn, torch.nn.functional as F
import dbl_pairs as P, dbl_net2 as N, net2_runtime as R, stage_b_rollout as SB


def parse():
    p = argparse.ArgumentParser()
    p.add_argument("--out", default="vendor/pikapro/work/stage_b"); p.add_argument("--init", required=True, help="Net 2 (stage (a) checkpoint with args res/sheet)"); p.add_argument("--device", default="cuda")
    p.add_argument("--hours", type=float, default=8.0, help="hard cap on training time (evaluations are not counted)"); p.add_argument("--minutes", type=float, default=None, help="cap in minutes (smoke test)")
    p.add_argument("--workers", type=int, default=6); p.add_argument("--conc", type=int, default=128, help="battles per worker"); p.add_argument("--chunk", type=int, default=1500, help="decisions per message")
    p.add_argument("--batch", type=int, default=16000, help="learner decisions per update"); p.add_argument("--epochs", type=int, default=4); p.add_argument("--minibatches", type=int, default=4)
    p.add_argument("--lr", type=float, default=1e-4); p.add_argument("--lr-final", type=float, default=0.1); p.add_argument("--lr-v", type=float, default=1e-3, help="phase V value-head learning rate"); p.add_argument("--ema", type=float, default=0.998)
    p.add_argument("--warmup-updates", type=int, default=60); p.add_argument("--kl-beta0", type=float, default=20.0); p.add_argument("--kl-beta-min", type=float, default=2.0); p.add_argument("--fade-updates", type=int, default=1500)
    p.add_argument("--kl-beta-end", type=float, default=0.2, help="second fade: after the stop-check is passed, beta goes from --kl-beta-min to this, then is held"); p.add_argument("--fade2-end-hours", type=float, default=5.0, help="training hour at which the second fade ends")
    p.add_argument("--plateau-after-fade2-checks", type=int, default=2, help="plateau rule is silent until this many checks have been made after the second fade ended")
    p.add_argument("--temp", type=float, default=1.0, help="sampling temperature of the learner seats in self-play; the PPO loss uses the same tempered distribution (1 = as before)"); p.add_argument("--gamma", type=float, default=0.99); p.add_argument("--lam", type=float, default=0.95, help="GAE lambda; 1.0 = Monte-Carlo advantages (return minus value baseline): a biased value of the state after an action no longer enters that action's advantage")
    p.add_argument("--min-switches-at-stop-check", type=float, default=0.0, help="the stop-check also needs this many voluntary switches per game on the hourly teams (the habit the run is meant to keep alive)")
    p.add_argument("--lr-hours", type=float, default=None, help="horizon of the cosine learning-rate decay (default: the training cap); the A/B arms set 8 so that a 2-hour arm and its continuation to 8 hours follow one schedule")
    p.add_argument("--no-stop-check", action="store_true", help="the 2-hour stop-check is off (an outer driver decides; the plateau rule still applies)"); p.add_argument("--stop-file", default=None, help="path of the file that stops the run (default <out>\\STOP)")
    p.add_argument("--force-pass-stop-check", action="store_true", help="TEST ONLY: treat the stop-check as passed (to test the second fade with short timings)")
    p.add_argument("--ent", type=float, default=0.01); p.add_argument("--aux-w", type=float, default=0.3); p.add_argument("--ko-weight", type=float, default=0.1)
    p.add_argument("--view", default="real", choices=["real", "human"]); p.add_argument("--seed", type=int, default=5_300_000); p.add_argument("--variants", type=int, default=20000)
    p.add_argument("--share-live", type=float, default=0.35); p.add_argument("--share-frozen", type=float, default=0.15); p.add_argument("--share-past", type=float, default=0.25); p.add_argument("--share-heur", type=float, default=0.25)
    p.add_argument("--check-every-minutes", type=float, default=60.0); p.add_argument("--stop-check-hours", type=float, default=2.0); p.add_argument("--plateau-checks", type=int, default=3)
    p.add_argument("--val-games", type=int, default=24, help="games per pair and side on the 100 validation pairs (24 = 4,800 games)"); p.add_argument("--hourly-games", type=int, default=8)
    p.add_argument("--bot-games", type=int, default=1); p.add_argument("--eval-jobs", type=int, default=8); p.add_argument("--no-bot", action="store_true")
    p.add_argument("--fresh", action="store_true"); p.add_argument("--grad-probe-every", type=int, default=20); p.add_argument("--pool-every", type=int, default=300, help="updates between saved opponent checkpoints (41 MB each)")
    return p.parse_args()


def bar(x):
    return f"{100 * x:.1f}"


def main():
    args = parse(); out = (REPO / args.out).resolve(); [(out / d).mkdir(parents=True, exist_ok=True) for d in ("", "pool", "evals", "weights")]
    cap_s = (args.minutes * 60) if args.minutes is not None else args.hours * 3600; lr_cap_s = args.lr_hours * 3600 if args.lr_hours else cap_s
    stop_path = Path(args.stop_file) if args.stop_file else None
    dev = torch.device(args.device); torch.manual_seed(args.seed); np.random.seed(args.seed); random.seed(args.seed)
    say = lambda *a: print(time.strftime("%H:%M:%S"), *a, flush=True)
    init = str((REPO / args.init).resolve()) if not Path(args.init).is_absolute() else args.init
    agent, ck0 = SB.load_b(init, dev, vmlp=True); human, _ = SB.load_b(init, dev, vmlp=False)
    for q in human.parameters(): q.requires_grad_(False)
    assert agent.use_res and not human.use_vmlp, "stage (b) expects Net 2 (with the res input)"
    ema = copy.deepcopy(agent).eval()
    for q in ema.parameters(): q.requires_grad_(False)
    OBS = ck0["obs_size"]; ck_args = {"hidden": agent.hidden, "sheet": agent.use_sheet, "res": True, "vmlp": True, "obs": "richer", "net": "net2"}
    for q in agent.v.parameters(): q.requires_grad_(False)                                                     # the old linear value head is not used
    trunk = [q for n_, q in agent.named_parameters() if not n_.startswith(("vmlp", "v."))]; vparams = list(agent.vmlp.parameters())
    ema_params = list(ema.parameters()); live_params = list(agent.parameters())
    wsum = lambda: float(sum(float(q.detach().double().sum()) for q in trunk))
    S = dict(update=0, train_s=0.0, wall_s=0.0, checks=0, hist=[], pool=[], stopped=None, last_check_s=0.0, base_val=None, base_hourly=None, best=dict(val=-1.0, check=None, update=None), passed_stop_check=False)
    sp = out / "state.pt"; opt_state = None
    if sp.exists() and not args.fresh:
        ck = torch.load(sp, map_location=dev, weights_only=False); agent.load_state_dict(ck["model"]); ema.load_state_dict(ck["ema"]); S = ck["S"]; opt_state = ck.get("opt")
        say(f"RESUMED: update {S['update']}, train {S['train_s'] / 60:.1f} min, {S['checks']} checks")
    elif args.fresh:
        for f in list(out.glob("*.pt")) + list((out / "pool").glob("*.pt")) + list((out / "weights").glob("*.pt")): f.unlink()
    for f in ("STOP", "STOPPED.txt"): (out / f).unlink(missing_ok=True)
    if args.no_stop_check: S["passed_stop_check"] = True
    w0 = wsum()

    def set_phase(v_phase):
        for q in trunk: q.requires_grad_(not v_phase)
    def make_opt(v_phase):
        return torch.optim.Adam(vparams, lr=args.lr_v, eps=1e-5) if v_phase else torch.optim.Adam(trunk + vparams, lr=args.lr, eps=1e-5)
    v_phase = S["update"] < args.warmup_updates; set_phase(v_phase); opt = make_opt(v_phase)
    if opt_state is not None:
        try: opt.load_state_dict(opt_state)
        except Exception as e: say("optimizer state not restored:", repr(e)[:100])

    def save_model(path, net, tag=""):
        torch.save({"model": net.state_dict(), "obs_size": OBS, "args": {**ck_args, "tag": tag}, "update": S["update"]}, path)

    def save_state():
        tmp = out / "state.tmp"; torch.save({"model": agent.state_dict(), "ema": ema.state_dict(), "opt": opt.state_dict(), "S": S}, tmp); os.replace(tmp, out / "state.pt")

    import torch.multiprocessing as tmp_
    mp = tmp_.get_context("spawn"); q = mp.Queue(maxsize=args.workers * 2); stop_evt = mp.Event(); ver = mp.Value("i", 0); ver_n = [S["update"]]
    def publish():
        ver_n[0] += 1; v = ver_n[0]; tmp = out / "weights" / "tmp.pt"; torch.save(agent.state_dict(), tmp); os.replace(tmp, out / "weights" / f"w_{v:06d}.pt"); ver.value = v
        for f in (out / "weights").glob("w_*.pt"):
            if f.stem[2:].isdigit() and int(f.stem[2:]) < v - 6:
                try: f.unlink()
                except OSError: pass
    shares = (args.share_live, args.share_frozen, args.share_past, args.share_heur)
    cfg = dict(device=args.device, out=str(out), seed=args.seed, init=init, variants=args.variants, p_keep=0.2, max_swap=2, conc=args.conc, view=args.view, shares=shares, ko_weight=args.ko_weight, gamma=args.gamma, lam=args.lam, temp=args.temp, chunk=args.chunk, resample_every=20)

    def beta_now():
        u = S["update"] - args.warmup_updates
        if u < 0: return 0.0
        b1 = args.kl_beta_min + (args.kl_beta0 - args.kl_beta_min) * max(0.0, 1.0 - u / max(1, args.fade_updates))        # first fade: by update count
        f2 = S.get("fade2")                                                                                              # second fade: by training time, only after the stop-check was passed (state in S, so a resume keeps its place)
        if f2 is None: return b1
        fr = min(1.0, max(0.0, (S["train_s"] - f2["start_s"]) / max(1.0, f2["end_s"] - f2["start_s"])))
        return b1 + (args.kl_beta_end - args.kl_beta_min) * fr
    def lr_now(): return args.lr * (args.lr_final + (1 - args.lr_final) * 0.5 * (1 + math.cos(math.pi * min(1.0, S["train_s"] / lr_cap_s))))

    STAT = {}; RECENT = []                                                                                            # RECENT: the last 20 updates' STAT, for the failed-check log

    def ppo(b, phase_v):
        bad = [k for k in ("adv", "ret", "mc", "logp", "res") if not np.isfinite(np.asarray(b[k], np.float64)).all()]
        assert not bad, f"non-finite rollout data: {bad}"
        n = len(b["act"]); g = {k: torch.as_tensor(v).to(dev) for k, v in b.items()}; beta = beta_now(); fl = lambda z: z.float()
        st = dict(ent=0.0, vloss=0.0, kl_old=0.0, clipfrac=0.0, kl_human=0.0, agree_human=0.0, aux=0.0, aux_acc=0.0, ev=0.0, n=0)
        tgt = g["mc"] if phase_v else g["ret"]
        for ep in range(1 if phase_v else args.epochs):
            for mb in torch.tensor_split(torch.randperm(n, device=dev), args.minibatches):       # equal parts (a one-element remainder made the advantage std NaN)
                x, ids, mem, prev, mask, res = fl(g["x"][mb]), g["ids"][mb].long(), fl(g["mem"][mb]), g["prev"][mb].long(), g["mask"][mb], fl(g["res"][mb])
                act, logp0, adv, ret, opp = g["act"][mb], g["logp"][mb], g["adv"][mb], tgt[mb], g["opp"][mb].long(); m_ok = mask | ~mask.any(-1, keepdim=True)
                dist, value, ol = agent(x, ids, mem, prev, m_ok, with_opp=True, res=res)                          # phase V: the trunk has no gradient, only the value head
                dist = R.tempered(dist, m_ok, args.temp)                                                          # the loss is on the distribution the moves were sampled from
                ratio = (dist.log_prob(act) - logp0).exp(); ent = dist.entropy().mean(); aux = x.new_zeros(()); acc = 0.0; k_ = 0
                with torch.no_grad(): hl = human(x, ids, mem, prev, m_ok, res=res)[0].logits
                lp = F.log_softmax(dist.logits, -1); lh = F.log_softmax(hl, -1); klh = (lp.exp() * (lp - lh) * m_ok).sum(-1).mean(); vl = 0.5 * (value - ret).pow(2).mean()
                if phase_v: loss = vl
                else:
                    a_ = (adv - adv.mean()) / (adv.std() + 1e-8); pg = torch.max(-a_ * ratio, -a_ * ratio.clamp(0.8, 1.2)).mean()
                    for k in (0, 1):
                        ok = opp[:, k] >= 0
                        if ok.any(): aux = aux + F.cross_entropy(ol[ok, k], opp[ok, k]); acc += float((ol[ok, k].argmax(-1) == opp[ok, k]).float().mean()); k_ += 1
                    aux = aux / max(k_, 1); loss = pg + vl - args.ent * ent + args.aux_w * aux + beta * klh
                    if args.grad_probe_every and S["update"] % args.grad_probe_every == 0 and st["n"] == 0 and ep == 0:       # how strong the pull is next to the policy gradient (gradient norms over the policy network)
                        ps = [q_ for q_ in trunk if q_.requires_grad]
                        g_pg = torch.autograd.grad(pg, ps, retain_graph=True, allow_unused=True); g_kl = torch.autograd.grad(klh, ps, retain_graph=True, allow_unused=True)
                        nrm = lambda gs: float(torch.sqrt(sum((x_ ** 2).sum() for x_ in gs if x_ is not None)))
                        STAT["gn_pg"], STAT["gn_kl_unit"] = nrm(g_pg), nrm(g_kl)
                assert torch.isfinite(loss), f"non-finite loss: vl {float(vl)} klh {float(klh)} ent {float(ent)} aux {float(aux)} ratio max {float(ratio.max())} pg {float(pg) if not phase_v else 0}"
                opt.zero_grad(); loss.backward(); gn = nn.utils.clip_grad_norm_([q_ for q_ in agent.parameters() if q_.requires_grad], 0.5); assert torch.isfinite(gn), f"non-finite gradient norm (loss {float(loss)}, phase_v {phase_v})"; opt.step()
                if not phase_v:
                    with torch.no_grad(): torch._foreach_mul_(ema_params, args.ema ** (1 / 16)); torch._foreach_add_(ema_params, live_params, alpha=1 - args.ema ** (1 / 16))
                with torch.no_grad():
                    st["ent"] += float(ent); st["vloss"] += float((value - ret).pow(2).mean()); st["kl_old"] += float((logp0 - dist.log_prob(act)).mean()); st["clipfrac"] += float(((ratio - 1).abs() > 0.2).float().mean())
                    st["kl_human"] += float(klh); st["agree_human"] += float((dist.probs.argmax(-1) == hl.masked_fill(~m_ok, -1e9).argmax(-1)).float().mean()); st["aux"] += float(aux); st["aux_acc"] += acc / max(k_, 1)
                    st["ev"] += 1 - float((value - ret).var()) / max(float(ret.var()), 1e-8); st["n"] += 1
        STAT.update({k: v / max(1, st["n"]) for k, v in st.items() if k != "n"})
        if not phase_v: RECENT.append(dict(STAT)); del RECENT[:-20]

    # ---------------- evaluations (the same code that plays in training: stage_b_rollout / dbl_playout seats)
    import dbl_seat_eval as DS
    VAL = SB.val_pairs(); HOURLY = P.pair_set("hourly")[:100]

    def human_rates():
        f = REPO / "teamfinder/results/data/2026-12-30-parity/human_rates_b.json"
        return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}

    def play_eval(net, pairs, games, seed):
        w, ties, st, fb, dt = DS.play(net, dev, args.view, pairs, games, seed, conc=400, greedy=True, log=lambda *a: None)
        tot = {k: sum(s[k] for s in st) for k in st[0]}; ng = len(st)
        return dict(per_pair=[float(v) for v in w.mean(1)], mean=float(w.mean()), games=int(w.size), ties=int(ties), fallbacks=int(fb), vol_switches_per_game=tot["vol_switches"] / max(ng, 1),
                    repeated_protect=tot["protect_repeats"] / max(tot["protects"], 1), partner_single=tot["ally_single"] / max(tot["moves"], 1), partner_spread=tot["ally_spread"] / max(tot["moves"], 1), protects_per_game=tot["protects"] / max(ng, 1), seconds=dt)

    def run_bot(ck, idx, sd):
        import socket
        with socket.socket() as s_:
            s_.settimeout(0.5)
            if s_.connect_ex(("127.0.0.1", 8000)) != 0: return {"error": "no Showdown server on :8000 (node pokemon-showdown start --no-security 8000, in vendor/pokemon-showdown)"}
        bo = out / "evals" / f"bot_{idx:02d}.json"
        cmd = [str(REPO / "teamfinder/.venv/Scripts/python.exe"), "-u", str(REPO / "teamfinder/scripts/pikapro/dbl_eval.py"), "--checkpoint", str(ck), "--pair-set", "hourly", "--pairs", "100", "--games", str(args.bot_games), "--jobs", str(args.eval_jobs), "--seed", str(sd), "--out", str(bo)]
        env_ = {k: v for k, v in os.environ.items() if k not in ("PYTHONHOME", "PYTHONPATH", "VIRTUAL_ENV", "__PYVENV_LAUNCHER__")}; env_["PYTHONIOENCODING"] = "utf-8"
        cp = subprocess.run(cmd, cwd=REPO, env=env_, capture_output=True, text=True, timeout=7200); (out / "evals" / f"bot_{idx:02d}.log").write_text(cp.stdout + "\n" + cp.stderr, encoding="utf-8")
        rows = json.loads(bo.read_text(encoding="utf-8")); per = {}
        for r in rows: a_ = per.setdefault(r["pair"], [0, 0]); a_[0] += r["wins"]; a_[1] += r["games"]
        rates = [a_[0] / a_[1] for a_ in per.values() if a_[1]]; m, lo, hi = P.pair_stats(rates)
        return {"mean": m, "ci": [lo, hi], "pairs": len(rates), "games": sum(a_[1] for a_ in per.values()), "per_pair": {str(k): a_[0] / a_[1] for k, a_ in per.items() if a_[1]}}

    def baseline():
        if S["base_val"] is None:
            say("baseline: Net 2 on the validation and hourly pairs (the same games every check uses)"); S["base_val"] = play_eval(human, VAL, args.val_games, 7001); S["base_hourly"] = play_eval(human, HOURLY, args.hourly_games, 7002)
            (out / "evals" / "baseline.json").write_text(json.dumps(dict(validation=S["base_val"], hourly=S["base_hourly"], view=args.view, val_games=args.val_games, hourly_games=args.hourly_games)), encoding="utf-8")
            say(f"  Net 2 through the stage (b) code (view {args.view}): validation {bar(S['base_val']['mean'])}%, hourly {bar(S['base_hourly']['mean'])}%"); save_state()

    def check(idx):
        te = time.time(); ck = out / f"eval_{idx:02d}.pt"; save_model(ck, ema, "ema"); res = dict(check=idx, update=S["update"], train_min=S["train_s"] / 60)
        v = play_eval(ema, VAL, args.val_games, 7001); d = np.array(v["per_pair"]) - np.array(S["base_val"]["per_pair"]); m, lo, hi = P.pair_stats(d)
        res["validation"] = {**{k: v[k] for k in v}, "ci": list(P.pair_stats(v["per_pair"])[1:]), "vs_net2": {"mean": m, "ci": [lo, hi]}}
        h = play_eval(ema, HOURLY, args.hourly_games, 7002); mh, loh, hih = P.pair_stats(h["per_pair"]); dh = P.pair_stats(np.array(h["per_pair"]) - np.array(S["base_hourly"]["per_pair"]))
        res["hourly"] = {**{k: h[k] for k in h}, "ci": [loh, hih], "vs_net2": {"mean": dh[0], "ci": list(dh[1:])}}
        res["train"] = dict(beta=beta_now(), **({k: float(np.mean([r_[k] for r_ in RECENT])) for k in ("kl_human", "agree_human", "ent", "vloss", "ev", "clipfrac")} if RECENT else {}))     # training means over the last 20 updates
        try: res["vs_bot"] = run_bot(ck, idx, args.seed + 10_000 * (idx + 1)) if not args.no_bot else {"skipped": True}
        except Exception as e: res["vs_bot"] = {"error": repr(e)[:300]}
        res["seconds"] = time.time() - te; (out / "evals" / f"eval_{idx:02d}.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
        hr = human_rates(); b = res["vs_bot"]; nan = float("nan")
        say(f"CHECK {idx} (update {S['update']}, train {S['train_s'] / 60:.0f} min, {res['seconds']:.0f} s): validation vs simple_heuristics {bar(v['mean'])}% (Net 2 {bar(S['base_val']['mean'])}%, paired {100 * m:+.1f} [{100 * lo:+.1f}, {100 * hi:+.1f}]) | hourly {bar(h['mean'])}% [{bar(loh)}, {bar(hih)}] | vs our bot "
            + (f"{bar(b['mean'])}% [{bar(b['ci'][0])}, {bar(b['ci'][1])}] ({b['pairs']} pairs)" if "mean" in b else str(b)) +
            f" | per game: voluntary switches {h['vol_switches_per_game']:.2f} (humans {hr.get('vol_switches_per_game', nan):.2f}), repeated Protect {100 * h['repeated_protect']:.1f}% (humans {100 * hr.get('repeated_protect', nan):.1f}%), partner single-target {100 * h['partner_single']:.2f}% of moves (humans {100 * hr.get('partner_single', nan):.2f}%)")
        S["hist"].append(dict(check=idx, update=S["update"], train_min=S["train_s"] / 60, val=v["mean"], val_vs_net2=m, val_vs_net2_ci=[lo, hi], hourly=h["mean"], bot=b.get("mean"), vol=h["vol_switches_per_game"], rp=h["repeated_protect"], partner=h["partner_single"]))
        if v["mean"] > S["best"]["val"]:
            S["best"] = dict(val=v["mean"], check=idx, update=S["update"]); save_model(out / "best_val.pt", ema, "best on validation teams"); say(f"  new best on validation teams: {bar(v['mean'])}% (check {idx})")
        S["last_check_s"] = S["train_s"]; reason = None
        if S["train_s"] >= args.stop_check_hours * 3600 and not S["passed_stop_check"]:
            if args.force_pass_stop_check and not lo > 0: say("  (TEST ONLY: stop-check forced to pass)"); lo = 1e-9
            sw_fail = lo > 0 and h["vol_switches_per_game"] < args.min_switches_at_stop_check
            if sw_fail: say(f"  stop-check: win-rate gain passed but voluntary switches {h['vol_switches_per_game']:.2f} per game < {args.min_switches_at_stop_check}")
            if lo > 0 and not sw_fail:
                S["passed_stop_check"] = True; S["fade2"] = dict(start_s=S["train_s"], end_s=max(args.fade2_end_hours * 3600, S["train_s"] + 60), check=idx, update=S["update"])
                say(f"  second fade: beta {args.kl_beta_min} -> {args.kl_beta_end} from {S['train_s'] / 3600:.2f} h to {S['fade2']['end_s'] / 3600:.2f} h of training, then held"); say(f"  stop-check passed: paired difference to Net 2 {100 * m:+.1f} [{100 * lo:+.1f}, {100 * hi:+.1f}]")
            else:
                reason = f"stop rule: at {S['train_s'] / 3600:.1f} h " + (f"the win-rate gain passed but voluntary switches per game are {h['vol_switches_per_game']:.2f} < {args.min_switches_at_stop_check}" if sw_fail else "the net does not beat Net 2 against simple_heuristics on validation teams") + f" (paired {100 * m:+.1f} [{100 * lo:+.1f}, {100 * hi:+.1f}])"
                # to tell "held too close to Net 2" (klHuman small, agree high, no gain) from "not learning" (klHuman large or training stats flat): save the checkpoint and the numbers
                rc = {k: float(np.mean([r_[k] for r_ in RECENT])) for k in ("kl_human", "agree_human", "ent", "vloss", "ev", "clipfrac")} if RECENT else {}
                fc = dict(check=idx, update=S["update"], train_min=S["train_s"] / 60, beta=beta_now(), recent_training_stats_mean_last_20_updates=rc, last_update_stat=dict(STAT), validation_paired_vs_net2=dict(mean=m, ci=[lo, hi]), validation_win_rate=v["mean"], net2_validation_win_rate=S["base_val"]["mean"], hourly_paired_vs_net2=dict(mean=dh[0], ci=list(dh[1:])), best=S["best"])
                save_model(out / "failed_2h_check.pt", ema, "ema at the failed stop-check"); (out / "failed_2h_check.json").write_text(json.dumps(fc, indent=1), encoding="utf-8")
                say(f"  FAILED stop-check, checkpoint failed_2h_check.pt saved: klHuman {rc.get('kl_human', float('nan')):.4f} agree {rc.get('agree_human', float('nan')):.3f} (training means, last 20 updates, beta {beta_now():.2f}); paired difference from Net 2 {100 * m:+.1f} [{100 * lo:+.1f}, {100 * hi:+.1f}]")
                reason += f" | klHuman {rc.get('kl_human', float('nan')):.4f}, agree {rc.get('agree_human', float('nan')):.3f}, beta {beta_now():.2f}; checkpoint failed_2h_check.pt"
        f2 = S.get("fade2"); after = sum(1 for x in S["hist"] if f2 and x["train_min"] * 60 > f2["end_s"] + 60)
        if reason is None and S["passed_stop_check"] and after >= args.plateau_after_fade2_checks:                       # silent until 2 checks after the second fade ended
            vals = [x["val"] for x in S["hist"]]; k = args.plateau_checks
            if len(vals) > k and max(vals[-k:]) < max(vals[:-k]) + 0.005: reason = f"plateau: no new best (by 0.5 points) on validation teams in the last {k} checks"
        save_state(); return reason

    # ---------------- the local Showdown server the hourly bot checks need: started here when nothing listens on :8000, stopped at the end (only the one this run started)
    sd_proc = [None]
    def ensure_server():
        import socket, shutil
        def up():
            with socket.socket() as s_:
                s_.settimeout(0.5); return s_.connect_ex(("127.0.0.1", 8000)) == 0
        if args.no_bot or up(): return
        node = shutil.which("node")
        if not node: say("WARNING: node not found, the hourly checks against our bot will be skipped (start the Showdown server yourself)"); return
        sd_proc[0] = subprocess.Popen([node, "pokemon-showdown", "start", "--no-security", "8000"], cwd=REPO / "vendor/pokemon-showdown", stdout=open(out / "showdown.log", "w"), stderr=subprocess.STDOUT)
        for _ in range(60):
            time.sleep(1)
            if up(): say(f"started the Showdown server (pid {sd_proc[0].pid}) for the checks against our bot"); return
        say("WARNING: the Showdown server did not come up in 60 s")
    ensure_server()

    # ---------------- run
    baseline(); publish()
    procs = [mp.Process(target=SB.worker_main, args=(i, cfg, q, stop_evt, ver), daemon=True) for i in range(args.workers)]
    for p_ in procs: p_.start()
    say(f"start: {args.workers} workers x {args.conc} battles, update {S['update']}, phase V {args.warmup_updates} updates, KL beta {args.kl_beta0} -> {args.kl_beta_min} over {args.fade_updates} updates (second fade to {args.kl_beta_end} by hour {args.fade2_end_hours} if the {args.stop_check_hours} h check passes; fade2 state {S.get('fade2')}), budget {cap_s / 3600:.2f} h, view {args.view}, checks every {args.check_every_minutes:.0f} min")
    t_run0 = time.perf_counter(); wall0 = S["wall_s"]; stop_reason = None; wl = {k: [0, 0] for k in ("live", "frozen", "older", "heur")}; lagsum = [0, 0]; fb_tot = 0; games_win = 0; dec_win = 0; t_log = time.perf_counter()
    next_check = (S["checks"] + 1) * args.check_every_minutes * 60; proc = __import__("psutil").Process()
    try:
        while True:
            if (stop_path or out / "STOP").exists(): stop_reason = "STOP file"; break
            if S["train_s"] >= cap_s:
                if S["train_s"] - S["last_check_s"] > 120: S["checks"] += 1; check(S["checks"])
                stop_reason = f"training cap {cap_s / 3600:.2f} h"; break
            if S["train_s"] >= next_check:
                S["checks"] += 1; r = check(S["checks"]); next_check += args.check_every_minutes * 60
                if r: stop_reason = r; break
                continue
            t0 = time.perf_counter(); parts = []; nd = 0
            while nd < args.batch:
                try: m = q.get(timeout=120)
                except Exception: stop_reason = "no data from the workers for 120 s"; break
                parts.append(m["batch"]); nd += len(m["batch"]["act"]); lagsum[0] += ver.value - m["ver"]; lagsum[1] += 1; fb_tot += m["fallbacks"]; games_win += m["n_games"]
                for k_, (w_, n_) in m["stats"].items(): wl[k_][0] += w_; wl[k_][1] += n_
            if stop_reason: break
            b = {k: np.concatenate([p_[k] for p_ in parts], 0) for k in parts[0]}; dec_win += len(b["act"]); phase_v = S["update"] < args.warmup_updates
            for g_ in opt.param_groups: g_["lr"] = args.lr_v if phase_v else lr_now()
            ppo(b, phase_v); torch.cuda.synchronize() if dev.type == "cuda" else None
            S["update"] += 1; S["train_s"] += time.perf_counter() - t0; publish()
            if S["update"] == args.warmup_updates:
                say(f"phase V done after {S['update']} updates: policy weights unchanged = {wsum() == w0}; value loss in the last phase V update {STAT['vloss']:.3f}, explained variance {STAT['ev']:.2f}. Main phase: PPO + KL pull beta {args.kl_beta0}")
                set_phase(False); opt = make_opt(False)
            if S["update"] % args.pool_every == 0:
                pth = out / "pool" / f"ckpt_{S['update']:06d}.pt"; save_model(pth, agent, "live"); S["pool"].append(str(pth))
            if S["update"] % 10 == 0:
                save_state(); dt = time.perf_counter() - t_log; rss = proc.memory_info().rss + sum(c.memory_info().rss for c in proc.children(recursive=True))
                rec = {"update": S["update"], "train_min": round(S["train_s"] / 60, 2), "phase": "V" if S["update"] <= args.warmup_updates else "main", "beta": round(beta_now(), 4), "decisions_per_s": round(dec_win / dt), "games_per_s": round(games_win / dt, 1),
                       "lag_updates": round(lagsum[0] / max(1, lagsum[1]), 2), "rss_gb": round(rss / 1e9, 1), "fallbacks": fb_tot, **{k: round(v, 5) for k, v in STAT.items()}}
                (out / "train_stats.jsonl").open("a").write(json.dumps(rec) + "\n")
                say(f"update {S['update']:5d} {rec['phase']} train {S['train_s'] / 60:6.1f} min | {rec['games_per_s']:5.0f} games/s {rec['decisions_per_s']:6d} dec/s lag {rec['lag_updates']} rss {rec['rss_gb']} GB | win live {wl['live'][0] / max(1, wl['live'][1]):.2f} frozen {wl['frozen'][0] / max(1, wl['frozen'][1]):.2f} older {wl['older'][0] / max(1, wl['older'][1]):.2f} heur {wl['heur'][0] / max(1, wl['heur'][1]):.2f} (n={wl['heur'][1]}) | vloss {STAT['vloss']:.3f} ev {STAT['ev']:.2f} ent {STAT['ent']:.2f} klHuman {STAT['kl_human']:.4f} agree {STAT['agree_human']:.3f} beta {rec['beta']} clip {STAT['clipfrac']:.3f} aux {STAT['aux_acc']:.2f}" + (f" | grad pg {STAT['gn_pg']:.3f} kl/unit {STAT['gn_kl_unit']:.3f}" if "gn_pg" in STAT else ""))
                wl = {k: [0, 0] for k in wl}; lagsum = [0, 0]; fb_tot = 0; games_win = 0; dec_win = 0; t_log = time.perf_counter()
    except KeyboardInterrupt:
        stop_reason = "Ctrl+C (resumable)"
    finally:
        if sd_proc[0] is not None: subprocess.run(["taskkill", "/F", "/T", "/PID", str(sd_proc[0].pid)], capture_output=True) if os.name == "nt" else sd_proc[0].terminate()
        stop_evt.set(); t_d = time.time()
        while time.time() - t_d < 30 and any(p_.is_alive() for p_ in procs):                                           # workers block on a full queue: drain it so they see the stop event (stopping took ~2 min without this)
            try: q.get(timeout=0.5)
            except Exception: pass
        for p_ in procs: p_.join(timeout=5)
        for p_ in procs:
            if p_.is_alive(): p_.terminate()
    S["wall_s"] = wall0 + time.perf_counter() - t_run0; S["stopped"] = None if (stop_reason is None or stop_reason.startswith(("STOP", "Ctrl+C", "training cap"))) else stop_reason
    save_state(); save_model(out / "final.pt", agent, "live"); save_model(out / "final_ema.pt", ema, "ema")
    (out / "STOPPED.txt").write_text(f"{stop_reason}\nupdate {S['update']} train_min {S['train_s'] / 60:.1f} checks {S['checks']} best_val {S['best']}\n", encoding="utf-8"); say("stopped:", stop_reason)


if __name__ == "__main__":
    main()
