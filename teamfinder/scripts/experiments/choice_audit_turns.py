"""Choice audit helper (speed_scorer_protocol.md part 2): reads data/runs/choice_audit/<tag>.json written by choice_audit.py."""
import json, sys
d = json.load(open(f"data/runs/choice_audit/{sys.argv[1]}.json"))
for spec in sys.argv[2:]:
    tid, t = spec.split(":"); lo, hi = (int(x) for x in t.split("-"))
    tag = next(k for k in d["logs"] if k.endswith(tid)); lg = d["logs"][tag]
    print(f"=== {tid} turns {lo}-{hi}")
    turn = 0
    for m in lg:
        if m[1] == "turn": turn = int(m[2])
        if lo - 1 <= turn <= hi and m[1] in ("move", "switch", "drag", "faint", "-damage", "-immune", "-resisted", "-supereffective", "-boost", "-unboost", "cant", "turn", "-enditem", "-item", "-activate", "-fail", "-miss", "win", "-ability", "-heal"):
            print("  " + "|".join(m[1:6]))
