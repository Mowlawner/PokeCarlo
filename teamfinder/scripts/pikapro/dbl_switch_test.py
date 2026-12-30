"""Switch / repeated-Protect playout test (pikapro venv, repo root; never touches the `final` split: positions come from the `hourly` (unseen) pairs).

  gen      OUT.jsonl  --kind switch|protect --n N --workers W --seed S [--checkpoint CK]
              net-vs-net self-play (sampled actions); saves positions (teams, battle seed, every choice so far) where the player to move
              had a voluntary switch legal (kind switch) or the net's greedy choice repeats Protect with a mon that Protected last turn (kind protect).
  stage1   POS.jsonl OUT.jsonl --m 24     every alternative played out M times with the net on both sides (the alternative is forced for the first turn only)
  confirm  S1.jsonl  OUT.jsonl --m 120    the net's choice twice (null control) and the stage-1 best alternative, with fresh seeds
  report   CONFIRM.jsonl ...              summary (see dbl_switch_report.py)

Alternatives for a switch position: every jointly legal choice that switches exactly one slot to a bench mon and keeps a move for the other slot (the highest-probability
such choice for each (slot, bench mon)). Alternatives for a Protect position: the net's best choice whose slot is not Protect-like (partner slot as the net chose if possible)."""
import argparse, json, sys, time, os
for _v in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "RAYON_NUM_THREADS", "OPENBLAS_NUM_THREADS"): os.environ.setdefault(_v, "1")   # one thread per worker process: without this the workers slow each other down ~7x
from pathlib import Path
import numpy as np, torch
sys.path.insert(0, str(Path(__file__).resolve().parent))
import dbl_common as C, dbl_pairs as P, dbl_playout as D
from pikapro import Battle

SLOT, SW0, SW1, PASS = 47, 40, 46, 46
PROTECT_IDS = {"protect", "detect", "spikyshield", "kingsshield", "banefulbunker", "burningbulwark", "silktrap", "obstruct", "wideguard", "quickguard", "maxguard"}
CK = "vendor/pikapro/work/rich_overnight/final_ema.pt"
POOL = None


def pool():
    global POOL
    if POOL is None: POOL = {t["id"]: t["text"] for t in P.load_pool()}
    return POOL


def decode(j):
    return j // SLOT, j % SLOT


def is_switch(a): return (a >= SW0) & (a < SW1)


class Game:
    """One battle with both seats and a record of every submitted choice."""
    def __init__(self, ids, seed, net_kind, battle=None):
        self.ids, self.seed = ids, seed
        ta, tb = pool()[ids[0]], pool()[ids[1]]
        self.b = battle or Battle(D.FMT, [ta, tb], seed)
        self.seats = (D.Seat(self.b, "p1", net_kind, ta), D.Seat(self.b, "p2", net_kind, tb))
        self.hist = []; self.tainted = False; self.protected_last = set(); self.nl = self.b.event_count


def replay(rec, net_kind):
    ids = rec["ids"]; b = Battle(D.FMT, [pool()[ids[0]], pool()[ids[1]]], rec["seed"])
    for side, txt in rec["hist"]: b.submit(side, b.parse_choice(side, txt))
    return b


def own_names(b, side):
    return [l.split("|")[3].split(",")[0] for l in b.log(side) if l.startswith(f"|poke|{side}|")]


def slot_info(b, side):
    """For each active slot: (own row of the mon in it, its legal move ids)."""
    rq = json.loads(b.request_json(side)); names = own_names(b, side); out = []
    for k, p in enumerate(rq["side"]["pokemon"][:2]):
        nm = p["ident"].split(": ", 1)[1]; row = names.index(nm) if nm in names else -1
        mv = [m["id"] for m in rq["active"][k]["moves"]] if k < len(rq.get("active", [])) and rq["active"][k] else []
        out.append((row, mv))
    return out


def protect_slots(b, side, joint_idx):
    """Slots (0/1) whose chosen action is a Protect-like move, given the engine request."""
    a = decode(joint_idx); info = slot_info(b, side); res = []
    for k in (0, 1):
        if a[k] < SW0 and a[k] // 10 < len(info[k][1]) and info[k][1][a[k] // 10] in PROTECT_IDS: res.append(k)
    return res


def gen_worker(args):
    wid, kind, n_target, seed, ck = args
    torch.set_num_threads(1); net = C.load_net(ck); rng = np.random.default_rng(seed); gen = torch.Generator().manual_seed(seed)
    pairs = P.pair_set("hourly"); out = []; gi = 0
    while len(out) < n_target:
        games = []
        for _ in range(16):
            ia, ib = pairs[int(rng.integers(len(pairs)))]
            if rng.random() < .5: ia, ib = ib, ia
            games.append(Game([ia, ib], int(rng.integers(1 << 30)), net.obs_kind))
        stored = [False] * len(games)
        while True:
            todo = []
            for gi_, g in enumerate(games):
                if g.b.over: continue
                for st in g.seats:
                    if st.needs(): todo.append((gi_, g, st))
            if not todo: break
            obs = np.stack([st.s.obs for *_, st in todo]); masks = np.stack([st.s.mask for *_, st in todo])
            m = torch.as_tensor(masks)
            with torch.no_grad(): dist, _ = net(torch.as_tensor(obs), m | ~m.any(-1, keepdim=True))
            samp = torch.multinomial(dist.probs, 1, generator=gen)[:, 0].numpy(); greedy = dist.probs.argmax(-1).numpy()
            for (gi_, g, st), a, ga, mk in zip(todo, samp, greedy, masks):
                if g.b.turn >= 1 and not stored[gi_] and not g.tainted and len(out) < n_target:
                    j = np.flatnonzero(mk[:SLOT * SLOT])
                    if j.size:
                        a0, a1 = j // SLOT, j % SLOT; hasm = (a0 < SW0) | (a1 < SW0); sw = (is_switch(a0) | is_switch(a1))
                        take = False
                        if kind == "switch": take = bool((sw & hasm).any()) and rng.random() < .07
                        else:
                            ps = protect_slots(g.b, st.side, int(ga)) if ga < SLOT * SLOT else []
                            take = any((g.b.turn - 1, st.side, k) in g.protected_last for k in ps) and rng.random() < .5
                        if take:
                            out.append(dict(ids=g.ids, seed=g.seed, hist=[list(h) for h in g.hist], side=st.side, turn=g.b.turn, kind=kind)); stored[gi_] = True
            before = D.STATS["fallbacks"]
            for (gi_, g, st), a in zip(todo, samp):
                txt = st.s.choice([int(a)]); txt = txt[8:] if txt.startswith("/choose ") else txt
                n0 = D.STATS["fallbacks"]; st.act(txt)
                if D.STATS["fallbacks"] != n0: g.tainted = True
                g.hist.append((st.side, txt))
            for g in games:
                if g.b.over: continue
                for st in g.seats: st.sync()
                lines = g.b.log("p1", start=g.nl); g.nl = g.b.event_count
                for l in lines:                                     # who used a Protect-like move on the turn that just resolved
                    p = l.split("|")
                    if len(p) > 3 and p[1] == "move" and p[3].replace(" ", "").replace("'", "").lower() in PROTECT_IDS:
                        g.protected_last.add((g.b.turn - 1, p[2][:2], 0 if p[2][2] == "a" else 1))
        if len(out) >= n_target: break
    return out


def probs_for(seat, net):
    m = torch.as_tensor(seat.s.mask)[None]
    with torch.no_grad(): dist, _ = net(torch.as_tensor(seat.s.obs)[None], m | ~m.any(-1, keepdim=True))
    return dist.probs[0].numpy(), seat.s.mask


def alternatives(rec, net):
    """The decision at the position: returns dict(net=idx, alts=[(label, idx)], probs, seat)."""
    b = replay(rec, net.obs_kind); g = Game(rec["ids"], rec["seed"], net.obs_kind, battle=b); st = g.seats[0 if rec["side"] == "p1" else 1]
    pr, mk = probs_for(st, net); j = np.flatnonzero(mk[:SLOT * SLOT]); a0, a1 = j // SLOT, j % SLOT; pj = pr[j]
    best = int(j[np.argmax(pj)]); A = decode(best); alts = []
    if rec["kind"] == "switch":
        seen = {}
        for ji, x0, x1, p in zip(j, a0, a1, pj):
            for k, (xs, xo) in enumerate(((x0, x1), (x1, x0))):
                if is_switch(xs) and xo < SW0:           # exactly one slot switches, the other keeps a move
                    key = (k, int(xs))
                    if key not in seen or p > seen[key][1]: seen[key] = (int(ji), float(p))
        alts = [(f"switch slot{k} -> row{r - SW0}", ji) for (k, r), (ji, _) in sorted(seen.items())]
    else:
        info = slot_info(b, rec["side"]); ps = protect_slots(b, rec["side"], best)
        for k in ps:
            cand = [(float(p), int(ji)) for ji, x0, x1, p in zip(j, a0, a1, pj) if ((x0, x1)[k] < SW0 and (x0, x1)[k] // 10 < len(info[k][1]) and info[k][1][(x0, x1)[k] // 10] not in PROTECT_IDS) and (x0, x1)[1 - k] == A[1 - k]]
            if not cand: cand = [(float(p), int(ji)) for ji, x0, x1, p in zip(j, a0, a1, pj) if ((x0, x1)[k] < SW0 and (x0, x1)[k] // 10 < len(info[k][1]) and info[k][1][(x0, x1)[k] // 10] not in PROTECT_IDS)]
            if cand: alts.append((f"no-protect slot{k}", max(cand)[1]))
    pswitch = float(sum(pr[ji] for ji, x0, x1 in zip(j, a0, a1) if (is_switch(x0) or is_switch(x1)) and (x0 < SW0 or x1 < SW0)))
    return dict(net=best, alts=alts, p_net=float(pr[best]), p_switch=pswitch, g=g, st=st)


def playouts(rec, net, labels_idx, m, seed, max_rounds=100):
    """labels_idx: list of (label, joint index or None=net). Returns {label: mean score for the mover} (win 1, tie .5)."""
    gen = torch.Generator().manual_seed(seed); rng = np.random.default_rng(seed)
    base = replay(rec, net.obs_kind); games = []; forced = {}
    txts = {}
    for label, idx in labels_idx:     # a session answers once, so each joint index is turned into the choice text by its own fresh session on the same position
        if idx is None: txts[label] = None; continue
        st0 = Game(rec["ids"], rec["seed"], net.obs_kind, battle=base).seats[0 if rec["side"] == "p1" else 1]
        t = st0.s.choice([int(idx)]); txts[label] = t[8:] if t.startswith("/choose ") else t
    for label, _ in labels_idx:
        for r in range(m):
            b = base.fork(int(rng.integers(1 << 30))); g = Game(rec["ids"], rec["seed"], net.obs_kind, battle=b); g.label = label; games.append(g)
    seats = [g.seats for g in games]; first = True; rounds = 0
    me = rec["side"]
    while True:
        todo = []
        for i, g in enumerate(games):
            if g.b.over: continue
            for st in g.seats:
                if st.needs(): todo.append((i, g, st))
        if not todo or rounds > max_rounds: break
        obs = np.stack([st.s.obs for *_, st in todo]); masks = np.stack([st.s.mask for *_, st in todo]); mm = torch.as_tensor(masks)
        with torch.no_grad(): dist, _ = net(torch.as_tensor(obs), mm | ~mm.any(-1, keepdim=True))
        samp = torch.multinomial(dist.probs, 1, generator=gen)[:, 0].numpy()
        for (i, g, st), a in zip(todo, samp):
            if first and st.side == me and txts[g.label] is not None: st.act(txts[g.label])
            else: st.act(int(a))
        for g in games:
            if not g.b.over:
                for st in g.seats: st.sync()
        first = False; rounds += 1
    out = {}
    for label, _ in labels_idx:
        sc = []
        for g in games:
            if g.label != label: continue
            w = g.b.winner; sc.append(.5 if w is None else float((w == 0) == (me == "p1")))
        out[label] = float(np.mean(sc))
    return out


def stage1_worker(args):
    recs, m, seed, ck = args; torch.set_num_threads(1); net = C.load_net(ck); res = []
    for k, rec in enumerate(recs):
        try:
            d = alternatives(rec, net)
            if not d["alts"]: res.append(dict(rec, skipped="no alternative")); continue
            lab = [("net", None)] + d["alts"]
            sc = playouts(rec, net, lab, m, seed + k)
            res.append(dict(rec, net_idx=d["net"], p_net=d["p_net"], p_switch=d["p_switch"], alts=[(a, int(i)) for a, i in d["alts"]], stage1=sc))
        except Exception as e:
            res.append(dict(rec, skipped=f"{type(e).__name__}: {e}"))
    return res


def confirm_worker(args):
    recs, m, seed, ck = args; torch.set_num_threads(1); net = C.load_net(ck); res = []
    for k, rec in enumerate(recs):
        if "skipped" in rec: res.append(rec); continue
        s1 = rec["stage1"]; alts = [(a, i) for a, i in rec["alts"]]
        best = max(alts, key=lambda ai: s1[ai[0]]); other = ("net2", None)
        # same labels twice: 'net' and 'net2' are both the net's own choice (null control)
        sc = playouts(rec, net, [("net", None), other, ("best", best[1])], m, seed + 7 * k)
        res.append(dict(rec, best_label=best[0], best_idx=int(best[1]), confirm=sc))
    return res


def run_pool(fn, jobs, workers):
    import multiprocessing as mp
    ctx = mp.get_context("spawn")
    with ctx.Pool(workers) as p: return [x for part in p.imap_unordered(fn, jobs) for x in part]


def chunks(xs, n): return [xs[i::n] for i in range(n)]


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("cmd"); ap.add_argument("files", nargs="*"); ap.add_argument("--kind", default="switch"); ap.add_argument("--n", type=int, default=520)
    ap.add_argument("--workers", type=int, default=10); ap.add_argument("--seed", type=int, default=1); ap.add_argument("--m", type=int, default=24); ap.add_argument("--checkpoint", default=CK)
    a = ap.parse_args(); t0 = time.time()
    if a.cmd == "gen":
        per = -(-a.n // a.workers); res = run_pool(gen_worker, [(w, a.kind, per, a.seed * 1000 + w, a.checkpoint) for w in range(a.workers)], a.workers)[:a.n]
    elif a.cmd in ("stage1", "confirm"):
        recs = [json.loads(l) for l in Path(a.files[0]).read_text(encoding="utf-8").splitlines() if l.strip()]
        fn = stage1_worker if a.cmd == "stage1" else confirm_worker
        res = run_pool(fn, [(c, a.m, a.seed * 100000 + 1000 * i, a.checkpoint) for i, c in enumerate(chunks(recs, a.workers * 3)) if c], a.workers)
    Path(a.files[-1] if a.cmd != "gen" else a.files[0]).write_text("\n".join(json.dumps(r) for r in res) + "\n", encoding="utf-8")
    print(a.cmd, len(res), "records", round(time.time() - t0), "s", D.STATS)
