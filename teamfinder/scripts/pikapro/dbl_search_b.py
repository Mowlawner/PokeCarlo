"""One-turn lookahead with the value head, an UPPER BOUND test (pikapro venv, repo root; validation teams only).

  dbl_search_b.py WINNER.pt OUT.json [--games 2] [--workers 11] [--k 4] [--replies 3] [--seed 31]

The searcher is the winner net (greedy) on seat 0 against the engine's simple_heuristics, on the 100 validation pairs, both orientations, `games` games each. At every move decision it takes the net's top K joint
choices plus its two likeliest voluntary switches, forks the real battle for each choice and each of `replies` opponent replies (simple_heuristics with different seeds), plays the one turn, and scores the choice by the
winner's own value head at its next move decision (the outcome, +-1, if the game ended); the best mean wins. Team preview and forced replacements are the net's own choice.
It is NOT a legitimate imperfect-information search: the forks carry the true hidden state (the opponent's real moves, items, bring) and the replies come from the real opponent policy. It measures the headroom: if even
this does not beat the plain net, a legitimate search (which has less information) cannot either. The plain net plays the same jobs (same battle seeds) through dbl_seat_eval.play."""
import argparse, json, os, sys, time
for _v in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "RAYON_NUM_THREADS", "OPENBLAS_NUM_THREADS"): os.environ.setdefault(_v, "1")
from pathlib import Path
import numpy as np, torch
sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault("PIKAPRO_USAGE", str(Path(__file__).resolve().parents[3] / "vendor/pikapro/work/usage/doubles_md_usage.txt"))
import pikapro
import dbl_pairs as P, dbl_playout as D, stage_b_rollout as SB, dbl_probe_b as PB, dbl_switch_test as T, dbl_seat_eval as DS

SLOT, SW0 = T.SLOT, T.SW0
DEV = os.environ.get("SEARCH_DEVICE", "cpu")             # SEARCH_DEVICE=cuda: the net forward passes are 87% of the search time


def play_one(W, job, seed, K, Rn, searcher=True, model="Wh"):
    pi, swap, g, ta, tb = job; bs = int(np.random.default_rng([seed, pi, swap, g]).integers(1 << 30)); bt = pikapro.Battle(D.FMT, [ta, tb], bs, log=True)
    seats = [D.Seat(bt, 0, "richer", ta, view="real"), D.Seat(bt, 1, "richer", tb, view="real")]; pil = PB.Pilot(W, 1, True, seed); rounds = 0; n_search = 0; n_changed = 0; t_search = 0.0; rng = np.random.default_rng(bs)
    while not bt.over and bt.turn <= 100 and rounds < 400:
        rounds += 1
        if seats[0].needs():
            obs = seats[0].s.obs[None]; mask = seats[0].s.mask[None]; res = seats[0].res[None]; pr, v = pil.peek(np.array([0]), obs, mask, res); pr = pr[0]; chosen = int(pr.argmax())
            if searcher and str(seats[0].s.request_kind) == "move" and mask[0, :SLOT * SLOT].any():
                j = np.flatnonzero(mask[0, :SLOT * SLOT]); top = [int(i) for i in j[np.argsort(-pr[j])][:K]]
                try: _, alts, _, _ = PB.alts_for("switch", bt, "p1", pr, mask[0]); sw = [i for _, i in sorted(alts, key=lambda a: -pr[a[1]])[:2]]
                except Exception: sw = []
                cands = list(dict.fromkeys(top + sw))
                if len(cands) > 1:
                    t0 = time.time(); snap = dict(base=bt.fork(int(rng.integers(1 << 30))), side=0, teams=(ta, tb), win=[list(seats[0].win_lines), list(seats[1].win_lines)], mem=[PB.snap_mem(pil, 0), PB.snap_mem(pil, 0)], turn=bt.turn)
                    if model == "Wo": snap["opp_p"] = pil.peek(np.array([0]), obs, mask, res, with_opp=True)[2][0]
                    sc = PB.rollouts(snap, [(str(c), c) for c in cands], Rn, int(rng.integers(1 << 30)), model, W, None, v1_only=True); best = max(cands, key=lambda c: (sc[str(c)]["val"], c == chosen))
                    t_search += time.time() - t0; n_search += 1; n_changed += int(best != chosen); chosen = best
            pil.commit(np.array([0]), obs, np.array([chosen])); seats[0].act(chosen)
        if seats[1].needs(): seats[1].act(seats[1].s.choose_builtin("simple_heuristics", bs + rounds))
        if not bt.over and bt.turn <= 100:
            for s_ in seats: s_.sync()
    w = bt.winner; st = DS.game_stats(list(bt.log("spectator")))
    return dict(pair=pi, swap=swap, g=g, win=(0.5 if (w is None or not bt.over) else float(w == 0)), vol_switches=st["vol_switches"], n_search=n_search, n_changed=n_changed, search_seconds=t_search, turns=bt.turn)


def worker(args):
    wid, ck, jobs, seed, K, Rn, searcher, model = args; torch.set_num_threads(1); W, _ = SB.load_b(ck, DEV); out = []
    for k, job in enumerate(jobs):
        try: out.append(play_one(W, job, seed, K, Rn, searcher, model))
        except Exception as e: out.append(dict(pair=job[0], swap=job[1], g=job[2], error=f"{type(e).__name__}: {e}"))
        if k % 5 == 0: print(f"worker {wid}: {k + 1}/{len(jobs)}", flush=True)
    return out


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("ck"); ap.add_argument("out"); ap.add_argument("--games", type=int, default=2); ap.add_argument("--workers", type=int, default=11); ap.add_argument("--k", type=int, default=4)
    ap.add_argument("--replies", type=int, default=3); ap.add_argument("--seed", type=int, default=31); ap.add_argument("--pairs", type=int, default=100); ap.add_argument("--model", default="Wh", help="opponent reply model in the lookahead: Wh = the real opponent policy (simple_heuristics), Ws = the winner net sampling (not the real opponent), Wo = the opponent's first choice drawn from the searcher's own opponent-prediction head (no access to the opponent's private view)"); a = ap.parse_args()
    pairs = SB.val_pairs()[:a.pairs]; pool = {t["id"]: t["text"] for t in P.load_pool()}; jobs = []
    for pi, (x, y) in enumerate(pairs):
        for swap in (0, 1):
            ta, tb = (pool[x], pool[y]) if swap == 0 else (pool[y], pool[x])
            for g in range(a.games): jobs.append((pi, swap, g, ta, tb))
    import multiprocessing as mp; t0 = time.time(); res = {}
    for name, searcher in (("search", True), ("plain", False)):
        with mp.get_context("spawn").Pool(a.workers) as p:
            rows = [r for part in p.imap_unordered(worker, [(w, a.ck, jobs[w::a.workers], a.seed, a.k, a.replies, searcher, a.model) for w in range(a.workers)]) for r in part]
        res[name] = rows; print(name, len(rows), "games", round(time.time() - t0), "s", flush=True)
    def per_pair(rows):
        d = {}
        for r in rows:
            if "error" in r: continue
            d.setdefault(r["pair"], []).append(r["win"])
        return d
    ps, pp = per_pair(res["search"]), per_pair(res["plain"]); ks = sorted(set(ps) & set(pp)); xs = np.array([np.mean(ps[k]) for k in ks]); yp = np.array([np.mean(pp[k]) for k in ks])
    summ = dict(search=P.pair_stats(xs), plain=P.pair_stats(yp), paired=P.pair_stats(xs - yp), pairs=len(ks), games_search=len(res["search"]), errors=sum("error" in r for r in res["search"] + res["plain"]))
    for nm in ("search", "plain"):
        rr = [r for r in res[nm] if "error" not in r]; summ[nm + "_switches_per_game"] = float(np.mean([r["vol_switches"] for r in rr]))
    rr = [r for r in res["search"] if "error" not in r]; ns = sum(r["n_search"] for r in rr)
    summ.update(searched_decisions=ns, changed_share=sum(r["n_changed"] for r in rr) / max(ns, 1), seconds_per_searched_decision=sum(r["search_seconds"] for r in rr) / max(ns, 1))
    Path(a.out).write_text(json.dumps(dict(summary=summ, rows=res), indent=1)); print(json.dumps(summ, indent=1))


if __name__ == "__main__":
    main()
