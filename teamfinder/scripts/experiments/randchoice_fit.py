"""Step 4a: fit a simple bring/lead scorer on half of the lab opponents (alternating index), test offline on the other half.

Bring: win rate of each of the 15 brings (120 games each) regressed on the current scorer's six terms (+ frag, minmem, sumoff), all centred within
the matchup; ridge, lambda picked by leave-one-matchup-out on the TRAIN half (criterion: win rate of the bring it picks). Lead: win rate of each
lead pair inside a bring (20 games) on lead_value, pair_avg, pair_frag, pair_cover, centred within (matchup, bring).
Writes data/runs/randchoice/fit.json (raw weights). Test opponents are never used for fitting or lambda choice."""
import itertools, json, math, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from teamfinder.regret import slug                                              # noqa: E402

D = Path("data/runs/randchoice")
feat = json.load(open(D / "features.json"))
FB6 = ["cover", "avg", "mega", "support", "synergy", "extra"]
FB9 = FB6 + ["frag", "minmem", "sumoff"]
FL = ["lead_value", "pair_avg", "pair_frag", "pair_cover"]


def sc(r):
    return 1.0 if r["winner"] == "a" else (0.5 if r["winner"] is None else 0.0)


def matchups():
    out = []
    for k, (key, t) in enumerate(feat.items()):
        team, opp = key.split("||")
        p = D / f"{slug(team)}__{slug(opp)}.jsonl"
        if not p.exists():
            continue
        rows = [json.loads(l) for l in p.open()]
        if len(rows) < 1800:
            continue
        names = t["names"]; idx = {n: i for i, n in enumerate(names)}
        br, op = {}, {}
        for r in rows:
            b = tuple(sorted(idx[x] for x in r["lead"] + r["back"])); l = tuple(sorted(idx[x] for x in r["lead"]))
            for d, kk in ((br, b), (op, (b, l))):
                a = d.setdefault(kk, [0.0, 0]); a[0] += sc(r); a[1] += 1
        out.append(dict(team=team, opp=opp, k=k, opp_idx=k % 12, t=t, br=br, op=op, n=len(rows), names=names))
    return out


def bring_xy(m, feats):
    keys = sorted(m["br"]); X = np.array([[m["t"]["subsets"][",".join(map(str, b))][f] for f in feats] for b in keys])
    y = np.array([m["br"][b][0] / m["br"][b][1] for b in keys])
    return keys, X - X.mean(0), y - y.mean(), y


def lead_xy(m):
    X, Y, K = [], [], []
    for b in sorted(m["br"]):
        ls = [l for (bb, l) in m["op"] if bb == b]
        x = np.array([[m["t"]["leads"][",".join(map(str, b)) + "|" + ",".join(map(str, l))][f] for f in FL] for l in ls])
        y = np.array([m["op"][(b, l)][0] / m["op"][(b, l)][1] for l in ls])
        X.append(x - x.mean(0)); Y.append(y - y.mean()); K += [(b, l) for l in ls]
    return K, np.vstack(X), np.concatenate(Y)


def ridge(X, y, lam, scale):
    Xs = X / scale
    w = np.linalg.solve(Xs.T @ Xs + lam * np.eye(X.shape[1]), Xs.T @ y)
    return w / scale


def fit_bring(train, feats, lam):
    xs, ys = zip(*[bring_xy(m, feats)[1:3] for m in train])
    X, y = np.vstack(xs), np.concatenate(ys)
    scale = X.std(0) + 1e-9
    return ridge(X, y, lam * len(y) / 1000, scale)


def pick_rate(m, feats, w):
    keys, X, _, y = bring_xy(m, feats)
    return y[int(np.argmax(X @ w))], keys[int(np.argmax(X @ w))]


def loo(train, feats, lam):
    tot = 0
    for i, m in enumerate(train):
        w = fit_bring(train[:i] + train[i + 1:], feats, lam)
        tot += pick_rate(m, feats, w)[0]
    return tot / len(train)


def main():
    ms = matchups(); print(len(ms), "complete matchups")
    ALL = len(sys.argv) > 1 and sys.argv[1] == "all"     # `all`: fit on every matchup (no held-out half), writes fit_all.json
    train = ms if ALL else [m for m in ms if m["opp_idx"] % 2 == 0]; test = [] if ALL else [m for m in ms if m["opp_idx"] % 2 == 1]
    print("train", len(train), "test", len(test))
    cur6 = np.ones(6)
    cands = {}
    for name, feats in (("fit6", FB6), ("fit9", FB9)):
        for lam in (0.1, 1.0, 10.0, 100.0):
            cands[(name, lam)] = loo(train, feats, lam)
    base_loo = np.mean([pick_rate(m, FB6, cur6)[0] for m in train])
    print(f"train leave-one-matchup-out win rate of the picked bring: current {base_loo:.4f}")
    for k, v in cands.items():
        print("  ", k, f"{v:.4f}")
    (best_name, best_lam) = max(cands, key=cands.get)
    feats = FB6 if best_name == "fit6" else FB9
    wb = fit_bring(train, feats, best_lam)
    print("chosen", best_name, best_lam, dict(zip(feats, np.round(wb, 3))))
    # lead
    xs = [lead_xy(m) for m in train]
    X, y = np.vstack([x[1] for x in xs]), np.concatenate([x[2] for x in xs])
    scale = X.std(0) + 1e-9
    lamsL = {lam: None for lam in (1.0, 10.0, 100.0)}
    def lead_loo(lam):
        tot = 0
        for i, m in enumerate(train):
            Xi = np.vstack([x[1] for j, x in enumerate(xs) if j != i]); yi = np.concatenate([x[2] for j, x in enumerate(xs) if j != i])
            w = ridge(Xi, yi, lam * len(yi) / 1000, Xi.std(0) + 1e-9)
            K, Xm, _ = xs[i]
            tot += lead_rate(m, K, Xm, w)
        return tot / len(train)
    def lead_rate(m, K, Xm, w):          # mean win rate of the lead each bring would pick (equal-weight over the 15 brings)
        s = Xm @ w; vals = []
        for b in sorted(m["br"]):
            ii = [i for i, (bb, l) in enumerate(K) if bb == b]
            j = max(ii, key=lambda i: s[i]); vals.append(m["op"][K[j]][0] / m["op"][K[j]][1])
        return float(np.mean(vals))
    cur_l = np.array([1.0, 0, 0, 0])
    base_l = np.mean([lead_rate(m, x[0], x[1], cur_l) for m, x in zip(train, xs)])
    resL = {lam: lead_loo(lam) for lam in lamsL}
    print(f"lead (train LOO) current {base_l:.4f}", {k: round(v, 4) for k, v in resL.items()})
    bl = max(resL, key=resL.get)
    wl = ridge(X, y, bl * len(y) / 1000, scale)
    print("lead weights", dict(zip(FL, np.round(wl, 3))), "lambda", bl)
    Path(D / ("fit_all.json" if ALL else "fit.json")).write_text(json.dumps({"bring_feats": feats, "bring_w": wb.tolist(), "lead_feats": FL, "lead_w": wl.tolist(),
                                                "bring_model": [best_name, best_lam], "lead_lambda": bl,
                                                "train_opps": sorted({m["opp"] for m in train}), "test_opps": sorted({m["opp"] for m in test})}, indent=1))
    if ALL:
        return
    # offline test on the held-out opponents
    rows = []
    for m in test:
        K, Xl, _ = lead_xy(m)
        keys, Xb, _, yb = bring_xy(m, FB6)
        cur_pick = tuple(sorted(m["t"]["pick"])); cur_bring = tuple(sorted(m["t"]["pick"]))
        pick = m["t"]["pick"]; cb = tuple(sorted(pick)); cl = tuple(sorted(pick[:2]))
        _, Xn, _, _ = bring_xy(m, feats)
        nb = keys[int(np.argmax(Xn @ wb))]
        def best_lead(b, w):
            ii = [i for i, (bb, l) in enumerate(K) if bb == b]
            return K[max(ii, key=lambda i: (Xl @ w)[i])][1]
        nl = best_lead(nb, wl); nl_c = best_lead(cb, wl)
        wr = lambda b, l: m["op"][(b, l)][0] / m["op"][(b, l)][1]
        brr = lambda b: m["br"][b][0] / m["br"][b][1]
        rows.append(dict(team=m["team"], opp=m["opp"], cur=wr(cb, cl), new=wr(nb, nl), cur_bring=brr(cb), new_bring=brr(nb),
                         cur_b_newlead=wr(cb, nl_c), same_bring=nb == cb, same_lead=nl == cl))
    for lab, a, b in (("full option (bring+lead)", "new", "cur"), ("bring only (bring-level rates, 120 games)", "new_bring", "cur_bring"),
                      ("current bring, fitted lead", "cur_b_newlead", "cur")):
        d = np.array([r[a] - r[b] for r in rows]) * 100
        print(f"offline test: {lab}: mean diff {d.mean():+.2f} points over {len(d)} held-out matchups (sd {d.std(ddof=1):.1f}, CI {d.mean() - 1.96 * d.std(ddof=1) / len(d) ** .5:+.1f}..{d.mean() + 1.96 * d.std(ddof=1) / len(d) ** .5:+.1f})")
    print("new picks differ from current in", sum(not r["same_bring"] for r in rows), "bring /", sum(not r["same_lead"] for r in rows), "lead of", len(rows))
    Path(D / "fit_offline.json").write_text(json.dumps(rows))


main()
