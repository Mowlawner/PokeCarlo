"""Running a Net2 in an environment or a Showdown game (pikapro venv): the per-game memory it reads and the batched actor.

Memory = what the net saw at its previous two decisions (12 Pokemon rows x [present, active, fainted, hp, status(6), boosts(7)] taken from the first 17 values of each
`basic` row) plus the joint choice it made last time (as two 47-way slot actions; -1 after a team preview). It is rebuilt only from the net's own earlier observations
and choices, so it holds nothing the player did not know. The same recipe built the human-game dataset (human_build_dataset.py)."""
import numpy as np, torch
import dbl_net2 as N

MON_BASIC, PER_ROW, ROWS, SLOT, J = 136, 17, 12, 47, 47 * 47
MEM = ROWS * PER_ROW


def mem_of(obs):
    """obs [n, OBS] float -> [n, 204] float32 (the first 17 values of each of the 12 basic rows)."""
    o = np.asarray(obs, np.float32)
    return o[:, :ROWS * MON_BASIC].reshape(len(o), ROWS, MON_BASIC)[:, :, :PER_ROW].reshape(len(o), MEM)


def slots_of(a):
    """joint choice index -> (slot0, slot1) in 47-space; preview orders (>= 2209) -> (-1, -1)."""
    a = np.asarray(a, np.int64); ok = (a >= 0) & (a < J)
    return np.where(ok, a // SLOT, -1), np.where(ok, a % SLOT, -1)


def split_ids(obs):
    """full richer observation [n, OBS] -> (obs with the identity columns zeroed, ids int64 [n, 84])."""
    o = np.array(obs, np.float32, copy=True); ids = np.rint(o[:, N.ID_START:N.ID_START + N.ID_N]).astype(np.int64); o[:, N.ID_START:N.ID_START + N.ID_N] = 0
    return o, np.maximum(ids, 0)


def hide(ids, rng, hide_row=0.25, hide_tok=0.10):
    """Randomly hide identities (training only): a whole row with probability hide_row, otherwise each token with probability hide_tok."""
    n = len(ids); v = ids.reshape(n, 12, 7).copy()
    keep = (rng.random((n, 12, 1)) >= hide_row) & (rng.random((n, 12, 7)) >= hide_tok)
    return (v * keep).reshape(n, 84)


class Mem:
    """Per-environment memory for one seat."""
    def __init__(self, n):
        self.n = n; self.m1 = np.zeros((n, MEM), np.float32); self.m2 = np.zeros((n, MEM), np.float32); self.pa = np.full((n, 2), -1, np.int64)

    def reset(self, rows):
        self.m1[rows] = 0; self.m2[rows] = 0; self.pa[rows] = -1

    def inputs(self, rows):
        return np.concatenate([self.m1[rows], self.m2[rows]], 1), self.pa[rows].copy()

    def commit(self, rows, obs_rows, a):
        self.m2[rows] = self.m1[rows]; self.m1[rows] = mem_of(obs_rows); s0, s1 = slots_of(a); self.pa[rows, 0] = s0; self.pa[rows, 1] = s1


def tempered(dist, mask, temp):
    """The distribution actually sampled from at sampling temperature `temp` (probabilities proportional to p**(1/temp) over the legal moves). temp 1 returns `dist` unchanged. The PPO loss must use this same object, so that log-probabilities, ratio and entropy refer to the policy the moves came from."""
    if temp == 1.0: return dist
    return torch.distributions.Categorical(logits=dist.logits.masked_fill(~mask, -1e9) / temp)


class Actor:
    """A Net2 acting for one seat of n environments (own memory). `act` returns the choices and everything the PPO update needs to recompute them."""
    def __init__(self, net, n, dev, hide_ids=False, seed=0, temp=1.0):
        self.net, self.mem, self.dev, self.hide_ids, self.temp = net, Mem(n), dev, hide_ids, temp; self.rng = np.random.default_rng(seed)

    def act(self, rows, obs, mask, greedy=False, res=None):
        """rows: env indices that must act; obs/mask: their rows. Returns dict(a, logp, value, x, ids, mem, prev, opp_logits)."""
        x, ids = split_ids(obs)
        if self.hide_ids: ids = hide(ids, self.rng)
        mem, prev = self.mem.inputs(rows); T = lambda z, dt=None: torch.as_tensor(z, dtype=dt).to(self.dev)
        m = T(mask, torch.bool); m = m | ~m.any(-1, keepdim=True)
        with torch.no_grad():
            kw = dict(res=T(res, torch.float32)) if (res is not None and getattr(self.net, "use_res", False)) else {}
            dist, value, ol = self.net(T(x), T(ids, torch.long), T(mem), T(prev, torch.long), m, with_opp=True, **kw)
            if not greedy: dist = tempered(dist, m, self.temp)
            a = dist.probs.argmax(-1) if greedy else dist.sample(); logp = dist.log_prob(a)
        a = a.cpu().numpy(); self.mem.commit(rows, obs, a)
        return dict(a=a, logp=logp.cpu().numpy(), value=value.cpu().numpy(), x=x, ids=ids, mem=mem, prev=prev)

    def reset(self, rows):
        self.mem.reset(rows)


def eval_vs_heuristics(net, dev, pairs, games, seed, threads=10, greedy=True, **env_kw):
    """As dbl_common.eval_pairs_vs_heuristics, for a Net2 with memory (greedy): wins[pair, 2*games]."""
    import dbl_common as C, dbl_pairs as P, pikapro.rl as rl
    pool = {t["id"]: t["text"] for t in P.load_pool()}; entries = []
    for a, b in pairs: entries += [(pool[a], pool[b]), (pool[b], pool[a])]
    env = rl.VecEnv(C.FORMAT, n=len(entries), threads=threads, seed=seed, teams=entries, opponent="simple_heuristics", observation="richer", masks="joint", reward="terminal", max_turns=100, **env_kw)
    step = env.reset(seed=seed); actor = Actor(net, len(entries), dev); n = len(entries)
    wins = np.zeros((n, games), np.float32); done_n = np.zeros(n, int); ties = 0; guard = 0
    while done_n.min() < games and guard < 5000:
        guard += 1; rows = np.flatnonzero(step.needs_action[:, 0]); actions = np.full((n, 2), -1, np.int64)
        if len(rows): actions[rows, 0] = actor.act(rows, step.obs[rows, 0], step.masks[rows, 0], greedy=greedy)["a"]
        step = env.step(actions); d = step.terminated | step.truncated
        for i in np.flatnonzero(d & (done_n < games)):
            wins[i, done_n[i]] = 1.0 if step.winner[i] == 0 else 0.0; ties += int(step.winner[i] < 0); done_n[i] += 1
        if d.any(): actor.reset(np.flatnonzero(d))
    return wins.reshape(len(pairs), 2 * games), ties, len(env.take_errors())
