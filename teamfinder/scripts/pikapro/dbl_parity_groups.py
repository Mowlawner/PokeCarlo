"""Which inputs differ between live play and a log-built observation, and which of them matter (pikapro venv, repo root).

  dbl_parity_groups.py CHECKPOINT.pt PARITY.npz [--out FILE.json]

PARITY.npz is written by dbl_input_parity.py (the live inputs and the log-built inputs of the SAME positions). For every named input group (a block of observation columns, the identity
tokens, the memory summaries, the previous action, the legal-choice mask) it reports how often the group differs between the two, by how much (mean absolute difference over the cells that
differ) and how much the agreement of the net's top choice improves when ONLY that group is made to match (the log-built input with that one group copied from the live one)."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np, torch
import dbl_net2 as N, net2_runtime as R

B = 1688; MON_X = 375; ROWS12 = 12; MON_BASIC = 136
RICH0 = B; DMG0 = B + ROWS12 * MON_X; SPD0 = DMG0 + 576; TEAM0 = SPD0 + 12; FLD0 = TEAM0 + 32; IDS0 = 6819


def groups(n_cols):
    g = {}
    for who, rows in (("own", range(0, 6)), ("foe", range(6, 12))):
        for nm, lo, hi in (("alive/active/fainted", 0, 3), ("hp", 3, 4), ("status", 4, 10), ("boosts", 10, 17), ("types", 17, 35), ("gimmick", 35, 36), ("move known/power/type/category", 36, 136)):
            cols = []
            for r in rows:
                for c in range(lo, hi):
                    if nm.startswith("move"):
                        k = (c - 36) % 25                          # known, bp, type18, phys/spec/status, pp, disabled
                        if k in (23, 24): continue
                    cols.append(r * MON_BASIC + c)
            g[f"basic {who}: {nm}"] = cols
        g[f"basic {who}: move PP"] = [r * MON_BASIC + 36 + 25 * m + 23 for r in rows for m in range(4)]
        g[f"basic {who}: move disabled"] = [r * MON_BASIC + 36 + 25 * m + 24 for r in rows for m in range(4)]
    g["basic tail (side summaries, field, turn, request kind)"] = list(range(1632, B))
    for who, rows in (("own", range(0, 6)), ("foe", range(6, 12))):
        for nm, lo, hi in (("species/base stats/mega", 0, 16), ("speed range", 16, 18), ("ability flags", 18, 74), ("item flags", 74, 124), ("protect chain+turns active+choice lock", 124, 127), ("move descriptions", 127, 375)):
            g[f"rich {who}: {nm}"] = [RICH0 + r * MON_X + c for r in rows for c in range(lo, hi)]
    g["damage: own moves into foes"] = list(range(DMG0, DMG0 + 288)); g["damage: foe moves into own"] = list(range(DMG0 + 288, DMG0 + 576))
    g["speed order"] = list(range(SPD0, SPD0 + 12)); g["team summaries"] = list(range(TEAM0, TEAM0 + 32)); g["field effects"] = list(range(FLD0, IDS0))
    p = IDS0 + 84
    g["identity tokens"] = list(range(IDS0, IDS0 + 84)); g["RISK block"] = list(range(p, p + 24)); p += 24
    g["BENCH block"] = list(range(p, p + 120)); p += 120; g["LATER block"] = list(range(p, p + 84)); p += 84; g["PRIOR block (usage table)"] = list(range(p, n_cols))
    return g


def policy(net, dev, obs, mem, prev, mask, res=None):
    x, ids = R.split_ids(obs); T = lambda z, dt=None: torch.as_tensor(z, dtype=dt).to(dev); m = T(mask, torch.bool); m = m | ~m.any(-1, keepdim=True); out = []
    with torch.no_grad():
        for i in range(0, len(x), 2048):
            kw = dict(res=T(res[i:i + 2048], torch.float32)) if (res is not None and getattr(net, "use_res", False)) else {}
            d, v = net(T(x[i:i + 2048]), T(ids[i:i + 2048], torch.long), T(mem[i:i + 2048]), T(prev[i:i + 2048], torch.long), m[i:i + 2048], **kw); out.append(d.probs.cpu().numpy())
    return np.concatenate(out)


def main():
    ck, npz = sys.argv[1], sys.argv[2]; outf = sys.argv[sys.argv.index("--out") + 1] if "--out" in sys.argv else None
    dev = torch.device("cuda" if torch.cuda.is_available() else "cpu"); net = N.load_net2(ck, dev); Z = np.load(npz)
    L, Hh = Z["live"].astype(np.float32), Z["human"].astype(np.float32); lm, hm = Z["lmask"], Z["hmask"]; lmem, hmem = Z["lmem"].astype(np.float32), Z["hmem"].astype(np.float32); lp, hp = Z["lprev"], Z["hprev"]
    if "--not-padded" in sys.argv and "padded" in Z.files:
        keep = ~Z["padded"]; L, Hh, lm, hm, lmem, hmem, lp, hp = L[keep], Hh[keep], lm[keep], hm[keep], lmem[keep], hmem[keep], lp[keep], hp[keep]
    n = len(L); pl = policy(net, dev, L, lmem, lp, lm); top_l = pl.argmax(1)
    def agree(o, mem, prev, mask): p = policy(net, dev, o, mem, prev, mask); return float((p.argmax(1) == top_l).mean()), float(0.5 * np.abs(p - pl).sum(1).mean())
    base = agree(Hh, hmem, hp, hm); res = dict(decisions=n, baseline_top1=base[0], baseline_tv=base[1], groups={})
    print(f"{n} decisions; log-built vs live: top choice agrees {base[0]:.3f}, TV {base[1]:.3f}")
    G = groups(L.shape[1]); G["memory summaries (last two decisions)"] = None; G["previous action"] = None; G["legal-choice mask"] = None
    for name, cols in G.items():
        if cols is not None:
            cols = np.array(cols); d = np.abs(L[:, cols] - Hh[:, cols]) > 1e-2; frac_pos = float(d.any(1).mean())
            if frac_pos == 0 and not name.startswith("identity"): res["groups"][name] = dict(differs_in_positions=0.0); continue
            mean_abs = float(np.abs(L[:, cols] - Hh[:, cols])[d].mean()) if d.any() else 0.0
            H2 = Hh.copy(); H2[:, cols] = L[:, cols]; a = agree(H2, hmem, hp, hm)
            only = dict(differs_in_positions=frac_pos, cells_differing=float(d.mean()), mean_abs_diff_where_differs=mean_abs)
        elif name.startswith("memory"):
            dm = np.abs(lmem - hmem) > 1e-2; a = agree(Hh, lmem, hp, hm); only = dict(differs_in_positions=float(dm.any(1).mean()), cells_differing=float(dm.mean()), mean_abs_diff_where_differs=float(np.abs(lmem - hmem)[dm].mean()) if dm.any() else 0.0)
        elif name.startswith("previous"):
            a = agree(Hh, hmem, lp, hm); only = dict(differs_in_positions=float((lp != hp).any(1).mean()))
        else:
            a = agree(Hh, hmem, hp, lm); only = dict(differs_in_positions=float((lm != hm).any(1).mean()), mean_cells_differing=float((lm != hm).sum(1).mean()))
        only["top1_if_only_this_matched"] = a[0]; only["gain"] = a[0] - base[0]; only["tv_if_only_this_matched"] = a[1]; res["groups"][name] = only
    # all at once, and everything except groups that cannot be matched
    a = agree(L, lmem, lp, lm); res["all_matched_check"] = a[0]
    for k, v in sorted(res["groups"].items(), key=lambda kv: -kv[1].get("gain", 0)):
        if v.get("differs_in_positions", 0) > 0: print(f"{k:58s} differs in {v['differs_in_positions']:.3f} of positions  gain if matched alone {v.get('gain', 0):+.3f}  mean|diff| {v.get('mean_abs_diff_where_differs', 0):.3f}")
    if outf: Path(outf).write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
