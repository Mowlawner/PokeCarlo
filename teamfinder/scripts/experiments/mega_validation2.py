"""Mega timing (search-d1-megacmp) vs off, second validation: the no-prior finalists + the mono-Grass team, 2 CRN seeds, fresh pool (seed 20261216).

  mega_validation2.py make-pool | run | analyse
Protocol: benchmarks/preregistered/mega_compare2_protocol.md"""
import json, sys, time
from collections import Counter
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2])); sys.path.insert(0, str(Path(__file__).resolve().parent))
from teamfinder import battle, showdown                                         # noqa: E402
from teamfinder.bot.greedy import GreedyPolicy                                  # noqa: E402
from teamfinder.bot.search import SearchPolicy                                  # noqa: E402
from teamfinder.evaluate import Evaluator, OpponentPool, ResultCache           # noqa: E402
from teamfinder.formats import get_format                                       # noqa: E402
from teamfinder.teams import TeamFile, parse_team_file                          # noqa: E402
from frag_validation import wilson                                              # noqa: E402

SEED, N, GAMES, CRNS = 20261216, 180, 2, (1, 2)
POOL_FILE = Path("benchmarks/preregistered/mega_compare2_pool_20261216.txt")
TEAMS = ["Search No Species Prior/Top 1 (g7-17) (91.0%)", "Search No Species Prior/Top 2 (g8-79) (84.7%)", "Search No Species Prior/Top 3 (g8-4) (85.7%)",
         "Search No Species Prior/Top 4 (g6-8) (78.7%)", "Search No Species Prior/Top 5 (g7-2) (79.3%)", "Search Mono Grass/3 Top 4 (g5-9) (36.0%)"]
ARMS = {"off": "search-d1-allystay", "on": "search-d1-megacmp"}
# Opponent pilot: default = strong (same as the off-arm pilot); "--opponent-policy greedy" reproduces the committed greedy-opponent run (data/runs/mega_validation2.json).
OPP = "search-d1-allystay"
if "--opponent-policy" in sys.argv:
    i = sys.argv.index("--opponent-policy"); OPP = sys.argv[i + 1]; del sys.argv[i:i + 2]
OUT = Path("data/runs/mega_validation2.json" if OPP == "greedy" else f"data/runs/mega_validation2_{OPP}.json")
T = {5: 2.571, 11: 2.201}


def delays(rows):
    by = {}
    for r in rows:
        if r["policy"] == "search":
            by.setdefault(r["battle"], []).append(r)
    first = later = never = waited = 0
    waited_foes = Counter(); chance_foes = Counter()
    for b, rs in by.items():
        rs.sort(key=lambda r: r["turn"])
        done = [r for r in rs if r["now"]]
        for r in rs:
            if not done or r["turn"] <= done[0]["turn"]:
                for f in r["foes"]:
                    chance_foes[f] += 1
                    if not r["now"]:
                        waited_foes[f] += 1
        waited += sum(1 for r in rs if not r["now"] and (not done or r["turn"] < done[0]["turn"]))
        if rs[0]["now"]: first += 1
        elif done: later += 1
        else: never += 1
    return dict(battles_with_chance=len(by), first_chance=first, delayed_then_evolved=later, never=never, waited_turns=waited,
                waited_foes=dict(waited_foes), chance_foes=dict(chance_foes))


def main():
    spec = get_format("doubles-md"); ctx = battle.policy_context(spec); showdown.ensure_server()
    if sys.argv[1] == "make-pool":
        if POOL_FILE.exists(): sys.exit("pool already frozen")
        from teamfinder.evaluate import OpponentPool as OP
        pool = OP.sample(ctx, N, seed=SEED, format_id=spec.sim_format)
        POOL_FILE.write_text("\n\n".join(f"=== [{spec.sim_format}] Preregistered/{t.name} ===\n\n{t.to_showdown()}" for t in pool.teams) + "\n")
        print("wrote", len(pool.teams)); return
    if sys.argv[1] == "analyse":
        analyse(json.loads(OUT.read_text())); return
    opps = parse_team_file(POOL_FILE.read_text()); assert len(opps) == N
    tf = TeamFile.load("my_teams.txt")
    res = json.loads(OUT.read_text()) if OUT.exists() else {}
    cache = ResultCache(OUT.with_suffix(".sqlite"))
    GreedyPolicy.MEGA_LOG = []
    for tn in TEAMS:
        for crn in CRNS:
            for v, pol in ARMS.items():
                key = f"{tn}|{v}|{crn}"
                if key in res: continue
                GreedyPolicy.MEGA_LOG.clear(); s0, d0 = SearchPolicy.TOTAL; t0 = time.perf_counter()
                ev = Evaluator(spec, ctx, OpponentPool(opps, seed=0), policy=pol, opponent_policy=OPP, games_per_opponent=GAMES, concurrency=2, cache=cache, crn=crn)
                ms = ev.evaluate_sync([tf.get(tn)])[0].matchups
                games = sum(m.games for m in ms)
                res[key] = {"opp": {m.opponent.name: [m.wins, m.games] for m in ms}, "delays": delays(GreedyPolicy.MEGA_LOG), "games": games,
                            "decision_seconds": SearchPolicy.TOTAL[0] - s0, "decisions": SearchPolicy.TOTAL[1] - d0, "wall": time.perf_counter() - t0}
                print(f"{key[:70]:70} {100 * sum(m.wins for m in ms) / games:5.1f}%  {res[key]['wall']:.0f}s", flush=True)
                OUT.write_text(json.dumps(res))
    analyse(res)


def tci(d):
    n = len(d); m = sum(d) / n; sd = (sum((x - m) ** 2 for x in d) / (n - 1)) ** 0.5
    z = 1.96  # opponents x seeds are many units: normal interval
    return m, m - z * sd / n ** 0.5, m + z * sd / n ** 0.5


def analyse(res):
    def units(names):   # paired unit: (team, seed, opponent)
        return [100 * (res[f"{t}|on|{c}"]["opp"][o][0] / res[f"{t}|on|{c}"]["opp"][o][1] - res[f"{t}|off|{c}"]["opp"][o][0] / res[f"{t}|off|{c}"]["opp"][o][1])
                for t in names for c in CRNS for o in res[f"{t}|off|{c}"]["opp"]]
    for tn in TEAMS + ["POOLED"]:
        names = [tn] if tn != "POOLED" else TEAMS
        arm = {v: [sum(x[0] for t in names for c in CRNS for x in res[f"{t}|{v}|{c}"]["opp"].values()), sum(x[1] for t in names for c in CRNS for x in res[f"{t}|{v}|{c}"]["opp"].values())] for v in ARMS}
        m, lo, hi = tci(units(names)); l0, h0 = wilson(*arm["off"]); l1, h1 = wilson(*arm["on"])
        print(f"{tn[:46]:46} off {100 * arm['off'][0] / arm['off'][1]:5.1f} [{l0:.1f},{h0:.1f}]  on {100 * arm['on'][0] / arm['on'][1]:5.1f} [{l1:.1f},{h1:.1f}]  paired {m:+.2f} [{lo:+.2f},{hi:+.2f}] (n={len(units(names))})")
    for c in CRNS:
        d = [100 * (res[f"{t}|on|{c}"]["opp"][o][0] / res[f"{t}|on|{c}"]["opp"][o][1] - res[f"{t}|off|{c}"]["opp"][o][0] / res[f"{t}|off|{c}"]["opp"][o][1]) for t in TEAMS for o in res[f"{t}|off|{c}"]["opp"]]
        print(f"  seed {c}: pooled {sum(d) / len(d):+.2f}")
    for v in ARMS:
        agg = {k: sum(res[f"{t}|{v}|{c}"]["delays"][k] for t in TEAMS for c in CRNS) for k in ("battles_with_chance", "first_chance", "delayed_then_evolved", "never", "waited_turns")}
        sec = sum(res[f"{t}|{v}|{c}"]["decision_seconds"] for t in TEAMS for c in CRNS); g = sum(res[f"{t}|{v}|{c}"]["games"] for t in TEAMS for c in CRNS)
        print(f"{v:4} {agg}  decision seconds/game {sec / g:.2f}")
        for t in TEAMS:
            dd = [res[f"{t}|{v}|{c}"]["delays"] for c in CRNS]
            print(f"      {t[:44]:44} chances {sum(x['battles_with_chance'] for x in dd):4} first {sum(x['first_chance'] for x in dd):4} later {sum(x['delayed_then_evolved'] for x in dd):3} never {sum(x['never'] for x in dd):3} waited turns {sum(x['waited_turns'] for x in dd)}")
    for v in ARMS:
        w, ch = Counter(), Counter()
        for t in TEAMS:
            for c in CRNS:
                w.update(res[f"{t}|{v}|{c}"]["delays"]["waited_foes"]); ch.update(res[f"{t}|{v}|{c}"]["delays"]["chance_foes"])
        rows = sorted(((w[f] / ch[f], w[f], ch[f], f) for f in ch if ch[f] >= 60), reverse=True)[:10]
        print(f"{v}: foe Pokemon most often on the field when the Mega waited (turns waited / turns with a chance, foe active, >=60):",
              "; ".join(f"{f} {100 * a:.0f}% ({w_}/{c_})" for a, w_, c_, f in rows))


if __name__ == "__main__":
    main()
