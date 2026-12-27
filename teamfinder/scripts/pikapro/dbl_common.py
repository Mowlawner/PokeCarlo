"""Doubles pilot (pikapro venv): Reg M-D VGC env helpers, the junk-team pools, a multi-env wrapper and engine-side pair evaluation."""
from __future__ import annotations
import sys
from pathlib import Path
from types import SimpleNamespace
import numpy as np
import torch
import pikapro, pikapro.rl as rl
sys.path.insert(0, str(Path(__file__).resolve().parent))
import dbl_pairs as P
from agent_net import Agent

FORMAT = "championsvgc"          # = gen9championsvgc2026regmd (Reg M-D is pikapro's current regulation)
OBS, ACTIONS = 1688, 2569


def team_pool(ids_or_texts, by_id=True):
    pool = {t["id"]: t["text"] for t in P.load_pool()}
    texts = [pool[i] for i in ids_or_texts] if by_id else list(ids_or_texts)
    tp = rl.teams.from_export_texts(texts, FORMAT, labels=list(ids_or_texts) if by_id else None)
    assert len(tp) == len(texts), f"pikapro rejected {len(texts) - len(tp)} teams"
    return tp


def junk_pool(n, seed):
    """n freshly generated legal junk teams: pikapro's RandomTeams 'uniform' (every legal choice drawn uniformly: random moves, items, spreads)."""
    pairs = pikapro._pikapro._episode_teams(pikapro.RandomTeams(FORMAT, "uniform"), FORMAT, (n + 1) // 2, seed)
    texts = [a for a, b in pairs] + [b for a, b in pairs]
    texts = texts[:n]
    return rl.teams.from_export_texts(texts, FORMAT)


class Multi:
    """Several VecEnvs stepped in turn and presented as one (rows concatenated). Same attributes the trainer reads from a VecEnv step."""
    def __init__(self, envs):
        self.envs = envs; self.n = sum(e.n for e in envs); self.sizes = [e.n for e in envs]
        self.obs_shape = envs[0].obs_shape; self.mask_width = envs[0].mask_width

    def _cat(self, steps):
        f = lambda k: np.concatenate([getattr(s, k) for s in steps], 0)
        return SimpleNamespace(obs=f("obs"), masks=f("masks"), needs_action=f("needs_action"), reward=f("reward"), terminated=f("terminated"),
                               truncated=f("truncated"), winner=f("winner"))

    def reset(self, seed=0):
        return self._cat([e.reset(seed=seed + 1000 * i) for i, e in enumerate(self.envs)])

    def step(self, actions):
        out, o = [], 0
        for e, n in zip(self.envs, self.sizes):
            out.append(e.step(actions[o:o + n])); o += n
        return self._cat(out)

    def take_errors(self):
        return [x for e in self.envs for x in e.take_errors()]


def greedy_fn(net, dev):
    def act(obs, mask):
        m = torch.as_tensor(mask).to(dev); asked = m.any(-1)
        with torch.no_grad():
            dist, _ = net(torch.as_tensor(obs).to(dev), m | ~asked[:, None])
            a = dist.probs.argmax(-1)
        return np.where(asked.cpu().numpy(), a.cpu().numpy(), -1)
    return act


def eval_pairs_vs_heuristics(net, dev, pairs, games, seed, threads=10):
    """The net and simple_heuristics play each team pair, then swap teams (the net keeps its seat): wins[pair, 2*games] with games per orientation.
    pairs: list of (id_a, id_b). Returns (wins array of 0/1, ties, errors)."""
    pool = {t["id"]: t["text"] for t in P.load_pool()}
    entries = []
    for a, b in pairs: entries += [(pool[a], pool[b]), (pool[b], pool[a])]
    env = rl.VecEnv(FORMAT, n=len(entries), threads=threads, seed=seed, teams=entries, opponent="simple_heuristics", observation="basic", masks="joint",
                    reward="terminal", max_turns=100)
    step = env.reset(seed=seed); act = greedy_fn(net, dev)
    wins = np.zeros((len(entries), games), np.float32); done_n = np.zeros(len(entries), int); ties = 0
    guard = 0
    while done_n.min() < games and guard < 5000:
        guard += 1
        a = act(step.obs[:, 0], step.masks[:, 0]); actions = np.full((len(entries), 2), -1, np.int64); actions[:, 0] = a
        step = env.step(actions)
        d = step.terminated | step.truncated
        for i in np.flatnonzero(d & (done_n < games)):
            wins[i, done_n[i]] = 1.0 if step.winner[i] == 0 else 0.0; ties += int(step.winner[i] < 0); done_n[i] += 1
    return wins.reshape(len(pairs), 2 * games), ties, len(env.take_errors())


def load_net(path, dev="cpu"):
    ck = torch.load(path, map_location=dev, weights_only=False)
    hidden = (ck.get("args") or {}).get("hidden", 512)
    a = Agent(OBS, ACTIONS, hidden).to(dev); a.load_state_dict(ck["model"]); return a.eval()
