"""Choice audit helper (speed_scorer_protocol.md part 2): reads data/runs/choice_audit/<tag>.json written by choice_audit.py."""
import json, sys
from collections import Counter
d = json.load(open(f"data/runs/choice_audit/{sys.argv[1]}.json"))
c = Counter(); ex = {}
for tag, lg in d["logs"].items():
    me = next(m[2] for m in lg if m[1] == "player" and not m[3].startswith("pkmn"))
    alive = {}; active = None; last = None; nlock = 0; turn = 0
    for i, m in enumerate(lg):
        k = m[1]
        if k == "turn": turn = int(m[2])
        if k in ("switch", "drag") and m[2].startswith(me):
            name = m[3].split(",")[0]
            if active == "Quaquaval" and alive.get("Quaquaval", True) and last and lg[i - 1][1] != "faint" and not (lg[i-1][1] == "move" and lg[i-1][3] == "Flip Turn"):
                # voluntary switch while locked (not a Flip Turn exit, not a faint)
                prev_moves = [n for n in lg[max(0, i - 12):i] if n[1] == "move" and n[2].startswith(me)]
                if not (prev_moves and prev_moves[-1][3] == "Flip Turn"):
                    c["voluntary switch-out while locked"] += 1
            active = name; alive[name] = True; last = None; nlock = 0
        if k == "faint" and m[2].startswith(me):
            alive[m[2].split(": ")[1]] = False
        if k == "move" and m[2].startswith(me) and active == "Quaquaval":
            mv = m[3]; nlock = nlock + 1 if mv == last else 1; last = mv
            bench = [n for n, a in alive.items() if a and n != "Quaquaval"]
            unseen = 3 - len(alive)          # brought but not yet sent out
            has_bench = bool(bench) or unseen > 0
            res = [n[1] for n in lg[i + 1:i + 6] if n[1] in ("-resisted", "-immune", "-supereffective")]
            if mv == "Flip Turn":
                c["Flip Turn"] += 1
                if not has_bench:
                    c["Flip Turn with no teammate left"] += 1; ex.setdefault("ft", []).append((tag[-7:], turn, nlock))
            if nlock >= 2:
                c["turns locked (2nd+ use)"] += 1
                if "-immune" in res: c["locked: into immunity"] += 1
                elif "-resisted" in res: c["locked: into a resist"] += 1
                if "-resisted" in res and has_bench: c["locked into a resist with a teammate available"] += 1
for k, v in c.items(): print(f"  {k}: {v}")
print("  Flip Turn with no teammate (game, turn, use# in lock):", ex.get("ft", []))
