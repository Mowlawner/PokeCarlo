"""Diagnosis 2026-12-27 (any python with numpy; run from the repo root): where does the net lose? Splits by archetype of the NET's team and, for unseen
teams, by how close the team is to the training set.

  dbl_diag_split.py DIAG_DIR OUT.json

Sources (all final EMA unless noted): engine vs simple_heuristics (recheck_10.npz: unseen = hourly pairs, train pairs), vs our bot: R1 train greedy, R3 unseen
greedy, R2 unseen sampled, R4 train sampled, and the ten hourly checks pooled (unseen; earlier nets, for volume). CIs resample team PAIRS.
Archetype (first match): trick_room > weather_terrain > tailwind > redirect_support > other. Closeness of an unseen team: its max shared species with any
train team (<= 4 by construction), and how many of its six complete sets (species, item, ability, nature, spread, moves) also occur in a train team."""
import json, sys
from collections import defaultdict
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent))
import dbl_pairs as P, dbl_diag_teams as T

REPO = Path(__file__).resolve().parents[3]; D = Path(sys.argv[1]); EV = REPO / "vendor/pikapro/work/doubles/evals"
pool = {t["id"]: t for t in P.load_pool()}; tr = T.Train()
arch = {i: T.archetype(t["text"]) for i, t in pool.items()}
near = {i: tr.nearest(pool[i]["text"]) for i in pool if pool[i]["split"] == "hourly"}


def from_npz(path, key, pairs):
    w = np.load(path)[key]; g = w.shape[1] // 2; rec = []
    for i, (a, b) in enumerate(pairs):
        rec.append((i, a, b, float(w[i, :g].sum()), g)); rec.append((i, b, a, float(w[i, g:].sum()), g))
    return rec


def from_bot(paths):
    rec = []
    for p in paths:
        for r in json.loads(Path(p).read_text()):
            if r.get("games"): rec.append((r["pair"], r["a"] if r["orient"] == 0 else r["b"], r["b"] if r["orient"] == 0 else r["a"], float(r["wins"]), r["games"]))
    return rec


def summarize(rec, key, npairs, seed=9001, n=2000):
    """rec: [(pair, net_team, opp_team, wins, games)]; key(net_team) -> bucket. Pair-resampled CI per bucket."""
    by = defaultdict(lambda: np.zeros((npairs, 2)))
    for pr, nt, ot, w, g in rec: by[key(nt)][pr] += (w, g)
    rng = np.random.default_rng(seed); B = rng.integers(0, npairs, (n, npairs)); out = {}
    for k, a in sorted(by.items(), key=lambda kv: str(kv[0])):
        if a[:, 1].sum() == 0: continue
        r = a[B].sum(1); rate = r[:, 0] / np.maximum(r[:, 1], 1); out[str(k)] = dict(rate=float(a[:, 0].sum() / a[:, 1].sum()), lo=float(np.percentile(rate, 2.5)), hi=float(np.percentile(rate, 97.5)), games=int(a[:, 1].sum()),
                                                                                  teams=len({nt for pr, nt, ot, w, g in rec if key(nt) == k}))
    return out


HP, TP = P.pair_set("hourly")[:100], P.pair_set("train")[:100]
src = {"heur_unseen": (from_npz(D / "recheck_10.npz", "hourly", HP), 100), "heur_train": (from_npz(D / "recheck_10.npz", "train", TP), 100)}
for name, f in (("bot_R3_unseen_greedy", "R3_unseen_greedy.json"), ("bot_R2_unseen_sampled", "R2_unseen_sampled.json"), ("bot_R1_train_greedy", "R1_train_greedy.json"), ("bot_R4_train_sampled", "R4_train_sampled.json")):
    if (D / f).exists(): src[name] = (from_bot([D / f]), 100)
src["bot_checks1-10_unseen"] = (from_bot([EV / f"bot_{k:02d}.json" for k in range(1, 11)]), 100)
bucket = {"archetype": lambda t: arch[t], "mega_count": lambda t: min(T.facts(pool[t]["text"])["megas"], 3)}
close = {"shared_species_with_train": lambda t: near[t]["max_shared_species"], "identical_sets_in_train": lambda t: "0" if near[t]["identical_sets"] == 0 else "1-2" if near[t]["identical_sets"] <= 2 else "3+"}
res = {"team_counts": {}, "closeness_of_unseen_teams": {}}
for s in ("train", "hourly"):
    ids = [i for i in pool if pool[i]["split"] == s]; res["team_counts"][s] = {a: sum(arch[i] == a for i in ids) for a in sorted(set(arch.values()))}
hid = list(near); res["closeness_of_unseen_teams"] = {"max_shared_species": {str(k): sum(near[i]["max_shared_species"] == k for i in hid) for k in range(0, 5)},
                                                      "identical_sets": {str(k): sum(near[i]["identical_sets"] == k for i in hid) for k in range(0, 7)}}
for name, (rec, npairs) in src.items():
    res[name] = {"overall": summarize(rec, lambda t: "all", npairs), "by_archetype": summarize(rec, bucket["archetype"], npairs), "by_megas": summarize(rec, bucket["mega_count"], npairs)}
    if "unseen" in name:
        for ck, kf in close.items(): res[name][ck] = summarize(rec, kf, npairs)
Path(sys.argv[2]).write_text(json.dumps(res, indent=1))
print("team counts by archetype", json.dumps(res["team_counts"])); print("closeness of the 68 unseen teams", json.dumps(res["closeness_of_unseen_teams"]))
for name in src:
    print(f"\n== {name}")
    for sec in ("overall", "by_archetype", "by_megas") + (tuple(close) if "unseen" in name else ()):
        print(f"  {sec}: " + "; ".join(f"{k}: {100 * v['rate']:.1f}% [{100 * v['lo']:.0f},{100 * v['hi']:.0f}] ({v['games']}g,{v['teams']}t)" for k, v in res[name][sec].items()))
