"""A Net2 (greedy, with memory) vs the built-in simple_heuristics, played through the text channel (pikapro venv, repo root).

  dbl_seat_eval.py CHECKPOINT.pt --view human|real [--pairs 100] [--games 8] [--seed 777] [--conc 400] [--sample] [--out FILE.json]

Same game set as net2_vs_heuristics.py: the unseen "hourly" team pairs, `games` games per pair and side (so 100 pairs x 8 x 2 = 1,600 games), the net always on player 0 with the pair's two teams swapped
in turn. Unlike the native environment (VecEnv, which builds the observation in Rust from the engine's own state), every seat here is a `ChannelSession` fed with what a Showdown client would see, so
the inputs can be the ones a human log gives: --view human gives the net the log-built kind of request (estimated stats, percentage HP, 8/8 PP), no team text, and the previous action as the log shows
it (dbl_playout.default_view / Seat); --view real gives the engine's own request. Also counted from each game's log: the net's partner attacks (single-target damaging moves aimed at its own partner;
damaging spread moves that also hit it) and repeated Protects."""
import json, os, sys, time
from pathlib import Path
os.environ.setdefault("PIKAPRO_USAGE", str(Path(__file__).resolve().parents[3] / "vendor/pikapro/work/usage/doubles_md_usage.txt"))
for _v in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "RAYON_NUM_THREADS"): os.environ.setdefault(_v, "1")
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np, torch
import pikapro
import dbl_net2 as N, net2_runtime as R, dbl_pairs as P, dbl_common as C, dbl_playout as DP, human_convert as H

PROTECT = {"protect", "detect", "spikyshield", "kingsshield", "banefulbunker", "obstruct", "silktrap", "burningbulwark", "wideguard", "quickguard", "maxguard"}
SINGLE = {"normal", "any", "adjacentFoe", "adjacentAlly", "adjacentAllyOrSelf"}


def game_stats(lines, me="p1"):
    """From a spectator log: the net's (= me) move lines. Returns dict(moves, damaging, ally_single, ally_spread, protects, protect_repeats)."""
    cats, tg = H.move_cats(), H.move_targets(); partner = {"a": "b", "b": "a"}
    d = dict(moves=0, damaging=0, ally_single=0, ally_spread=0, ally_target_field=0, protects=0, protect_repeats=0, vol_switches=0); last_protect = {}; turn = 0; used_this_turn = set(); can_vol = False
    for x in lines:
        q = x.split("|")
        if len(q) > 2 and q[1] == "turn": turn = int(q[2]); used_this_turn = set(); can_vol = True
        elif len(q) > 2 and q[1] in ("move", "upkeep", "cant"): can_vol = False
        if len(q) > 3 and q[1] == "switch" and can_vol and q[2][:2] == me and "[from]" not in "".join(q[4:]): d["vol_switches"] += 1      # a switch chosen as the turn's action (before the turn's first move; not a replacement after a faint, not a pivot)
        if len(q) < 5 or q[1] != "move" or q[2][:2] != me: continue
        tail = "".join(q[5:])
        if "[from]" in tail: continue
        mid = H.tid(q[3]); slot = q[2][2]; d["moves"] += 1
        if cats.get(mid, "Status") != "Status": d["damaging"] += 1
        if mid in PROTECT:
            d["protects"] += 1
            if last_protect.get(slot) == turn - 1: d["protect_repeats"] += 1
            last_protect[slot] = turn
        if cats.get(mid, "Status") == "Status": continue
        if q[4][:2] == me and q[4] != q[2]: d["ally_target_field"] += 1               # the definition of dbl_loss_review.py: the log names the partner as the target
        if tg.get(mid, "normal") in SINGLE and q[4][:2] == me and q[4][2] == partner[slot]: d["ally_single"] += 1
        if "[spread]" in tail:
            hit = tail.split("[spread]")[1].strip().split(",")
            if any(h.strip().startswith(me + partner[slot]) for h in hit): d["ally_spread"] += 1
    return d


def play(net, dev, view, pairs, games, seed, conc=400, greedy=True, log=print):
    pool = {t["id"]: t["text"] for t in P.load_pool()}; jobs = []
    for pi, (a, b) in enumerate(pairs):
        for swap in (0, 1):
            ta, tb = (pool[a], pool[b]) if swap == 0 else (pool[b], pool[a])
            for g in range(games): jobs.append((pi, swap, g, ta, tb))
    n_games = len(jobs); wins = np.zeros((len(pairs), 2 * games), np.float32); ties = 0; stats = []; nxt = 0
    actor = R.Actor(net, conc, dev, seed=seed); active = [None] * conc; done = 0; t0 = time.time(); fallbacks0 = DP.STATS["fallbacks"]; rounds = 0
    def start(slot):
        nonlocal nxt
        if nxt >= len(jobs): active[slot] = None; return
        pi, swap, g, ta, tb = jobs[nxt]; nxt += 1
        bs = int(np.random.default_rng([seed, pi, swap, g]).integers(1 << 30)); bt = pikapro.Battle(C.FORMAT, [ta, tb], bs, log=True)
        active[slot] = dict(job=(pi, swap, g), bt=bt, net=DP.Seat(bt, 0, "richer", ta, view=view), opp=DP.Seat(bt, 1, "richer", tb, view="real"), seed=bs); actor.reset(np.array([slot]))
    for s in range(conc): start(s)
    while any(x is not None for x in active) and rounds < 3000:
        rounds += 1; todo = [s for s, x in enumerate(active) if x is not None and x["net"].needs()]
        if todo:
            obs = np.stack([active[s]["net"].s.obs for s in todo]); mask = np.stack([active[s]["net"].s.mask for s in todo])
            out = actor.act(np.array(todo), obs, mask, greedy=greedy, res=np.stack([active[s]["net"].res for s in todo]))
            for t, s in enumerate(todo): active[s]["net"].act(int(out["a"][t]))
        for s, x in enumerate(active):
            if x is None: continue
            if x["opp"].needs(): x["opp"].act(x["opp"].s.choose_builtin("simple_heuristics", x["seed"] + rounds))
        for s, x in enumerate(active):
            if x is None: continue
            bt = x["bt"]
            if not bt.over and bt.turn <= 100: x["net"].sync(); x["opp"].sync();
            if x["net"].vis is not None: actor.mem.pa[s] = x["net"].vis; x["net"].vis = None
            if bt.over or bt.turn > 100:
                pi, swap, g = x["job"]; w = bt.winner
                if bt.over and w == 0: wins[pi, swap * games + g] = 1.0
                elif (not bt.over) or w is None: ties += 1
                stats.append(game_stats(list(bt.log("spectator")))); done += 1
                if done % 200 == 0: log(f"  {done}/{n_games} games, {time.time() - t0:.0f} s")
                start(s)
    return wins, ties, stats, DP.STATS["fallbacks"] - fallbacks0, time.time() - t0


if __name__ == "__main__":
    a = sys.argv; ck = a[1]; view = a[a.index("--view") + 1]; npairs = int(a[a.index("--pairs") + 1]) if "--pairs" in a else 100; games = int(a[a.index("--games") + 1]) if "--games" in a else 8
    seed = int(a[a.index("--seed") + 1]) if "--seed" in a else 777; conc = int(a[a.index("--conc") + 1]) if "--conc" in a else 400; outf = a[a.index("--out") + 1] if "--out" in a else None
    dev = torch.device("cuda" if torch.cuda.is_available() else "cpu"); net = N.load_net2(ck, dev)
    w, ties, st, fb, dt = play(net, dev, view, P.pair_set("hourly")[:npairs], games, seed, conc, greedy="--sample" not in a, log=lambda *x: print(*x, flush=True))
    m, lo, hi = P.pair_stats(w.mean(1)); tot = {k: sum(s[k] for s in st) for k in st[0]}
    res = dict(checkpoint=ck, view=view, pairs=npairs, games=int(w.size), win_rate=m, ci95=[lo, hi], ties_or_truncated=ties, engine_fallbacks=fb, seconds=dt,
               per_pair=[float(x) for x in w.mean(1)], partner_attack_single_per_move=tot["ally_single"] / max(tot["moves"], 1), partner_attack_spread_per_move=tot["ally_spread"] / max(tot["moves"], 1),
               partner_attack_target_field_per_move=tot["ally_target_field"] / max(tot["moves"], 1), partner_attack_any_per_damaging_move=(tot["ally_single"] + tot["ally_spread"]) / max(tot["damaging"], 1), repeated_protect_rate=tot["protect_repeats"] / max(tot["protects"], 1), totals=tot)
    print(f"{view} view, {ck}: {100 * m:.1f}% [{100 * lo:.1f}, {100 * hi:.1f}] on {w.size} games ({dt:.0f} s, ties/truncated {ties}, engine fallbacks {fb})")
    print(f"  partner attacks per move: single-target {100 * res['partner_attack_single_per_move']:.2f}%, spread-also-hits-partner {100 * res['partner_attack_spread_per_move']:.2f}%, partner named as target in the log {100 * res['partner_attack_target_field_per_move']:.2f}%; repeated Protect {100 * res['repeated_protect_rate']:.1f}% of {tot['protects']} Protects")
    if outf: Path(outf).write_text(json.dumps(res, indent=1))
