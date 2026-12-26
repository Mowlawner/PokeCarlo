"""Choice audit helper (speed_scorer_protocol.md part 2): reads data/runs/choice_audit/<tag>.json written by choice_audit.py."""
import json, sys
from collections import Counter
d = json.load(open(f"data/runs/choice_audit/{sys.argv[1] if len(sys.argv) > 1 else 'prefix'}.json"))
stats = Counter(); flags = []; seqs = Counter(); t1 = Counter()
def hp(s):
    s = s.split()[0]
    if s.startswith("0"): return 0.0
    import re; a, b = s.split("/"); return float(a) / float(re.match(r"\d+", b).group())
for tag, lg in d["logs"].items():
    me = next(m[2] for m in lg if m[1] == "player" and not m[3].startswith("pkmn"))
    opp = "p2" if me == "p1" else "p1"
    turn = 0; active = None; foe = None; last_move = None; locked_turns = 0; seq = []; foe_hp = {}
    pending = None
    for i, m in enumerate(lg):
        k = m[1]
        if k == "turn":
            turn = int(m[2])
            if pending: flags.append(pending); pending = None
        elif k in ("switch", "drag") and m[2].startswith(me):
            if active == "Quaquaval" and turn > 0:
                seq.append(f"T{turn}:out(locked {last_move}x{locked_turns})" if last_move else f"T{turn}:out")
                if turn == 1 and lg[i - 1][1] == "turn": t1["switched out turn 1"] += 1
            active = m[3].split(",")[0]; last_move = None; locked_turns = 0
            if active == "Quaquaval": seq.append(f"T{turn}:in vs {foe}")
        elif k in ("switch", "drag") and m[2].startswith(opp):
            foe = m[3].split(",")[0]
        elif k == "move" and m[2].startswith(me) and active == "Quaquaval":
            mv = m[3]
            locked_turns = locked_turns + 1 if mv == last_move else 1
            last_move = mv
            seq.append(f"T{turn}:{mv}->{foe}")
            stats[mv] += 1
            if turn == 1: t1[f"turn-1 {mv}"] += 1
            # outcome of this move
            before = foe_hp.get(foe, 1.0); after = before; immune = resisted = False
            for n in lg[i + 1:i + 8]:
                if n[1] in ("move", "turn", "switch"): break
                if n[1] == "-immune": immune = True
                if n[1] == "-resisted": resisted = True
                if n[1] == "-damage" and n[2].startswith(opp) and len(n) == 4: after = hp(n[3])
            dealt = before - after
            if locked_turns >= 2 and (immune or dealt < 0.15) and mv != "Flip Turn":
                pending = (tag, turn, f"locked {mv} x{locked_turns} into {foe}: {'immune' if immune else f'{100*dealt:.0f}%'}{' resisted' if resisted else ''}")
        elif k == "-damage" and m[2].startswith(opp) and len(m) >= 4:
            foe_hp[foe] = hp(m[3])
        elif k == "faint" and m[2].startswith(me) and active == "Quaquaval":
            seq.append(f"T{turn}:fainted")
        elif k == "-boost" and m[2].startswith(me) and active == "Quaquaval" and "Moxie" in "|".join(m):
            stats["moxie boost"] += 1
    seqs[len([s for s in seq if "->" in s])] += 1
    if len(sys.argv) > 2: print(tag[-7:], " ".join(seq))
print("Quaquaval moves:", dict(stats))
print("turn 1:", dict(t1))
print("games by number of Quaquaval attacks:", sorted(seqs.items()))
print(len(flags), "flagged locked-bad turns")
for f in flags[:40]: print(" ", f[0][-7:], "T", f[1], f[2])
