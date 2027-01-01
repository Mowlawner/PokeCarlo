"""Switch / repeated-Protect playout test for a stage (b) Net2 (memory, res input, value head), pikapro venv, repo root. Validation teams only (never the final-test split).

  dbl_probe_b.py run OUT.jsonl --checkpoint WINNER.pt --kind switch|protect --n 300 --workers 10 --seed 1 [--m1 16 --m2 64]

Each worker plays greedy winner-vs-winner games (validation pairs, both orientations) and, at a random decision, takes a position (switch: a voluntary switch is legal; protect: the greedy choice repeats Protect with a Pokemon that
Protected last turn). A position is a forked engine battle plus the memory (last two observations, previous action) and the last-move-result window of both seats, so every rollout continues exactly as the original game
would have, with no replay. Alternatives, as in dbl_switch_test.py: switch kind = for each (slot, bench Pokemon) the most likely joint choice that switches exactly that slot and keeps a move for the other; protect kind =
the net's best choice whose Protect slot is not Protect-like. Each alternative and the net's own greedy choice are forced for the first turn, then continued by a PILOT on both seats:
  W  the winner itself (greedy, as it is evaluated),
  H  Net 2 (the human-imitation net, sampling: it switches about 1.3x per game as humans do), the "pilot that does switch",
  Wh the winner as the mover's pilot against simple_heuristics on the other seat (an opponent from the training mix).
STAGE 1 scores every label with --m1 rollouts; the best alternative by stage 1 is then CONFIRMED on fresh rollouts (--m2) next to the net's choice twice (null control), so the winner's curse of the max does not
inflate the gain. Also saved: the winner's probabilities (mass on voluntary switches), its value at the position and at the mover's next move decision after each forced label (value calibration)."""
import argparse, json, os, sys, time
for _v in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "RAYON_NUM_THREADS", "OPENBLAS_NUM_THREADS"): os.environ.setdefault(_v, "1")
from pathlib import Path
import numpy as np, torch
sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault("PIKAPRO_USAGE", str(Path(__file__).resolve().parents[3] / "vendor/pikapro/work/usage/doubles_md_usage.txt"))
import pikapro
import dbl_common as C, dbl_pairs as P, dbl_playout as D, net2_runtime as R, stage_b_rollout as SB, dbl_switch_test as T

SLOT, SW0, SW1 = T.SLOT, T.SW0, T.SW1
REPO = Path(__file__).resolve().parents[3]
NET2 = str(REPO / "vendor/pikapro/work/net2/stage_a.pt")


class Pilot:
    """A Net2 acting for one seat of n battles (own memory rows). forced: {row: joint idx}. Returns actions, values, probabilities."""
    def __init__(self, net, n, greedy, seed):
        self.net, self.mem, self.greedy = net, R.Mem(n), greedy; self.dev = next(net.parameters()).device; self.gen = torch.Generator().manual_seed(seed)

    def peek(self, rows, obs, mask, res, with_opp=False):
        """probabilities and value of the net at these inputs, without touching the memory. with_opp: also its predicted distribution of the opponent's two slot choices [B, 2, 47] (its own prediction from its own inputs)."""
        x, ids = R.split_ids(obs); mem, prev = self.mem.inputs(rows); Tt = lambda z, dtype=None: torch.as_tensor(z, dtype=dtype).to(self.dev); m = Tt(mask, dtype=torch.bool); m = m | ~m.any(-1, keepdim=True)
        with torch.no_grad(): dist, value, ol = self.net(Tt(x), Tt(ids, dtype=torch.long), Tt(mem), Tt(prev, dtype=torch.long), m, with_opp=True, res=Tt(res, dtype=torch.float32))
        return (dist.probs.cpu().numpy(), value.cpu().numpy(), torch.softmax(ol, -1).cpu().numpy()) if with_opp else (dist.probs.cpu().numpy(), value.cpu().numpy())

    def commit(self, rows, obs, a):
        self.mem.commit(rows, obs, a)

    def act(self, rows, obs, mask, res, forced=None, want_probs=False):
        x, ids = R.split_ids(obs); mem, prev = self.mem.inputs(rows); Tt = lambda z, dtype=None: torch.as_tensor(z, dtype=dtype).to(self.dev)
        m = Tt(mask, dtype=torch.bool); m = m | ~m.any(-1, keepdim=True)
        with torch.no_grad():
            dist, value, _ = self.net(Tt(x), Tt(ids, dtype=torch.long), Tt(mem), Tt(prev, dtype=torch.long), m, with_opp=True, res=Tt(res, dtype=torch.float32))
            pc = dist.probs.cpu(); a = (pc.argmax(-1) if self.greedy else torch.multinomial(pc, 1, generator=self.gen)[:, 0]).numpy().copy()
        if forced:
            for i, r in enumerate(rows):
                if int(r) in forced: a[i] = forced[int(r)]
        self.mem.commit(rows, obs, a)
        return a, value.cpu().numpy(), (pc.numpy() if want_probs else None)


def snap_mem(p, row):
    return (p.mem.m1[row].copy(), p.mem.m2[row].copy(), p.mem.pa[row].copy())


def set_mem(p, row, s):
    p.mem.m1[row], p.mem.m2[row], p.mem.pa[row] = s


def rollouts(snap, labels, m, seed, cfg, W, H, v1_only=False):
    """labels: [(name, joint idx or None)]. Returns {name: dict(score=mean, v1=mean next-decision value or nan)}. The mover's first choice is the forced label; None = the winner's own greedy choice (idx given by snap)."""
    me = snap["side"]; rng = np.random.default_rng(seed); games = []
    bases = snap.get("bases") or [(snap["base"], snap["teams"], snap["win"])]             # "bases": several sampled worlds [(battle, (team0, team1), (win0, win1))] (the open-sheet lookahead); m games per label and world
    for name, idx in labels:
        for bb, tt, ww in bases:
          for _ in range(m):
            b = bb.fork(int(rng.integers(1 << 30)))
            seats = [D.Seat(b, 0, "richer", tt[0], view="real"), D.Seat(b, 1, "richer", tt[1], view="real")]
            for k in (0, 1): seats[k].win_lines = list(ww[k])
            g_ = dict(b=b, seats=seats, name=name, idx=idx, forced=False, v1=None, seed=int(rng.integers(1 << 30)), ofirst=False, oidx=None)
            if cfg == "Wo":        # blind reply: the opponent's first choice is drawn from the mover's OWN opponent-prediction head (slot choices independently), not from a net that sees the opponent's private view
                po = snap["opp_p"]; g_["oidx"] = int(rng.choice(po.shape[1], p=po[0] / po[0].sum())) * SLOT + int(rng.choice(po.shape[1], p=po[1] / po[1].sum()))
            games.append(g_)
    n = len(games); net_p = (H, False) if cfg == "H" else (W, True); pilots = [Pilot(net_p[0], n, (not (cfg == "H")) and not (cfg in ("Ws", "Wo") and k != me), seed + 1 + k) for k in (0, 1)]       # Ws: the other seat is the winner SAMPLING (an opponent model that is not the real opponent)
    for i in range(n):
        for k in (0, 1): set_mem(pilots[k], i, snap["mem"][k])
    rounds = 0
    while rounds < 400:
        if v1_only and all(g["b"].over or g["v1"] is not None for g in games): break              # one-turn lookahead: stop once the mover has reached its next move decision
        rounds += 1; asked = [[], []]
        for i, g in enumerate(games):
            if g["b"].over or g["b"].turn > 100: continue
            for k in (0, 1):
                if g["seats"][k].needs(): asked[k].append(i)
        if not asked[0] and not asked[1]: break
        acts = {}
        for k in (0, 1):
            if not asked[k]: continue
            if cfg == "Wh" and k != me:                                                  # the other seat plays simple_heuristics
                for i in asked[k]: games[i]["seats"][k].act(games[i]["seats"][k].s.choose_builtin("simple_heuristics", games[i]["seed"] + rounds))
                continue
            rows = np.array(asked[k]); obs = np.stack([games[i]["seats"][k].s.obs for i in rows]); mask = np.stack([games[i]["seats"][k].s.mask for i in rows]); res = np.stack([games[i]["seats"][k].res for i in rows])
            forced = {int(i): games[i]["idx"] for i in rows if k == me and not games[i]["forced"] and games[i]["idx"] is not None}
            if cfg == "Wo" and k != me:
                for i in rows:
                    g = games[int(i)]
                    if not g["ofirst"]:
                        g["ofirst"] = True
                        if g["seats"][k].s.mask[g["oidx"]]: forced[int(i)] = g["oidx"]
            a, v, _ = pilots[k].act(rows, obs, mask, res, forced=forced)
            for t, i in enumerate(rows):
                g = games[i]
                if k == me:
                    if not g["forced"]: g["forced"] = True
                    elif g["v1"] is None and str(g["seats"][k].s.request_kind) == "move": g["v1"] = float(v[t])
                acts[(i, k)] = int(a[t])
        for (i, k), a in acts.items(): games[i]["seats"][k].act(a)
        for g in games:
            if not g["b"].over and g["b"].turn <= 100:
                for s_ in g["seats"]: s_.sync()
    out = {}
    for name, _ in labels:
        sc = []; v1 = []
        for g in games:
            if g["name"] != name: continue
            w = g["b"].winner; sc.append(.5 if (w is None or not g["b"].over) else float(w == me))
            if g["v1"] is not None: v1.append(g["v1"])
        out[name] = dict(score=float(np.mean(sc)), v1=float(np.mean(v1)) if v1 else None, n_v1=len(v1))
        if v1_only: out[name]["val"] = float(np.mean([g["v1"] if g["v1"] is not None else (2 * (0.5 if (g["b"].winner is None or not g["b"].over) else float(g["b"].winner == me)) - 1) for g in games if g["name"] == name]))
    return out


def alts_for(kind, b, side_s, pr, mk):
    j = np.flatnonzero(mk[:SLOT * SLOT]); a0, a1 = j // SLOT, j % SLOT; pj = pr[j]; best = int(j[np.argmax(pj)]); A = T.decode(best); alts = []
    if kind == "switch":
        seen = {}
        for ji, x0, x1, p in zip(j, a0, a1, pj):
            for k, (xs, xo) in enumerate(((x0, x1), (x1, x0))):
                if T.is_switch(xs) and xo < SW0:
                    key = (k, int(xs))
                    if key not in seen or p > seen[key][1]: seen[key] = (int(ji), float(p))
        alts = [(f"switch slot{k} -> row{r - SW0}", ji) for (k, r), (ji, _) in sorted(seen.items())]
    else:
        info = T.slot_info(b, side_s); ps = T.protect_slots(b, side_s, best)
        for k in ps:
            ok = lambda x0, x1: ((x0, x1)[k] < SW0 and (x0, x1)[k] // 10 < len(info[k][1]) and info[k][1][(x0, x1)[k] // 10] not in T.PROTECT_IDS)
            cand = [(float(p), int(ji)) for ji, x0, x1, p in zip(j, a0, a1, pj) if ok(x0, x1) and (x0, x1)[1 - k] == A[1 - k]]
            if not cand: cand = [(float(p), int(ji)) for ji, x0, x1, p in zip(j, a0, a1, pj) if ok(x0, x1)]
            if cand: alts.append((f"no-protect slot{k}", max(cand)[1]))
    psw = float(sum(pr[ji] for ji, x0, x1 in zip(j, a0, a1) if (T.is_switch(x0) or T.is_switch(x1)) and (x0 < SW0 or x1 < SW0)))
    return best, alts, float(pr[best]), psw


def evaluate(snap, W, H, m1, m2, seed, cfgs=("W", "H", "Wh")):
    res = dict(kind=snap["kind"], turn=snap["turn"], side=snap["side"], ids=snap["ids"], p_net=snap["p_net"], p_switch=snap["p_switch"], v0=snap["v0"], alts=[a for a, _ in snap["alts"]], cfg={})
    labs = [("net", snap["net"])] + snap["alts"]
    for ci, cfg in enumerate(cfgs):
        s1 = rollouts(snap, labs, m1, seed + 100 * ci, cfg, W, H); best = max([a for a, _ in snap["alts"]], key=lambda a: s1[a]["score"]); bi = dict(snap["alts"])[best]
        cf = rollouts(snap, [("net", snap["net"]), ("net2", snap["net"]), ("best", bi)], m2, seed + 100 * ci + 50, cfg, W, H)
        res["cfg"][cfg] = dict(stage1={k: v for k, v in s1.items()}, best=best, best_idx=int(bi), confirm=cf)
    return res


def worker(args):
    wid, kind, n_target, seed, ck, m1, m2, cfgs = args
    torch.set_num_threads(1); W, _ = SB.load_b(ck, "cpu"); H, _ = SB.load_b(NET2, "cpu"); rng = np.random.default_rng(seed); pairs = SB.val_pairs(); pool = {t["id"]: t["text"] for t in P.load_pool()}
    out = []; NG = 12; t0 = time.time()
    while len(out) < n_target:
        games = []
        for _ in range(NG):
            ia, ib = pairs[int(rng.integers(len(pairs)))]
            if rng.random() < .5: ia, ib = ib, ia
            ta, tb = pool[ia], pool[ib]; b = pikapro.Battle(D.FMT, [ta, tb], int(rng.integers(1 << 30)), log=True)
            games.append(dict(b=b, ids=(ia, ib), teams=(ta, tb), seats=[D.Seat(b, 0, "richer", ta, view="real"), D.Seat(b, 1, "richer", tb, view="real")], stored=False, prot=set(), nl=b.event_count))
        pil = [Pilot(W, NG, True, seed + 1), Pilot(W, NG, True, seed + 2)]; todo_eval = []; rounds = 0
        while len(out) + len(todo_eval) < n_target + 8 and rounds < 400:
            rounds += 1; asked = [[], []]
            for i, g in enumerate(games):
                if g["b"].over: continue
                for k in (0, 1):
                    if g["seats"][k].needs(): asked[k].append(i)
            if not asked[0] and not asked[1]: break
            acts = {}; snaps = {}; pre = [{int(i): snap_mem(pil[k], i) for i in range(NG)} for k in (0, 1)]       # memory of both seats before this round's commits
            for k in (0, 1):
                if not asked[k]: continue
                rows = np.array(asked[k]); obs = np.stack([games[i]["seats"][k].s.obs for i in rows]); mask = np.stack([games[i]["seats"][k].s.mask for i in rows]); res = np.stack([games[i]["seats"][k].res for i in rows])
                a, v, pr = pil[k].act(rows, obs, mask, res, want_probs=True)
                for t, i in enumerate(rows):
                    g = games[i]; acts[(i, k)] = int(a[t])
                    if g["stored"] or g["b"].turn < 1 or str(g["seats"][k].s.request_kind) != "move" or len(todo_eval) + len(out) >= n_target + 8: continue
                    side_s = f"p{k + 1}"; best, alts, p_net, psw = alts_for(kind, g["b"], side_s, pr[t], mask[t])
                    take = False
                    if kind == "switch": take = bool(alts) and rng.random() < .07
                    else:
                        ps = T.protect_slots(g["b"], side_s, int(best)) if best < SLOT * SLOT else []
                        take = bool(alts) and any((g["b"].turn - 1, side_s, kk) in g["prot"] for kk in ps) and rng.random() < .5
                    if take:
                        g["stored"] = True; k_other = 1 - k
                        snaps[(i, k)] = dict(kind=kind, turn=g["b"].turn, side=k, ids=g["ids"], teams=g["teams"], net=int(best), alts=alts, p_net=p_net, p_switch=psw, v0=float(v[t]), win=[list(g["seats"][0].win_lines), list(g["seats"][1].win_lines)],
                                             mem=[pre[0][int(i)], pre[1][int(i)]], base=g["b"].fork(int(rng.integers(1 << 30))))
            for (i, k), a in acts.items(): games[i]["seats"][k].act(a)
            for (i, k), s_ in snaps.items(): todo_eval.append((i, k, s_))
            for g in games:
                if g["b"].over: continue
                for s_ in g["seats"]: s_.sync()
                lines = g["b"].log(0, start=g["nl"]); g["nl"] = g["b"].event_count
                for l in lines:
                    p = l.split("|")
                    if len(p) > 3 and p[1] == "move" and p[3].replace(" ", "").replace("'", "").lower() in T.PROTECT_IDS: g["prot"].add((g["b"].turn - 1, p[2][:2], 0 if p[2][2] == "a" else 1))
            if len(out) + len(todo_eval) >= n_target + 8: break
        for i, k, s_ in todo_eval[: n_target - len(out)]:
            try: out.append(evaluate(s_, W, H, m1, m2, seed * 7 + len(out), cfgs))
            except Exception as e: out.append(dict(skipped=f"{type(e).__name__}: {e}"))
        print(f"worker {wid}: {len(out)}/{n_target} positions, {time.time() - t0:.0f} s", flush=True)
    return out[:n_target]


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("cmd"); ap.add_argument("out"); ap.add_argument("--checkpoint", required=True); ap.add_argument("--kind", default="switch"); ap.add_argument("--n", type=int, default=300)
    ap.add_argument("--workers", type=int, default=10); ap.add_argument("--seed", type=int, default=1); ap.add_argument("--m1", type=int, default=16); ap.add_argument("--m2", type=int, default=64); ap.add_argument("--cfgs", default="W,H,Wh")
    a = ap.parse_args(); t0 = time.time(); per = -(-a.n // a.workers)
    import multiprocessing as mp
    with mp.get_context("spawn").Pool(a.workers) as p:
        res = [x for part in p.imap_unordered(worker, [(w, a.kind, per, a.seed * 1000 + w, a.checkpoint, a.m1, a.m2, tuple(a.cfgs.split(","))) for w in range(a.workers)]) for x in part]
    Path(a.out).write_text("\n".join(json.dumps(r) for r in res) + "\n", encoding="utf-8"); print("done", len(res), "positions", round(time.time() - t0), "s")


if __name__ == "__main__":
    main()
