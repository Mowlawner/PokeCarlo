"""Diagnostic: Search/Top 1 vs Gengar Perish / Blastoise Salamence in our lab copy: bring, leads and the first three turns.
Protocol: benchmarks/preregistered/strong_opponent_protocol.md (descriptive only).

  diag_search_top1.py run | report"""
import json, sys
from collections import Counter
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from teamfinder import battle, benchmark, showdown                              # noqa: E402
from teamfinder.exploitcheck import collect_logs                                # noqa: E402
from teamfinder.formats import get_format                                       # noqa: E402
from teamfinder.teams import TeamFile                                           # noqa: E402

OUT = Path("data/runs/diag_search_top1.json")
TEAM = "Search/Top 1"
OPPS = ["Gengar Perish", "Blastoise Salamence"]
ARMS = {"strong": "search-d1-allystay", "greedy": "greedy"}
N = 60; SHOW = 20


def sp(detail):
    return detail.split(",")[0]


def digest(g):
    """role-relative summary of one game: leads, brought (species seen on the field), moves/switches on turns 1-3, winner."""
    me, foe = g.role, ("p2" if g.role == "p1" else "p1")
    leads = {me: [], foe: []}; seen = {me: [], foe: []}; turn = 0; acts = {1: [], 2: [], 3: []}; mega = {me: None, foe: None}
    for parts in g.log:
        if len(parts) < 2: continue
        k = parts[1]
        if k == "turn": turn = int(parts[2])
        elif k in ("switch", "drag") and len(parts) > 3:
            side = parts[2][:2]; s = sp(parts[3])
            if s not in seen[side]: seen[side].append(s)
            if turn == 0 and k == "switch": leads[side].append(s)
        elif k == "move" and 1 <= turn <= 3:
            acts[turn].append(f"{'we' if parts[2][:2] == me else 'they'}:{sp_name(parts[2])}:{parts[3]}")
        elif k == "-mega" and len(parts) > 2:
            mega[parts[2][:2]] = (turn, parts[2].split(": ")[-1])
    return {"won": g.won, "our_leads": sorted(leads[me]), "foe_leads": sorted(leads[foe]), "our_bring": sorted(seen[me]), "foe_bring": sorted(seen[foe]),
            "acts": {str(t): v for t, v in acts.items()}, "our_mega": mega[me], "foe_mega": mega[foe]}


def sp_name(ident):
    return ident.split(": ")[-1]


def run():
    showdown.ensure_server()
    spec = get_format("doubles-mc"); ctx = battle.policy_context(spec)
    team = TeamFile.load("my_teams.txt").get(TEAM); pool = {o.name: o for o in benchmark.load_pool()[0]}
    res = json.loads(OUT.read_text()) if OUT.exists() else {}
    for opp in OPPS:
        for arm, pol in ARMS.items():
            k = f"{opp}|{arm}"
            if k in res: continue
            logs = collect_logs(spec, ctx, team, [pool[opp]] * N, games=1, seed=5, policy="search-d1-allystay", opponent_policy=pol)
            res[k] = [digest(g) for g in logs]
            print(k, sum(d["won"] for d in res[k]), "/", len(res[k]), flush=True)
            OUT.write_text(json.dumps(res))
    report(res)


def report(res=None):
    res = res or json.loads(OUT.read_text())
    for k, games in res.items():
        n = len(games); w = sum(g["won"] for g in games)
        print(f"\n=== {k}: {w}/{n} = {100 * w / n:.1f}%")
        for lab, f in (("our leads", "our_leads"), ("our bring (seen)", "our_bring"), ("foe leads", "foe_leads"), ("foe bring (seen)", "foe_bring")):
            c = Counter(tuple(g[f]) for g in games)
            print(f"  {lab}: " + "; ".join(f"{'+'.join(t)} x{v}" for t, v in c.most_common(3)))
        mon = Counter(s for g in games for s in g["our_bring"]); print("  our brought, per mon: " + ", ".join(f"{s} {v}/{n}" for s, v in mon.most_common()))
        mon = Counter(s for g in games for s in g["foe_bring"]); print("  foe brought, per mon: " + ", ".join(f"{s} {v}/{n}" for s, v in mon.most_common()))
        for lab, f in (("our Mega", "our_mega"), ("foe Mega", "foe_mega")):
            c = Counter(tuple(g[f]) if g[f] else None for g in games); print(f"  {lab}: " + "; ".join(f"{t} x{v}" for t, v in c.most_common(3)))
        by_lead = Counter((tuple(g["our_leads"]), g["won"]) for g in games)
        print("  win by our lead pair: " + "; ".join(f"{'+'.join(l)} {by_lead[(l, True)]}/{by_lead[(l, True)] + by_lead[(l, False)]}" for l in sorted({l for l, _ in by_lead})))
        print("  first three turns (first %d games; we=ours):" % 3)
        for g in games[:3]:
            print("   ", "WIN " if g["won"] else "LOSS", " | ".join(f"T{t}: " + ", ".join(a.split(":", 1)[0] + ":" + a.split(":", 1)[1] for a in g["acts"][t]) for t in ("1", "2", "3")))


if __name__ == "__main__":
    run() if sys.argv[1] == "run" else report()
