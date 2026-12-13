"""item_matter_bias 0 vs 1.0: small searches (6 seeds x 2 settings x 2 arms), finalists re-scored on a fresh 180-opponent pool (seed 20261215).

  bias_validation.py make-pool   # freeze the pool file (commit before any search)
  bias_validation.py search      # 24 searches, nice 19, resumable
  bias_validation.py rescore     # re-play every finalist on the pool
  bias_validation.py analyse
Protocol: benchmarks/preregistered/item_bias_protocol.md"""
import json, math, subprocess, sys
from collections import Counter
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
SEED, N = 20261215, 180
POOL_FILE = ROOT / "benchmarks/preregistered/item_bias_pool_20261215.txt"
RUNS = ROOT / "data/runs/biasval"
OUT = ROOT / "data/runs/bias_validation.json"
SETTINGS = {"mono": ("configs/mono_grass.toml", 7101), "noprior": ("configs/no_species_prior.toml", 7201)}
ARMS = {"off": 0.0, "bias": 1.0}
COMMON = "--population 16 --offspring 24 --immigrants 3 --generations 5 --opponents-per-round 12 --games 2 --final-top 5 " \
         "--heldout-opponents 60 --heldout-games 2 --ablate 0 --exploit-check 0 --workers 2".split()


def run_dir(setting, i, arm):
    return RUNS / f"{setting}-{SETTINGS[setting][1] + i}-{arm}"


def search():
    RUNS.mkdir(parents=True, exist_ok=True)
    for i in range(6):
        for setting, (cfg, s0) in SETTINGS.items():
            for arm, b in ARMS.items():
                d = run_dir(setting, i, arm)
                if (d / "heldout.json").exists():
                    continue
                cmd = ["nice", "-n", "19", str(ROOT / ".venv/bin/python"), "-u", "-m", "teamfinder", "search", "--config", cfg, "--seed", str(s0 + i), *COMMON,
                       "--item-matter-bias", str(b), "--name", f"bias-{setting}-{s0 + i}-{arm}", "--run-dir", str(d)]
                print(" ".join(cmd[3:]), flush=True)
                with open(RUNS / (d.name + ".log"), "w") as f:
                    subprocess.run(cmd, cwd=ROOT, stdout=f, stderr=subprocess.STDOUT, check=True)


def rescore():
    from teamfinder import battle, showdown
    from teamfinder.evaluate import Evaluator, OpponentPool, ResultCache
    from teamfinder.formats import get_format
    from teamfinder.teams import TeamFile, parse_team_file
    spec = get_format("doubles-md"); ctx = battle.policy_context(spec); showdown.ensure_server()
    opps = parse_team_file(POOL_FILE.read_text()); assert len(opps) == N
    res = json.loads(OUT.read_text()) if OUT.exists() else {}
    cache = ResultCache(OUT.with_suffix(".sqlite"))
    for i in range(6):
        for setting in SETTINGS:
            for arm in ARMS:
                d = run_dir(setting, i, arm); key = d.name
                if key in res:
                    continue
                teams = TeamFile.load(d / "finalists.txt").teams
                held = {h["team"]: h["heldout_rate"] for h in json.loads((d / "heldout.json").read_text()) if h["kind"] == "finalist"}
                ev = Evaluator(spec, ctx, OpponentPool(opps, seed=0), policy="greedy-mt", opponent_policy="greedy-mt", games_per_opponent=2, concurrency=2, cache=cache, crn=1)
                rows = []
                for t, r in zip(teams, ev.evaluate_sync(teams)):
                    rows.append({"team": t.name, "heldout": held.get(t.name), "wins": sum(m.wins for m in r.matchups), "games": sum(m.games for m in r.matchups),
                                 "items": [s.item for s in t.sets], "species": [s.species for s in t.sets]})
                res[key] = rows
                print(key, " ".join(f"{100 * r['wins'] / r['games']:.1f}" for r in rows), flush=True)
                OUT.write_text(json.dumps(res))


def tci(xs):
    n = len(xs); m = sum(xs) / n
    sd = (sum((x - m) ** 2 for x in xs) / (n - 1)) ** 0.5
    t = {5: 2.571, 11: 2.201}[n - 1]
    return m, m - t * sd / n ** 0.5, m + t * sd / n ** 0.5


def analyse():
    from teamfinder.itemuse import matter_rates
    from teamfinder.dex import to_id
    from teamfinder import battle
    from teamfinder.formats import get_format
    dex = battle.policy_context(get_format("doubles-md")).dex
    res = json.loads(OUT.read_text()); rates = matter_rates()
    stone = dex.is_mega_stone
    def rate(r):
        return 100 * r["wins"] / r["games"]
    prim, top1 = {}, {}
    for setting in SETTINGS:
        for i in range(6):
            for arm in ARMS:
                rows = res[run_dir(setting, i, arm).name]
                prim[setting, i, arm] = sum(rate(r) for r in rows) / len(rows)
                best = max((r for r in rows if r["heldout"] is not None), key=lambda r: r["heldout"])
                top1[setting, i, arm] = rate(best)
    for name, tab in (("primary: mean re-scored rate of the 5 finalists", prim), ("secondary: finalist ranked first by held-out", top1)):
        print(f"\n{name}")
        allp = []
        for setting in SETTINGS:
            d = [tab[setting, i, "bias"] - tab[setting, i, "off"] for i in range(6)]
            allp += d
            m, lo, hi = tci(d)
            print(f"  {setting:8} off {sum(tab[setting, i, 'off'] for i in range(6)) / 6:5.1f}  bias {sum(tab[setting, i, 'bias'] for i in range(6)) / 6:5.1f}  diff {m:+5.2f} [{lo:+5.2f},{hi:+5.2f}]  per seed {[round(x, 1) for x in d]}")
        m, lo, hi = tci(allp)
        print(f"  pooled   diff {m:+5.2f} [{lo:+5.2f},{hi:+5.2f}] (n=12)")
    print("\nitem diversity of the finalists (non-Mega-stone items)")
    div = {}
    for arm in ARMS:
        items = Counter(); per = []
        for setting in SETTINGS:
            for i in range(6):
                its = [it for r in res[run_dir(setting, i, arm).name] for it in r["items"] if it and not stone(it)]
                per.append(len(set(its))); items.update(to_id(x) for x in its)
        tot = sum(items.values()); H = -sum(c / tot * math.log(c / tot) for c in items.values())
        top3 = sum(c for _, c in items.most_common(3)) / tot
        low = sum(c for k, c in items.items() if k in rates and rates[k][0] < 0.10) / tot
        div[arm] = dict(distinct_per_search=per, entropy=H, top3=top3, low=low, distinct_total=len(items), top=items.most_common(6))
        print(f"  {arm:5} distinct/search {sum(per) / len(per):.1f}, distinct overall {len(items)}, entropy {H:.2f} nats, top-3 share {100 * top3:.1f}%, slots with matter-rate <10%: {100 * low:.1f}%  top {items.most_common(6)}")
    dd = [a - b for a, b in zip(div["bias"]["distinct_per_search"], div["off"]["distinct_per_search"])]
    # paired by (setting, seed): lists are in the same order
    m, lo, hi = tci(dd)
    ent = div["bias"]["entropy"] / div["off"]["entropy"] - 1; t3 = 100 * (div["bias"]["top3"] - div["off"]["top3"])
    print(f"  distinct items per search, bias minus off: {m:+.2f} [{lo:+.2f},{hi:+.2f}]; entropy {100 * ent:+.1f}% vs off; top-3 share {t3:+.1f} points")
    flags = []
    if ent < -0.15: flags.append("entropy >15% below off")
    if hi < 0: flags.append("distinct items per search lower (CI below 0)")
    if t3 > 15: flags.append("top-3 share >15 points above off")
    print("  COLLAPSE FLAG:", "; ".join(flags) if flags else "none")


if __name__ == "__main__":
    c = sys.argv[1]
    if c == "make-pool":
        from teamfinder import battle
        from teamfinder.evaluate import OpponentPool
        from teamfinder.formats import get_format
        spec = get_format("doubles-md"); ctx = battle.policy_context(spec)
        if POOL_FILE.exists(): sys.exit("pool already frozen")
        pool = OpponentPool.sample(ctx, N, seed=SEED, format_id=spec.sim_format)
        POOL_FILE.write_text("\n\n".join(f"=== [{spec.sim_format}] Preregistered/{t.name} ===\n\n{t.to_showdown()}" for t in pool.teams) + "\n")
        print("wrote", len(pool.teams))
    else:
        {"search": search, "rescore": rescore, "analyse": analyse}[c]()
