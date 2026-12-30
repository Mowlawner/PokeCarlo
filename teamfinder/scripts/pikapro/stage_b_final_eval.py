"""Final evaluation of a stage (b) net (pikapro venv, repo root; Showdown server on :8000 for the bot part).

  stage_b_final_eval.py CHECKPOINT.pt --out DIR [--net2 vendor/pikapro/work/net2/stage_a.pt] [--no-bot]

Unseen (hourly) teams only; the final-test teams are never read. Written to DIR/final_eval.json and printed:
 1. against our bot through Showdown (dbl_eval.py: 100 unseen pairs x 2 games per direction and orientation = 800 games, the protocol of the overnight net's 25.8% [22.0, 29.5]), paired by pair with the overnight net's
    games (vendor/pikapro/work/rich_overnight/bot/O_unseen.json). PASS RULE (written before the run): the stage (b) net beats the overnight net by at least +5.0 points AND the lower end of the 95% CI of the paired difference is above 0.
 2. against simple_heuristics through the text channel (the code that trained it): 100 unseen pairs x 8 games x 2 sides x 5 seeds (8,000 games), real stats, greedy; paired with Net 2 on the same games, next to the overnight net's
    roughly 42% (a different, native-environment measurement) and Net 2's 21.7%.
 3. voluntary switches per game, repeated-Protect rate, partner-attack rates next to the human rates."""
import json, os, subprocess, sys, time
from pathlib import Path
REPO = Path(__file__).resolve().parents[3]
os.environ.setdefault("PIKAPRO_USAGE", str(REPO / "vendor/pikapro/work/usage/doubles_md_usage.txt"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np, torch
import dbl_pairs as P, stage_b_rollout as SB, dbl_seat_eval as DS

a = sys.argv; ck = a[1]; out = Path(a[a.index("--out") + 1]); out.mkdir(parents=True, exist_ok=True); pset = a[a.index("--pair-set") + 1] if "--pair-set" in a else "hourly"; npairs = int(a[a.index("--pairs") + 1]) if "--pairs" in a else 100
assert pset in ("hourly", "validation"), "the final-test teams are never used"                     # --pair-set validation / --pairs N / --seeds N / --games-per N: TEST options only (quick check of the server start/stop); the real evaluation uses the defaults
nseeds = int(a[a.index("--seeds") + 1]) if "--seeds" in a else 5; gper = int(a[a.index("--games-per") + 1]) if "--games-per" in a else 8
net2 = a[a.index("--net2") + 1] if "--net2" in a else str(REPO / "vendor/pikapro/work/net2/stage_a.pt")
dev = torch.device("cuda" if torch.cuda.is_available() else "cpu"); res = dict(checkpoint=ck); t0 = time.time(); pc = lambda x: f"{100 * x:.1f}"
rng = np.random.default_rng(9001); BI = rng.integers(0, npairs, (10000, npairs)); ci = lambda x: (float(np.mean(x)), float(np.percentile(np.asarray(x)[BI].mean(1), 2.5)), float(np.percentile(np.asarray(x)[BI].mean(1), 97.5)))


def per_pair(path):
    w = np.zeros(npairs); g = np.zeros(npairs)
    for x in json.loads(Path(path).read_text()):
        if x["pair"] >= npairs: continue
        w[x["pair"]] += x["wins"]; g[x["pair"]] += x["games"]
    return w / np.maximum(g, 1), int(g.sum())


# 2 and 3 first (they need no server)
net, _ = SB.load_b(ck, dev); base, _ = SB.load_b(net2, dev); HOURLY = (SB.val_pairs() if pset == "validation" else P.pair_set("hourly"))[:npairs]; per = {"net": [], "net2": []}; tot = {}
for nm, n_ in (("net", net), ("net2", base)):
    stats = []
    for seed in range(777, 777 + nseeds):
        w, ties, st, fb, dt = DS.play(n_, dev, "real", HOURLY, gper, seed, conc=400, greedy=True, log=lambda *x: None); per[nm].append(w.mean(1)); stats += st
    tot[nm] = {k: sum(s[k] for s in stats) for k in stats[0]}; tot[nm]["games"] = len(stats)
pn, p2 = np.mean(per["net"], 0), np.mean(per["net2"], 0); d = pn - p2
res["vs_heuristics"] = dict(net=ci(pn), net2=ci(p2), paired_vs_net2=ci(d), games=8000, overnight_native_env_reference=0.421)
hr = json.loads((REPO / "teamfinder/results/data/2026-12-30-parity/human_rates_b.json").read_text()) if (REPO / "teamfinder/results/data/2026-12-30-parity/human_rates_b.json").exists() else {}
for nm in ("net", "net2"):
    t = tot[nm]; res[f"rates_{nm}"] = dict(vol_switches_per_game=t["vol_switches"] / t["games"], repeated_protect=t["protect_repeats"] / max(t["protects"], 1), partner_single=t["ally_single"] / t["moves"], partner_spread=t["ally_spread"] / t["moves"])
res["rates_humans"] = hr
print(f"vs simple_heuristics (8,000 games, text path, real stats): net {pc(ci(pn)[0])}% [{pc(ci(pn)[1])}, {pc(ci(pn)[2])}], Net 2 {pc(ci(p2)[0])}%, paired {100 * ci(d)[0]:+.1f} [{100 * ci(d)[1]:+.1f}, {100 * ci(d)[2]:+.1f}] (overnight net ~42%, native env)")
for k in ("net", "net2", "humans"): print(f"  {k}: ", {x: round(v, 4) for x, v in res.get(f"rates_{k}", {}).items() if isinstance(v, float)})

if "--no-bot" not in a:
    import socket
    with socket.socket() as s_:
        s_.settimeout(0.5)
        up = s_.connect_ex(("127.0.0.1", 8000)) == 0
    sd = None
    if not up:                                                    # start the local server for the bot games and stop it afterwards (only the one started here)
        import shutil
        node = shutil.which("node") or sys.exit("no Showdown server on :8000 and no node on the PATH")
        sd = subprocess.Popen([node, "pokemon-showdown", "start", "--no-security", "8000"], cwd=REPO / "vendor/pokemon-showdown", stdout=open(out / "showdown.log", "w"), stderr=subprocess.STDOUT); time.sleep(25)
    bo = out / "bot_final.json"
    cmd = [str(REPO / "teamfinder/.venv/Scripts/python.exe"), "-u", str(REPO / "teamfinder/scripts/pikapro/dbl_eval.py"), "--checkpoint", str(ck), "--pair-set", pset, "--pairs", str(npairs), "--games", "2", "--jobs", "8", "--seed", "4242", "--out", str(bo)]
    env_ = {k: v for k, v in os.environ.items() if k not in ("PYTHONHOME", "PYTHONPATH", "VIRTUAL_ENV", "__PYVENV_LAUNCHER__")}; env_["PYTHONIOENCODING"] = "utf-8"
    try: cp = subprocess.run(cmd, cwd=REPO, env=env_, capture_output=True, text=True, timeout=14400)
    finally:
        if sd is not None: subprocess.run(["taskkill", "/F", "/T", "/PID", str(sd.pid)], capture_output=True)
    (out / "bot_final.log").write_text(cp.stdout + "\n" + cp.stderr, encoding="utf-8")
    pb, ng = per_pair(bo); po, no = per_pair(REPO / "vendor/pikapro/work/rich_overnight/bot/O_unseen.json"); dd = pb - po
    res["vs_bot"] = dict(net=ci(pb), games=ng, overnight=ci(po), overnight_games=no, paired_vs_overnight=ci(dd), pass_rule_min_points=5.0, passed=bool(ci(dd)[0] >= 0.05 and ci(dd)[1] > 0))
    print(f"vs our bot ({ng} games): net {pc(ci(pb)[0])}% [{pc(ci(pb)[1])}, {pc(ci(pb)[2])}]; overnight {pc(ci(po)[0])}% [{pc(ci(po)[1])}, {pc(ci(po)[2])}] ({no} games); paired difference {100 * ci(dd)[0]:+.1f} [{100 * ci(dd)[1]:+.1f}, {100 * ci(dd)[2]:+.1f}] points")
    print("PASS RULE (>= +5.0 points and lower CI end > 0):", "PASSED" if res["vs_bot"]["passed"] else "NOT PASSED")
res["test_options"] = None if (pset == "hourly" and npairs == 100 and nseeds == 5 and gper == 8) else dict(pair_set=pset, pairs=npairs, seeds=nseeds, games_per=gper, note="NOT the real evaluation: do not read the pass rule from this file")
res["seconds"] = time.time() - t0; (out / "final_eval.json").write_text(json.dumps(res, indent=1)); print("wrote", out / "final_eval.json")
