"""Stage (a): learn to predict human choices (pikapro venv, repo root). Resumable (state in OUT/state.pt); `--minutes` caps training time (default 28).

  human_train_a.py --data DIR [DIR ...] --out OUT [--minutes 28] [--init CK.pt] [--device cuda]

Loss per decision: cross-entropy of the net's masked choice distribution against the human choice. A slot whose action is not visible in the log is unknown: the
target is then the SET of joint choices consistent with what is known (loss = -log sum of their probabilities). Team preview: the set of orders whose first two are
the human's leads (in order) and that contain every other Pokemon seen later. Aux: per-slot cross-entropy of the opponent-action heads (labels from the same turn of the log,
never an input) and a value head on the game result. Held-out = games whose hash % 20 == 0 (by game, so both players of a game are held out together).
The `report` command prints the held-out metrics (see human_eval_a.py)."""
import argparse, json, math, os, sys, time
from pathlib import Path
import numpy as np, torch, torch.nn.functional as F
sys.path.insert(0, str(Path(__file__).resolve().parent))
import dbl_net2 as N

SLOT, J = 47, 47 * 47
SW0, SW1, PASS = 40, 46, 46


def load_data(dirs, max_n=None, prefix="shard"):
    files = [f for d in dirs for f in sorted(Path(d).glob(f"{prefix}_*.npz"))]; keys = list(np.load(files[0]).files); D = {}
    for k in keys:                                  # one key at a time keeps the peak memory near one copy of the data
        D[k] = np.concatenate([np.load(f)[k] for f in files])
    if max_n and len(D["kind"]) > max_n:
        rng = np.random.default_rng(1); idx = np.sort(rng.choice(len(D["kind"]), max_n, replace=False)); D = {k: v[idx] for k, v in D.items()}
    return D


def split(D):
    g = D["game"] % 20          # 0 = test (reported), 1 = validation (picks the checkpoint), rest = training; by game, so both players of a game stay together
    return np.flatnonzero(g > 1), np.flatnonzero(g == 0), np.flatnonzero(g == 1)


def preview_orders():
    import pikapro
    sp = pikapro.ActionSpace("championsvgc"); return np.array([list(sp.decode(J + i).order)[:4] for i in range(360)], np.int64)


def batch(D, idx, dev):
    g = lambda k, dt=None: torch.as_tensor(D[k][idx] if dt is None else D[k][idx].astype(dt)).to(dev)
    obs = g("obs", np.float32); ids = g("ids", np.int64); mem = torch.cat([g("prev1", np.float32), g("prev2", np.float32)], -1)
    return dict(obs=obs, ids=ids, mem=mem, prev=g("prev_act", np.int64), mask=g("mask"), kind=g("kind", np.int64), acts=g("acts", np.int64), opp=g("opp", np.int64),
                lead=g("lead", np.int64), app=g("app", np.int64), win=g("win", np.float32),
                **({k: g(k, np.int64) for k in ("sheet", "rating", "ff") if k in D}), **({"res": g("res", np.float32)} if "res" in D else {}))


def target_sets(b, orders):
    """bool [B, 2569]: the choices consistent with the human's (and legal)."""
    B = b["mask"].shape[0]; dev = b["mask"].device
    jj = torch.arange(J, device=dev); a0, a1 = jj // SLOT, jj % SLOT
    x0, x1 = b["acts"][:, 0:1], b["acts"][:, 1:2]
    cons = ((x0 < 0) | (a0[None] == x0)) & ((x1 < 0) | (a1[None] == x1))
    S = torch.zeros(B, N.ACTIONS, dtype=torch.bool, device=dev)
    mv = (b["kind"] != 0)
    S[:, :J] = cons & b["mask"][:, :J] & mv[:, None]
    unknown_both = (x0[:, 0] < 0) & (x1[:, 0] < 0)
    S[unknown_both] = False
    # preview
    pv = b["kind"] == 0
    if pv.any():
        o = torch.as_tensor(orders, device=dev)                                   # [360, 4]
        lead = b["lead"][:, :2]; app = b["app"]
        ok = (o[None, :, 0] == lead[:, 0:1]) & (o[None, :, 1] == lead[:, 1:2])
        for k in range(4):
            a = app[:, k:k + 1]; has = (o[None, :, :] == a[:, :, None]).any(-1) | (a < 0)
            ok = ok & has
        S[:, J:J + 360] = ok & b["mask"][:, J:J + 360] & pv[:, None]
    return S


def fwd(net, b, sheet_mode="train", with_opp=True, p_sheet=0.5):
    """The net on a batch. A net with a sheet input gets the foe's open team sheet: shown in a random `p_sheet` of the samples while training ("train"), always ("shown"), never ("hidden", as in play)."""
    kw = dict(res=b["res"]) if getattr(net, "use_res", False) and "res" in b else {}
    if getattr(net, "use_sheet", False) and "sheet" in b:
        B = b["obs"].shape[0]
        known = (torch.rand(B, device=b["obs"].device) < p_sheet) if sheet_mode == "train" else torch.full((B,), sheet_mode == "shown", device=b["obs"].device)
        return net(b["obs"], b["ids"], b["mem"], b["prev"], b["mask"], with_opp=with_opp, sheet=b["sheet"], sheet_known=known, **kw)
    return net(b["obs"], b["ids"], b["mem"], b["prev"], b["mask"], with_opp=with_opp, **kw)


def losses(net, b, orders, sheet_mode="train", p_sheet=0.5):
    dist, value, ol = fwd(net, b, sheet_mode, True, p_sheet)
    lp = torch.log_softmax(dist.logits, -1)
    S = target_sets(b, orders); valid = S.any(-1)
    ll = torch.logsumexp(lp.masked_fill(~S, -1e9), -1)
    pol = -(ll[valid]).mean() if valid.any() else lp.sum() * 0
    opp = lp.sum() * 0; n = 0
    for k in (0, 1):
        y = b["opp"][:, k]; ok = (y >= 0) & (b["kind"] == 1)
        if ok.any(): opp = opp + F.cross_entropy(ol[ok, k], y[ok]); n += 1
    opp = opp / max(n, 1)
    ok_v = (b["ff"] == 0) if "ff" in b else torch.ones_like(b["win"], dtype=torch.bool)       # a forfeited game's result says nothing about the position: no value target from it
    val = F.mse_loss(torch.tanh(value[ok_v]), b["win"][ok_v]) if ok_v.any() else value.sum() * 0
    return pol, opp, val, valid.float().mean()


@torch.no_grad()
def evaluate(net, D, idx, dev, orders, freq, opp_freq, bs=2048, sheet_mode="hidden"):
    """Held-out metrics: see the module docstring of human_eval_a.py for the definitions."""
    net.eval(); out = dict(n=0)
    hit = base_hit = 0; n_ev = 0; sw_human = sw_net = sw_both = 0; n_move = 0; p_sw = 0.0; slot_hit = slot_n = 0; slot_base = 0
    pv_hit = pv_base = pv_n = 0; opp_hit = opp_n = opp_base = 0; opp_top3 = 0
    sw_dec_hit = sw_dec_n = 0; sw_dec_base = 0
    for i in range(0, len(idx), bs):
        b = batch(D, idx[i:i + bs], dev); dist, value, ol = fwd(net, b, sheet_mode, True)
        S = target_sets(b, orders); valid = S.any(-1); pred = dist.logits.argmax(-1)
        fm = torch.as_tensor(freq, device=dev)[None].expand(len(pred), -1).masked_fill(~b["mask"], -1.0); bpred = fm.argmax(-1)
        h = S.gather(1, pred[:, None])[:, 0]; bh = S.gather(1, bpred[:, None])[:, 0]
        mvk = valid & (b["kind"] != 0); pvk = valid & (b["kind"] == 0)
        hit += int((h & mvk).sum()); base_hit += int((bh & mvk).sum()); n_ev += int(mvk.sum())
        pv_hit += int((h & pvk).sum()); pv_base += int((bh & pvk).sum()); pv_n += int(pvk.sum())
        # switches (kind move only): human switched at a slot where it could have used a move
        a0, a1 = pred // SLOT, pred % SLOT; isw = lambda a: (a >= SW0) & (a < SW1)
        net_sw = (isw(a0) | isw(a1)) & (pred < J); mvdec = b["kind"] == 1
        hum_sw = ((b["acts"] >= SW0) & (b["acts"] < SW1)).any(-1) & mvdec
        jj = torch.arange(J, device=dev); sw_cols = (isw(jj // SLOT) | isw(jj % SLOT))
        pr = torch.softmax(dist.logits, -1)[:, :J]
        p_sw += float((pr[:, sw_cols].sum(-1) * mvdec.float()).sum()); n_move += int(mvdec.sum())
        sw_human += int(hum_sw.sum()); sw_net += int((net_sw & mvdec).sum()); sw_both += int((net_sw & hum_sw).sum())
        sw_dec_hit += int((h & hum_sw & valid).sum()); sw_dec_n += int((hum_sw & valid).sum()); sw_dec_base += int((bh & hum_sw & valid).sum())
        # slot-level agreement on known slots
        for k in (0, 1):
            ak = (pred // SLOT) if k == 0 else (pred % SLOT); bk = (bpred // SLOT) if k == 0 else (bpred % SLOT); y = b["acts"][:, k]; ok = (y >= 0) & mvdec
            slot_hit += int(((ak == y) & ok).sum()); slot_base += int(((bk == y) & ok).sum()); slot_n += int(ok.sum())
            yo = b["opp"][:, k]; oko = (yo >= 0) & mvdec
            top = ol[:, k].argmax(-1); opp_hit += int(((top == yo) & oko).sum()); opp_n += int(oko.sum())
            opp_base += int(((torch.as_tensor(opp_freq[k], device=dev).argmax() == yo) & oko).sum())
            t3 = ol[:, k].topk(3, -1).indices; opp_top3 += int(((t3 == yo[:, None]).any(-1) & oko).sum())
    r = lambda a, b_: a / max(b_, 1)
    out.update(n_decisions=len(idx), joint_match=r(hit, n_ev), joint_match_baseline=r(base_hit, n_ev), n_move_decisions=n_ev,
               slot_match=r(slot_hit, slot_n), slot_match_baseline=r(slot_base, slot_n), n_slots=slot_n,
               preview_match=r(pv_hit, pv_n), preview_match_baseline=r(pv_base, pv_n), n_previews=pv_n,
               human_switch_rate=r(sw_human, n_move), net_switch_rate_greedy=r(sw_net, n_move), net_switch_prob_mass=r(p_sw, n_move), n_turn_decisions=n_move,
               switch_recall=r(sw_both, sw_human), switch_precision=r(sw_both, sw_net), match_on_human_switch_decisions=r(sw_dec_hit, sw_dec_n), baseline_match_on_human_switch_decisions=r(sw_dec_base, sw_dec_n), n_human_switch=sw_dec_n,
               opp_move_match=r(opp_hit, opp_n), opp_move_top3=r(opp_top3, opp_n), opp_move_baseline=r(opp_base, opp_n), n_opp_slots=opp_n)
    net.train(); return out


def freqs(D, idx):
    """Training frequency of every joint choice (for the most-common-choice baseline) and of every opponent slot action."""
    f = np.zeros(N.ACTIONS, np.float64); of = np.zeros((2, SLOT), np.float64)
    k = D["kind"][idx]; a = D["acts"][idx].astype(np.int64)
    ok = (k != 0) & (a >= 0).all(1); np.add.at(f, a[ok, 0] * SLOT + a[ok, 1], 1.0)
    for s in (0, 1):
        y = D["opp"][idx, s].astype(np.int64); m = (y >= 0) & (k == 1); np.add.at(of[s], y[m], 1.0)
    return f, of


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--data", nargs="+", required=True); ap.add_argument("--out", required=True); ap.add_argument("--minutes", type=float, default=28.0)
    ap.add_argument("--init", default=None); ap.add_argument("--device", default="cuda"); ap.add_argument("--hidden", type=int, default=768); ap.add_argument("--batch", type=int, default=512)
    ap.add_argument("--lr", type=float, default=5e-4); ap.add_argument("--dropout", type=float, default=0.3); ap.add_argument("--wd", type=float, default=1e-2); ap.add_argument("--opp-w", type=float, default=0.3); ap.add_argument("--val-w", type=float, default=0.1); ap.add_argument("--eval-every", type=float, default=5.0)
    ap.add_argument("--max-n", type=int, default=None); ap.add_argument("--seed", type=int, default=1); ap.add_argument("--fresh", action="store_true")
    a = ap.parse_args(); out = Path(a.out); out.mkdir(parents=True, exist_ok=True); dev = torch.device(a.device if torch.cuda.is_available() or a.device == "cpu" else "cpu")
    torch.manual_seed(a.seed); np.random.seed(a.seed)
    log = lambda *x: print(time.strftime("%H:%M:%S"), *x, flush=True)
    log("loading", a.data); D = load_data(a.data, a.max_n); tr, ho, va = split(D); log(f"{len(D['kind'])} decisions: train {len(tr)}, validation {len(va)}, held-out test {len(ho)} (by game)")
    orders = preview_orders(); freq, ofreq = freqs(D, tr)
    net = N.Net2(D["obs"].shape[1], a.hidden, dropout=a.dropout).to(dev)
    st = out / "state.pt"; opt = torch.optim.AdamW(net.parameters(), lr=a.lr, weight_decay=a.wd); trained = 0.0; step = 0; hist = []; best_val = -1.0
    if st.exists() and not a.fresh:
        s = torch.load(st, map_location=dev, weights_only=False); net.load_state_dict(s["model"]); opt.load_state_dict(s["opt"]); trained, step, hist, best_val = s["trained"], s["step"], s["hist"], s.get("best_val", -1.0); log(f"resumed: {trained / 60:.1f} min, step {step}")
    elif a.init:
        s = torch.load(a.init, map_location=dev, weights_only=False); net.load_state_dict(s["model"]); log("initialised from", a.init)
    cap = a.minutes * 60; t_last_eval = time.time(); t0 = time.time() - 0.0; run0 = trained
    log(f"training {a.minutes} min budget (device {dev}, hidden {a.hidden}, batch {a.batch})")
    rng = np.random.default_rng(a.seed + step)
    while trained < cap:
        t_it = time.time(); idx = rng.choice(tr, a.batch, replace=False); b = batch(D, idx, dev)
        lr = a.lr * (0.1 + 0.9 * 0.5 * (1 + math.cos(math.pi * min(1.0, trained / cap)))); [g.__setitem__("lr", lr) for g in opt.param_groups]
        pol, opp, val, vf = losses(net, b, orders); loss = pol + a.opp_w * opp + a.val_w * val
        opt.zero_grad(); loss.backward(); torch.nn.utils.clip_grad_norm_(net.parameters(), 1.0); opt.step(); step += 1; trained += time.time() - t_it
        if step % 100 == 0: log(f"step {step} {trained / 60:.1f} min  policy {pol.item():.3f} opp {opp.item():.3f} value {val.item():.3f} lr {lr:.2e}  labelled {vf.item():.2f}")
        if time.time() - t_last_eval > a.eval_every * 60 or trained >= cap:
            m = evaluate(net, D, va[:20000], dev, orders, freq, ofreq); m["train_min"] = trained / 60; hist.append(m); t_last_eval = time.time()
            log("VALIDATION", json.dumps({k: (round(v, 4) if isinstance(v, float) else v) for k, v in m.items()}))
            if m["joint_match"] >= best_val: best_val = m["joint_match"]; torch.save(dict(model=net.state_dict(), obs_size=int(D["obs"].shape[1]), args=dict(hidden=a.hidden), val=m), out / "best_val.pt")
            torch.save(dict(model=net.state_dict(), opt=opt.state_dict(), trained=trained, step=step, hist=hist, best_val=best_val), st)
    bk = torch.load(out / "best_val.pt", map_location=dev, weights_only=False); net.load_state_dict(bk["model"])      # the checkpoint with the best validation match, then scored once on the test games
    m = evaluate(net, D, ho, dev, orders, freq, ofreq); m["train_min"] = bk["val"]["train_min"]
    torch.save(dict(model=net.state_dict(), obs_size=int(D["obs"].shape[1]), args=dict(hidden=a.hidden), final_metrics=m, hist=hist), out / "stage_a.pt")
    (out / "heldout_metrics.json").write_text(json.dumps(dict(final=m, history=hist, train_decisions=len(tr), validation_decisions=len(va), heldout_decisions=len(ho), data=a.data), indent=1))
    log("FINAL HELD-OUT TEST", json.dumps({k: (round(v, 4) if isinstance(v, float) else v) for k, v in m.items()}))
