"""Label-count scaling for the teacher pilot, from the saved labels only (no games, no search).
Fixed validation shards (5% of the shards, never trained on, same for every size) choose the epoch (patience); the unseen-team labels (pilot_heldout)
report held-out loss/agreement. Agreement is also scored only where the search clearly prefers one move (best-vs-second score gap >= GAP).
Constant lr, so a run is short and the result doesn't depend on a time budget. Every epoch is saved."""
import argparse, glob, json, sys, time
from pathlib import Path
import numpy as np, torch
sys.path.insert(0, str(Path(__file__).parent))
import dbl_teacher_b as T
import stage_b_rollout as SB  # noqa

def shard_load(d):
    parts = []
    for f in sorted(glob.glob(str(Path(d) / "w*.npz"))):
        if f.endswith(".tmp.npz"): continue
        z = np.load(f); p = {k: z[k] for k in z.files}; p["shard"] = np.full(len(p["z"]), len(parts)); parts.append(p)
    return {k: np.concatenate([p[k] for p in parts], 0) for k in parts[0]}

def sub(L, idx): return {k: v[idx] for k, v in L.items()}

def gaps(L):
    v = np.where(L["cands"] >= 0, L["val"], -9.0); s = np.sort(v, 1); return s[:, -1] - s[:, -2]

@torch.no_grad()
def metrics(net, ref, L, dev, tau, gs=(0.0, 0.1, 0.2, 0.4)):
    net.eval(); n = len(L["z"]); kl = []; vl = []; top = []; g = gaps(L)
    for i in range(0, n, 1024):
        idx = np.arange(i, min(n, i + 1024)); x, ids, mem, prev, mask, res = T.batch_inputs(L, idx, dev); m = mask | ~mask.any(-1, keepdim=True)
        rp = ref(x, ids, mem, prev, m, with_opp=True, res=res)[0].probs; cands = torch.as_tensor(L["cands"][idx]).to(dev).long(); tg = T.targets(rp, cands, torch.as_tensor(L["val"][idx]).to(dev), tau)
        dist, value, _ = net(x, ids, mem, prev, m, with_opp=True, res=res); lp = torch.log_softmax(dist.logits, -1).masked_fill(~m, 0.0)
        kl.append((tg * (torch.log(tg.clamp_min(1e-12)) - lp)).sum(-1).cpu().numpy()); vl.append((0.5 * (value - torch.as_tensor(L["z"][idx]).to(dev)).pow(2)).cpu().numpy())
        a = dist.probs.argmax(-1).cpu().numpy()
        for k, j in enumerate(idx):
            c = L["cands"][j]; ok = c >= 0; top.append(int(a[k] == c[ok][int(np.argmax(L["val"][j][ok]))]))
    top = np.array(top); out = dict(kl=float(np.concatenate(kl).mean()), value_loss=float(np.concatenate(vl).mean()))
    for t in gs: s = g >= t; out[f"agree_gap{t}"] = float(top[s].mean()) if s.any() else None; out[f"n_gap{t}"] = int(s.sum())
    net.train(); return out

def run(a):
    dev = torch.device("cuda"); L = shard_load(a.labels); H = shard_load(a.heldout); rng = np.random.default_rng(a.seed)
    sh = np.unique(L["shard"]); rng.shuffle(sh); nv = max(2, int(0.05 * len(sh))); vsh, tsh = sh[:nv], sh[nv:]; V = sub(L, np.where(np.isin(L["shard"], vsh))[0])
    res = dict(heldout_labels=len(H["z"]), val_labels=len(V["z"]), runs={})
    ref, _ = SB.load_b(a.checkpoint, dev, vmlp=True); [q.requires_grad_(False) for q in ref.parameters()]
    res["winner_heldout"] = metrics(ref, ref, H, dev, a.tau); print("winner", json.dumps(res["winner_heldout"]), flush=True)
    for size in a.sizes:
        chosen = []; tot = 0
        for s in tsh:
            if tot >= size: break
            chosen.append(s); tot += int((L["shard"] == s).sum())
        Tr = sub(L, np.where(np.isin(L["shard"], chosen))[0]); n = len(Tr["z"]); out = Path(a.out) / f"n{size}"; out.mkdir(parents=True, exist_ok=True)
        net, ck = SB.load_b(a.checkpoint, dev, vmlp=True); net.train(); opt = torch.optim.AdamW(net.parameters(), lr=a.lr, weight_decay=0.0); best = (1e9, 0, None); t0 = time.time(); log = []; bad = 0; ep = 0
        while ep < a.max_epochs and bad < a.patience:
            ep += 1; perm = rng.permutation(n)
            for i in range(0, len(perm) - a.batch + 1, a.batch):
                idx = perm[i:i + a.batch]; x, ids, mem, prev, mask, r = T.batch_inputs(Tr, idx, dev); m = mask | ~mask.any(-1, keepdim=True)
                with torch.no_grad(): rp = ref(x, ids, mem, prev, m, with_opp=True, res=r)[0].probs
                tg = T.targets(rp, torch.as_tensor(Tr["cands"][idx]).to(dev).long(), torch.as_tensor(Tr["val"][idx]).to(dev), a.tau)
                dist, value, _ = net(x, ids, mem, prev, m, with_opp=True, res=r); lp = torch.log_softmax(dist.logits, -1).masked_fill(~m, 0.0)
                loss = -(tg * lp).sum(-1).mean() + 0.25 * 0.5 * (value - torch.as_tensor(Tr["z"][idx]).to(dev)).pow(2).mean()
                opt.zero_grad(); loss.backward(); torch.nn.utils.clip_grad_norm_(net.parameters(), 1.0); opt.step()
            mv = metrics(net, ref, V, dev, a.tau, gs=(0.0,)); log.append(dict(epoch=ep, val_kl=mv["kl"], min=(time.time() - t0) / 60))
            torch.save({"model": net.state_dict(), "obs_size": ck["obs_size"], "args": {**ck.get("args", {}), "tag": f"scale n{size} epoch {ep}"}, "update": ck.get("update")}, out / f"epoch_{ep:03d}.pt")
            if mv["kl"] < best[0] - 1e-4: best = (mv["kl"], ep, {k: v.clone() for k, v in net.state_dict().items()}); bad = 0
            else: bad += 1
        net.load_state_dict(best[2]); torch.save({"model": best[2], "obs_size": ck["obs_size"], "args": {**ck.get("args", {}), "tag": f"scale n{size} best"}, "update": ck.get("update")}, out / "best_val_kl.pt")
        r_ = dict(train_labels=n, best_epoch=best[1], epochs_run=ep, minutes=(time.time() - t0) / 60, val_kl=best[0], heldout=metrics(net, ref, H, dev, a.tau)); res["runs"][str(size)] = r_; print(size, json.dumps(r_), flush=True)
        (Path(a.out) / "scale.json").write_text(json.dumps(res, indent=1))

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("out"); ap.add_argument("--checkpoint", required=True); ap.add_argument("--labels", required=True); ap.add_argument("--heldout", required=True)
    ap.add_argument("--sizes", type=int, nargs="+", default=[10000, 20000, 40000, 79306]); ap.add_argument("--tau", type=float, default=0.1); ap.add_argument("--lr", type=float, default=5e-5)
    ap.add_argument("--batch", type=int, default=512); ap.add_argument("--patience", type=int, default=6); ap.add_argument("--max-epochs", type=int, default=120); ap.add_argument("--seed", type=int, default=1)
    run(ap.parse_args())
