"""Doubles pilot: build the proven-team pool from the pkmn/teams doubles-md import (pikapro venv, run from the repo root).
Steps (counts are printed and written to teamfinder/data/runs/pikapro_doubles/pool_report.json):
  1. the 'doubles-md' teams of teamfinder/benchmarks/pkmn_teams/teams.json.gz (already legal under Showdown's Reg M-D validator, deduplicated)
  2. keep teams whose six sets all have a FULL spread (stat points sum to 66, the Champions maximum)
  3. keep teams pikapro's championsvgc (= Reg M-D) accepts (rl.teams.from_export_texts)
  4. source tier from vendor/pkmn-teams/<folder>/README.md (the repo records no tournament finish, only the source column)
  5. group near-identical teams: connected components where two teams share >= 5 species
  6. split GROUPS (never single teams) at seed 9101: ~15% final-test, ~5% hourly-check, the rest train
Writes teamfinder/data/runs/pikapro_doubles/pool.json (list of {id, text, source_tier, source, group, split})."""
import gzip, json, random, re, sys
from collections import Counter, defaultdict
from pathlib import Path
import pikapro, pikapro.rl as rl
FMT = "championsvgc"; OUT = Path("teamfinder/data/runs/pikapro_doubles"); OUT.mkdir(parents=True, exist_ok=True)
VENDOR = Path("vendor/pkmn-teams")
raw = json.loads(gzip.decompress(Path("teamfinder/benchmarks/pkmn_teams/teams.json.gz").read_bytes()))
teams = {k: v for k, v in raw.items() if v["pools"].get("doubles-md")}
rep = {"doubles_md_legal_in_import": len(teams)}

def sets_of(text): return [b for b in re.split(r"\n\s*\n", text.strip()) if b.strip()]
def spread_total(block):
    m = re.search(r"^EVs:\s*(.*)$", block, re.M)
    return sum(int(x) for x in re.findall(r"(\d+)\s*(?:HP|Atk|Def|SpA|SpD|Spe)", m.group(1))) if m else 0
full = {k: v for k, v in teams.items() if len(sets_of(v["text"])) == 6 and all(spread_total(b) == 66 for b in sets_of(v["text"]))}
rep["dropped_not_full_spread"] = len(teams) - len(full)
spread_hist = Counter(min(spread_total(b) for b in sets_of(v["text"])) for v in teams.values())
rep["min_set_total_histogram_all"] = dict(sorted(spread_hist.items()))
ids = sorted(full); texts = [full[k]["text"] for k in ids]
pool = rl.teams.from_export_texts(texts, FMT, labels=ids)
rejected = {r[0] if isinstance(r, (tuple, list)) else str(r) for r in pool.rejected}
rep["pikapro_rejected"] = len(texts) - len(pool)
rep["pikapro_reject_examples"] = [str(r)[:200] for r in list(pool.rejected)[:5]]
kept = [k for k, t in zip(ids, texts) if len(pool) == len(texts) or True]
if len(pool) != len(texts):                      # find which ones were rejected: validate individually
    kept = [k for k in ids if not pikapro.validate(full[k]["text"], FMT)]
    assert len(kept) == len(pool), (len(kept), len(pool))
rep["kept_after_pikapro"] = len(kept)

# source tier from the folder READMEs
src = {}
for readme in VENDOR.glob("gen9championsvgc2026reg*/README.md"):
    for line in readme.read_text(encoding="utf-8").splitlines():
        m = re.match(r"\|\s*([\d-]+)\s*\|.*?\]\(([0-9a-f]{12})\)\s*\|\s*\[?([^\]|]*?)\]?(?:\([^)]*\))?\s*\|", line)
        if m: src[f"{readme.parent.name}/{m.group(2)}"] = m.group(3).strip()
TIER = {"Tournament Team Dump": "tournament", "Victory Road VGC": "tournament", "Smogon VGC": "curated", "VGCPastes Featured": "curated", "crob.at": "community", "RMT Forum": "community", "VGCPastes": "paste"}
def source_of(k):
    ss = [src.get(f) for f in teams[k]["files"] if src.get(f)]
    order = ["tournament", "curated", "community", "paste"]
    best = min(ss, key=lambda s: order.index(TIER.get(s, "paste"))) if ss else "unknown"
    return best, TIER.get(best, "unknown")
info = {k: source_of(k) for k in kept}
rep["source_tier_counts_kept"] = dict(Counter(t for _, t in info.values()))
rep["dropped_tier_note"] = "pkmn/teams records no tournament finish (Rating column is empty for VGC); source tier is the only quality signal and no team is dropped for it"

def species(text):
    out = set()
    for b in sets_of(text):
        first = b.splitlines()[0].split(" @ ")[0].strip()
        first = re.sub(r"\s*\((?:M|F)\)\s*$", "", first)
        m = re.search(r"\(([^()]+)\)\s*$", first)
        out.add((m.group(1) if m else first).strip())
    return out
sp = {k: species(full[k]["text"]) for k in kept}
parent = {k: k for k in kept}
def find(x):
    while parent[x] != x: parent[x] = parent[parent[x]]; x = parent[x]
    return x
by_species = defaultdict(list)
for k in kept:
    for s in sp[k]: by_species[s].append(k)
for i, a in enumerate(kept):                           # compare only teams that share at least one species
    cand = Counter(b for s in sp[a] for b in by_species[s] if b != a)
    for b, n in cand.items():
        if n >= 5: parent[find(a)] = find(b)
comp = defaultdict(list)
for k in kept: comp[find(k)].append(k)
groups = sorted(comp.values(), key=lambda g: (-len(g), g[0]))
sizes = [len(g) for g in groups]
rep["groups"] = len(groups); rep["group_size_top10"] = sizes[:10]; rep["group_size_hist"] = dict(sorted(Counter(sizes).items()))
rng = random.Random(9101); order = list(range(len(groups))); rng.shuffle(order)
n_final = round(0.15 * len(groups)); n_hour = round(0.05 * len(groups))
split_of = {}
for j, gi in enumerate(order):
    for k in groups[gi]: split_of[k] = "final" if j < n_final else "hourly" if j < n_final + n_hour else "train"
rep["groups_per_split"] = {"final": n_final, "hourly": n_hour, "train": len(groups) - n_final - n_hour}
rep["teams_per_split"] = dict(Counter(split_of.values()))
gid = {k: i for i, g in enumerate(groups) for k in g}
rows = [{"id": k, "text": full[k]["text"], "source": info[k][0], "source_tier": info[k][1], "group": gid[k], "split": split_of[k]} for k in kept]
(OUT / "pool.json").write_text(json.dumps(rows), encoding="utf-8"); (OUT / "pool_report.json").write_text(json.dumps(rep, indent=1), encoding="utf-8")
print(json.dumps(rep, indent=1))
