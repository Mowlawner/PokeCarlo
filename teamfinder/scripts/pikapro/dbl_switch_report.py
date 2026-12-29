"""Report for the switch / repeated-Protect playout test (run from repo root with the pikapro venv):
  dbl_switch_report.py CF_SWITCH.jsonl CF_PROTECT.jsonl OUT.json

Per position the mover's alternatives were scored with the net playing both sides (stage 1: 24 playouts each, best picked), then the net's own choice
("net", sampled), a second independent run of the same choice ("net2", null control) and the stage-1 winner ("best") were replayed with FRESH seeds (100 playouts each).
gain = best - net on the fresh seeds, so selection noise (winner's curse) is not in it. The null control net - net2 shows how large gains are from noise alone.

Classes (defined on the mover's rich observation at the position, X = the active Pokemon the best alternative takes out, Y = the one it brings in; all of it uses the net's own damage
estimates, so a foe's unrevealed moves count as 0 damage):
  risk(M)  = min(1, sum over the foe's active Pokemon of the best revealed-move damage fraction into M's current HP)
  A (bet on the opponent's move)  = risk(X) >= .5, risk(Y) <= .5 * risk(X) and <= .4, and Y's best move into some foe active is >= .4 of its HP
  B (save X for later)            = (hp(X) <= .6 or risk(X) >= .5) and later(X) >= max(.3, median over own alive of later(.)), later(M) = mean over the foe's alive Pokemon
                                    (also unseen/benched ones) of M's best move damage fraction into them
  A+B = both, neither = none."""
import json, os, sys
os.environ.setdefault("OMP_NUM_THREADS", "1"); os.environ.setdefault("MKL_NUM_THREADS", "1")
from pathlib import Path
import numpy as np, torch
sys.path.insert(0, str(Path(__file__).resolve().parent))
import dbl_switch_test as T, dbl_common as C

BASE, DMG, ROWS, MON = 0, 6188, 6, 136
W = Path("vendor/pikapro/work/rich_overnight")


def dm(obs, d, a, j, t, k): return float(obs[DMG + (((d * 6 + a) * 4 + j) * 6 + t) * 2 + k])
def hp(obs, side, r): return float(obs[(side * ROWS + r) * MON + 3])
def act(obs, side, r): return obs[(side * ROWS + r) * MON + 1] > .5
def dead(obs, side, r): return obs[(side * ROWS + r) * MON + 2] > .5 or hp(obs, side, r) <= 0


def risk(obs, t):
    s = 0.0
    for f in range(ROWS):
        if act(obs, 1, f) and not dead(obs, 1, f): s += max(dm(obs, 1, f, j, t, 1) for j in range(4))
    return min(1.0, s)


def later(obs, m):
    v = [max(dm(obs, 0, m, j, f, 1) for j in range(4)) for f in range(ROWS) if not dead(obs, 1, f)]
    return float(np.mean(v)) if v else 0.0


def classify(obs, x, y):
    rx, ry = risk(obs, x), risk(obs, y)
    ybest = max([dm(obs, 0, y, j, f, 1) for f in range(ROWS) if act(obs, 1, f) and not dead(obs, 1, f) for j in range(4)] or [0])
    A = rx >= .5 and ry <= .5 * rx and ry <= .4 and ybest >= .4
    alive = [m for m in range(ROWS) if not dead(obs, 0, m)]; lv = {m: later(obs, m) for m in alive}
    thr = max(.3, float(np.median(list(lv.values())))) if lv else .3
    B = (hp(obs, 0, x) <= .6 or rx >= .5) and lv.get(x, 0) >= thr
    return ("A+B" if A and B else "A" if A else "B" if B else "neither"), dict(risk_x=rx, risk_y=ry, y_best=ybest, hp_x=hp(obs, 0, x), later_x=lv.get(x, 0), later_thr=thr)


def position_obs(rec, net):
    g = T.Game(rec["ids"], rec["seed"], net.obs_kind, battle=T.replay(rec, net.obs_kind)); st = g.seats[0 if rec["side"] == "p1" else 1]
    return g, st


def own_row_of_slot(g, rec, k): return T.slot_info(g.b, rec["side"])[k][0]


def boot(x, n=4000, seed=0):
    x = np.asarray(x, float); r = np.random.default_rng(seed); m = r.choice(x, (n, len(x))).mean(1); return float(x.mean()), float(np.percentile(m, 2.5)), float(np.percentile(m, 97.5))


def summarize(recs, label, net):
    rows = []
    for rec in recs:
        if "confirm" not in rec: continue
        c = rec["confirm"]; row = dict(label=rec["best_label"], turn=rec["turn"], net=c["net"], net2=c["net2"], best=c["best"], gain=c["best"] - c["net"], null=c["net2"] - c["net"], s1_net=rec["stage1"]["net"], s1_best=max(v for k, v in rec["stage1"].items() if k != "net"))
        if label == "switch":
            try:
                g, st = position_obs(rec, net); obs = st.s.obs; lab = rec["best_label"]; k = int(lab.split("slot")[1][0]); y = int(lab.split("row")[1]); x = own_row_of_slot(g, rec, k)
                row["cls"], row["feat"] = classify(obs, x, y)
            except Exception as e: row["cls"] = f"error {type(e).__name__}"
        rows.append(row)
    if not rows: return dict(n=0), rows
    gain = np.array([r["gain"] for r in rows]); null = np.array([r["null"] for r in rows]); thr = float(np.percentile(np.abs(null), 95))
    # what a pure-noise 'best' would look like: gains of the same size in the null are expected in 5%
    out = dict(n=len(rows), mean_gain=boot(gain), mean_null=boot(null), noise_95th_abs=thr, share_gain_above_noise=float((gain > thr).mean()), share_null_above_noise=float((null > thr).mean()),
               share_gain_positive=float((gain > 0).mean()), share_null_positive=float((null > 0).mean()), mean_net_winrate=float(np.mean([r["net"] for r in rows])), mean_best_winrate=float(np.mean([r["best"] for r in rows])),
               mean_stage1_best_minus_net=float(np.mean([r["s1_best"] - r["s1_net"] for r in rows])))
    out["share_really_better_net_of_noise"] = max(0.0, out["share_gain_above_noise"] - out["share_null_above_noise"])
    if label == "switch":
        cl = {}
        for c in ("A", "B", "A+B", "neither"):
            rr = [r for r in rows if r.get("cls") == c]
            if rr:
                g_ = np.array([r["gain"] for r in rr]); n_ = np.array([r["null"] for r in rr])
                cl[c] = dict(n=len(rr), mean_gain=boot(g_), mean_null=boot(n_) if len(n_) > 1 else None, share_above_noise=float((g_ > thr).mean()), null_share_above_noise=float((n_ > thr).mean()), net_winrate=float(np.mean([r["net"] for r in rr])))
        out["by_class"] = cl
    return out, rows


def switch_prob(ck, recs, net_cache={}):
    net = C.load_net(ck); ps = []
    for rec in recs:
        try:
            g, st = position_obs(rec, net); o = torch.as_tensor(st.s.obs)[None]; m = torch.as_tensor(st.s.mask)[None]
            with torch.no_grad(): d, _ = net(o, m)
            pr = d.probs[0].numpy()[:T.SLOT * T.SLOT].reshape(T.SLOT, T.SLOT); sw = np.zeros(T.SLOT, bool); sw[T.SW0:T.SW1] = True
            ps.append(float(pr[sw].sum() + pr[~sw][:, sw].sum()))
        except Exception: pass
    return float(np.mean(ps)) if ps else None, len(ps)


if __name__ == "__main__":
    cs, cp, out_p = sys.argv[1:4]; net = C.load_net(str(W / "final_ema.pt"))
    rs = [json.loads(l) for l in open(cs)]; rp = [json.loads(l) for l in open(cp)] if os.path.exists(cp) else []
    res = dict(n_positions_switch=len(rs), skipped_switch=sum("skipped" in r for r in rs), n_positions_protect=len(rp), skipped_protect=sum("skipped" in r for r in rp))
    res["switch"], rows_s = summarize(rs, "switch", net); res["protect"], rows_p = summarize(rp, "protect", net)
    res["turn_hist_switch"] = np.bincount([min(r["turn"], 12) for r in rs]).tolist()
    pos = [r for r in rs if "skipped" not in r]
    res["switch_prob_on_the_same_positions"] = {}
    for name in ["stage1_ema"] + [f"eval_{i:02d}" for i in (1, 4, 8, 12, 16)] + ["final_ema"]:
        p = W / f"{name}.pt"
        if p.exists(): v, n = switch_prob(str(p), pos); res["switch_prob_on_the_same_positions"][name] = dict(mean_prob_mass_on_switch=v, n=n)
    Path(out_p).write_text(json.dumps(dict(summary=res, rows_switch=rows_s, rows_protect=rows_p), indent=1))
    print(json.dumps(res, indent=1))
