"""Condensed turn-by-turn reader for the net's Showdown room logs + audit of the net's first request against the team file.
python read_games.py <out.json> <team> [n] [--lost] [--audit]   (any python; roomlogs next to out.json)"""
import json, re, sys
from pathlib import Path
out = Path(sys.argv[1]); team = sys.argv[2]; n = int(sys.argv[3]) if len(sys.argv) > 3 and sys.argv[3].isdigit() else 10
rows = [r for r in json.loads(out.read_text()) if r["team"] == team]
tf = Path("teamfinder/data/runs/pikapro_bridge/teams") / f"{team}.txt"
def norm(s): return re.sub(r"[^a-z0-9]", "", s.lower())
def team_file():
    res = []
    for blk in tf.read_text(encoding="utf-8").strip().split("\n\n"):
        ls = blk.strip().splitlines(); head = ls[0]; sp, _, item = head.partition(" @ ")
        ab = next((l.split(": ", 1)[1] for l in ls if l.startswith("Ability:")), "")
        res.append({"species": norm(sp.split(" (")[0]), "item": norm(item), "ability": norm(ab), "moves": sorted(norm(l[2:]) for l in ls if l.startswith("- "))})
    return res
TF = team_file()
def game_list(lost_only=True):
    for r in rows:
        for g in r["net"]["games"]:
            if (not g["won"]) or not lost_only: yield r["mode"], g
def audit(log):
    req = next(json.loads(l[len("|request|"):]) for l in log if l.startswith("|request|") and '"teamPreview"' in l)
    mons = req["side"]["pokemon"]; issues = []
    if len(mons) != len(TF): issues.append(f"{len(mons)} mons vs {len(TF)}")
    for i, (m, t) in enumerate(zip(mons, TF)):
        sp = norm(m["details"].split(",")[0])
        if sp != t["species"] and not sp.startswith(t["species"]) : issues.append(f"slot {i}: net got {sp}, file {t['species']}")
        if norm(m["item"]) != t["item"]: issues.append(f"slot {i} {sp} item {m['item']} vs {t['item']}")
        if norm(m["baseAbility"]) != t["ability"]: issues.append(f"slot {i} {sp} ability {m['baseAbility']} vs {t['ability']}")
        if sorted(norm(x) for x in m["moves"]) != t["moves"]: issues.append(f"slot {i} {sp} moves {sorted(m['moves'])} vs {t['moves']}")
    return [m["details"].split(",")[0] for m in mons], issues
def condense(log, side):
    o = []
    for l in log:
        p = l.split("|")
        if len(p) < 2: continue
        k = p[1]
        if k == "turn": o.append(f"-- turn {p[2]}")
        elif k == "switch" or k == "drag": o.append(f"  {p[2][:3]} {'sends' if k=='switch' else 'drags'} {p[3].split(',')[0]} ({p[4]})")
        elif k == "move": o.append(f"  {p[2]} uses {p[3]}" + (f" [{p[5].strip()}]" if len(p) > 5 and "[from]" in p[5] else ""))
        elif k == "-damage" and "[from]" not in l: o.append(f"    {p[2]} -> {p[3]}")
        elif k in ("-heal", "-boost", "-unboost", "-status", "-weather", "-sidestart", "-fieldstart", "-mega", "-terastallize", "detailschange", "-activate", "-immune", "-fail", "-miss", "-crit", "-supereffective", "-resisted", "-ability", "-item", "-enditem", "-singleturn", "-start", "-end", "cant"):
            o.append(f"    {k} " + " ".join(x for x in p[2:6] if x))
        elif k == "faint": o.append(f"  FAINT {p[2]}")
        elif k == "win": o.append(f"WIN {p[2]}")
        elif k == "teampreview": o.append("teampreview")
    return o
if "--audit" in sys.argv:
    bad = 0; seen = 0
    for mode, g in game_list(False):
        log = (out.parent / "roomlogs" / f"{g['room']}.log").read_text(encoding="utf-8").splitlines(); names, issues = audit(log); seen += 1
        if issues: bad += 1; print(g["room"], issues[:4])
    print(f"audited {seen} games, {bad} with request/team-file differences; team order in the net's request: {names}")
    sys.exit()
shown = 0
for mode, g in game_list():
    if shown >= n: break
    log = (out.parent / "roomlogs" / f"{g['room']}.log").read_text(encoding="utf-8").splitlines()
    names, issues = audit(log); me = g["side"]
    print(f"\n===== {g['room']} {mode} net side {me} turns {g['turns']} | request issues: {issues[:3]}")
    print("\n".join(condense(log, me)))
    shown += 1
