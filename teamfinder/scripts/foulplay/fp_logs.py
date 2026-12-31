"""Read fp_match.py logs: bring size, Mega Evolution, illegal choices, and Trick / Shed Tail use.

  fp_logs.py mega RUN.jsonl            # step 1: bring 3, Megas per side, games with two Mega Stones brought
  fp_logs.py moves RUN.jsonl [MOVE..]  # step 5: who uses MOVE (default Trick, Shed Tail), when, and what follows
  fp_logs.py trickshed RESCORE.jsonl [TEAM]  # step 5: the team side's Trick / Shed Tail in an fp_rescore.py run
"""
from __future__ import annotations

import gzip, json, re, sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "scripts" / "experiments")); sys.path.insert(0, str(Path(__file__).parent))


def load(run: Path):
    rows = {json.loads(l)["job"]: json.loads(l) for l in run.read_text().splitlines()}
    logs = {}
    lp = Path(str(run) + ".logs.gz")
    if lp.exists():
        with gzip.open(lp, "rt") as fh:
            for line in fh:
                d = json.loads(line)
                logs[d["job"]] = [l[1:] if l.startswith("|") else l for l in d["log"]]
    return rows, logs


def sides(row):
    ours = row.get("our_side") or "p1"
    return ("p2" if ours == "p1" else "p1"), ours


def teams_by_name():
    from fp_match import heldout
    from md_inventory import five_teams
    d = {t.name: t for t in heldout()}
    for short, t in five_teams().items():
        d[t.name] = t
    return d


def mega(run: Path):
    from fp_match import is_stone
    rows, logs = load(run)
    T = teams_by_name()
    tsize = Counter(); megas = {"fp": Counter(), "our": Counter()}
    two_brought = Counter(); which = Counter(); err_games = 0; outcomes = Counter()
    for job, r in rows.items():
        outcomes[r["outcome"]] += 1
        if job not in logs:
            continue
        fp, ours = sides(r)
        log = logs[job]
        size = {m.split("|")[1]: int(m.split("|")[2]) for m in log if m.startswith("teamsize|")}
        tsize[(size.get(fp), size.get(ours))] += 1
        mg = defaultdict(list)
        for m in log:
            if m.startswith("-mega|"):
                parts = m.split("|")
                mg[parts[1][:2]].append(parts[2])
        megas["fp"][len(mg[fp])] += 1
        megas["our"][len(mg[ours])] += 1
        # FP's brought Pokemon: the nicknames it switched in
        sent = []
        for m in log:
            if m.startswith(("switch|", "drag|")) and m.split("|")[1].startswith(fp):
                sp = m.split("|")[2].split(",")[0]
                if sp not in sent:
                    sent.append(sp)
        team = T.get(r["fp_team"])
        if team is not None:
            holders = {s.species for s in team.sets if is_stone(s.item)}
            seen_holders = [h for h in holders if any(x == h or x.startswith(h.split("-")[0]) for x in sent)]
            if len(seen_holders) >= 2:
                two_brought[len(mg[fp])] += 1
                for sp in mg[fp]:
                    which[(r["fp_team"], sp)] += 1
        if r.get("fp_errors") or r.get("our_errors"):
            err_games += 1
    print(f"{run.name}: {len(rows)} games, outcomes {dict(outcomes)}")
    print(f"  team sizes (FP, ours) after preview: {dict(tsize)}")
    print(f"  Mega Evolutions per game, Foul Play: {dict(sorted(megas['fp'].items()))}; ours: {dict(sorted(megas['our'].items()))}")
    print(f"  games where Foul Play sent out two Mega Stone holders: {sum(two_brought.values())}; Megas used in those: "
          f"{dict(sorted(two_brought.items()))}")
    per_team = defaultdict(set)
    for (tn, sp), c in which.items():
        per_team[tn].add(sp)
    print(f"  two-holder teams where different games Mega Evolved different holders: "
          f"{sum(1 for v in per_team.values() if len(v) >= 2)} of {len(per_team)}")
    print(f"  games with any |error| (illegal choice) on either side: {err_games}")


def moves(run: Path, names: list[str]):
    """Per use of each move: user side (fp/our), turn, the user's item and the foe's item when known, and what happened."""
    rows, logs = load(run)
    out = defaultdict(list)
    for job, r in rows.items():
        log = logs.get(job)
        if not log:
            continue
        fp, ours = sides(r)
        turn = 0
        for i, m in enumerate(log):
            if m.startswith("turn|"):
                turn = int(m.split("|")[1])
            if m.startswith("move|"):
                parts = m.split("|")
                if parts[2] in names:
                    who = "fp" if parts[1].startswith(fp) else "our"
                    follow = [x for x in log[i + 1:i + 6] if x.startswith(("-item", "-enditem", "-activate", "-fail", "-start", "switch", "-miss"))]
                    out[parts[2]].append({"job": job, "who": who, "turn": turn, "user": parts[1], "target": parts[3] if len(parts) > 3 else "",
                                          "follow": follow[:4], "won": (r["outcome"] == "fp_win") == (who == "fp")})
    for mv, uses in out.items():
        c = Counter(u["who"] for u in uses)
        print(f"{mv}: {len(uses)} uses ({dict(c)})")
    return out


def trickshed(run: Path, team: str = "The Last in Line", show: int = 3):
    """Step 5: Trick and Shed Tail by the team side in a rescore run (fp_rescore.py): uses, whether Trick swapped items
    and what each side got, who received the Shed Tail substitute and what it did next. Prints a few example games."""
    rows, logs = load(run)
    st = Counter(); trick_res = Counter(); recv = Counter(); nxt = Counter(); examples = []
    for job, r in rows.items():
        if r["team"] != team or job not in logs:
            continue
        ts = r["team_side"]; log = logs[job]; won = r["outcome"] == "team_win"
        brought = {m.split("|")[2].split(",")[0] for m in log if m.startswith(("switch|" + ts, "drag|" + ts))}
        for mon in ("Rotom-Mow", "Orthworm"):
            if mon in brought:
                st[f"{mon} brought"] += 1; st[f"{mon} brought, won"] += won
        turn = 0; used = Counter()
        for i, m in enumerate(log):
            if m.startswith("turn|"):
                turn = int(m.split("|")[1])
            if not m.startswith("move|" + ts):
                continue
            parts = m.split("|"); mv = parts[2]
            if mv == "Trick":
                used["Trick"] += 1
                seg = []
                for x in log[i + 1:]:
                    if x.startswith(("move|", "turn|", "upkeep")):
                        break
                    seg.append(x)
                items = [x for x in seg if x.startswith("-item|")]
                if any(x.startswith("-fail") for x in seg) or not items:
                    trick_res["no swap (" + ("fail" if any(x.startswith("-fail") for x in seg) else
                                             "miss/immune/protect" if seg else "no effect") + ")"] += 1
                else:
                    got = [x.split("|")[2] for x in items if x.split("|")[1].startswith(ts)]
                    gave = [x.split("|")[2] for x in items if not x.split("|")[1].startswith(ts)]
                    trick_res[f"swap: foe got {gave[0] if gave else '?'}, we got {got[0] if got else '?'}"] += 1
                if len(examples) < show:
                    examples.append((job, turn, "Trick", seg[:6]))
            elif mv == "Shed Tail":
                used["Shed Tail"] += 1
                seg = []
                for x in log[i + 1:i + 12]:
                    seg.append(x)
                if any(x.startswith("-fail") for x in seg[:3]):
                    recv["(failed)"] += 1; continue
                sw = next((x for x in seg if x.startswith("switch|" + ts)), None)
                who = sw.split("|")[2].split(",")[0] if sw else "(none)"
                recv[who] += 1
                if sw:
                    k = log.index(sw, i)
                    nm = next((x.split("|")[2] for x in log[k + 1:] if x.startswith("move|" + ts)), "(none)")
                    nxt[f"{who}: {nm}"] += 1
                if len(examples) < 2 * show:
                    examples.append((job, turn, "Shed Tail", seg[:8]))
        for mv, c in used.items():
            st[f"games with {mv}"] += 1; st[f"{mv} uses"] += c; st[f"games with {mv}, won"] += won
    print(dict(st)); print("Trick:", dict(trick_res)); print("Shed Tail sub to:", dict(recv)); print("then:", dict(nxt))
    for e in examples:
        print(e)


if __name__ == "__main__":
    cmd, run = sys.argv[1], Path(sys.argv[2])
    if cmd == "mega":
        mega(run)
    elif cmd == "moves":
        moves(run, sys.argv[3:] or ["Trick", "Shed Tail"])
    elif cmd == "trickshed":
        trickshed(run, *(sys.argv[3:4] or []))
