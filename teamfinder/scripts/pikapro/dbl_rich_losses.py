"""Turn-by-turn digest of lost games (python; repo root).  dbl_rich_losses.py ROOMLOG_DIR N [SEED] > out.txt

Picks N lost games at random (seed, default 9001) from the net client's room logs and prints, per turn: the moves/switches/faints in order and the
end-of-turn HP% of every Pokemon that is still on the field, plus the number of Pokemon alive on each side (of the 4 brought). 'net' is the pknet client.
Also prints, per game, the last turn at which the net still had at least as many Pokemon alive as the bot ('lead lost on turn')."""
import random, re, sys
from pathlib import Path


def digest(path):
    L = Path(path).read_text(encoding="utf-8", errors="replace").splitlines()
    names, winner = {}, None
    for l in L:
        p = l.split("|")
        if len(p) > 3 and p[1] == "player" and p[3]: names[p[2]] = p[3]
        elif len(p) > 2 and p[1] == "win": winner = p[2]
    net = next((s for s, n in names.items() if n.startswith("pknet")), None)
    if not net or winner is None or winner == names[net]: return None
    tag = lambda s: "net" if s == net else "bot"
    hp, alive, active, turn, out, lead_lost = {}, {"p1": 4, "p2": 4}, {}, 0, {}, None  # alive: of the 4 brought
    cur = []
    team = {"p1": [], "p2": []}
    def flush():
        nonlocal cur
        if turn > 0 or cur:
            act = " ".join(f"{tag(k[:2])}:{active[k]}{hp.get(k, '?')}" for k in sorted(active))
            out[turn] = (cur, dict(alive), act)
        cur = []
    for l in L:
        p = l.split("|")
        if len(p) < 2: continue
        k = p[1]
        if k == "poke": team[p[2]].append(p[3].split(",")[0])
        if k == "turn": flush(); turn = int(p[2])
        elif k in ("switch", "drag") and len(p) > 4:
            s = p[2][:2]; slot = p[2][:3]; active[slot] = p[2][5:]; cur.append(f"{tag(s)} sends in {p[2][5:]}")
            m = re.match(r"(\d+)/(\d+)", p[4]); hp[slot] = f"({round(100 * int(m.group(1)) / int(m.group(2)))}%)" if m else "(0%)"
        elif k == "move" and len(p) > 4:
            cur.append(f"{tag(p[2][:2])} {p[2][5:]} {p[3]}" + (f" -> {p[4][5:] if p[4][:2] in ('p1', 'p2') else p[4]}" if p[4] else "") + (" [miss]" if "[miss]" in "".join(p[5:]) else ""))
        elif k in ("-damage", "-heal") and len(p) > 3 and "/" in p[3]:
            m = re.match(r"(\d+)/(\d+)", p[3]); hp[p[2][:3]] = f"({round(100 * int(m.group(1)) / int(m.group(2)))}%)" if m else "(0%)"
        elif k == "-damage" and len(p) > 3 and p[3].startswith("0"):
            hp[p[2][:3]] = "(0%)"
        elif k == "faint":
            s = p[2][:2]; alive[s] -= 1; hp[p[2][:3]] = "(fnt)"; cur.append(f"{tag(s)} {p[2][5:]} FAINTS")
            active.pop(p[2][:3], None)
        elif k == "-mega": cur.append(f"{tag(p[2][:2])} {p[2][5:]} Mega Evolves")
        elif k in ("cant",) and len(p) > 3: cur.append(f"{tag(p[2][:2])} {p[2][5:]} can't move ({p[3]})")
        elif k == "-fail" and len(p) > 2: cur.append(f"{tag(p[2][:2])} {p[2][5:]} move failed")
        elif k == "-immune" and len(p) > 2: cur.append(f"{p[2][5:]} immune")
        elif k == "-activate" and len(p) > 3 and p[3] == "move: Protect": cur.append(f"{p[2][5:]} protected")
    flush()
    lines = [f"{Path(path).stem}: net {names[net]} lost to bot; {turn} turns; teams net={', '.join(team[net])} | bot={', '.join(team['p2' if net == 'p1' else 'p1'])}"]
    prev = None
    for t, (ev, al, act) in sorted(out.items()):
        n, b = al[net], al["p2" if net == "p1" else "p1"]
        if n >= b: lead_lost = t
        lines.append(f"  T{t} [alive net {n} bot {b}] " + "; ".join(ev) + (f"  || on field: {act}" if act else ""))
    lines.append(f"  -> last turn the net was not behind on Pokemon alive: {lead_lost}")
    return "\n".join(lines)


if __name__ == "__main__":
    d, n = Path(sys.argv[1]), int(sys.argv[2]); seed = int(sys.argv[3]) if len(sys.argv) > 3 else 9001
    lost = [(f, digest(f)) for f in sorted(d.glob("*.log"))]; lost = [(f, x) for f, x in lost if x]
    print(f"{len(lost)} lost games in {d}; sampling {n} with seed {seed}\n")
    for f, x in random.Random(seed).sample(lost, n): print(x + "\n")
