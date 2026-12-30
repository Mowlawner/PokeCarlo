"""Stage (a), the full run: learn to play from human games (pikapro venv, repo root). Resumable, stops by itself.

  human_train_a2.py --phase1 DS_DIR [--md-replays REPLAY_DIR --md-dir MD_DIR] --out OUT [--budget-min 600] [--eval-min 4] [--patience 4] [--init CK.pt]

Phase 1: every usable VGC-Bench Champions game (DS_DIR/shard_*.npz, built by human_build_dataset.py). Phase 2 (when --md-dir is given): the Reg M-D Bo3 games
(MD_DIR/md*_*.npz) mixed 75/25 with VGC-Bench, starting from the best phase-1 checkpoint at a lower learning rate. If --md-replays is given, phase 2 first converts every downloaded
replay that is not converted yet (so the download can still be running while phase 1 trains).
 * The foe's open team sheet is an input with a known-flag; each training sample shows it with probability --p-sheet (0.5), so one net plays both ways. The main observation never contains it.
 * Rating weights: a sample is drawn with probability proportional to 0.3 + 0.7 * clip((rating - 1000) / 500, 0, 1) (unknown rating: 0.5). Nothing is dropped.
 * Forfeits: no value target from a forfeited game (its result says nothing about the position); the moves are still imitated.
 * Split by best-of-3 set: set hash % 20 == 0 test, == 1 validation, the rest train, so a set never straddles the split.
 * Stopping: every --eval-min minutes the validation joint-match (sheet hidden, 20k decisions) is measured. No gain of --min-delta for 2 evaluations halves the learning rate; --patience
   evaluations without gain end the phase. The best checkpoint of each phase is kept; the final test table (sheet hidden and shown) is written once at the end.
 STOP file in OUT ends the run cleanly (the best checkpoint is kept); the same command resumes (state.pt). `--minutes M` caps the run for a speed test."""
import argparse, json, math, subprocess, sys, time
from pathlib import Path
import numpy as np, torch
sys.path.insert(0, str(Path(__file__).resolve().parent))
import dbl_net2 as N, human_train_a as A

REPO = Path(__file__).resolve().parents[3]


def load(dirs, prefix, max_n=None):
    files = [f for d in dirs for f in sorted(Path(d).glob(f"{prefix}_*.npz"))]
    if not files: return None
    keys = list(np.load(files[0]).files); sizes = [len(np.load(f)["kind"]) for f in files]; n = sum(sizes); D = {}
    for k in keys:                                  # preallocated, one key at a time: the peak memory is one copy of the data
        first = np.load(files[0])[k]; D[k] = np.empty((n,) + first.shape[1:], first.dtype); o = 0
        for f, m in zip(files, sizes): D[k][o:o + m] = np.load(f)[k]; o += m
    if max_n and n > max_n:
        idx = np.sort(np.random.default_rng(1).choice(n, max_n, replace=False)); D = {k: v[idx] for k, v in D.items()}
    return D


def weights(D):
    r = D["rating"].astype(np.float64); w = np.where(r > 0, 0.3 + 0.7 * np.clip((r - 1000) / 500, 0, 1), 0.5)
    return w


class Sampler:
    """Draws training indices with probability proportional to the weights (cumulative sum + search)."""
    def __init__(self, idx, w, rng): self.idx, self.cum, self.rng = idx, np.cumsum(w[idx]), rng

    def draw(self, n): return self.idx[np.minimum(np.searchsorted(self.cum, self.rng.random(n) * self.cum[-1]), len(self.idx) - 1)]


def table(m):
    return {k: (round(v, 4) if isinstance(v, float) else v) for k, v in m.items()}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--phase1", nargs="+", required=True); ap.add_argument("--md-dir", default=None); ap.add_argument("--md-replays", default=None)
    ap.add_argument("--out", required=True); ap.add_argument("--init", default=None); ap.add_argument("--device", default="cuda"); ap.add_argument("--hidden", type=int, default=768); ap.add_argument("--batch", type=int, default=1024)
    ap.add_argument("--lr", type=float, default=5e-4); ap.add_argument("--lr-p2", type=float, default=1.5e-4); ap.add_argument("--dropout", type=float, default=0.3); ap.add_argument("--wd", type=float, default=1e-2)
    ap.add_argument("--opp-w", type=float, default=0.3); ap.add_argument("--val-w", type=float, default=0.1); ap.add_argument("--p-sheet", type=float, default=0.5)
    ap.add_argument("--eval-min", type=float, default=4.0); ap.add_argument("--patience", type=int, default=4); ap.add_argument("--min-delta", type=float, default=0.0005)
    ap.add_argument("--budget-min", type=float, default=600.0, help="hard cap on training minutes, all phases"); ap.add_argument("--minutes", type=float, default=None, help="cap for this run only (speed test)")
    ap.add_argument("--max-n", type=int, default=None); ap.add_argument("--seed", type=int, default=1); ap.add_argument("--no-sheet", action="store_true", help="a net without the sheet input"); ap.add_argument("--no-res", action="store_true", help="a net without the last-move-outcome input")
    ap.add_argument("--p1-minutes", type=float, default=None, help="cap for phase 1 alone: at the cap the model is evaluated, saved as best_p1 and phase 2 starts (a fixed-time two-phase run)")
    ap.add_argument("--md-test", action="store_true", help="load the Reg M-D data for the final test table even when phase 2 does not run")
    a = ap.parse_args(); out = Path(a.out); out.mkdir(parents=True, exist_ok=True); dev = torch.device(a.device if torch.cuda.is_available() or a.device == "cpu" else "cpu")
    torch.manual_seed(a.seed); log = lambda *x: print(time.strftime("%H:%M:%S"), *x, flush=True)
    log("loading phase 1", a.phase1); D1 = load(a.phase1, "shard", a.max_n)
    tr1, ho1, va1 = A.split(D1); log(f"VGC-Bench: {len(D1['kind'])} decisions: train {len(tr1)}, validation {len(va1)}, test {len(ho1)} (by set)")
    w1 = weights(D1); orders = A.preview_orders(); freq, ofreq = A.freqs(D1, tr1)
    net = N.Net2(D1["obs"].shape[1], a.hidden, dropout=a.dropout, use_sheet=not a.no_sheet, use_res=("res" in D1) and not a.no_res).to(dev); opt = torch.optim.AdamW(net.parameters(), lr=a.lr, weight_decay=a.wd)
    st_f = out / "state.pt"; S = dict(phase=1, trained=0.0, step=0, hist=[], best={1: -1.0, 2: -1.0}, bad=0, lr_scale=1.0)
    if st_f.exists():
        s = torch.load(st_f, map_location=dev, weights_only=False); net.load_state_dict(s["model"]); opt.load_state_dict(s["opt"]); S = s["S"]; log(f"resumed: phase {S['phase']}, {S['trained'] / 60:.1f} min, step {S['step']}")
    elif a.init:
        net.load_state_dict(torch.load(a.init, map_location=dev, weights_only=False)["model"], strict=False); log("initialised from", a.init)
    args_d = dict(hidden=a.hidden, sheet=not a.no_sheet, res=bool(net.use_res)); rng = np.random.default_rng(a.seed + S["step"]); run_t0 = S["trained"]
    D2 = None

    def save_state(): torch.save(dict(model=net.state_dict(), opt=opt.state_dict(), S=S), st_f)

    def start_phase2():
        nonlocal D2
        if not a.md_dir: return False
        if a.md_replays:
            log("converting downloaded Reg M-D replays that are not converted yet")
            subprocess.run([sys.executable, str(REPO / "teamfinder/scripts/pikapro/human_build_dataset.py"), a.md_dir, a.md_replays, "--games", "1000000", "--workers", "6", "--prefix", f"md{int(time.time())}"], check=False,
                           env={**__import__("os").environ, "PIKAPRO_USAGE": str(REPO / "vendor/pikapro/work/usage/doubles_md_usage.txt")})
        D2 = load([a.md_dir], "md", None)
        if D2 is None: log("no Reg M-D data found: phase 2 skipped"); return False
        return True

    while True:
        ph = S["phase"]
        if ph == 2 and D2 is None and not start_phase2(): break
        if ph == 1: D, tr, ho, va, w = D1, tr1, ho1, va1, w1; samplers = [(1.0, Sampler(tr1, w1, rng))]
        else:
            tr2, ho2, va2 = A.split(D2); w2 = weights(D2); log(f"Reg M-D: {len(D2['kind'])} decisions: train {len(tr2)}, validation {len(va2)}, test {len(ho2)} (by set)")
            samplers = [(0.75, Sampler(tr2, w2, rng)), (0.25, Sampler(tr1, w1, rng))]; va = va2 if len(va2) else va1
        base_lr = a.lr if ph == 1 else a.lr_p2; t_eval = time.time(); log(f"phase {ph}: training (lr {base_lr * S['lr_scale']:.2e}, patience {a.patience})"); stop = False
        while True:
            if S["bad"] >= a.patience: log(f"phase {ph} already finished (no gain for {S['bad']} evaluations)"); break
            if (out / "STOP").exists(): log("STOP file: ending cleanly"); stop = True; break
            if S["trained"] >= a.budget_min * 60 or (a.minutes and S["trained"] - run_t0 >= a.minutes * 60): log("time cap reached"); stop = True; capped = True
            elif ph == 1 and a.p1_minutes and a.md_dir and S["trained"] - run_t0 >= a.p1_minutes * 60: log("phase 1 cap reached"); capped = True
            else: capped = False
            t_it = time.time(); parts = []
            if not capped:
              for p, sm in samplers: parts.append(sm.draw(int(round(a.batch * p))))
            idx = np.concatenate(parts) if parts else None
            if capped: pass
            elif ph == 1: b = A.batch(D1, idx, dev)
            elif True:                                                             # mixed batch: M-D rows and VGC-Bench rows come from different arrays
                n2 = len(parts[0]); b2 = A.batch(D2, parts[0], dev); b1 = A.batch(D1, parts[1], dev); b = {k: torch.cat([b2[k], b1[k]]) for k in b2}
            if not capped:
                for g in opt.param_groups: g["lr"] = (base_lr * S["lr_scale"]) * min(1.0, (S["step"] + 1) / 300)
                pol, opp, val, vf = A.losses(net, b, orders, "train", a.p_sheet); loss = pol + a.opp_w * opp + a.val_w * val
                opt.zero_grad(); loss.backward(); torch.nn.utils.clip_grad_norm_(net.parameters(), 1.0); opt.step(); S["step"] += 1; S["trained"] += time.time() - t_it
            if S["step"] % 200 == 0 and not capped: log(f"step {S['step']} {S['trained'] / 60:.1f} min  policy {pol.item():.3f} opp {opp.item():.3f} value {val.item():.3f} lr {opt.param_groups[0]['lr']:.2e}")
            if capped or time.time() - t_eval > a.eval_min * 60:   # a capped run is evaluated one last time, so the final minutes count
                t_eval = time.time(); m = A.evaluate(net, D if ph == 1 else D2, va[:20000], dev, orders, freq, ofreq, sheet_mode="hidden"); m2 = A.evaluate(net, D if ph == 1 else D2, va[:20000], dev, orders, freq, ofreq, sheet_mode="shown")
                m["train_min"] = S["trained"] / 60; m["shown_joint_match"] = m2["joint_match"]; m["phase"] = ph; S["hist"].append(m)
                log("VALIDATION", json.dumps(table({k: m[k] for k in ("phase", "train_min", "joint_match", "joint_match_baseline", "shown_joint_match", "slot_match", "preview_match", "opp_move_match", "human_switch_rate", "net_switch_rate_greedy")})))
                if m["joint_match"] > S["best"][ph] + a.min_delta: S["best"][ph] = m["joint_match"]; S["bad"] = 0; torch.save(dict(model=net.state_dict(), obs_size=int(D1["obs"].shape[1]), args=args_d, val=m, phase=ph), out / f"best_p{ph}.pt")
                else:
                    S["bad"] += 1
                    if S["bad"] in (2, 3): S["lr_scale"] *= 0.5; log(f"no gain: learning rate halved (scale {S['lr_scale']})")
                torch.save(dict(model=net.state_dict(), obs_size=int(D1["obs"].shape[1]), args=args_d), out / "last.pt"); save_state()
                if S["bad"] >= a.patience: log(f"phase {ph}: no gain for {S['bad']} evaluations: stopping the phase"); break
            if capped:
                if ph == 1 and not stop: torch.save(dict(model=net.state_dict(), obs_size=int(D1["obs"].shape[1]), args=args_d, val=S["hist"][-1], phase=1), out / "best_p1.pt")   # phase 2 starts from the model as it is at the cap
                break
        save_state()
        if stop: break
        if ph == 1 and a.md_dir: S.update(phase=2, bad=0, lr_scale=1.0); bk = torch.load(out / "best_p1.pt", map_location=dev, weights_only=False); net.load_state_dict(bk["model"]); opt = torch.optim.AdamW(net.parameters(), lr=a.lr_p2, weight_decay=a.wd); save_state(); continue
        break
    # final: best checkpoint of the last phase run, scored once on the held-out test sets
    last = 2 if (S["phase"] == 2 and (out / "best_p2.pt").exists()) else 1
    if not (out / f"best_p{last}.pt").exists(): log("no checkpoint was saved yet (run longer)"); return
    bk = torch.load(out / f"best_p{last}.pt", map_location=dev, weights_only=False); net.load_state_dict(bk["model"]); res = dict(checkpoint=f"best_p{last}.pt", train_min=S["trained"] / 60, history=S["hist"])
    if D2 is None and a.md_dir and a.md_test: D2 = load([a.md_dir], "md", None)
    sets = [("vgc_bench", D1, ho1)] + ([("reg_md", D2, A.split(D2)[1])] if D2 is not None else [])
    for nm, DD, ho in sets:
        fr, of = A.freqs(DD, A.split(DD)[0])
        for mode in ("hidden", "shown"): res[f"test_{nm}_{mode}"] = A.evaluate(net, DD, ho, dev, orders, fr, of, sheet_mode=mode); log(f"TEST {nm} sheet {mode}", json.dumps(table(res[f"test_{nm}_{mode}"])))
    torch.save(dict(model=net.state_dict(), obs_size=int(D1["obs"].shape[1]), args=args_d, final=res), out / "stage_a.pt"); (out / "heldout_metrics.json").write_text(json.dumps(res, indent=1)); log("wrote", out / "stage_a.pt")


if __name__ == "__main__":
    main()
