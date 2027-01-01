"""Lab-ranking check inside the pikapro engine (pass rule: results/2027-01-01-pikapro-lab-ranking-prereg.md).

The user's 10 teams (benchmarks/lab_md/lab_ranking_teams.json; the ones whose sheets are in my_teams.txt) play the 12 lab opponents
(benchmarks/lab_md/battle_lab_md.json) with one pilot on both sides: `ots` (open-sheet lookahead, both open sheets visible, stat points
and nature hidden), `plain` (the winner net, greedy). Team order and cell correlations are scored in lab_rank_score.py.

    lab_rank_b.py run  CK OUT.jsonl --mode ots|plain --games N [--workers 20] [--teams a,b]   (resumable: rows are appended)
    lab_rank_b.py list                                                                         (teams found / missing / not runnable)
"""
import argparse, json, os, re, sys, time
from pathlib import Path
import numpy as np, torch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pikapro
import dbl_pairs as P, dbl_playout as D, stage_b_rollout as SB, dbl_probe_b as PB, dbl_seat_eval as DS
import dbl_ots_search_b as O

ROOT = Path(__file__).resolve().parents[2]
BEN = ROOT / "benchmarks" / "lab_md"
HEAD = re.compile(r"^=== \[(?P<fmt>[^\]]+)\] (?P<name>.*) ===\s*$")


def team_file_texts(path=ROOT / "my_teams.txt"):
    """header (without the format) -> paste text, read from the one team file; the `final` split is never read here"""
    out, name, buf = {}, None, []
    for line in path.read_text(encoding="utf8").splitlines():
        m = HEAD.match(line)
        if m:
            if name is not None: out[name] = "\n".join(buf).strip() + "\n"
            name, buf = m.group("name"), []
        elif name is not None: buf.append(line)
    if name is not None: out[name] = "\n".join(buf).strip() + "\n"
    return out


def runnable(text):
    """None if the engine can build the team, else the error"""
    try: pikapro.Battle(D.FMT, [text, text], 1, log=True); return None
    except Exception as e: return str(e)[:200]


def load_all():
    """(teams, opps): teams = list of dict(label, lab, text or None, why), opps = list of dict(name, text, why)"""
    spec = json.loads((BEN / "lab_ranking_teams.json").read_text(encoding="utf8")); texts = team_file_texts(); teams = []
    for t in spec["teams"]:
        txt = texts.get(t["header"]) if t.get("header") else None
        why = "no sheet in my_teams.txt" if txt is None else runnable(txt)
        teams.append(dict(label=t["label"], lab=t["lab"], text=txt if why is None else None, why=why, cells=t.get("cells")))
    lab = json.loads((BEN / "battle_lab_md.json").read_text(encoding="utf8")); opps = []
    for o in lab["teams"]:
        why = runnable(o["showdown"]); opps.append(dict(name=o["name"], number=o["number"], text=o["showdown"] if why is None else None, why=why))
    return teams, opps


def play_rank(W, ta, tb, modes, seed, key, K=4, worlds=8, npart=64):
    """one game, side 0 = ta, side 1 = tb, each side piloted by modes[side] (`ots` or `plain`). Returns dict(win0, turns, searched..)"""
    bs = int(np.random.default_rng([seed] + list(key)).integers(1 << 30)); bt = pikapro.Battle(D.FMT, [ta, tb], bs, log=True); teams = [ta, tb]
    seats = [D.Seat(bt, k, "richer", teams[k], view="real") for k in (0, 1)]; pil = [PB.Pilot(W, 1, True, seed + k) for k in (0, 1)]; rng = [np.random.default_rng(bs + 1 + k) for k in (0, 1)]
    bel = [O.Belief(teams[k], O.open_sheet(teams[1 - k]), bs + 2 + k, n=npart, me=k) for k in (0, 1)]; trk = [O.Tracker(), O.Tracker()]; nl = [0, 0]; rounds = 0; st = dict(searched=[0, 0], decisions=[0, 0], dead=[0, 0])
    while not bt.over and bt.turn <= 100 and rounds < 400:
        rounds += 1
        for k in (0, 1):
            s = seats[k]
            if not s.needs(): continue
            ls = list(bt.log(k)); trk[k].add_lines(ls[nl[k]:]); nl[k] = len(ls); is_move = str(s.s.request_kind) == "move"
            chosen, info = O.decide_core(s.s.obs[None], s.s.mask[None], s.res[None], s.win_lines, is_move, bel[k], trk[k], pil[k], W, rng[k], K, worlds, plain=(modes[k] == "plain"))
            if is_move: st["decisions"][k] += 1
            if info.get("searched"): st["searched"][k] += 1
            elif info.get("belief_alive") is False: st["dead"][k] += 1
            pil[k].commit(np.array([0]), s.s.obs[None], np.array([chosen])); s.act(chosen); trk[k].add_ours(s.last_txt)
        if not bt.over and bt.turn <= 100:
            for s_ in seats: s_.sync()
    w = bt.winner
    return dict(win0=(0.5 if (w is None or not bt.over) else float(w == 0)), turns=bt.turn, **st)


def worker(args):
    wid, ck, jobs, seed, mode, npart = args; torch.set_num_threads(1); W, _ = SB.load_b(ck, O.DEV); out = []
    for job in jobs:
        ti, oi, g, ta, tb = job; swap = g % 2                                  # odd games: our team on side 1
        try:
            r = play_rank(W, *((tb, ta) if swap else (ta, tb)), (mode, mode), seed, (ti, oi, g), npart=npart)
            out.append(dict(team=ti, opp=oi, g=g, win=(1.0 - r["win0"]) if swap else r["win0"], turns=r["turns"], searched=sum(r["searched"]), decisions=sum(r["decisions"]), dead=sum(r["dead"])))
        except Exception as e: out.append(dict(team=ti, opp=oi, g=g, error=f"{type(e).__name__}: {e}"[:300]))
    return out


def cmd_list(a):
    teams, opps = load_all()
    for i, t in enumerate(teams): print(f"team {i}: {t['label']:<42} lab {t['lab']:>5}  " + ("runnable" if t["text"] else f"NOT RUN: {t['why']}"))
    for i, o in enumerate(opps): print(f"opp {i}: {o['name']:<34} " + ("runnable" if o["text"] else f"NOT RUN: {o['why']}"))


def cmd_count(a):
    teams, opps = load_all(); print(json.dumps(dict(teams=[t["label"] for t in teams if t["text"]], missing=[t["label"] for t in teams if not t["text"]], opps=[o["name"] for o in opps if o["text"]])))


def cmd_run(a):
    import multiprocessing as mp
    teams, opps = load_all(); out = Path(a.out); done = set()
    if out.exists():
        for l in out.read_text().splitlines():
            if l.strip():
                r = json.loads(l)
                if "error" not in r: done.add((r["team"], r["opp"], r["g"]))
    sel = set(a.teams.split(",")) if a.teams else None; jobs = []
    for g in range(a.games):
        for ti, t in enumerate(teams):
            if t["text"] is None or (sel and str(ti) not in sel): continue
            for oi, o in enumerate(opps):
                if o["text"] is not None and (ti, oi, g) not in done: jobs.append((ti, oi, g, t["text"], o["text"]))
    print(f"{len(jobs)} games to play ({len(done)} done), mode {a.mode}", flush=True); t0 = time.time(); stop = Path(a.stop_file) if a.stop_file else None; n = 0
    chunk = a.workers * 6
    with mp.get_context("spawn").Pool(a.workers) as pool:
        for c0 in range(0, len(jobs), chunk):
            if stop and stop.exists(): print("stop file found: stopping after the last finished chunk", flush=True); break
            part = jobs[c0:c0 + chunk]; rows = [r for rr in pool.map(worker, [(w, a.ck, part[w::a.workers], a.seed, a.mode, a.particles) for w in range(a.workers)]) for r in rr]
            with open(out, "a") as f:
                for r in rows: f.write(json.dumps(r) + "\n")
            n += len(rows); print(f"{n}/{len(jobs)} games, {time.time() - t0:.0f}s, errors {sum('error' in r for r in rows)} in last chunk", flush=True)
    print("DONE", n, "games", round(time.time() - t0), "s", flush=True)


def main():
    ap = argparse.ArgumentParser(); sp = ap.add_subparsers(dest="cmd", required=True); sp.add_parser("list"); sp.add_parser("count")
    q = sp.add_parser("run"); q.add_argument("ck"); q.add_argument("out"); q.add_argument("--mode", default="ots"); q.add_argument("--games", type=int, default=8); q.add_argument("--workers", type=int, default=20)
    q.add_argument("--particles", type=int, default=64); q.add_argument("--seed", type=int, default=41); q.add_argument("--teams", default=""); q.add_argument("--stop-file", default="")
    a = ap.parse_args(); {"list": cmd_list, "count": cmd_count, "run": cmd_run}[a.cmd](a)


if __name__ == "__main__":
    main()
