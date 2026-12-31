"""Stage (b) self-play through the text channel (pikapro venv, repo root).

Every seat is a `dbl_playout.Seat`: a ChannelSession fed with the battle's own log from that player's view plus the request, which is exactly what a Showdown client gives the net in a real game.
That is the one path that can give a net its last-move-result input (`res`) the way it was trained (human_convert.window_results over the log lines since the last decision); the native VecEnv has no
log. The same code plays the evaluation games, so what the net sees in training and in play is built by one implementation.

`Rollout` plays `conc` battles in lock step (one batched forward pass per seat group per round), starts a new battle in a slot when one ends, and hands back finished games' trajectories with
GAE advantages. Learner seats hide identities at random (as the earlier stage (b) did); frozen and older nets and the evaluation do not. Teams: variants of proven TRAIN teams only (dbl_augment:
1-2 members swapped for proven members of other train teams, members and moves shuffled), so a layout cannot be memorised."""
import os, sys, time, random
from pathlib import Path
import numpy as np, torch
sys.path.insert(0, str(Path(__file__).resolve().parent))
import pikapro, pikapro.rl as rl
import dbl_common as C, dbl_pairs as P, dbl_playout as DP, net2_runtime as R, dbl_augment as A

REPO = Path(__file__).resolve().parents[3]
FMT = C.FORMAT


def team_variants(n, seed, p_keep=0.2, max_swap=2):
    """n validated export texts: variants of proven train teams (donors: train teams only; hourly and final-test teams are never read)."""
    txt = {t["id"]: t["text"] for t in P.load_pool()}; ids = P.split_ids("train")
    var = A.make_variants({i: txt[i] for i in ids}, n, seed, p_keep, max_swap)
    tp = rl.teams.from_export_texts([t for _, t, _ in var], FMT)
    return list(tp.teams(packed=False)), len(var)


class Rollout:
    def __init__(self, learner, dev, texts, conc=256, view="real", seed=0, shares=(0.35, 0.15, 0.25, 0.25), ko_weight=0.1, gamma=0.99, lam=0.95, hide_ids=True, max_turns=100, record=False, temp=1.0):
        """learner: the net that acts for the learner seats (weights may change between calls). shares: live self / frozen Net 2 / older checkpoints / simple_heuristics."""
        self.net, self.dev, self.texts, self.conc, self.view = learner, dev, texts, conc, view
        self.rng = np.random.default_rng(seed); self.pyrng = random.Random(seed); self.seed = seed; self.ko_weight, self.gamma, self.lam, self.max_turns = ko_weight, gamma, lam, max_turns
        self.shares = np.array(shares, float) / np.sum(shares)
        self.actA = R.Actor(learner, conc, dev, hide_ids=hide_ids, seed=seed + 1, temp=temp); self.actB = R.Actor(learner, conc, dev, hide_ids=hide_ids, seed=seed + 2, temp=temp)     # temp: sampling temperature of the learner seats (opponent nets sample at 1)
        self.frozen = None; self.past = []; self.opp_actors = {}            # group 1: frozen net; 2..: older checkpoints
        self.slots = [None] * conc; self.rounds = 0; self.games = 0; self.t0 = time.time(); self.counts = {}
        self.stats = {k: [0, 0] for k in ("live", "frozen", "older", "heur")}                  # [learner wins, games]
        self.fallbacks0 = DP.STATS["fallbacks"]; self.record = record; self.records = []

    def set_opponents(self, frozen, past_nets):
        """frozen: the frozen Net 2 (or None); past_nets: a list of older nets. Takes effect for games that start from now on."""
        self.frozen, self.past = frozen, past_nets; self.opp_actors = {}
        if frozen is not None: self.opp_actors[1] = R.Actor(frozen, self.conc, self.dev, seed=self.seed + 3)
        for i, n in enumerate(past_nets): self.opp_actors[2 + i] = R.Actor(n, self.conc, self.dev, seed=self.seed + 4 + i)

    def _group(self):
        sh = self.shares.copy()
        if self.frozen is None: sh[1] = 0
        if not self.past: sh[2] = 0
        sh = sh / sh.sum(); k = int(self.rng.choice(4, p=sh))
        if k == 0: return 0
        if k == 1: return 1
        if k == 2: return 2 + self.pyrng.randrange(len(self.past))
        return -1

    def _start(self, s):
        ta, tb = self.pyrng.choice(self.texts), self.pyrng.choice(self.texts); aside = self.pyrng.randrange(2); g = self._group()
        bs = int(self.rng.integers(1 << 30)); bt = pikapro.Battle(FMT, [ta, tb], bs, log=True); teams = (ta, tb)
        a = DP.Seat(bt, aside, "richer", teams[aside], view=self.view); b = DP.Seat(bt, 1 - aside, "richer", teams[1 - aside], view=self.view)
        self.slots[s] = dict(bt=bt, A=a, B=b, aside=aside, group=g, seed=bs, ta=[], tb=[], teams=teams); self.actA.reset(np.array([s])); self.actB.reset(np.array([s]))
        for ac in self.opp_actors.values(): ac.reset(np.array([s]))

    @staticmethod
    def _rec(r, i, mask, res, obs=None, turn=0, kind=None):
        d = dict(x=r["x"][i].astype(np.float16), ids=r["ids"][i].astype(np.int16), mem=r["mem"][i].astype(np.float16), prev=r["prev"][i].astype(np.int16), res=np.asarray(res, np.int8),
                    mask=mask.copy(), act=int(r["a"][i]), logp=float(r["logp"][i]), val=float(r["value"][i]), opp=(-1, -1))
        if obs is not None: d.update(obs=np.array(obs, np.float32), turn=turn, kind=kind, xf=np.array(r["x"][i], np.float32), idf=np.array(r["ids"][i], np.int64), memf=np.array(r["mem"][i], np.float32), prevf=np.array(r["prev"][i], np.int64))
        return d

    def _finish(self, s, out):
        x = self.slots[s]; bt = x["bt"]; over = bt.over; w = bt.winner if over else None
        log = list(bt.log("spectator")); f0 = sum(1 for l in log if l.startswith("|faint|p1")); f1 = sum(1 for l in log if l.startswith("|faint|p2"))
        if self.record and x["group"] == 0: self.records.append(dict(teams=(x["teams"]), seed=x["seed"], aside=x["aside"], ta=x["ta"], tb=x["tb"], over=over))
        for seat, tr, k in ((x["A"], x["ta"], x["aside"]), (x["B"], x["tb"], 1 - x["aside"])):
            if not tr: continue
            res = (1.0 if w == k else (-1.0 if (w is not None and w != k) else 0.0)); foe_f, own_f = (f1, f0) if k == 0 else (f0, f1)
            R_ = res + self.ko_weight * (foe_f - own_f) / 1.0
            out.append(self._gae(tr, R_))
        g = x["group"]; key = "live" if g == 0 else ("frozen" if g == 1 else ("older" if g >= 2 else "heur")); won = 1 if (over and w == x["aside"]) else 0
        self.stats[key][0] += won; self.stats[key][1] += 1; self.games += 1
        self.counts["turns"] = self.counts.get("turns", 0) + bt.turn; self.counts["truncated"] = self.counts.get("truncated", 0) + (0 if over else 1)

    def _gae(self, tr, R_):
        n = len(tr); v = np.array([t["val"] for t in tr], np.float32); r = np.zeros(n, np.float32); r[-1] = R_; adv = np.zeros(n, np.float32); last = 0.0
        for t in range(n - 1, -1, -1):
            nv = v[t + 1] if t + 1 < n else 0.0; delta = r[t] + self.gamma * nv - v[t]; last = delta + self.gamma * self.lam * last; adv[t] = last
        st = {k: np.stack([t[k] for t in tr]) for k in ("x", "ids", "mem", "prev", "res", "mask")}
        st.update(act=np.array([t["act"] for t in tr], np.int64), logp=np.array([t["logp"] for t in tr], np.float32), adv=adv, ret=adv + v, mc=(R_ * self.gamma ** np.arange(n - 1, -1, -1)).astype(np.float32), opp=np.array([t["opp"] for t in tr], np.int16), ret_game=float(R_))
        return st

    def run(self, min_decisions, max_seconds=None, learn=True):
        """Plays until at least `min_decisions` learner decisions came from finished games. Returns the list of finished trajectories (one per learner seat per game)."""
        out = []; n_dec = 0; t_start = time.time()
        for s in range(self.conc):
            if self.slots[s] is None: self._start(s)
        while n_dec < min_decisions and not (max_seconds and time.time() - t_start > max_seconds):
            self.rounds += 1; asked = {}
            for s, x in enumerate(self.slots):
                if x["bt"].over: continue
                if x["A"].needs(): asked.setdefault("A", []).append(s)
                if x["group"] == 0 and x["B"].needs(): asked.setdefault("B", []).append(s)
            acts_A = {}; acts_B = {}
            if "A" in asked:
                rows = np.array(asked["A"]); obs = np.stack([self.slots[s]["A"].s.obs for s in rows]); mask = np.stack([self.slots[s]["A"].s.mask for s in rows]); res = np.stack([self.slots[s]["A"].res for s in rows])
                r = self.actA.act(rows, obs, mask, res=res)
                for i, s in enumerate(rows): self.slots[s]["ta"].append(self._rec(r, i, mask[i], res[i], obs[i] if self.record else None, self.slots[s]["bt"].turn, str(self.slots[s]["A"].s.request_kind))); acts_A[s] = int(r["a"][i])
            if "B" in asked:
                rows = np.array(asked["B"]); obs = np.stack([self.slots[s]["B"].s.obs for s in rows]); mask = np.stack([self.slots[s]["B"].s.mask for s in rows]); res = np.stack([self.slots[s]["B"].res for s in rows])
                r = self.actB.act(rows, obs, mask, res=res)
                for i, s in enumerate(rows): self.slots[s]["tb"].append(self._rec(r, i, mask[i], res[i], obs[i] if self.record else None, self.slots[s]["bt"].turn, str(self.slots[s]["B"].s.request_kind))); acts_B[s] = int(r["a"][i])
            for g, ac in self.opp_actors.items():
                rows = [s for s, x in enumerate(self.slots) if x["group"] == g and not x["bt"].over and x["B"].needs()]
                if not rows: continue
                rows = np.array(rows); obs = np.stack([self.slots[s]["B"].s.obs for s in rows]); mask = np.stack([self.slots[s]["B"].s.mask for s in rows]); res = np.stack([self.slots[s]["B"].res for s in rows])
                r = ac.act(rows, obs, mask, res=res)
                for i, s in enumerate(rows): acts_B[s] = int(r["a"][i])
            # the opponent's real choice this round: auxiliary label for the learner's record (never an input), only when the opponent is a net
            for s in set(acts_A) & set(acts_B):
                a0, a1 = R.slots_of([acts_B[s]]); self.slots[s]["ta"][-1]["opp"] = (int(a0[0]), int(a1[0]))
                if s in asked.get("B", []) and self.slots[s]["group"] == 0:
                    b0, b1 = R.slots_of([acts_A[s]]); self.slots[s]["tb"][-1]["opp"] = (int(b0[0]), int(b1[0]))
            for s, a in acts_A.items():
                self.slots[s]["A"].act(a)
                if self.record: self.slots[s]["ta"][-1]["txt"] = self.slots[s]["A"].last_txt
            for s, a in acts_B.items():
                self.slots[s]["B"].act(a)
                if self.record and self.slots[s]["tb"] and self.slots[s]["group"] == 0: self.slots[s]["tb"][-1]["txt"] = self.slots[s]["B"].last_txt
            for s, x in enumerate(self.slots):
                if x["group"] == -1 and not x["bt"].over and x["B"].needs(): x["B"].act(x["B"].s.choose_builtin("simple_heuristics", x["seed"] + self.rounds))
            for s, x in enumerate(self.slots):
                bt = x["bt"]
                if not bt.over and bt.turn <= self.max_turns: x["A"].sync(); x["B"].sync()
                if bt.over or bt.turn > self.max_turns:
                    before = len(out); self._finish(s, out); n_dec += sum(len(t["act"]) for t in out[before:]); self._start(s)
        return out

    def fallbacks(self): return DP.STATS["fallbacks"] - self.fallbacks0


def collate(trajs):
    """List of trajectories -> one dict of arrays (decision-major)."""
    return {k: np.concatenate([t[k] for t in trajs], 0) for k in ("x", "ids", "mem", "prev", "res", "mask", "act", "logp", "adv", "ret", "mc", "opp")}


# ---- validation teams: 1 in 20 of the train split is held out of training (never played by a learner, never a donor), so checkpoints can be chosen on teams the net never saw
# without touching the hourly teams (reported) or the final-test teams (never loaded).
def val_ids():
    return sorted(P.split_ids("train"))[::20]


def train_ids_b():
    v = set(val_ids()); return [i for i in sorted(P.split_ids("train")) if i not in v]


def val_pairs(n=100, seed=9301):
    ids = val_ids(); rng = random.Random(seed); return [tuple(rng.sample(ids, 2)) for _ in range(n)]


def team_variants_b(n, seed, p_keep=0.2, max_swap=2):
    txt = {t["id"]: t["text"] for t in P.load_pool()}; ids = train_ids_b()
    var = A.make_variants({i: txt[i] for i in ids}, n, seed, p_keep, max_swap)
    tp = rl.teams.from_export_texts([t for _, t, _ in var], FMT)
    return list(tp.teams(packed=False)), len(var)


def load_b(path, dev, vmlp=None):
    """A Net2 (stage (a) or (b) checkpoint) on `dev`, in eval mode; vmlp=True adds the stage (b) value head if the checkpoint has none (new weights)."""
    import dbl_net2 as N
    ck = torch.load(path, map_location=dev, weights_only=False); a = ck.get("args", {}); has = bool(a.get("vmlp", False)); use = has if vmlp is None else vmlp
    net = N.Net2(ck["obs_size"], a.get("hidden", 768), dropout=0.0, use_sheet=a.get("sheet", False), use_res=a.get("res", False), use_vmlp=use).to(dev)
    missing = net.load_state_dict(ck["model"], strict=False)
    bad = [k for k in missing.missing_keys if not k.startswith("vmlp")] + list(missing.unexpected_keys)
    assert not bad, f"checkpoint {path} does not fit the net: {bad[:5]}"
    return net.eval(), ck


def worker_main(wid, cfg, q, stop_evt, ver):
    """One rollout process: plays games with the latest published weights and sends chunks of finished trajectories to the learner."""
    import queue
    for v in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "RAYON_NUM_THREADS"): os.environ[v] = "1"
    torch.set_num_threads(1); dev = torch.device(cfg["device"]); out = Path(cfg["out"]); seed = cfg["seed"] + 1000 * (wid + 1)
    net, _ = load_b(cfg["init"], dev, vmlp=True); frozen, _ = load_b(cfg["init"], dev, vmlp=False)
    texts, _ = team_variants_b(cfg["variants"], seed, cfg["p_keep"], cfg["max_swap"])
    ro = Rollout(net, dev, texts, conc=cfg["conc"], view=cfg["view"], seed=seed, shares=cfg["shares"], ko_weight=cfg["ko_weight"], hide_ids=True, gamma=cfg.get("gamma", 0.99), lam=cfg.get("lam", 0.95), temp=cfg.get("temp", 1.0))
    my_ver = -1; cache = {}; chunk_i = 0
    def refresh(v):
        for _try in range(50):
            f = out / "weights" / f"w_{v:06d}.pt"
            try:
                sd = torch.load(f, map_location=dev, weights_only=False); net.load_state_dict(sd); return True
            except Exception: time.sleep(0.2)
        return False
    while not stop_evt.is_set():
        v = ver.value
        if v != my_ver and refresh(v): my_ver = v
        if chunk_i % cfg["resample_every"] == 0:
            pool = sorted((out / "pool").glob("ckpt_*.pt"))
            pick = random.Random(seed + chunk_i).sample(pool, min(3, len(pool))) if pool else []
            nets = []
            for pth in pick:
                if str(pth) not in cache:
                    try: cache[str(pth)] = load_b(pth, dev)[0]
                    except Exception: continue
                nets.append(cache[str(pth)])
            if len(cache) > 12:
                for k in list(cache)[:-12]: cache.pop(k, None)
            ro.set_opponents(frozen, nets)
        g0 = ro.games; st0 = {k: list(v_) for k, v_ in ro.stats.items()}; fb0 = ro.fallbacks()
        tr = ro.run(cfg["chunk"]); chunk_i += 1
        payload = dict(wid=wid, ver=my_ver, batch=collate(tr), n_games=ro.games - g0, ret=[t["ret_game"] for t in tr], fallbacks=ro.fallbacks() - fb0,
                       stats={k: [ro.stats[k][0] - st0[k][0], ro.stats[k][1] - st0[k][1]] for k in ro.stats}, turns=ro.counts.get("turns", 0), trunc=ro.counts.get("truncated", 0))
        ro.counts = {}
        while not stop_evt.is_set():
            try: q.put(payload, timeout=1.0); break
            except queue.Full: continue
