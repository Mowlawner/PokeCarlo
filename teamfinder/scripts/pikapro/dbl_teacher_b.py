"""Lookahead search as a TEACHER for the stage (b) winner (pikapro venv, repo root; training/held-out teams only, never the final-test split).

  dbl_teacher_b.py gen   OUT_DIR --checkpoint WINNER.pt [--minutes 45] [--workers 22] [--teams train|hourly] [--k 4] [--replies 4] [--model Ws|Wo] [--seed 1]
  dbl_teacher_b.py train OUT_DIR --checkpoint WINNER.pt --labels DIR[,DIR..] [--minutes 14] [--tau 0.1] [--out CKPT_DIR]
  dbl_teacher_b.py agree --checkpoint NET.pt --reference WINNER.pt --labels DIR     (agreement of a net with the search on positions it did not train on)
  dbl_teacher_b.py cheap OUT.json --checkpoint WINNER.pt [--n 300]                  (what a cheaper search loses against a rich one, on the same positions)

Label generation. The student seat plays games (the winner, greedy, with memory, text channel: its inputs are exactly what it has in a real game). The other seat is the winner sampling, Net 2 sampling, or the engine's
simple_heuristics. At every move decision of the student seat the search forks the real battle for each candidate (the net's top K joint choices plus its two likeliest voluntary switches) and each of `replies` opponent
replies, plays one turn, and scores the candidate by the winner's value at the student's next move decision (+-1 if the game ended). THE REPLY MODEL IS THE WINNER SAMPLING (model Ws), not the opponent's real policy.
Model Wo draws the opponent's first choice from the student's own opponent-prediction head instead (a reply model with no access to the opponent's private view).
Each label stores only what the net has in a real game (x, ids, memory, previous action, last-move result, legal mask) plus the candidates and their search scores. The search itself runs on forks that carry the
true hidden state: that is a leak in the SCORES (not in the inputs), and it is estimated in the results note.
The student then plays the search's choice (argmax with probability 0.8, else a draw from softmax(score / 0.15)), so the positions are the ones a search-guided player visits.

Training target (`train`): the winner's own probabilities, with the mass it puts on the candidates re-distributed over them as softmax(score / tau); everything outside the candidates keeps the winner's probability. Loss = cross-entropy
of the student against that target (so the whole score profile across moves is used, not only the top pick) + 0.25 x value loss on the game outcome. Policy and value are trained from the winner; all epochs are saved."""
import argparse, json, os, sys, time, math, random
for _v in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "RAYON_NUM_THREADS", "OPENBLAS_NUM_THREADS"): os.environ.setdefault(_v, "1")
from pathlib import Path
import numpy as np, torch
sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault("PIKAPRO_USAGE", str(Path(__file__).resolve().parents[3] / "vendor/pikapro/work/usage/doubles_md_usage.txt"))
import pikapro
import dbl_pairs as P, dbl_playout as D, net2_runtime as R, stage_b_rollout as SB, dbl_probe_b as PB, dbl_switch_test as T

SLOT, SW0, J = T.SLOT, T.SW0, T.SLOT * T.SLOT
NET2 = PB.NET2
KMAX = 8
TAU_PLAY = 0.15


def pick_cands(pr, mask, kind, bt, side_s, K):
    j = np.flatnonzero(mask[:J]); top = [int(i) for i in j[np.argsort(-pr[j])][:K]]
    try: _, alts, _, _ = PB.alts_for("switch", bt, side_s, pr, mask); sw = [i for _, i in sorted(alts, key=lambda a: -pr[a[1]])[:2]]
    except Exception: sw = []
    return list(dict.fromkeys(top + sw))[:KMAX]


def search_scores(bt, pil, oppil, seats, me, cands, Rn, rng, model, W, teams, obs, mask, res):
    """mean value per candidate (return units, +-1 if the game ended) after one turn with `Rn` opponent replies per candidate."""
    snap = dict(base=bt.fork(int(rng.integers(1 << 30))), side=me, teams=teams, win=[list(seats[0].win_lines), list(seats[1].win_lines)], turn=bt.turn)
    mem_me = PB.snap_mem(pil, 0); mem_op = PB.snap_mem(oppil, 0); snap["mem"] = [mem_me, mem_op] if me == 0 else [mem_op, mem_me]
    if model == "Wo":
        _, _, po = pil.peek(np.array([0]), obs, mask, res, with_opp=True); snap["opp_p"] = po[0]
    sc = PB.rollouts(snap, [(str(c), c) for c in cands], Rn, int(rng.integers(1 << 30)), model, W, None, v1_only=True)
    return np.array([sc[str(c)]["val"] for c in cands], np.float32)


def play_game(W, H, ta, tb, rng, K, Rn, model, opp_kind, me, search=True, play_search=True):
    """one game; returns the labels of the student seat (list of dicts) and the outcome."""
    bs = int(rng.integers(1 << 30)); bt = pikapro.Battle(D.FMT, [ta, tb], bs, log=True); op = 1 - me
    seats = [D.Seat(bt, 0, "richer", ta, view="real"), D.Seat(bt, 1, "richer", tb, view="real")]
    pil = PB.Pilot(W, 1, True, int(rng.integers(1 << 30))); oppil = PB.Pilot(H if opp_kind == "H" else W, 1, False, int(rng.integers(1 << 30)))
    labels = []; rounds = 0; side_s = "p1" if me == 0 else "p2"; rows = np.array([0])
    while not bt.over and bt.turn <= 100 and rounds < 400:
        rounds += 1
        if seats[me].needs():
            obs = seats[me].s.obs[None]; mask = seats[me].s.mask[None]; res = seats[me].res[None]
            x, ids = R.split_ids(obs); mem, prev = pil.mem.inputs(rows)
            pr, v = pil.peek(rows, obs, mask, res); pr = pr[0]; net_choice = int(pr.argmax()); chosen = net_choice
            if search and str(seats[me].s.request_kind) == "move" and mask[0, :J].any():
                cands = pick_cands(pr, mask[0], "move", bt, side_s, K)
                if len(cands) > 1:
                    t0 = time.time(); val = search_scores(bt, pil, oppil, seats, me, cands, Rn, rng, model, W, (ta, tb), obs, mask, res); dt = time.time() - t0
                    c = np.full(KMAX, -1, np.int16); c[:len(cands)] = cands; vv = np.zeros(KMAX, np.float32); vv[:len(cands)] = val
                    labels.append(dict(x=x[0].astype(np.float16), ids=ids[0].astype(np.int16), mem=mem[0].astype(np.float16), prev=np.asarray(prev[0], np.int16), res=np.asarray(res[0], np.int8), mask=mask[0].copy(),
                                       cands=c, val=vv, net=np.int16(net_choice), turn=np.int16(bt.turn), opp=np.int8({"Ws": 0, "H": 1, "heur": 2}[opp_kind]), secs=np.float32(dt), v0=np.float32(v[0])))
                    if play_search:
                        if rng.random() < 0.8: chosen = int(cands[int(np.argmax(val))])
                        else: p_ = np.exp((val - val.max()) / TAU_PLAY); chosen = int(cands[int(rng.choice(len(cands), p=p_ / p_.sum()))])
            pil.commit(rows, obs, np.array([chosen])); seats[me].act(chosen)
        if seats[op].needs():
            if opp_kind == "heur": seats[op].act(seats[op].s.choose_builtin("simple_heuristics", bs + rounds))
            else:
                o2 = seats[op].s.obs[None]; m2 = seats[op].s.mask[None]; r2 = seats[op].res[None]; a, _, _ = oppil.act(rows, o2, m2, r2); seats[op].act(int(a[0]))
        if not bt.over and bt.turn <= 100:
            for s_ in seats: s_.sync()
    w = bt.winner; z = 0.0 if (w is None or not bt.over) else (1.0 if w == me else -1.0)
    for l in labels: l["z"] = np.float32(z)
    return labels, z, bt.turn


def team_source(kind, seed):
    if kind == "hourly":                                              # unseen teams: the stage (b) hourly pairs (held-out label set)
        pool = {t["id"]: t["text"] for t in P.load_pool()}; pairs = P.pair_set("hourly"); return [(pool[a], pool[b]) for a, b in pairs]
    texts, _ = SB.team_variants_b(1500, seed); return texts


def gen_worker(a):
    wid, ck, out, deadline, seed, K, Rn, model, teams_kind, mix, dev = a
    torch.set_num_threads(1); W, _ = SB.load_b(ck, dev); H, _ = SB.load_b(NET2, dev); rng = np.random.default_rng([seed, wid]); src = team_source(teams_kind, seed + wid)
    shard = []; n_sh = 0; games = 0; wins = []; secs = []
    def flush():
        nonlocal shard, n_sh
        if not shard: return
        arr = {k: np.stack([l[k] for l in shard]) for k in shard[0]}; tmp = Path(out) / f"w{wid:02d}_{n_sh:04d}.tmp.npz"; np.savez(tmp, **arr); os.replace(tmp, Path(out) / f"w{wid:02d}_{n_sh:04d}.npz"); n_sh += 1; shard = []
    while time.time() < deadline:
        if teams_kind == "hourly": ta, tb = src[int(rng.integers(len(src)))]; (ta, tb) = (ta, tb) if rng.random() < 0.5 else (tb, ta)
        else: ta, tb = src[int(rng.integers(len(src)))], src[int(rng.integers(len(src)))]
        me = int(rng.integers(2)); opp = ["Ws", "H", "heur"][int(rng.choice(3, p=mix))]
        try: lab, z, turns = play_game(W, H, ta, tb, rng, K, Rn, model, opp, me)
        except Exception as e: print(f"worker {wid}: game error {type(e).__name__}: {e}", flush=True); continue
        shard += lab; games += 1; wins.append(z); secs += [float(l["secs"]) for l in lab]
        if len(shard) >= 300: flush()
    flush(); return dict(worker=wid, games=games, labels=len(secs), search_seconds=float(sum(secs)), mean_z=float(np.mean(wins)) if wins else None)


def gen(a):
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True); deadline = time.time() + a.minutes * 60; mix = [float(x) for x in a.opp_mix.split(",")]; mix = [m / sum(mix) for m in mix]
    import multiprocessing as mp; t0 = time.time()
    with mp.get_context("spawn").Pool(a.workers) as p:
        res = p.map(gen_worker, [(w, a.checkpoint, str(out), deadline, a.seed, a.k, a.replies, a.model, a.teams, mix, a.device) for w in range(a.workers)])
    el = time.time() - t0; nl = sum(r["labels"] for r in res); summ = dict(seconds=el, workers=a.workers, labels=nl, labels_per_hour=nl / el * 3600, games=sum(r["games"] for r in res), search_seconds_per_label=sum(r["search_seconds"] for r in res) / max(nl, 1),
                                                                         k=a.k, replies=a.replies, model=a.model, device=a.device, teams=a.teams, opp_mix=mix, per_worker=res)
    (out / "gen_summary.json").write_text(json.dumps(summ, indent=1)); print(json.dumps({k: v for k, v in summ.items() if k != "per_worker"}, indent=1))


def load_labels(dirs):
    parts = []
    for d in dirs.split(","):
        for f in sorted(Path(d).glob("w*.npz")):
            if f.name.endswith(".tmp.npz"): continue
            z = np.load(f); parts.append({k: z[k] for k in z.files})
    return {k: np.concatenate([p[k] for p in parts], 0) for k in parts[0]}


def targets(ref_probs, cands, val, tau):
    """winner's probabilities with the mass on the candidates re-distributed as softmax(val / tau); the rest unchanged. All torch, [B, 2569]."""
    B = ref_probs.shape[0]; ok = cands >= 0; ci = cands.clamp(min=0).long(); pc = ref_probs.gather(1, ci) * ok; q = pc.sum(1, keepdim=True)
    w = torch.softmax(((val - val.masked_fill(~ok, -1e9).max(1, keepdim=True).values) / tau).masked_fill(~ok, -1e9), 1) * ok
    t = ref_probs.clone(); bi = torch.arange(B, device=ref_probs.device)[:, None].expand_as(ci); t[bi[ok], ci[ok]] = (w * q)[ok]; return t


def batch_inputs(L, idx, dev):
    Tt = lambda k, dt: torch.as_tensor(L[k][idx]).to(dev).to(dt)
    return Tt("x", torch.float32), Tt("ids", torch.long), Tt("mem", torch.float32), Tt("prev", torch.long), Tt("mask", torch.bool), Tt("res", torch.float32)


def train(a):
    dev = torch.device(a.device); out = Path(a.out); out.mkdir(parents=True, exist_ok=True); L = load_labels(a.labels); n = len(L["z"])
    net, ck = SB.load_b(a.checkpoint, dev, vmlp=True); ref, _ = SB.load_b(a.checkpoint, dev, vmlp=True); [q.requires_grad_(False) for q in ref.parameters()]; net.train()
    rng = np.random.default_rng(a.seed); order = rng.permutation(n); nv = max(200, n // 20); va, tr = order[:nv], order[nv:]               # 5% of the labels for choosing the epoch (not the held-out teams)
    opt = torch.optim.AdamW([q for q in net.parameters() if q.requires_grad], lr=a.lr, weight_decay=0.0); t0 = time.time(); budget = a.minutes * 60; step = 0; log = []
    def loss_of(idx, train_=True):
        x, ids, mem, prev, mask, res = batch_inputs(L, idx, dev); m = mask | ~mask.any(-1, keepdim=True)
        with torch.no_grad(): rp = ref(x, ids, mem, prev, m, with_opp=True, res=res)[0].probs
        tg = targets(rp, torch.as_tensor(L["cands"][idx]).to(dev).long(), torch.as_tensor(L["val"][idx]).to(dev), a.tau)
        dist, value, _ = net(x, ids, mem, prev, m, with_opp=True, res=res); lp = torch.log_softmax(dist.logits, -1).masked_fill(~m, 0.0)
        ce = -(tg * lp).sum(-1).mean(); kl_ref = (tg * (torch.log(tg.clamp_min(1e-12)) - lp)).sum(-1).mean(); vl = 0.5 * (value - torch.as_tensor(L["z"][idx]).to(dev)).pow(2).mean()
        return ce + 0.25 * vl, float(kl_ref), float(vl), dist.probs.argmax(-1)
    ep = 0; best = (1e9, None)
    while time.time() - t0 < budget:
        ep += 1; perm = rng.permutation(tr)
        for i in range(0, len(perm) - a.batch + 1, a.batch):
            if time.time() - t0 > budget: break
            lr = a.lr * (0.5 * (1 + math.cos(math.pi * min(1.0, (time.time() - t0) / budget)))); [g.__setitem__("lr", lr) for g in opt.param_groups]
            loss, _, _, _ = loss_of(perm[i:i + a.batch]); opt.zero_grad(); loss.backward(); torch.nn.utils.clip_grad_norm_(net.parameters(), 1.0); opt.step(); step += 1
        net.eval()
        with torch.no_grad():
            r = [loss_of(va[i:i + 1024], False) for i in range(0, len(va), 1024)]
        net.train(); vkl = float(np.mean([x[1] for x in r])); vvl = float(np.mean([x[2] for x in r]))
        tl = loss_of(tr[:2048], False); row = dict(epoch=ep, step=step, minutes=(time.time() - t0) / 60, val_kl_to_target=vkl, val_value_loss=vvl, train_kl_to_target=tl[1])
        log.append(row); print(json.dumps(row), flush=True)
        path = out / f"epoch_{ep:03d}.pt"; torch.save({"model": net.state_dict(), "obs_size": ck["obs_size"], "args": {**ck.get("args", {}), "tag": f"teacher epoch {ep}"}, "update": ck.get("update")}, path)
        if vkl < best[0]: best = (vkl, ep)
    import shutil; shutil.copy(out / f"epoch_{best[1]:03d}.pt", out / "best_val_kl.pt"); (out / "train_log.json").write_text(json.dumps(dict(log=log, best_epoch=best[1], labels=n, tau=a.tau, lr=a.lr), indent=1)); print("best epoch", best[1])


def agree(a):
    dev = torch.device("cpu"); net, _ = SB.load_b(a.checkpoint, dev, vmlp=True); L = load_labels(a.labels); n = len(L["z"]); res = {}
    def stats(net_):
        top = []; reg = []; incand = []; mass = []; sw_ok = []
        with torch.no_grad():
            for i in range(0, n, 1024):
                idx = np.arange(i, min(n, i + 1024)); x, ids, mem, prev, mask, rs = batch_inputs(L, idx, dev); m = mask | ~mask.any(-1, keepdim=True); p = net_(x, ids, mem, prev, m, with_opp=True, res=rs)[0].probs.numpy()
                for k, j in enumerate(idx):
                    c = L["cands"][j]; ok = c >= 0; cv = L["val"][j][ok]; ci = c[ok].astype(int); best = ci[int(np.argmax(cv))]; a_ = int(p[k].argmax()); top.append(int(a_ == best)); incand.append(int(a_ in ci)); mass.append(float(p[k][ci].sum()))
                    reg.append(float(cv.max() - cv[list(ci).index(a_)]) if a_ in ci else np.nan)
        reg = np.array(reg); return dict(top_agree=float(np.mean(top)), argmax_in_candidates=float(np.mean(incand)), mass_on_candidates=float(np.mean(mass)), regret_when_in_candidates=float(np.nanmean(reg)))
    res["net"] = stats(net)
    if a.reference: ref, _ = SB.load_b(a.reference, dev, vmlp=True); res["reference"] = stats(ref)
    res["labels"] = n; res["search_best_is_net_choice"] = float(np.mean([int(L["cands"][j][int(np.argmax(L["val"][j][L["cands"][j] >= 0]))]) == int(L["net"][j]) for j in range(n)])); print(json.dumps(res, indent=1))
    if a.out: Path(a.out).write_text(json.dumps(res, indent=1))


def cheap_worker(a):
    wid, ck, n_games, seed, cfgs, gold = a; torch.set_num_threads(1); W, _ = SB.load_b(ck, "cuda"); H, _ = SB.load_b(NET2, "cuda"); rng = np.random.default_rng([seed, wid]); src = team_source("train", seed + wid); out = []
    for gi in range(n_games):
        ta, tb = src[int(rng.integers(len(src)))], src[int(rng.integers(len(src)))]; me = int(rng.integers(2)); bs = int(rng.integers(1 << 30)); bt = pikapro.Battle(D.FMT, [ta, tb], bs, log=True); op = 1 - me
        seats = [D.Seat(bt, 0, "richer", ta, view="real"), D.Seat(bt, 1, "richer", tb, view="real")]; pil = PB.Pilot(W, 1, True, bs); oppil = PB.Pilot(W, 1, False, bs + 1); rows = np.array([0]); rounds = 0; side_s = "p1" if me == 0 else "p2"
        while not bt.over and bt.turn <= 100 and rounds < 400:
            rounds += 1
            if seats[me].needs():
                obs = seats[me].s.obs[None]; mask = seats[me].s.mask[None]; res = seats[me].res[None]; pr, v = pil.peek(rows, obs, mask, res); pr = pr[0]; chosen = int(pr.argmax())
                if str(seats[me].s.request_kind) == "move" and mask[0, :J].any():
                    cands = pick_cands(pr, mask[0], "move", bt, side_s, gold["k"])
                    if len(cands) > 1 and rng.random() < 0.35:
                        r = {}
                        for name, (K, Rn) in cfgs.items():
                            cs = [c for c in cands if c in pick_cands(pr, mask[0], "move", bt, side_s, K)] if K < gold["k"] else cands
                            t0 = time.time(); val = search_scores(bt, pil, oppil, seats, me, cs, Rn, np.random.default_rng([seed, wid, gi, rounds, hash(name) % 1000]), "Ws", W, (ta, tb), obs, mask, res); r[name] = dict(cands=cs, val=val.tolist(), secs=time.time() - t0)
                        out.append(r); chosen = cands[int(np.argmax(r["gold"]["val"]))] if "gold" in r else chosen
                pil.commit(rows, obs, np.array([chosen])); seats[me].act(chosen)
            if seats[op].needs():
                o2 = seats[op].s.obs[None]; m2 = seats[op].s.mask[None]; r2 = seats[op].res[None]; a_, _, _ = oppil.act(rows, o2, m2, r2); seats[op].act(int(a_[0]))
            if not bt.over and bt.turn <= 100:
                for s_ in seats: s_.sync()
    return out


def cheap(a):
    """On the same positions: a rich search (gold) against cheaper ones, each re-run with fresh rollouts. Reports, per cheaper setting, how often its top choice equals the gold top choice, and the gold search's own score of the cheaper top choice (regret, in return units)."""
    cfgs = {"gold": (6, 8), "K4 R4": (4, 4), "K4 R2": (4, 2), "K3 R2": (3, 2), "K2 R1": (2, 1), "K6 R2": (6, 2), "gold repeat": (6, 8)}; gold = dict(k=6)
    import multiprocessing as mp
    with mp.get_context("spawn").Pool(a.workers) as p: rows = [r for part in p.map(cheap_worker, [(w, a.checkpoint, a.games, a.seed, cfgs, gold) for w in range(a.workers)]) for r in part]
    res = dict(positions=len(rows))
    for name in cfgs:
        if name == "gold": continue
        ag = []; rg = []; sec = []
        for r in rows:
            g = r["gold"]; gc = g["cands"]; gv = np.array(g["val"]); c = r[name]; cv = np.array(c["val"]); pick = c["cands"][int(np.argmax(cv))]; ag.append(int(pick == gc[int(np.argmax(gv))])); rg.append(float(gv.max() - gv[gc.index(pick)])); sec.append(c["secs"])
        res[name] = dict(top_agrees_with_gold=float(np.mean(ag)), regret_vs_gold_score=float(np.mean(rg)), seconds_per_decision=float(np.mean(sec)))
    res["gold"] = dict(seconds_per_decision=float(np.mean([r["gold"]["secs"] for r in rows])))
    Path(a.out).write_text(json.dumps(dict(summary=res, rows=rows), indent=1)); print(json.dumps(res, indent=1))


def val(a):
    """the net (greedy, no search) vs simple_heuristics on the 100 validation pairs (text channel, the code that trained it): per-pair rates, switches per game, repeated Protect."""
    import dbl_seat_eval as DS
    dev = torch.device(a.device); net, _ = SB.load_b(a.checkpoint, dev, vmlp=True); w, ties, st, fb, dt = DS.play(net, dev, "real", SB.val_pairs(), a.games, a.seed, conc=400, greedy=True, log=lambda *x: None)
    tot = {k: sum(s_[k] for s_ in st) for k in st[0]}; ng = len(st)
    r = dict(per_pair=[float(v) for v in w.mean(1)], mean=float(w.mean()), games=int(w.size), vol_switches_per_game=tot["vol_switches"] / max(ng, 1), repeated_protect=tot["protect_repeats"] / max(tot["protects"], 1), seconds=dt)
    Path(a.out).write_text(json.dumps(r)); print(json.dumps({k: v for k, v in r.items() if k != "per_pair"}))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); sp = ap.add_subparsers(dest="cmd", required=True)
    g = sp.add_parser("gen"); g.add_argument("out"); g.add_argument("--checkpoint", required=True); g.add_argument("--minutes", type=float, default=45); g.add_argument("--workers", type=int, default=22); g.add_argument("--teams", default="train", choices=["train", "hourly"])
    g.add_argument("--k", type=int, default=4); g.add_argument("--replies", type=int, default=4); g.add_argument("--model", default="Ws", choices=["Ws", "Wo"]); g.add_argument("--seed", type=int, default=1); g.add_argument("--device", default="cpu", help="net inference device of the label workers (cuda: the forward passes are 87% of the search time)"); g.add_argument("--opp-mix", default="0.45,0.3,0.25", help="opponent of the student seat: winner sampling, Net 2 sampling, simple_heuristics")
    t = sp.add_parser("train"); t.add_argument("out"); t.add_argument("--checkpoint", required=True); t.add_argument("--labels", required=True); t.add_argument("--minutes", type=float, default=14); t.add_argument("--tau", type=float, default=0.1)
    t.add_argument("--lr", type=float, default=5e-5); t.add_argument("--batch", type=int, default=512); t.add_argument("--device", default="cuda"); t.add_argument("--seed", type=int, default=1)
    c = sp.add_parser("agree"); c.add_argument("--checkpoint", required=True); c.add_argument("--reference", default=None); c.add_argument("--labels", required=True); c.add_argument("--out", default=None)
    h = sp.add_parser("cheap"); h.add_argument("out"); h.add_argument("--checkpoint", required=True); h.add_argument("--workers", type=int, default=22); h.add_argument("--games", type=int, default=12); h.add_argument("--seed", type=int, default=5)
    v = sp.add_parser("val"); v.add_argument("out"); v.add_argument("--checkpoint", required=True); v.add_argument("--games", type=int, default=8); v.add_argument("--seed", type=int, default=7001); v.add_argument("--device", default="cuda")
    a = ap.parse_args(); {"gen": gen, "train": train, "agree": agree, "cheap": cheap, "val": val}[a.cmd](a)
