"""Tune the position-evaluation leaf of `search-pos` on half of the Battle Lab opponents, test on the other half.

The 12 opponents are ranked by the lab's own win rate against Search/Top 1 and dealt out alternately, so that both
halves span easy and hard matchups. Weights are chosen on TUNE only; HELDOUT is run once for the chosen weights.

    python benchmarks/leaf_tuning.py sweep            # one-at-a-time sweep around the defaults, on TUNE
    python benchmarks/leaf_tuning.py combine          # best value of each weight together, on TUNE
    python benchmarks/leaf_tuning.py heldout NAME     # NAME from the results file, plus greedy, on HELDOUT
    python benchmarks/leaf_tuning.py report           # Spearman + bootstrap CIs from the stored results
"""

from __future__ import annotations

import json
import random
import sys
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from teamfinder import benchmark, showdown                      # noqa: E402
from teamfinder.battle import POLICIES, _search_variant, policy_context   # noqa: E402
from teamfinder.bot.search import POS_WEIGHTS                   # noqa: E402
from teamfinder.cli import DEFAULT_TEAMS, _spec                 # noqa: E402
from teamfinder.evaluate import Evaluator, OpponentPool         # noqa: E402
from teamfinder.statscompare import spearman                    # noqa: E402
from teamfinder.teams import TeamFile                           # noqa: E402

TEAM = "Top 1"
OUT = HERE / "calibration" / "leaf_tuning.json"
LAB = json.loads((HERE / "battle_lab_results.json").read_text(encoding="utf-8"))["Search/Top 1"]["by_opponent"]
_ranked = sorted(LAB, key=lambda n: -LAB[n])
TUNE = _ranked[0::2]            # lab ranks 1, 3, 5, ...
HELDOUT = _ranked[1::2]         # lab ranks 2, 4, 6, ...
SWEEP = {"default": {}, "hp=0": {"hp": 0.0}, "hp=1": {"hp": 1.0}, "alive=0.4": {"alive": 0.4},
         "alive=1.5": {"alive": 1.5}, "speed=0": {"speed": 0.0}, "speed=0.8": {"speed": 0.8},
         "screen=0": {"screen": 0.0}, "screen=0.5": {"screen": 0.5}, "boost=0": {"boost": 0.0},
         "boost=0.4": {"boost": 0.4}, "status=0": {"status": 0.0}, "status=0.8": {"status": 0.8},
         "r=0.5": {"r": 0.5}}


def load() -> dict:
    return json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {"tune": {}, "heldout": {}}


def save(d: dict) -> None:
    OUT.write_text(json.dumps(d, indent=2), encoding="utf-8")


def policy_name(label: str, weights: dict | None) -> str:
    if weights is None:
        return label                                    # a registered policy ("greedy", "search-d1")
    name = "search-pos:" + ",".join(f"{k}={v}" for k, v in sorted({**POS_WEIGHTS, **weights}.items()))
    POLICIES[name] = _search_variant(depth=1, leaf="position", pos_weights=weights)
    return name


def run(policy: str, names: list[str], games: int) -> dict:
    """name -> {"wins": float, "games": int} for TEAM against the given lab opponents."""
    a = SimpleNamespace(config=None, format="doubles-mc", month=None, cutoff=None, stats_format=None,
                        stats_source=None)
    spec = _spec(a)
    ctx = policy_context(spec)
    team = TeamFile.load(DEFAULT_TEAMS).get(TEAM)
    opps, _ = benchmark.load_pool()
    pool = OpponentPool([o for o in opps if o.name in names], seed=0)
    showdown.ensure_server(8000)
    ev = Evaluator(spec, ctx, pool, policy=policy, games_per_opponent=games, concurrency=10)
    res = ev.evaluate_sync([team])[0]
    return {m.opponent.name: {"wins": m.wins, "games": m.games} for m in res.matchups}


def rates(r: dict) -> dict:
    return {n: v["wins"] / v["games"] for n, v in r.items()}


def score(r: dict, names: list[str]) -> dict:
    ours = rates(r)
    xs, ys = [ours[n] * 100 for n in names], [LAB[n] for n in names]
    return {"spearman": spearman(xs, ys), "mae": sum(abs(x - y) for x, y in zip(xs, ys)) / len(xs),
            "overall": sum(xs) / len(xs)}


def bootstrap(a: dict, names: list[str], b: dict | None = None, n: int = 4000, seed: int = 1):
    """95% percentile CI of Spearman(a, lab) (and of Spearman(a) - Spearman(b) if b is given). Each draw resamples
    the opponents with replacement and redraws every win rate from Binomial(games, rate), so both the 6 (or 12)
    points and the noise in each point are in the interval."""
    rng = random.Random(seed)
    out, diff = [], []

    def sp(r, idx):
        xs = [rng.betavariate(r[names[i]]["wins"] + 0.5, r[names[i]]["games"] - r[names[i]]["wins"] + 0.5) * 100
              for i in idx]
        ys = [LAB[names[i]] for i in idx]
        if len(set(ys)) < 2 or len(set(xs)) < 2:
            return None
        return spearman(xs, ys)

    for _ in range(n):
        idx = [rng.randrange(len(names)) for _ in names]
        sa = sp(a, idx)
        sb = sp(b, idx) if b else 0.0
        if sa is None or sb is None:
            continue
        out.append(sa)
        diff.append(sa - sb)
    pct = lambda v, q: sorted(v)[int(q * (len(v) - 1))]                       # noqa: E731
    ci = (pct(out, 0.025), pct(out, 0.975))
    return ci if b is None else (ci, (pct(diff, 0.025), pct(diff, 0.975), sum(d > 0 for d in diff) / len(diff)))


def cmd_sweep(d: dict, games: int, configs: dict) -> None:
    for label, w in configs.items():
        if label in d["tune"]:
            continue
        r = run(policy_name(label, w), TUNE, games)
        d["tune"][label] = {"weights": {**POS_WEIGHTS, **w}, "games": games, "by_opponent": r}
        save(d)
        s = score(r, TUNE)
        print(f"{label:12} spearman {s['spearman']:+.2f}  mae {s['mae']:5.1f}  overall {s['overall']:5.1f}%", flush=True)


def best_of_sweep(d: dict) -> dict:
    """Per weight, the value (default included) with the best TUNE Spearman, ties broken by lower MAE."""
    base = d["tune"]["default"]["weights"]
    chosen = {}
    for key in base:
        cands = [(l, e) for l, e in d["tune"].items()
                 if l == "default" or (l.split("=")[0] == key and set(e["weights"]) and e["weights"][key] != base[key])]
        def rank(le):
            s = score(le[1]["by_opponent"], TUNE)
            return (-round(s["spearman"], 3), s["mae"])
        chosen[key] = min(cands, key=rank)[1]["weights"][key]
    return chosen


def main() -> None:
    cmd = sys.argv[1] if len(sys.argv) > 1 else "report"
    d = load()
    games = int(sys.argv[3]) if len(sys.argv) > 3 and cmd != "heldout" else 100
    print("TUNE   :", ", ".join(TUNE))
    print("HELDOUT:", ", ".join(HELDOUT))
    if cmd == "sweep":
        cmd_sweep(d, games, SWEEP)
    elif cmd == "combine":
        w = best_of_sweep(d)
        print("combined weights:", w)
        cmd_sweep(d, games, {"combined": {k: v for k, v in w.items()}})
    elif cmd == "heldout":
        label = sys.argv[2]
        n = int(sys.argv[3]) if len(sys.argv) > 3 else 200
        for key, pol, w in ((label, label, d["tune"][label]["weights"]), ("greedy", "greedy", None),
                            ("search-d1", "search-d1", None)):
            if key in d["heldout"]:
                continue
            d["heldout"][key] = {"games": n, "by_opponent": run(policy_name(pol, w), HELDOUT, n),
                                 "weights": w}
            save(d)
            print(key, score(d["heldout"][key]["by_opponent"], HELDOUT), flush=True)
    else:
        for key, e in d["tune"].items():
            s = score(e["by_opponent"], TUNE)
            print(f"tune    {key:12} spearman {s['spearman']:+.2f}  mae {s['mae']:5.1f}")
        h = d["heldout"]
        for key, e in h.items():
            s = score(e["by_opponent"], HELDOUT)
            ci = bootstrap(e["by_opponent"], HELDOUT)
            print(f"heldout {key:12} spearman {s['spearman']:+.2f}  95% CI [{ci[0]:+.2f}, {ci[1]:+.2f}]  "
                  f"mae {s['mae']:5.1f}")
        names = [k for k in h if k not in ("greedy", "search-d1")]
        for k in names:
            for other in ("greedy", "search-d1"):
                if other in h:
                    _, (lo, hi, p) = bootstrap(h[k]["by_opponent"], HELDOUT, h[other]["by_opponent"])
                    print(f"heldout {k} minus {other}: Spearman diff 95% CI [{lo:+.2f}, {hi:+.2f}], "
                          f"P(better) {p:.2f}")


if __name__ == "__main__":
    main()
