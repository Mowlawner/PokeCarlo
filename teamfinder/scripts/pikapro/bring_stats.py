"""Bring / lead / outcome statistics of the net and our bot on one team, from a bridge_run.py output + the net's room logs.
python bring_stats.py <out.json> <team>
net: bring = the pokemon in its first non-preview request (exact), lead = its first switch-in. bot: bring from bridge_run's bot_games, lead = first switch-in."""
import json, re, sys
from collections import Counter, defaultdict
from pathlib import Path
out = Path(sys.argv[1]); team = sys.argv[2]
norm = lambda s: re.sub(r"[^a-z0-9]", "", s.lower().split("-mega")[0])
st = {k: dict(bring=Counter(), lead=Counter(), bw=Counter(), lw=Counter(), n=0) for k in ("net", "bot")}
junk = Counter()
for r in json.loads(out.read_text()):
    if r["team"] != team: continue
    bots = {g["room"]: g for g in r["bot_games"]}
    for g in r["net"]["games"]:
        log = (out.parent / "roomlogs" / f"{g['room']}.log").read_text(encoding="utf-8").splitlines()
        reqs = [json.loads(l[9:]) for l in log if l.startswith("|request|")]
        play = next((q for q in reqs if not q.get("teamPreview") and "side" in q), None)
        netb = [norm(m["details"].split(",")[0]) for m in play["side"]["pokemon"]] if play else []
        me = g["side"]; opp = "p2" if me == "p1" else "p1"
        leads = {}
        for l in log:
            p = l.split("|")
            if len(p) > 4 and p[1] == "switch" and p[2][:2] not in leads: leads[p[2][:2]] = norm(p[3].split(",")[0])
            if len(p) > 3 and p[1] in ("-immune", "-fail", "-miss", "-resisted", "-notarget"): junk[(p[1], "net" if False else "all")] += 1
        won_net = bool(g["won"]); bg = bots.get(g["room"])
        for who, won, bring, lead in (("net", won_net, netb, leads.get(me)), ("bot", not won_net, [norm(x) for x in (bg["brought"] if bg else [])], leads.get(opp))):
            s = st[who]; s["n"] += 1
            for b in set(bring): s["bring"][b] += 1; s["bw"][b] += won
            if lead: s["lead"][lead] += 1; s["lw"][lead] += won
for who in ("net", "bot"):
    s = st[who]; print(f"\n{who.upper()} ({s['n']} games): species | brought % (win % when brought) | led % (win % when led)")
    for sp in sorted(set(s["bring"]) | set(s["lead"]), key=lambda x: -s["bring"][x]):
        b, l = s["bring"][sp], s["lead"][sp]
        print(f"  {sp:<14} {100*b/s['n']:5.1f}% ({100*s['bw'][sp]/b:5.1f}% win, n={b:3d}) | led {100*l/s['n']:5.1f}% ({(100*s['lw'][sp]/l if l else 0):5.1f}% win, n={l:3d})")
