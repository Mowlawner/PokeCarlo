"""Live inputs vs inputs built from a log, on the SAME positions (pikapro venv, repo root).

  dbl_input_parity.py CHECKPOINT.pt [--battles 60] [--out FILE.json]

A Net2 plays engine battles (both seats, sampled, own memory) and every decision's live observation (ChannelSession fed the player's own protocol view + the engine's request) is kept.
The finished battle's spectator log, plus its open team sheets, is then read the way a human log is (human_convert.run_player + the dataset's memory recipe). The two observations of
each decision are compared: which columns differ, whether the masks agree, and how far the net's policy moves when it reads one instead of the other."""
import json, os, sys, time
from pathlib import Path
os.environ.setdefault("PIKAPRO_USAGE", str(Path(__file__).resolve().parents[3] / "vendor/pikapro/work/usage/doubles_md_usage.txt"))
for _v in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "RAYON_NUM_THREADS"): os.environ.setdefault(_v, "1")
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np, torch
import pikapro, pikapro.rl as rl
import dbl_net2 as N, net2_runtime as R, dbl_pairs as P, dbl_common as C, dbl_playout as DP, human_convert as H, human_build_dataset as HB

SHEETS = []
KIND = {"teampreview": 0, "team_preview": 0, "preview": 0, "move": 1, "switch": 2, "force_switch": 2}


def play(net, dev, pairs, seed):
    """Plays one battle per pair; returns battles and, per (battle, side), the live decisions."""
    pool = {t["id"]: t["text"] for t in P.load_pool()}; rng = np.random.default_rng(seed)
    battles, seats = [], []
    for k, (a, b) in enumerate(pairs):
        ta, tb = pool[a], pool[b]; bt = pikapro.Battle(C.FORMAT, [ta, tb], int(rng.integers(1 << 30)), log=True); battles.append(bt); SHEETS.append(list(bt.open_team_sheets()))
        seats.append((DP.Seat(bt, 0, "richer", ta), DP.Seat(bt, 1, "richer", tb)))
    flat = [s for pr in seats for s in pr]; actor = R.Actor(net, len(flat), dev, seed=seed); rec = {(i, side): [] for i in range(len(battles)) for side in (0, 1)}
    guard = 0
    while not all(b.over for b in battles) and guard < 400:
        guard += 1; todo = [j for j, s in enumerate(flat) if s.needs()]
        if not todo: break
        obs = np.stack([flat[j].s.obs for j in todo]); mask = np.stack([flat[j].s.mask for j in todo])
        out_res = np.stack([flat[j].res for j in todo]); out = actor.act(np.array(todo), obs, mask, greedy=False, res=out_res)
        for t, j in enumerate(todo):
            s = flat[j]; kind = KIND.get(str(s.s.request_kind), 1)
            rec[(j // 2, j % 2)].append(dict(req=s.b.request_json(s.side), pa=None, res=out_res[t], obs=obs[t].copy(), mask=mask[t].copy(), kind=kind, mem=out["mem"][t].copy(), prev=out["prev"][t].copy(), a=int(out["a"][t]), turn=s.b.turn))
            s.act(int(out["a"][t]))
        for a, b in seats:
            if not a.b.over: a.sync(); b.sync()
        for j, s in enumerate(flat):
            if s.vis is not None: actor.mem.pa[j] = s.vis; s.vis = None             # view "human": the previous action as a log shows it
    return battles, rec


def human_lines(bt, idx):
    lines = list(bt.log("spectator")); sheets = SHEETS[idx]
    k = next((i for i, x in enumerate(lines) if x.startswith("|teampreview")), None)
    if k is None: return None
    return lines[:k] + list(sheets) + lines[k:]


def human_chain(lines, side, space, sheet=True):
    me = "p1" if side == 0 else "p2"; fac = lambda f, u: rl.ChannelSession(C.FORMAT, observation="richer", masks="joint", username=u)
    chain = list(H.run_player(lines, me, me, space, fac, C.FORMAT, sheet=sheet)); out = []; m1 = m2 = np.zeros(HB.MEM, np.float16); pa = np.full(2, -1, np.int64)
    for s in chain:
        out.append(dict(obs=np.asarray(s["obs"], np.float32), mask=np.asarray(s["mask"], bool), kind={"preview": 0, "move": 1, "replace": 2}[s["kind"]], mem=np.concatenate([m1, m2]).astype(np.float32), prev=pa.copy(), acts=s["acts"], turn=s["turn"], padded=bool(s.get("padded", False)), res=np.asarray(s["res"], np.int8)))
        m2, m1 = m1, HB.mem_of(s["obs"]); pa = np.asarray(s["acts"], np.int64) if s["kind"] != "preview" else np.full(2, -1, np.int64)
    return out


def policy(net, dev, obs, mem, prev, mask, res=None):
    x, ids = R.split_ids(obs); T = lambda z, dt=None: torch.as_tensor(z, dtype=dt).to(dev); m = T(mask, torch.bool); m = m | ~m.any(-1, keepdim=True)
    kw = dict(res=T(res, torch.float32)) if (res is not None and getattr(net, "use_res", False)) else {}
    with torch.no_grad(): d, v = net(T(x), T(ids, torch.long), T(mem), T(prev, torch.long), m, **kw)
    return d.probs.cpu().numpy(), v.cpu().numpy()


if __name__ == "__main__":
    SHEET = "--no-sheet" not in sys.argv
    ck = sys.argv[1]; nb = int(sys.argv[sys.argv.index("--battles") + 1]) if "--battles" in sys.argv else 60
    outf = sys.argv[sys.argv.index("--out") + 1] if "--out" in sys.argv else None
    dev = torch.device("cuda" if torch.cuda.is_available() else "cpu"); net = N.load_net2(ck, dev); pairs = P.pair_set("hourly")[:nb]
    bts, rec = play(net, dev, pairs, 4242); space = pikapro.ActionSpace("championsvgc")
    L, Hh = [], []; n_ok_b = 0; n_len_bad = 0; n_kind_bad = 0; no_lines = 0
    for i, bt in enumerate(bts):
        lines = human_lines(bt, i)
        if lines is None: no_lines += 1; continue
        for side in (0, 1):
            ch = human_chain(lines, side, space, sheet=SHEET); lv = rec[(i, side)]
            if len(ch) != len(lv): n_len_bad += 1
            ia = ib = 0                                           # pair decisions by (turn, kind); a decision only one side has is skipped
            while ia < len(lv) and ib < len(ch):
                a, b = lv[ia], ch[ib]
                if (a["turn"], a["kind"]) == (b["turn"], b["kind"]): L.append(a); Hh.append(b); ia += 1; ib += 1
                elif (a["turn"], a["kind"]) < (b["turn"], b["kind"]): ia += 1; n_kind_bad += 1
                else: ib += 1; n_kind_bad += 1
    n = len(L); print(f"battles {len(bts)}, aligned decisions {n}, length mismatches (per seat) {n_len_bad}, kind mismatch {n_kind_bad}, no preview line {no_lines}")
    lo = np.stack([a["obs"] for a in L]); ho = np.stack([b["obs"] for b in Hh]); diff = np.abs(lo - ho) > 1e-2
    colrate = diff.mean(0); mrate = np.mean([bool((a["mask"] != b["mask"]).any()) for a, b in zip(L, Hh)])
    # the net's reading of both
    pl, vl = policy(net, dev, lo, np.stack([a["mem"] for a in L]), np.stack([a["prev"] for a in L]), np.stack([a["mask"] for a in L]), np.stack([a["res"] for a in L]))
    ph, vh = policy(net, dev, ho, np.stack([b["mem"] for b in Hh]), np.stack([b["prev"] for b in Hh]), np.stack([b["mask"] for b in Hh]), np.stack([b["res"] for b in Hh]))
    tv = 0.5 * np.abs(pl - ph).sum(1); top = (pl.argmax(1) == ph.argmax(1))
    # live observation with the identity tokens zeroed vs human-built: is the id block the culprit?
    cols = np.flatnonzero(colrate > 0.05); res = dict(decisions=n, mask_differs=float(mrate), cols_differing_gt5pct=int(len(cols)), n_cols=int(lo.shape[1]), policy_tv_mean=float(tv.mean()), top1_agree=float(top.mean()), value_abs_diff=float(np.abs(vl - vh).mean()),
                                                   top_columns=[(int(c), round(float(colrate[c]), 3)) for c in np.argsort(-colrate)[:60]])
    # by kind
    kinds = np.array([a["kind"] for a in L]); res["padded_share"] = float(np.mean([b["padded"] for b in Hh])); pad = np.array([b["padded"] for b in Hh]); res["top1_agree_not_padded"] = float(top[~pad].mean()); res["top1_agree_padded"] = float(top[pad].mean()) if pad.any() else None; res["n_not_padded"] = int((~pad).sum())
    res["by_kind"] = {int(k): dict(n=int((kinds == k).sum()), top1_agree=float(top[kinds == k].mean()), tv=float(tv[kinds == k].mean())) for k in np.unique(kinds)}
    print(json.dumps({k: v for k, v in res.items() if k != "top_columns"}, indent=1)); print("top differing columns (index, rate):", res["top_columns"][:40])
    if outf: np.savez_compressed(outf.replace(".json", ".npz"), live=lo, human=ho, lmask=np.stack([a["mask"] for a in L]), hmask=np.stack([b["mask"] for b in Hh]), kind=kinds, turn=np.array([a["turn"] for a in L]), la=np.array([a["a"] for a in L]), padded=np.array([b["padded"] for b in Hh]), lres=np.stack([a["res"] for a in L]), hres=np.stack([b["res"] for b in Hh]), lreq=np.array([a["req"] for a in L]), lmem=np.stack([a["mem"] for a in L]), hmem=np.stack([b["mem"] for b in Hh]), lprev=np.stack([a["prev"] for a in L]), hprev=np.stack([b["prev"] for b in Hh])); Path(outf).write_text(json.dumps(res, indent=1))
