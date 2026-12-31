"""Why did voluntary switching die in stage (b) arm B? Evidence from the logs and checkpoints (pikapro venv, repo root; validation teams only).

  dbl_switch_death_b.py OUT.json [--decisions 40000]

1. A fixed set of decisions: Net 2 (sampled) plays itself on validation teams through the text channel (the training path); every decision input (observation, ids, memory, previous action, last-move results, mask),
   the Monte-Carlo return and the game's reward are kept.
2. Each checkpoint reads the same inputs: probability mass on voluntary switches (a switch for one slot while the other keeps a move) at positions where one is legal, the share of positions where the greedy
   choice is one, mean entropy, KL from Net 2, and (stage (b) nets) the value head's error against the Monte-Carlo return after a voluntary switch compared with after a plain turn.
3. Reward composition: from the games' rewards (result +-1 plus 0.1 x KO margin) the share of reward variance that comes from the KO margin, and whether games with a voluntary switch differ in result and margin."""
import json, os, sys, time
from pathlib import Path
os.environ.setdefault("PIKAPRO_USAGE", str(Path(__file__).resolve().parents[3] / "vendor/pikapro/work/usage/doubles_md_usage.txt"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np, torch
import dbl_pairs as P, stage_b_rollout as SB, net2_runtime as R

REPO = Path(__file__).resolve().parents[3]; W = REPO / "vendor/pikapro/work"; SLOT, SW0, SW1 = 47, 40, 46
torch.set_num_threads(6)


def gen(n_dec):
    net, _ = SB.load_b(str(W / "net2/stage_a.pt"), "cpu"); pool = {t["id"]: t["text"] for t in P.load_pool()}; texts = [pool[i] for i in SB.val_ids()]
    ro = SB.Rollout(net, torch.device("cpu"), texts, conc=96, view="real", seed=424242, shares=(1.0, 0, 0, 0), hide_ids=False)
    t0 = time.time(); tr = ro.run(n_dec); print(f"{len(tr)} trajectories, {sum(len(t['act']) for t in tr)} decisions, {time.time() - t0:.0f} s", flush=True); return tr


def vol_masks():
    j = np.arange(SLOT * SLOT); a0, a1 = j // SLOT, j % SLOT; sw = ((a0 >= SW0) & (a0 < SW1)) | ((a1 >= SW0) & (a1 < SW1)); hasm = (a0 < SW0) | (a1 < SW0)
    return sw & hasm                                          # joint choices that switch at least one slot while some slot keeps a move


def main():
    out = sys.argv[1]; n_dec = int(sys.argv[sys.argv.index("--decisions") + 1]) if "--decisions" in sys.argv else 40000
    tr = gen(n_dec); VM = vol_masks(); keys = ("x", "ids", "mem", "prev", "res", "mask", "act", "mc")
    D = {k: np.concatenate([t[k] for t in tr], 0) for k in keys}; N = len(D["act"]); traj_id = np.concatenate([np.full(len(t["act"]), i) for i, t in enumerate(tr)])
    mask = D["mask"].astype(bool); jm = mask[:, :SLOT * SLOT]; vol_legal = (jm & VM[None]).any(1)
    chosen_vol = np.array([bool(a < SLOT * SLOT and VM[a]) for a in D["act"]])
    # previous decision of the same trajectory was a voluntary switch?
    prev_vol = np.zeros(N, bool); prev_vol[1:] = chosen_vol[:-1]; prev_vol &= np.r_[False, traj_id[1:] == traj_id[:-1]]
    R_ = np.array([t["ret_game"] for t in tr]); result = np.where(R_ > 0.45, 1.0, np.where(R_ < -0.45, -1.0, 0.0)); margin = (R_ - result) / 0.1
    game_vol = np.array([bool(chosen_vol[traj_id == i].any()) for i in range(len(tr))])
    res = dict(n_decisions=int(N), n_trajectories=len(tr), voluntary_switch_legal_share=float(vol_legal.mean()), chosen_voluntary_switch_rate_net2_sampled=float(chosen_vol[vol_legal].mean()),
               switches_per_trajectory=float(chosen_vol.sum() / len(tr)))
    res["reward"] = dict(var_total=float(R_.var()), var_result=float(result.var()), var_margin_term=float((0.1 * margin).var()), share_of_variance_from_margin_term=float((0.1 * margin).var() / R_.var()),
                         margin_sd_kos=float(margin.std()), corr_result_margin=float(np.corrcoef(result, margin)[0, 1]), mean_result_games_with_vol_switch=float(result[game_vol].mean()) if game_vol.any() else None,
                         mean_result_games_without=float(result[~game_vol].mean()), mean_margin_with=float(margin[game_vol].mean()) if game_vol.any() else None, mean_margin_without=float(margin[~game_vol].mean()), n_games_with=int(game_vol.sum()), n_games_without=int((~game_vol).sum()))
    T = lambda z, dt=None: torch.as_tensor(z, dtype=dt)
    ckpts = [("Net 2 (start)", W / "net2/stage_a.pt")]
    dirs = (("failed run beta 20->2", "stage_b"), ("arm A beta 0.2", "stage_b_ab/arm_A"), ("arm B beta 0", "stage_b_ab/arm_B"))
    if "--dirs" in sys.argv: dirs = tuple((d, d) for d in sys.argv[sys.argv.index("--dirs") + 1].split(","))          # e.g. --dirs lam_test_95,lam_test_100 (folders under vendor/pikapro/work)
    for nm, d in dirs:
        for f in sorted((W / d).glob("pool/ckpt_*.pt")) + sorted((W / d).glob("eval_*.pt")):
            ckpts.append((f"{nm} {f.parent.name if f.parent.name == 'pool' else 'hourly'} {f.stem}", f))
    base_logp = None; rows = []
    for name, f in ckpts:
        net, ck = SB.load_b(str(f), "cpu"); P_ = []; V = []; ENT = []
        with torch.no_grad():
            for i in range(0, N, 2000):
                sl = slice(i, i + 2000); m = T(mask[sl]); m = m | ~m.any(-1, keepdim=True)
                dist, v, _ = net(T(D["x"][sl], torch.float32), T(D["ids"][sl], torch.long), T(D["mem"][sl], torch.float32), T(D["prev"][sl], torch.long), m, with_opp=True, res=T(D["res"][sl], torch.float32))
                P_.append(dist.probs.numpy()); V.append(v.numpy()); ENT.append(dist.entropy().numpy())
        pr = np.concatenate(P_); v = np.concatenate(V); ent = np.concatenate(ENT)
        if base_logp is None: base = pr.copy(); base_logp = True
        pj = pr[:, :SLOT * SLOT]; p_vol = (pj * VM[None]).sum(1); greedy = pr.argmax(1); greedy_vol = np.array([bool(a < SLOT * SLOT and VM[a]) for a in greedy])
        kl = float((pr * (np.log(pr + 1e-12) - np.log(base + 1e-12))).sum(1).mean())
        row = dict(name=name, update=ck.get("update"), p_vol_switch_mass=float(p_vol[vol_legal].mean()), greedy_vol_switch_share=float(greedy_vol[vol_legal].mean()), entropy=float(ent.mean()), kl_from_net2=kl)
        if getattr(net, "use_vmlp", False):
            tgt = D["mc"]; e = v - tgt
            row.update(value_rmse=float(np.sqrt((e ** 2).mean())), value_explained_var=float(1 - e.var() / tgt.var()), value_bias_after_vol_switch=float(e[prev_vol].mean()) if prev_vol.any() else None, value_bias_other=float(e[~prev_vol].mean()),
                       value_rmse_after_vol_switch=float(np.sqrt((e[prev_vol] ** 2).mean())) if prev_vol.any() else None, value_rmse_other=float(np.sqrt((e[~prev_vol] ** 2).mean())), n_after_vol_switch=int(prev_vol.sum()))
        rows.append(row); print(json.dumps({k: (round(v_, 4) if isinstance(v_, float) else v_) for k, v_ in row.items()}), flush=True)
    res["checkpoints"] = rows; Path(out).write_text(json.dumps(res, indent=1)); print("wrote", out)


if __name__ == "__main__":
    main()
