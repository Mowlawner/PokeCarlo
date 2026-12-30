"""Playouts from engine Battle positions with a net on both sides (pikapro venv, repo root).

A `Side` keeps a ChannelSession fed with the battle's own text log from that player's view (what a Showdown client would see) plus the request, so the
net reads exactly the observation it reads through the Showdown bridge. `step_all` plays many battles in lock step with one batched forward pass."""
import os, sys, json
from pathlib import Path
import numpy as np, torch
sys.path.insert(0, str(Path(__file__).resolve().parent))
import pikapro, pikapro.rl as rl
from pikapro import Battle

FMT = "gen9championsvgc2026regmd"
STATS = {"fallbacks": 0, "decisions": 0}


def _request_text(txt, view="real", team=None):
    """What request the net reads. view "real": the engine's request (exact stats, PP, HP). "human": the request as a human log builds it (human_convert.human_view_request: estimated stats, percentage HP,
    8/8 PP), what the stage (a) nets trained on. "strip": exact stats removed (the old DBL_HUMAN_VIEW=1). The default view is the environment variable DBL_REQUEST_VIEW (DBL_HUMAN_VIEW=1 means "strip")."""
    if view == "real": return txt
    r = json.loads(txt)
    if view == "human":
        import human_convert as H
        return json.dumps(H.human_view_request(r, team or []))
    for p in r.get("side", {}).get("pokemon", []): p.pop("stats", None)
    return json.dumps(r)


def default_view():
    return os.environ.get("DBL_REQUEST_VIEW") or ("strip" if os.environ.get("DBL_HUMAN_VIEW") == "1" else "real")


class Seat:
    def __init__(self, battle, side, kind, team_text, warm=True, view=None):
        self.b, self.side = battle, side; self.view = view or default_view()
        import human_convert as _H; self.team = _H.parse_export(team_text) if team_text else []
        # view "human": the session is not given the team text (it would read the exact stat points and natures from it instead of the request's estimated stats, which is what the stage (a) nets trained on)
        self.s = rl.ChannelSession(FMT, observation=kind, masks="joint", team=None if self.view == "human" else team_text)
        self.dec = None; self.vis = None; self.win_lines = []           # win_lines: the log lines since this seat's last decision (for the last-move-outcome input)
        self.n_log = 0; self.pending = None          # n_log counts EVENTS (Battle.log's `start` is an event index, not a line index)
        if warm and battle.turn > 0 or (warm and battle.request_kind(side) not in ("team_preview", "wait") and battle.event_count > 0):
            # A seat made on a battle that is already under way (a replayed or forked position) has not seen the team-preview request a seat made at the start has. The session keeps what it learned
            # from it (own team size, left-out Pokemon), so without this it reads a different observation from the one the original game's seat read. Feed it the way the original was fed.
            f = Battle(FMT, battle.teams(), battle.seed)
            pre = f.log(side); self.n_log = f.event_count; self.s.feed_many(pre)
            if f.request_kind(side) != "wait": self.s.feed("|request|" + _request_text(f.request_json(side), self.view, self.team))
        self.sync()

    def sync(self):
        lines = self.b.log(self.side, start=self.n_log)
        self.n_log = self.b.event_count
        if lines: self.s.feed_many(lines); self.win_lines.extend(lines)
        if self.dec is not None and self.view == "human": self.vis = self._visible(lines)
        self.dec = None
        if not self.b.over and self.b.request_kind(self.side) != "wait":
            self.s.feed("|request|" + _request_text(self.b.request_json(self.side), self.view, self.team))

    @property
    def res(self):
        """What happened to this player's own moves since its last decision (human_convert.window_results), int8 [14]: the last-move-outcome input of nets that have one."""
        import human_convert as _H
        return _H.window_results(self.win_lines, "p1" if self.side == 0 else "p2")

    def needs(self):
        return (not self.b.over) and self.b.request_kind(self.side) != "wait" and self.s.needs_action

    NEEDS_TARGET = {"normal", "any", "adjacentAlly", "adjacentAllyOrSelf", "adjacentFoe"}

    def _visible(self, lines):
        """The previous-action input as a log-built one has it (human_convert.choice_for): per slot, the move (with the target the log shows, so a redirected move shows its real target) or the switch that the
        log shows; -1 where the log shows nothing (the Pokemon fainted or was stopped before moving) once the turn is over. Mid-turn (a pivot request) the chosen action stays. Used for view "human"."""
        me = "p1" if self.side == 0 else "p2"; acts = self.dec["acts"]; out = [-1, -1]; seen = [False, False]; moved_any = False
        turn_over = any(x.startswith(("|turn|", "|upkeep")) for x in lines)
        for x in lines:
            q = x.split("|")
            if len(q) < 3: continue
            if q[1] == "move" and len(q) > 4:
                tail = "".join(q[5:]); moved_any = True
                if q[2][:2] == me and "[from]" not in tail and "[still]" not in tail:
                    k = 0 if q[2][2] == "a" else 1
                    if not seen[k] and 0 <= acts[k] < 40:
                        seen[k] = True; mi = acts[k] // 10; g = (acts[k] // 5) % 2; mv = (self.dec["moves"][k] or [None] * 4)[mi] if mi < len((self.dec["moves"][k] or [])) else None
                        code = 0
                        if mv is not None and mv in self.NEEDS_TARGET and q[4]: code = (1 + (0 if q[4][2] == "a" else 1)) if q[4][:2] != me else (3 + (0 if q[4][2] == "a" else 1))
                        out[k] = mi * 10 + g * 5 + code
            elif q[1] == "switch" and q[2][:2] == me and not moved_any and "[from]" not in "".join(q[5:]):
                k = 0 if q[2][2] == "a" else 1
                if not seen[k] and 40 <= acts[k] < 46: seen[k] = True; out[k] = acts[k]
        for k in (0, 1):
            if not seen[k]: out[k] = acts[k] if (acts[k] == 46 or not turn_over) else -1
        return np.array(out, np.int64)

    def act(self, a):
        self.win_lines = []
        if not isinstance(a, str) and 0 <= int(a) < 47 * 47 and str(self.s.request_kind) in ("move",):
            req = json.loads(self.b.request_json(self.side)); self.dec = dict(acts=(int(a) // 47, int(a) % 47), moves=[[m.get("target") for m in (x or {}).get("moves", [])] for x in req.get("active", [])] + [None] * 2)
        else: self.dec = None
        txt = self.s.choice([int(a)]) if not isinstance(a, str) else a
        txt = txt.replace("/choose ", "", 1) if txt.startswith("/choose ") else txt
        self.last_txt = txt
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
