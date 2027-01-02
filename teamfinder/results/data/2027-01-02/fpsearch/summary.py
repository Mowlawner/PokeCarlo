import json, sys
sys.path.insert(0, "scripts/foulplay")
R = "data/runs/fpsearch/"
fail = 0; games = 0
for i in range(1, 5):
    h = json.load(open(f"{R}island{i}/history.json"))
    fail += sum(g["failed_jobs"] for g in h); games += h[-1]["games"]
print("search failed_jobs", fail, "games", games)
d = json.load(open(R + "prescreen.json"))
T = {t["name"]: t for t in d["teams"]}
# species per team from top.json
sp = {}
for i in range(1, 5):
    top = json.load(open(f"{R}island{i}/top.json"))
    for key in ("top", "takeout"):
        for e in top[key]:
            nm = e.get("name") if isinstance(e, dict) else None
            print(i, key, type(e), (list(e.keys()) if isinstance(e, dict) else str(e)[:80])) if i == 1 and key == "top" and e is top[key][0] else None
def species(text):
    out = []
    for blk in text.strip().split("\n\n"):
        first = blk.strip().splitlines()[0]
        out.append(first.split("@")[0].strip().split(" (")[0])
    return frozenset(out)
for i in range(1, 5):
    top = json.load(open(f"{R}island{i}/top.json"))
    for e in top["top"]:
        sp[e["name"]] = species(e["team"])
    for e in top["takeout"]:
        sp["Takeout"] = species(e["team"] if isinstance(e, dict) else e)
print("Takeout", sorted(sp["Takeout"]))
names = list(sp)
# cores: connected components under >=4 shared species
parent = {n: n for n in names}
def f(x):
    while parent[x] != x: x = parent[x]
    return x
for a in names:
    for b in names:
        if a < b and len(sp[a] & sp[b]) >= 4: parent[f(a)] = f(b)
comp = {}
for n in names: comp.setdefault(f(n), []).append(n)
labels = {}
for k, (root, mem) in enumerate(sorted(comp.items(), key=lambda kv: min(kv[1]))):
    for m in mem: labels[m] = chr(65 + k)
for root, mem in comp.items():
    print("core", labels[mem[0]], sorted(mem))
for order, lst in d["orders"].items():
    top8 = lst[:8]
    print(order, [(n, labels[n]) for n in top8], "cores:", len({labels[n] for n in top8}))
for n in ["I1 g48-8", "I4 g50-18", "I3 g50-28"]:
    print(n, "shared with Takeout", len(sp[n] & sp["Takeout"]), sorted(sp[n] & sp["Takeout"]))
print("finalist pair overlaps", len(sp["I1 g48-8"] & sp["I4 g50-18"]), len(sp["I1 g48-8"] & sp["I3 g50-28"]), len(sp["I4 g50-18"] & sp["I3 g50-28"]))
for n in ["I1 g48-8", "I4 g50-18", "I3 g50-28", "Takeout"]:
    t = T[n]; print(n, {k: t[k] for k in ("wins","games","fp_wins","fp_games","fp_failed","combined","w","gap_all","gap_s1","gap_s2","variant")})
# I4 g50-18 vs I3 g50-28 in stage2 ; pass-through of I1 g49-18
