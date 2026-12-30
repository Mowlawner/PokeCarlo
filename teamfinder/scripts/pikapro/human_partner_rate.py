"""How often do the HUMANS in the training logs hit their own partner? (pikapro venv or any python with numpy; run from the repo root)

  human_partner_rate.py OUT.json SOURCE [SOURCE ...]        SOURCE: a VGC-Bench json {id: [time, log]} or a directory of replay jsons {log, ...}

For every move line of either player (not `[from]` ones): damaging moves (Showdown's category) counted as
  single-target at the partner: a single-target move whose log target is the mover's own partner (a deliberate aim, or a redirect);
  spread that also hits the partner: a damaging move whose `[spread]` list holds the partner (Earthquake, Surf, Discharge, ...);
  partner named as target in the log: dbl_loss_review.py's old definition (the move line's target field is a Pokemon of the mover's side that is not itself).
Rates are per move and per damaging move, with game-level bootstrap intervals (games resampled), and by outcome (the moves of the winner and the loser)."""
import json, sys
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE))
import human_convert as H
from dbl_seat_eval import PROTECT, SINGLE


def stats_for(lines, me, cats, tg):
    partner = {"a": "b", "b": "a"}; d = np.zeros(8); last = {}; turn = 0       # moves, damaging, single_at_partner, spread_hits_partner, target_field, protects, protect_repeats, status_at_partner
    for x in lines:
        q = x.split("|")
        if len(q) > 2 and q[1] == "turn":
            try: turn = int(q[2])
            except ValueError: pass
        if len(q) < 5 or q[1] != "move" or q[2][:2] != me: continue
        tail = "".join(q[5:])
        if "[from]" in tail: continue
        mid = H.tid(q[3]); slot = q[2][2]; d[0] += 1; cat = cats.get(mid, "Status")
        if mid in PROTECT:
            d[5] += 1
            if last.get(slot) == turn - 1: d[6] += 1
            last[slot] = turn
        if cat == "Status": continue
        d[1] += 1
        if q[4][:2] == me and q[4] != q[2]: d[4] += 1
        if tg.get(mid, "normal") in SINGLE and q[4][:2] == me and len(q[4]) > 2 and q[4][2] == partner[slot]: d[2] += 1
        if "[spread]" in tail and any(h.strip().startswith(me + partner[slot]) for h in tail.split("[spread]")[1].strip().split(",")): d[3] += 1
    return d


def main():
    out = sys.argv[1]; cats, tg = H.move_cats(), H.move_targets(); res = {}
    for src in sys.argv[2:]:
        p = Path(src); rows = []
        logs = [json.loads(f.read_text(encoding="utf-8")).get("log", "") for f in sorted(p.glob("*.json"))] if p.is_dir() else [v[1] for v in json.load(open(p, encoding="utf-8")).values()]
        for log in logs:
            lines = log.split("\n"); win = next((x.split("|")[2] for x in lines if x.startswith("|win|")), None); names = {}
            for x in lines:
                q = x.split("|")
                if len(q) > 3 and q[1] == "player" and q[3]: names[q[2]] = q[3]
            if win is None or len(names) < 2: continue
            for me in ("p1", "p2"): rows.append((stats_for(lines, me, cats, tg), 1 if names.get(me) == win else 0))
        A = np.array([r[0] for r in rows]); W = np.array([r[1] for r in rows]); rng = np.random.default_rng(1)
        def rate(M, k, den): return float(M[:, k].sum() / max(M[:, den].sum(), 1))
        def boot(M, k, den): idx = rng.integers(0, len(M), (2000, len(M))); v = np.array([M[i][:, k].sum() / max(M[i][:, den].sum(), 1) for i in idx[:300]]); return [float(np.percentile(v, 2.5)), float(np.percentile(v, 97.5))]
        r = dict(player_games=len(A), moves=int(A[:, 0].sum()), damaging=int(A[:, 1].sum()))
        for nm, k in (("single_target_at_partner", 2), ("spread_also_hits_partner", 3), ("partner_named_as_target", 4)):
            r[nm + "_per_move"] = rate(A, k, 0); r[nm + "_per_move_ci"] = boot(A, k, 0); r[nm + "_per_move_winners"] = rate(A[W == 1], k, 0); r[nm + "_per_move_losers"] = rate(A[W == 0], k, 0)
        r["games_with_a_single_target_partner_attack"] = float((A[:, 2] > 0).mean()); r["repeated_protect_rate"] = rate(A, 6, 5); r["protects"] = int(A[:, 5].sum())
        res[src] = r; print(src, json.dumps(r, indent=1))
    Path(out).write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
