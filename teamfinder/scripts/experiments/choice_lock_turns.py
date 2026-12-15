"""Choice-lock protocol, reading: pair the logged Takeout (b) games (model off / on, same seeds) and show the first turn where
our action differs. Reads data/runs/choice_lock_logs/{off,on}.json written by `choice_lock.py log`.

  choice_lock_turns.py [max_games_shown]
"""
import json, re, sys
from collections import defaultdict
from pathlib import Path

D = Path("data/runs/choice_lock_logs")


def games(mode):
    d = json.loads((D / f"{mode}.json").read_text())
    me = d["username"]
    by = defaultdict(list)
    for tag, lg in d["logs"].items():
        side = next((m[2] for m in lg if len(m) > 3 and m[1] == "player" and m[3].rsplit(" ", 1)[0] == me.rsplit(" ", 1)[0]), "p1")
        foe_team = tuple(sorted(m[3].split(",")[0] for m in lg if len(m) > 3 and m[1] == "poke" and m[2] != side))
        by[foe_team].append((int(re.search(r"(\d+)$", tag).group(1)), side, lg))
    return {k: [(s, lg) for _, s, lg in sorted(v)] for k, v in by.items()}


def turns(side, lg):
    """turn -> (our action, context lines of that turn), and the winner."""
    out, turn, ctx, win = {}, 0, defaultdict(list), None
    for m in lg:
        if len(m) < 2:
            continue
        if m[1] == "turn":
            turn = int(m[2])
        elif m[1] in ("move", "switch") and m[2].startswith(side):
            out.setdefault(turn, f"{m[1]} {m[3].split(',')[0]}" + (f" ({m[2].split(': ')[1]})" if m[1] == "move" else ""))
        elif m[1] == "win":
            win = m[2]
        if m[1] in ("move", "switch", "drag", "faint", "-damage", "-immune", "-resisted", "-supereffective", "cant", "-enditem"):
            ctx[turn].append("|".join(m[1:5]))
    return out, ctx, win


def main(show=12):
    off, on = games("off"), games("on")
    n = diff = 0
    shown = 0
    for k in off:
        for (s0, a), (s1, b) in zip(off[k], on.get(k, [])):
            n += 1
            ta, ca, wa = turns(s0, a)
            tb, cb, wb = turns(s1, b)
            first = next((t for t in sorted(set(ta) | set(tb)) if ta.get(t) != tb.get(t)), None)
            if first is None:
                continue
            diff += 1
            if shown < show:
                shown += 1
                print(f"=== vs {', '.join(k)}  first difference turn {first}: off -> {ta.get(first)} | on -> {tb.get(first)}  "
                      f"(winner off {wa}, on {wb})")
                for line in ca.get(first - 1, [])[-6:] + ["-- turn %d (off)" % first] + ca.get(first, [])[:8]:
                    print("   ", line)
    print(f"\n{n} paired games, {diff} with any different action of ours")


if __name__ == "__main__":
    main(*(int(x) for x in sys.argv[1:]))
