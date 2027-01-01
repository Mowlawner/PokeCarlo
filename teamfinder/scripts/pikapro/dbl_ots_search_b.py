"""Open-team-sheet lookahead (pikapro venv, repo root). A one-turn lookahead that knows only what a player knows at an official event.

It knows: its own team, the opponent's open sheet (species, item, ability, moves; the stat points and the nature are STRIPPED, and which four are brought is unknown), the public battle log
(Battle.log(side)) and the submitted choices of past turns. It samples the rest with a particle filter over (opponent's bring order, stat points and natures, random seeds): a particle is an engine
battle advanced with the real past choices; it survives a turn only if its log for our side is IDENTICAL to the real one (so damage percentages, speed order, revealed Pokemon and items all condition the
sample, exactly like a player's damage-calc inference), with a fresh random seed for every try (the real seed and rolls are never used).
Known residual leak: the opponent's submitted choice TEXT of past turns is replayed, so a choice that did not execute (flinch, full paralysis, sleep) is known. The choice of the turn being decided is never known.

  dbl_ots_search_b.py test  WINNER.pt OUT.json  [--positions 40]                 the invariance test
  dbl_ots_search_b.py games WINNER.pt OUT.json  [--pairs 100 --games 2 --workers 22 --k 4 --worlds 8 --particles 64]   OTS lookahead vs plain net vs simple_heuristics on the hourly pairs
"""
import argparse, json, os, re, sys, time
for _v in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "RAYON_NUM_THREADS", "OPENBLAS_NUM_THREADS"): os.environ.setdefault(_v, "1")
from pathlib import Path
import numpy as np, torch
sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault("PIKAPRO_USAGE", str(Path(__file__).resolve().parents[3] / "vendor/pikapro/work/usage/doubles_md_usage.txt"))
import pikapro
import dbl_pairs as P, dbl_playout as D, stage_b_rollout as SB, dbl_probe_b as PB, dbl_switch_test as T, dbl_seat_eval as DS

SLOT, SW0 = T.SLOT, T.SW0
DEV = os.environ.get("SEARCH_DEVICE", "cuda" if torch.cuda.is_available() else "cpu")


def split_blocks(text): return [b.strip("\n") for b in text.strip().split("\n\n") if b.strip()]
def species_key(block): return re.sub(r"\s*\((?:M|F)\)\s*", " ", block.split("\n")[0].split(" @")[0]).strip()
def strip_block(block): return "\n".join(l for l in block.split("\n") if not l.startswith(("EVs:", "IVs:")) and not l.endswith(" Nature"))
def spread_lines(block): return [l for l in block.split("\n") if l.startswith(("EVs:", "IVs:")) or l.endswith(" Nature")]
def with_spread(sheet_block, spread):
    ls = sheet_block.split("\n"); k = next((i for i, l in enumerate(ls) if l.startswith("Level:")), 2); return "\n".join(ls[:k + 1] + spread + ls[k + 1:])


def open_sheet(team_text):
    """what the opponent's open sheet shows: the blocks without stat points/IVs/nature, in a canonical order (so the order of the real team file cannot leak)"""
    return sorted((strip_block(b) for b in split_blocks(team_text)), key=lambda b: (species_key(b), b))


_PRIOR = {}
def prior():
    if not _PRIOR:
        for t in P.load_pool():
            for b in split_blocks(t["text"]): _PRIOR.setdefault(species_key(b), []).append(spread_lines(b))
    return _PRIOR


_FR = re.compile(r"(\d+)/(\d+)")
def lines_match(true, cand, tol):
    """same events; the hit points shown (fractions a/b) may differ by up to `tol` percentage points. Exact matching accepts about 1 in 5000 one-turn replays, 10 points about 1 in 30."""
    if len(true) != len(cand): return False
    for x, y in zip(true, cand):
        if x == y: continue
        fx = _FR.findall(x)
        if not fx: return False
        fy = _FR.findall(y)
        if len(fx) != len(fy) or _FR.sub("#", x) != _FR.sub("#", y): return False
        for (a, b), (c, d) in zip(fx, fy):
            if abs(int(a) / int(b) - int(c) / int(d)) * 100 > tol: return False
    return True


class Belief:
    """N particles over the opponent's hidden set-up. update(bt, hist) advances them to the real battle's present. A particle is (six blocks with sampled stat points/natures, the bring order, the seed chain), so that
    it can be REBUILT: after every update the Pokemon that have not been seen yet are re-drawn (other unseen species in the back slots, other stat points) and the particle is rebuilt with the same seed chain; it is kept only
    if its log is identical to the old one (unseen Pokemon cannot have changed anything). That keeps the back line diverse, which resampling alone loses."""
    def __init__(self, ta, sheet, seed, n=64, tries=300, init_tries=4000, tol=10.0, budget=12000):
        self.ta, self.sheet, self.n, self.tries, self.init_tries, self.tol, self.nlog, self.budget = ta, sheet, n, tries, init_tries, tol, 0, budget; self.rng = np.random.default_rng(seed); self.done = 0; self.P = []; self.alive = True; self.marks = []
        self.pr = prior(); self.stat = dict(updates=0, tries=0, accepted=0, unique_spreads=[], dead_at=None, rejuv_ok=0, rejuv_try=0)

    def _blocks(self):
        return [with_spread(b, (self.pr.get(species_key(b)) or [[]])[int(self.rng.integers(len(self.pr.get(species_key(b)) or [[]])))]) for b in self.sheet]

    def _build(self, blocks, order, seed0, seeds, hist, ours):
        b = pikapro.Battle(D.FMT, [self.ta, "\n\n".join(blocks)], seed0, log=True)
        try:
            b.submit(0, b.parse_choice(0, ours)); b.submit(1, b.parse_choice(1, "team " + "".join(str(int(i) + 1) for i in order))); pos = 1
            for sd, end in zip(seeds, self.marks[1:]):
                b = b.fork(sd)
                for rnd in hist[pos:end]:
                    for k, txt in rnd: b.submit(k, b.parse_choice(k, txt))
                pos = end
        except Exception: return None
        return b

    def _init(self, bt, hist):
        truelog = list(bt.log(0)); self.ours = hist[0][0][1] if hist[0][0][0] == 0 else hist[0][1][1]; out = []; tries = 0
        while len(out) < self.n and tries < self.init_tries:
            tries += 1; order = [int(i) for i in self.rng.permutation(len(self.sheet))[:4]]; blocks = self._blocks(); s0 = int(self.rng.integers(1 << 30)); self.marks = [1]; b = self._build(blocks, order, s0, [], hist, self.ours)
            if b is not None and list(b.log(0)) == truelog: out.append(dict(b=b, blocks=blocks, order=order, seed0=s0, seeds=[], w=1.0))        # the preview has no hit points: exact
        self.stat["tries"] += tries; self.stat["accepted"] += len(out); self.P = out; self.done = 1; self.nlog = len(truelog); self.marks = [1]
        if not out: self.alive = False; self.stat["dead_at"] = "init"

    def _rejuvenate(self, hist, truelog):
        rev = revealed_species(truelog); base = lambda s: s.split("-")[0]
        isrev = lambda blk: any(base(species_key(blk)) == base(s) for s in rev); new = []
        for p in self.P:
            q = p
            for _ in range(3):
                self.stat["rejuv_try"] += 1; blocks = list(p["blocks"]); order = list(p["order"]); unrev_blocks = [i for i in range(len(blocks)) if not isrev(blocks[i])]; slots = [s for s, i in enumerate(order) if i in unrev_blocks]
                pick = [int(i) for i in self.rng.permutation(unrev_blocks)]
                for s, i in zip(slots, pick): order[s] = i
                for i in unrev_blocks:
                    sp = self.pr.get(species_key(blocks[i])) or [[]]; blocks[i] = with_spread(self.sheet[i], sp[int(self.rng.integers(len(sp)))])
                b = self._build(blocks, order, p["seed0"], p["seeds"], hist, self.ours)
                if b is not None and list(b.log(0)) == list(p["b"].log(0)): q = dict(p, b=b, blocks=blocks, order=order); self.stat["rejuv_ok"] += 1; break
            new.append(q)
        self.P = new

    def update(self, bt, hist):
        if not self.alive: return
        if self.done == 0: self._init(bt, hist)
        if not self.alive or self.done >= len(hist): return
        new = hist[self.done:]; truelog = list(bt.log(0)); tail = truelog[self.nlog:]; out = []
        todo = list(self.P); need = max(4, self.n // 8); spent = 0
        for mult in (1, 6, 40):                    # a pass over the particles that have not matched yet; longer passes only if fewer than `need` matched (rare events in the turn: a critical hit, a secondary effect)
            nxt = []
            for p in todo:
                if len(out) >= self.n or (mult > 1 and (spent > self.budget or len(out) >= need)): break
                for t in range(1, self.tries * mult + 1):
                    sd = int(self.rng.integers(1 << 30)); b = p["b"].fork(sd); ok = True
                    try:
                        for rnd in new:
                            for k, txt in rnd: b.submit(k, b.parse_choice(k, txt))
                    except Exception: ok = False
                    if ok and lines_match(tail, list(b.log(0))[self.nlog:], self.tol):
                        out.append(dict(p, b=b, seeds=p["seeds"] + [sd], w=1.0 / (t + (self.tries * (mult // 6 if mult > 1 else 0))))); self.stat["tries"] += t; self.stat["accepted"] += 1; break
                else: self.stat["tries"] += self.tries * mult; nxt.append(p)
                spent += t if mult > 1 else 0
            todo = nxt
            if len(out) >= need or not todo: break
        self.stat["updates"] += 1; self.done = len(hist); self.nlog = len(truelog); self.marks.append(len(hist))
        if not out: self.alive = False; self.stat["dead_at"] = self.done; return
        w = np.array([q["w"] for q in out]); w /= w.sum(); idx = self.rng.choice(len(out), size=self.n, p=w); self.P = [out[i] for i in idx]
        self._rejuvenate(hist, truelog); self.stat["unique_spreads"].append(len({"".join(q["blocks"]) + str(q["order"]) for q in self.P}))

    def sample(self, k):
        idx = self.rng.choice(len(self.P), size=k, replace=True); return [self.P[i] for i in idx]


def decide(bt, seat, hist, belief, pil, W, rng, K, worlds, plain=False):
    """one move decision of seat 0: returns (joint idx, info). Uses only public inputs (see the module docstring)."""
    obs = seat.s.obs[None]; mask = seat.s.mask[None]; res = seat.res[None]; pr, v = pil.peek(np.array([0]), obs, mask, res); pr = pr[0]; chosen = int(pr.argmax()); info = dict(searched=False, changed=False)
    if plain or str(seat.s.request_kind) != "move" or not mask[0, :SLOT * SLOT].any(): return chosen, obs, info
    j = np.flatnonzero(mask[0, :SLOT * SLOT]); top = [int(i) for i in j[np.argsort(-pr[j])][:K]]
    try: _, alts, _, _ = PB.alts_for("switch", bt, "p1", pr, mask[0]); sw = [i for _, i in sorted(alts, key=lambda a: -pr[a[1]])[:2]]
    except Exception: sw = []
    cands = list(dict.fromkeys(top + sw))
    if len(cands) < 2: return chosen, obs, info
    belief.update(bt, hist); info["belief_alive"] = belief.alive
    if not belief.alive: return chosen, obs, info
    ws = belief.sample(worlds); mem = PB.snap_mem(pil, 0)
    snap = dict(bases=[(w["b"], (belief.ta, "\n\n".join(w["blocks"])), (list(seat.win_lines), [])) for w in ws], side=0, mem=[mem, mem], turn=bt.turn)
    sc = PB.rollouts(snap, [(str(c), c) for c in cands], 1, int(rng.integers(1 << 30)), "Ws", W, None, v1_only=True); best = max(cands, key=lambda c: (sc[str(c)]["val"], c == chosen))
    info.update(searched=True, changed=best != chosen, scores={str(c): round(sc[str(c)]["val"], 6) for c in cands}, cands=cands); return best, obs, info


def play_one(W, job, seed, mode, K, worlds, npart):
    pi, swap, g, ta, tb = job; bs = int(np.random.default_rng([seed, pi, swap, g]).integers(1 << 30)); bt = pikapro.Battle(D.FMT, [ta, tb], bs, log=True)
    seats = [D.Seat(bt, 0, "richer", ta, view="real"), D.Seat(bt, 1, "richer", tb, view="real")]; pil = PB.Pilot(W, 1, True, seed); rng = np.random.default_rng(bs + 1)
    belief = Belief(ta, open_sheet(tb), bs + 2, n=npart); hist = []; rounds = 0; ns = nc = nd = 0; ts = 0.0; ndec = 0
    while not bt.over and bt.turn <= 100 and rounds < 400:
        rounds += 1; cur = []
        if seats[0].needs():
            t0 = time.time(); chosen, obs, info = decide(bt, seats[0], hist, belief, pil, W, rng, K, worlds, plain=(mode == "plain"))
            if str(seats[0].s.request_kind) == "move": ndec += 1
            if info.get("searched"): ns += 1; nc += int(info["changed"]); ts += time.time() - t0
            elif info.get("belief_alive") is False: nd += 1
            pil.commit(np.array([0]), obs, np.array([chosen])); seats[0].act(chosen); cur.append((0, seats[0].last_txt))
        if seats[1].needs(): seats[1].act(seats[1].s.choose_builtin("simple_heuristics", bs + rounds)); cur.append((1, seats[1].last_txt))
        hist.append(cur)
        if not bt.over and bt.turn <= 100:
            for s_ in seats: s_.sync()
    w = bt.winner; st = DS.game_stats(list(bt.log("spectator")))
    return dict(pair=pi, swap=swap, g=g, win=(0.5 if (w is None or not bt.over) else float(w == 0)), vol_switches=st["vol_switches"], move_decisions=ndec, n_search=ns, n_changed=nc, n_dead=nd, search_seconds=ts, turns=bt.turn,
                belief=dict(tries=belief.stat["tries"], accepted=belief.stat["accepted"], updates=belief.stat["updates"], dead_at=belief.stat["dead_at"], unique=float(np.mean(belief.stat["unique_spreads"])) if belief.stat["unique_spreads"] else None))


def worker(args):
    wid, ck, jobs, seed, mode, K, worlds, npart = args; torch.set_num_threads(1); W, _ = SB.load_b(ck, DEV); out = []
    for k, job in enumerate(jobs):
        try: out.append(play_one(W, job, seed, mode, K, worlds, npart))
        except Exception as e:
            import traceback; out.append(dict(pair=job[0], swap=job[1], g=job[2], error=f"{type(e).__name__}: {e}", tb=traceback.format_exc()[-600:]))
        if k % 5 == 0: print(f"worker {wid}: {k + 1}/{len(jobs)}", flush=True)
    return out


def jobs_for(pairs_set, n_pairs, games):
    pairs = P.pair_set(pairs_set)[:n_pairs]; pool = {t["id"]: t["text"] for t in P.load_pool()}; jobs = []
    for pi, (x, y) in enumerate(pairs):
        for swap in (0, 1):
            ta, tb = (pool[x], pool[y]) if swap == 0 else (pool[y], pool[x])
            for g in range(games): jobs.append((pi, swap, g, ta, tb))
    return jobs


def cmd_games(a):
    import multiprocessing as mp; jobs = jobs_for(a.set, a.pairs, a.games); t0 = time.time(); res = {}
    for mode in a.modes:
        with mp.get_context("spawn").Pool(a.workers) as p:
            rows = [r for part in p.imap_unordered(worker, [(w, a.ck, jobs[w::a.workers], a.seed, mode, a.k, a.worlds, a.particles) for w in range(a.workers)]) for r in part]
        res[mode] = rows; print(mode, len(rows), "games", round(time.time() - t0), "s", flush=True)
        Path(a.out).write_text(json.dumps(dict(rows=res), indent=1))
    def per_pair(rows):
        d = {}
        for r in rows:
            if "error" not in r: d.setdefault(r["pair"], []).append(r["win"])
        return d
    summ = dict(errors=sum("error" in r for m in res for r in res[m]), wall_seconds=time.time() - t0, workers=a.workers)
    if "plain" in res and "ots" in res:
        ps, pp = per_pair(res["ots"]), per_pair(res["plain"]); ks = sorted(set(ps) & set(pp)); xs = np.array([np.mean(ps[k]) for k in ks]); yp = np.array([np.mean(pp[k]) for k in ks])
        summ.update(ots=P.pair_stats(xs), plain=P.pair_stats(yp), paired=P.pair_stats(xs - yp), pairs=len(ks))
    for nm in res:
        rr = [r for r in res[nm] if "error" not in r]; summ[nm + "_switches_per_game"] = float(np.mean([r["vol_switches"] for r in rr])); summ[nm + "_games"] = len(rr)
    rr = [r for r in res.get("ots", []) if "error" not in r]
    if rr:
        ns = sum(r["n_search"] for r in rr); nd = sum(r["n_dead"] for r in rr); md = sum(r["move_decisions"] for r in rr)
        summ.update(searched=ns, dead_belief_decisions=nd, move_decisions=md, alive_share=ns / max(ns + nd, 1), changed_share=sum(r["n_changed"] for r in rr) / max(ns, 1), seconds_per_searched_decision=sum(r["search_seconds"] for r in rr) / max(ns, 1),
                    belief_tries_per_accept=sum(r["belief"]["tries"] for r in rr) / max(sum(r["belief"]["accepted"] for r in rr), 1), games_dead=sum(r["belief"]["dead_at"] is not None for r in rr))
    Path(a.out).write_text(json.dumps(dict(summary=summ, rows=res), indent=1)); print(json.dumps(summ, indent=1))


# ---- invariance test -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------

def revealed_species(log):
    return {m.group(1) for l in log for m in [re.match(r"\|(?:switch|drag|replace)\|p2[ab]: [^|]*\|([^,|]+)", l)] if m}


def cmd_test(a):
    """Constructs pairs of worlds that differ only in what the opponent's sheet does not show and that produce the IDENTICAL public log, then runs the search on both with the same seeds."""
    W, _ = SB.load_b(a.ck, DEV); jobs = jobs_for("hourly", 100, 1); rng = np.random.default_rng(5); pr_ = prior(); results = []; tried = 0; t0 = time.time()
    while len(results) < a.positions and tried < a.positions * 12:
        tried += 1; job = jobs[int(rng.integers(len(jobs)))]; pi, swap, g, ta, tb = job; bs = int(rng.integers(1 << 30)); stop_turn = int(rng.integers(2, 5))
        world = {}
        def build(tb_text, order_swap=None):
            bt = pikapro.Battle(D.FMT, [ta, tb_text], bs, log=True); seats = [D.Seat(bt, 0, "richer", ta, view="real"), D.Seat(bt, 1, "richer", tb_text, view="real")]; return bt, seats
        # the real game, played to stop_turn, recording the submitted texts (opponent = simple_heuristics)
        bt, seats = build(tb); hist = []; r = 0
        while not bt.over and bt.turn < stop_turn and r < 100:
            r += 1; cur = []
            if seats[0].needs(): seats[0].act(seats[0].s.choose_builtin("simple_heuristics", bs + 7 * r)); cur.append((0, seats[0].last_txt))
            if seats[1].needs(): seats[1].act(seats[1].s.choose_builtin("simple_heuristics", bs + r)); cur.append((1, seats[1].last_txt))
            hist.append(cur)
            if not bt.over:
                for s_ in seats: s_.sync()
        if bt.over or not seats[0].needs() or str(seats[0].s.request_kind) != "move": continue
        truelog = list(bt.log(0)); rev = revealed_species(truelog); blocks = split_blocks(tb); order_true = None
        # world B: every opponent Pokemon gets another spread from the prior; Pokemon not revealed in the log swap places with each other (so the back slots hold other species)
        for attempt in range(60):
            nb = []
            for b in blocks:
                sp = pr_.get(species_key(b)); nb.append(with_spread(strip_block(b), sp[int(rng.integers(len(sp)))] if sp else spread_lines(b)))
            unrev = [i for i, b in enumerate(blocks) if not any(species_key(b).startswith(s.split("-")[0]) or s.startswith(species_key(b).split("-")[0]) for s in rev)]
            if len(unrev) >= 2 and attempt % 2 == 0:
                x, y = rng.choice(unrev, 2, replace=False); nb[x], nb[y] = nb[y], nb[x]
            tbB = "\n\n".join(nb); bB = pikapro.Battle(D.FMT, [ta, tbB], bs, log=True); ok = True
            try:
                for rnd in hist:
                    for k, txt in rnd: bB.submit(k, bB.parse_choice(k, txt))
            except Exception: ok = False
            if ok and list(bB.log(0)) == truelog and tbB != tb: break
        else: continue
        outs = []; dbg = []
        for tbX, leaky in ((tb, False), (tbB, False), (tb, True), (tbB, True)):           # the last two are the NEGATIVE CONTROL: the same search given the true stat points of each world as its prior (a leak); they must differ. Each world is replayed from the start round by round, with the belief updated after every round (as in play), then asked for its decision
            btX = pikapro.Battle(D.FMT, [ta, tbX], bs, log=True); belief = Belief(ta, open_sheet(tbX), 99, n=a.particles); pil = PB.Pilot(W, 1, True, 1)
            if leaky: belief.pr = {species_key(b_): [spread_lines(b_)] for b_ in split_blocks(tbX)}
            for ri, rnd in enumerate(hist):
                for k, txt in rnd: btX.submit(k, btX.parse_choice(k, txt))
                if ri + 1 < len(hist) or True: belief.update(btX, hist[:ri + 1])
            sX = D.Seat(btX, 0, "richer", ta, view="real"); r2 = np.random.default_rng(123)
            ch, _, info = decide(btX, sX, hist, belief, pil, W, r2, a.k, a.worlds); outs.append((ch, info.get("scores"), info.get("searched"), belief.alive)); dbg.append((info.get('searched'), belief.stat['dead_at'], len(belief.P)))
        same = outs[0][0] == outs[1][0] and outs[0][1] == outs[1][1] and outs[0][3] == outs[1][3]; leak_same = outs[2][0] == outs[3][0] and outs[2][1] == outs[3][1]
        results.append(dict(turn=bt.turn, same=bool(same), leak_control_same=bool(leak_same), searched=bool(outs[0][2]), a=outs[0][:2], b=outs[1][:2], alive=outs[0][3], differing_spreads=sum(x != y for x, y in zip(split_blocks(tb), split_blocks(tbB))), differing_sheet_order=(open_sheet(tb) != open_sheet(tbB)))); print(len(results), results[-1]["same"], results[-1]["searched"], dbg, flush=True)
    summ = dict(pairs=len(results), identical=sum(r["same"] for r in results), searched_pairs=sum(r["searched"] for r in results), identical_among_searched=sum(r["same"] for r in results if r["searched"]), leak_control_identical=sum(r["leak_control_same"] for r in results), seconds=time.time() - t0)
    Path(a.out).write_text(json.dumps(dict(summary=summ, results=results), indent=1)); print(json.dumps(summ))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); sp = ap.add_subparsers(dest="cmd", required=True)
    for nm in ("test", "games"):
        q = sp.add_parser(nm); q.add_argument("ck"); q.add_argument("out"); q.add_argument("--k", type=int, default=4); q.add_argument("--worlds", type=int, default=8); q.add_argument("--particles", type=int, default=64); q.add_argument("--seed", type=int, default=31)
        if nm == "test": q.add_argument("--positions", type=int, default=40)
        else: q.add_argument("--pairs", type=int, default=100); q.add_argument("--games", type=int, default=2); q.add_argument("--workers", type=int, default=22); q.add_argument("--set", default="hourly"); q.add_argument("--modes", nargs="+", default=["ots", "plain"])
    a = ap.parse_args(); {"test": cmd_test, "games": cmd_games}[a.cmd](a)
