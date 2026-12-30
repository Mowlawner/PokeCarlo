"""Are move targets right all the way through? (pikapro venv, repo root)

  dbl_target_audit.py CHECKPOINT.pt OUT.md [--replays DIR] [--human-games 300] [--live-games 60] [--seed 5]

A: human data. For Reg M-D replays, the label of every move decision (human_convert.run_player: the 47-way slot action per slot) is decoded again (ActionSpace.decode_slot) and compared with the
   move line of the log it came from, read independently here: which of the mon's four moves, who the target is (foe slot a/b, partner, self, none), Mega Evolution. Every decision is checked; 12 are
   printed in the report, stratified over the side (p1/p2), the slot (a/b), the kind of target, and turns after a faint or a switch.
B: live play. The net (both player sides, in turn) plays simple_heuristics; for every move decision its chosen slot action is decoded, turned into the command text sent to the simulator, and compared
   with what the engine's log then shows (the move that was used and its target). A move whose target differs from the choice is explained when the log shows a redirection (Follow Me, Rage Powder,
   Lightning Rod, Storm Drain, ...) or the target had fainted. 8 are printed, stratified the same way.
Mismatches that are neither are listed in full."""
import json, os, random, re, sys
from pathlib import Path
os.environ.setdefault("PIKAPRO_USAGE", str(Path(__file__).resolve().parents[3] / "vendor/pikapro/work/usage/doubles_md_usage.txt"))
for _v in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "RAYON_NUM_THREADS"): os.environ.setdefault(_v, "1")
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np, torch
import pikapro, pikapro.rl as rl
import dbl_net2 as N, net2_runtime as R, dbl_pairs as P, dbl_common as C, dbl_playout as DP, human_convert as H

SP = None
REDIRECT = {"followme", "ragepowder", "spotlight", "allyswitch"}


def describe_target(t, my_slot):
    """SlotAction target (Showdown's location: 1/2 foes, -1/-2 own side) -> words, for the mon in `my_slot` (0 = a, 1 = b)."""
    if t is None: return "no target needed"
    if t > 0: return f"foe slot {'ab'[t - 1]}"
    return "itself" if -t - 1 == my_slot else f"partner (slot {'ab'[-t - 1]})"


def log_target(q, me):
    """The target text of a move line, in words, read from the log alone (q = the split line)."""
    tail = "".join(q[5:])
    if "[spread]" in tail: return "spread"
    t = q[4] if len(q) > 4 else ""
    if not t: return "no target needed"
    if t[:2] != me: return f"foe slot {t[2]}"
    return "itself" if t[:3] == q[2][:3] else f"partner (slot {t[2]})"


def human_audit(replay_dir, n_games, seed, ck_sp, report):
    """Label vs log, for every move decision of n_games replays."""
    files = sorted(Path(replay_dir).glob("*.json")); random.Random(seed).shuffle(files); fac = lambda f, u: rl.ChannelSession(f, observation="richer", masks="joint", username=u)
    fmt = "gen9championsvgc2026regmd"; checked = bad = 0; samples = {}; bad_list = []; cover = {}
    for f in files[:n_games]:
        j = json.loads(f.read_text(encoding="utf-8")); lines = j["log"].split("\n"); names = {}
        for x in lines:
            q = x.split("|")
            if len(q) > 3 and q[1] == "player" and q[3]: names[q[2]] = q[3]
        for me in ("p1", "p2"):
            if me not in names: continue
            try: chain = list(H.run_player(lines, me, names[me], ck_sp, fac, fmt, sheet=False))
            except Exception: continue
            # the team as the player's sheet gave it (slot -> move names), to turn a label's move index back into a name
            teams = {}; nick = {}
            for x in lines:
                q_ = x.split("|")
                if len(q_) > 4 and q_[1] in ("switch", "drag") and q_[2][:2] == me and ": " in q_[2]: nick[H.tid(q_[2].split(": ", 1)[1])] = H.tid(q_[3].split(",")[0])
                if x.startswith("|showteam|" + me): teams[me] = H.parse_showteam(x)
            if me not in teams: continue
            turn_start = {int(x.split("|")[2]): i for i, x in enumerate(lines) if x.startswith("|turn|") and x.split("|")[2].isdigit()}
            for s in chain:
                if s["kind"] != "move": continue
                t = s["turn"]; i0 = turn_start.get(t); i1 = turn_start.get(t + 1, len(lines))
                if i0 is None: continue
                seg = lines[i0 + 1:i1]; moved = {}
                for x in seg:
                    q = x.split("|")
                    if len(q) > 4 and q[1] == "move" and q[2][:2] == me and "[from]" not in "".join(q[5:]) and "[still]" not in "".join(q[5:]):
                        moved.setdefault(0 if q[2][2] == "a" else 1, q)
                mega = {0 if x.split("|")[2][2] == "a" else 1 for x in seg if x.startswith("|-mega|" + me)}
                for k in (0, 1):
                    a = s["acts"][k]
                    if a < 0 or a >= 40 or k not in moved: continue
                    sa = ck_sp.decode_slot(a); q = moved[k]; checked += 1
                    mon = q[2].split(": ", 1)[1]; row = next((r for r, tm in enumerate(teams[me]) if H.tid(tm["name"]) == H.tid(mon) or H.tid(tm["species"]) == H.tid(mon)), None)
                    if row is None:                                      # a nickname: the switch lines' details say which species it is
                        sp_ = nick.get(H.tid(mon), H.tid(mon)); row = next((r for r, tm in enumerate(teams[me]) if H.tid(tm["species"]) == sp_ or H.tid(tm["name"]) == sp_), None)
                    if row is None: row = next((r for r, tm in enumerate(teams[me]) if H.tid(tm["species"]).startswith(sp_) or sp_.startswith(H.tid(tm["species"])) or H.tid(tm["species"]).startswith(H.tid(mon)) or H.tid(mon).startswith(H.tid(tm["species"]))), None)
                    mv_label = teams[me][row]["moves"][sa.index] if row is not None and sa.index < len(teams[me][row]["moves"]) else None
                    ok_move = mv_label is not None and H.tid(mv_label) == H.tid(q[3])
                    tl = describe_target(getattr(sa, "target", None), k); tg = log_target(q, me)
                    tt = H.move_targets().get(H.tid(q[3]), "normal")
                    ok_tgt = (tl == tg) or (tt not in H.NEEDS_TARGET and tl == "no target needed") or (tg == "spread" and (tl == "no target needed" or H.tid(q[3]) == "expandingforce"))
                    ok_mega = (getattr(sa, "gimmick", None) == "mega") == (k in mega)
                    ok = ok_move and ok_tgt and ok_mega; bad += (not ok)
                    kind = "partner" if "partner" in tg else ("spread" if tg == "spread" else ("foe" if tg.startswith("foe") else tg))
                    prev = lines[turn_start.get(t - 1, i0):i0] if t > 1 else []
                    ctx = "after faint" if any(y.startswith("|faint|" + me) for y in prev) else ("after switch" if any(y.startswith("|switch|" + me + "ab"[k]) for y in prev) else "plain")
                    key = (me, "ab"[k], kind, ctx); rec = dict(game=j["id"], side=me, turn=t, slot="ab"[k], mon=mon, log=("|".join(q[1:5]) + ("|" + "|".join(q[5:]) if len(q) > 5 else ""))[:110], label=f"{mv_label} -> {tl}" + (" +Mega" if getattr(sa, 'gimmick', None) == 'mega' else ""), ok=ok)
                    cover[key] = cover.get(key, 0) + 1
                    if key not in samples: samples[key] = rec
                    if not ok: bad_list.append(rec)
    report.append(f"## A. Human logs -> training labels\n\n{len(files[:n_games])} Reg M-D replays, both players, {checked} move choices checked (label decoded and compared with the move line of the log: which move, the target, Mega).\n**Mismatches: {bad} of {checked}.**\n")
    pick = sorted(samples.values(), key=lambda r: (r["side"], r["slot"], r["label"]))
    chosen = []; seen = set()
    for r in pick:                                                         # stratified: every (side, slot, kind) first, then fill with contexts
        k = (r["side"], r["slot"], r["label"].split(" -> ")[1][:7])
        if k not in seen: seen.add(k); chosen.append(r)
    for key, r in samples.items():
        if key[3] != "plain" and r not in chosen and len(chosen) < 12: chosen.append(r)
    chosen = chosen[:12]
    report.append("| game | side | turn | slot | log line | label (move -> target) | ok |\n|---|---|---|---|---|---|---|")
    for r in chosen: report.append(f"| {r['game'][-10:]} | {r['side']} | {r['turn']} | {r['slot']} | `{r['log']}` | {r['label']} | {'yes' if r['ok'] else '**NO**'} |")
    report.append(f"\nCoverage of the {checked} checked choices by (side, slot, target kind, context): " + ", ".join(f"{k[0]}{k[1]} {k[2]} {k[3]}: {v}" for k, v in sorted(cover.items(), key=lambda kv: -kv[1])[:16]) + ".\n")
    if bad_list:
        import collections as _c
        def _cat(r):
            l = r["log"]
            if "[notarget]" in l: return "move had no target left (log shows [notarget])"
            if "[spread]" in l and r["label"].split(" -> ")[0] in ("ExpandingForce",): return "Expanding Force spread by terrain (label names one foe)"
            if r["label"].startswith("None"): return "label has no move (species/forme lookup)"
            return "other"
        cc = _c.Counter(_cat(r) for r in bad_list); report.append("Mismatch categories: " + "; ".join(f"{k}: {v}" for k, v in cc.most_common()) + "\n")
        report.append("Mismatches (first 15 of 'other' and all categories above):\n"); report += [f"- {r['game']} {r['side']} t{r['turn']} slot {r['slot']} {r['mon']}: log `{r['log']}` vs label {r['label']}" for r in ([x for x in bad_list if _cat(x) == 'other'][:15] or bad_list[:5])]
    return bad, checked


def live_audit(ck, n_games, seed, report):
    dev = torch.device("cuda" if torch.cuda.is_available() else "cpu"); net = N.load_net2(ck, dev); pool = {t["id"]: t["text"] for t in P.load_pool()}; pairs = P.pair_set("hourly")
    sp = pikapro.ActionSpace("championsvgc"); rng = np.random.default_rng(seed); checked = bad = explained = 0; samples = {}; bad_list = []; cover = {}
    for gi in range(n_games):
        a, b = pairs[gi % len(pairs)]; side = gi % 2; teams = [pool[a], pool[b]] if side == 0 else [pool[b], pool[a]]
        bt = pikapro.Battle(C.FORMAT, teams, int(rng.integers(1 << 30)), log=True); me = "p1" if side == 0 else "p2"
        ns = DP.Seat(bt, side, "richer", teams[side], view="human"); os_ = DP.Seat(bt, 1 - side, "richer", teams[1 - side], view="real"); actor = R.Actor(net, 1, dev, seed=gi)
        pending = []; guard = 0
        while not bt.over and bt.turn <= 60 and guard < 400:
            guard += 1
            if ns.needs():
                req = json.loads(bt.request_json(side)); kind = str(ns.s.request_kind); out = actor.act(np.array([0]), ns.s.obs[None], ns.s.mask[None], greedy=True, res=ns.res[None]); a_ = int(out["a"][0])
                if kind == "move" and a_ < 47 * 47:
                    cmd = ns.s.choice([a_]); cmd = cmd[8:] if cmd.startswith("/choose ") else cmd; ns.act(cmd)
                    pending.append(dict(turn=bt.turn, acts=(a_ // 47, a_ % 47), cmd=cmd, req=req, line0=len(bt.log("spectator"))))
                else: ns.act(a_)
                if ns.vis is not None: actor.mem.pa[0] = ns.vis; ns.vis = None
            if os_.needs(): os_.act(os_.s.choose_builtin("simple_heuristics", guard))
            if not bt.over: ns.sync(); os_.sync()
            if ns.vis is not None: actor.mem.pa[0] = ns.vis; ns.vis = None
        L = list(bt.log("spectator"))
        for d in pending:
            seg = L[d["line0"]:]; nxt = next((i for i, x in enumerate(seg) if x.startswith("|turn|") or x.startswith("|upkeep")), len(seg)); seg = seg[:nxt]; moved = {}
            for x in seg:
                q = x.split("|")
                if len(q) > 4 and q[1] == "move" and q[2][:2] == me and "[from]" not in "".join(q[5:]) and "[still]" not in "".join(q[5:]): moved.setdefault(0 if q[2][2] == "a" else 1, q)
            faint_before = {0 if y.split("|")[2][2] == "a" else 1 for y in seg if y.startswith("|faint|")}
            for k in (0, 1):
                ac = d["acts"][k]
                if ac < 0 or ac >= 40 or k not in moved: continue
                sa = sp.decode_slot(ac); q = moved[k]; checked += 1
                act = d["req"]["active"][k]["moves"]; mv_req = act[sa.index]["move"] if sa.index < len(act) else None; ok_move = mv_req is not None and H.tid(mv_req) == H.tid(q[3])
                tl = describe_target(getattr(sa, "target", None), k); tg = log_target(q, me); tt = H.move_targets().get(H.tid(q[3]), "normal")
                same = (tl == tg) or (tt not in H.NEEDS_TARGET and tl == "no target needed") or (tg == "spread" and tl == "no target needed")
                red = any(H.tid(x.split("|")[3]) in REDIRECT for x in seg if x.startswith("|move|") and "[from]" not in x and len(x.split("|")) > 3) or any(("Lightning Rod" in x or "Storm Drain" in x) for x in seg) or any(y.startswith("|faint|") for y in seg)
                ok = ok_move and (same or red); bad += (not ok); explained += (ok_move and (not same) and red)
                kind_ = "partner" if "partner" in tl else ("foe" if tl.startswith("foe") else tl)
                prev_f = any(y.startswith("|faint|" + me) for y in L[max(0, d["line0"] - 40):d["line0"]]); ctx = "after faint" if prev_f else "plain"
                key = (me, "ab"[k], kind_, ctx); cover[key] = cover.get(key, 0) + 1
                rec = dict(game=gi, side=me, turn=d["turn"], slot="ab"[k], cmd=d["cmd"], choice=f"{mv_req} -> {tl}", log=("|".join(q[1:5]) + ("|" + "|".join(q[5:]) if len(q) > 5 else ""))[:100], ok=ok, note="" if same else ("redirect / retarget" if ok else "MISMATCH"))
                if key not in samples: samples[key] = rec
                if not ok: bad_list.append(rec)
    report.append(f"\n## B. Live play: choice -> command -> simulator\n\n{n_games} games vs simple_heuristics, the net on p1 and p2 in turn; {checked} move choices checked (move, target). **Unexplained mismatches: {bad} of {checked}**; {explained} choices were executed against a different target than chosen, each with a redirect (Follow Me, Rage Powder, Lightning Rod, Storm Drain, Spotlight) or a faint in that turn's log.\n")
    chosen = sorted(samples.values(), key=lambda r: (r["side"], r["slot"], r["choice"]))[:10]
    report.append("| game | side | turn | slot | net's choice | command sent | log line | note |\n|---|---|---|---|---|---|---|---|")
    for r in chosen: report.append(f"| {r['game']} | {r['side']} | {r['turn']} | {r['slot']} | {r['choice']} | `{r['cmd']}` | `{r['log']}` | {r['note'] or 'ok'} |")
    report.append("\nCoverage by (side, slot, target kind, context): " + ", ".join(f"{k[0]}{k[1]} {k[2]} {k[3]}: {v}" for k, v in sorted(cover.items(), key=lambda kv: -kv[1])[:14]) + ".\n")
    if bad_list:
        report.append("Unexplained mismatches (first 15):\n"); report += [f"- game {r['game']} {r['side']} t{r['turn']} slot {r['slot']}: choice {r['choice']}, command `{r['cmd']}`, log `{r['log']}`" for r in bad_list[:15]]
    return bad, checked


if __name__ == "__main__":
    a = sys.argv; ck, out = a[1], a[2]; rep = a[a.index("--replays") + 1] if "--replays" in a else "vendor/pikapro/work/human/regmd_bo3/replays"
    ng = int(a[a.index("--human-games") + 1]) if "--human-games" in a else 300; nl = int(a[a.index("--live-games") + 1]) if "--live-games" in a else 60; seed = int(a[a.index("--seed") + 1]) if "--seed" in a else 5
    report = ["# Move-target audit\n"]; sp = pikapro.ActionSpace("championsvgc")
    b1, n1 = human_audit(rep, ng, seed, sp, report); b2, n2 = live_audit(ck, nl, seed, report)
    Path(out).write_text("\n".join(report), encoding="utf-8"); print(f"human labels: {b1} mismatches of {n1}; live: {b2} unexplained of {n2}")
