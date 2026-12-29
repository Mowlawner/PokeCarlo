"""Playouts from engine Battle positions with a net on both sides (pikapro venv, repo root).

A `Side` keeps a ChannelSession fed with the battle's own text log from that player's view (what a Showdown client would see) plus the request, so the
net reads exactly the observation it reads through the Showdown bridge. `step_all` plays many battles in lock step with one batched forward pass."""
import sys, json
from pathlib import Path
import numpy as np, torch
sys.path.insert(0, str(Path(__file__).resolve().parent))
import pikapro, pikapro.rl as rl
from pikapro import Battle

FMT = "gen9championsvgc2026regmd"
STATS = {"fallbacks": 0, "decisions": 0}


class Seat:
    def __init__(self, battle, side, kind, team_text):
        self.b, self.side = battle, side
        self.s = rl.ChannelSession(FMT, observation=kind, masks="joint", team=team_text)
        self.n_log = 0; self.pending = None
        self.sync()

    def sync(self):
        lines = self.b.log(self.side, start=self.n_log)
        self.n_log += len(lines)
        if lines: self.s.feed_many(lines)
        if not self.b.over and self.b.request_kind(self.side) != "wait":
            self.s.feed("|request|" + self.b.request_json(self.side))

    def needs(self):
        return (not self.b.over) and self.b.request_kind(self.side) != "wait" and self.s.needs_action

    def act(self, a):
        txt = self.s.choice([int(a)]) if not isinstance(a, str) else a
        txt = txt.replace("/choose ", "", 1) if txt.startswith("/choose ") else txt
        try:
            self.b.submit(self.side, self.b.parse_choice(self.side, txt))
        except ValueError:                # the session's mask and the engine disagreed (about 1 in 300 games): play a random engine-legal choice and count it
            STATS["fallbacks"] += 1
            ch = self.b.legal_choices(self.side); self.b.submit(self.side, ch[STATS["fallbacks"] % len(ch)])


def net_actions(net, obs, masks, sample, gen):
    m = torch.as_tensor(masks)
    with torch.no_grad():
        dist, _ = net(torch.as_tensor(obs), m | ~m.any(-1, keepdim=True))
        if sample: return torch.multinomial(dist.probs, 1, generator=gen)[:, 0].numpy()
        return dist.probs.argmax(-1).numpy()


def step_all(seats, net, sample=True, gen=None, forced=None):
    """One decision round for every battle: seats[i] = (seat_p1, seat_p2). Returns the number of battles still running.
    forced: optional {(i, side): action_index_or_text} used instead of the net for that seat this round."""
    todo = []
    for i, (a, b) in enumerate(seats):
        if a.b.over: continue
        for st in (a, b):
            if st.needs(): todo.append((i, st))
    if not todo: return 0
    obs = np.stack([st.s.obs for _, st in todo]); masks = np.stack([st.s.mask for _, st in todo])
    acts = net_actions(net, obs, masks, sample, gen); STATS["decisions"] += len(todo)
    for (i, st), act in zip(todo, acts):
        f = (forced or {}).get((i, st.side))
        st.act(f if f is not None else act)
    for i, (a, b) in enumerate(seats):
        if not a.b.over: a.sync(); b.sync()
    return sum(not a.b.over for a, _ in seats)
