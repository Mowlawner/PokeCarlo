"""Doubles parity, step 3: compare dbl_parity_gen.py's pikapro games with dbl_parity_sd.js's Showdown replays.
  dbl_parity_cmp.py GEN.json SD.json [report.txt]
Spectator logs are normalised (Showdown's |split| lines keep the public copy; blank lines, |t:|, |uhtml*, |gametype, |j|, |request removed).
Compared per game: winner, turn count, and the full normalised event log (first differing line reported)."""
import json, sys, difflib
from collections import Counter
a = json.load(open(sys.argv[1])); b = json.load(open(sys.argv[2]))
def norm(L):
    out = []; i = 0
    while i < len(L):
        l = L[i]
        if l.startswith("|split|"): out.append(L[i + 2]) if i + 2 < len(L) else None; i += 3; continue
        i += 1
        if not l.strip() or l.startswith(("|uhtml", "|t:", "|j|", "|gametype", "|html", "|raw", "|c|", "|request", "|upkeep")): continue
        out.append(l)
    return [x for x in out if x.strip()]
import re
def cosmetic(L):
    """Known log-only differences: non-ASCII characters (accent/apostrophe encoding), Showdown's '|-start|..|ability: Flash Fire' announcement, [notarget] vs [miss] plus -fail vs -miss for a move aimed at a Commander-ed Tatsugiri."""
    out = []
    for l in L:
        l = re.sub(r"[^\x00-\x7f]+", "?", l).replace("[notarget]", "[miss]")
        l = re.sub(r"\|\[spread\] [^|]*", "", l)                                           # spread-target list when a foe Dondozo has Tatsugiri commanding
        if l.startswith("|-miss|") and ": Dondozo|" in l: continue                            # a miss logged against a Commander user
        if l.startswith("|-start|") and l.endswith("|ability: Flash Fire"): continue
        if l.startswith(("|-miss|", "|-fail|")) and out and out[-1].startswith("|move|") and out[-1].endswith("[miss]"): continue   # Commander: Showdown says -fail, pikapro -miss
        out.append(l)
    return out
W = {None: None, 0: "p1", 1: "p2"}
stat = Counter(); first = []; cats = Counter()
for i, (x, y) in enumerate(zip(a, b)):
    stat["games"] += 1
    if y["error"]: stat["showdown_error"] += 1; first.append((i, "ERROR " + y["error"][:120])); continue
    stat["finished_both"] += bool(x["over"] and y.get("ended"))
    stat["winner_match"] += W[x["winner"]] == y["winner"]; stat["turns_match"] += x["turns"] == y["turns"]
    nx, ny = norm(x["log"]), norm(y["log"])
    if nx == ny: stat["log_identical"] += 1; stat["log_identical_cosmetic"] += 1; continue
    nx, ny = cosmetic(nx), cosmetic(ny)
    if nx == ny: stat["log_identical_cosmetic"] += 1; continue
    d = next((k for k in range(min(len(nx), len(ny))) if nx[k] != ny[k]), min(len(nx), len(ny)))
    kind = (nx[d] if d < len(nx) else "<end>").split("|")[1:2] + ["vs"] + (ny[d] if d < len(ny) else "<end>").split("|")[1:2]
    cats[" ".join(kind)] += 1; first.append((i, f"line {d}: pikapro {nx[d][:110] if d < len(nx) else '<end>'} || showdown {ny[d][:110] if d < len(ny) else '<end>'}"))
rep = [f"games {stat['games']}: finished in both {stat['finished_both']}, same winner {stat['winner_match']}, same turn count {stat['turns_match']}, identical normalised log {stat['log_identical']}, identical after ignoring the cosmetic log differences {stat['log_identical_cosmetic']}, showdown errors {stat['showdown_error']}",
       f"first-difference kinds (after the cosmetic normalisation): {dict(cats)}"] + [f"  game {i}: {t}" for i, t in first[:25]]
print("\n".join(rep))
if len(sys.argv) > 3: open(sys.argv[3], "w", encoding="utf-8").write("\n".join(rep) + "\n")
