"""Mega timing (mega_compare) on 5 Mega-reliant teams vs a frozen 180-opponent pool (seed 20261214).

  mega_validation.py make-pool   # sample seed 20261214, write benchmarks/preregistered/mega_compare_pool_20261214.txt (commit before running)
  mega_validation.py run         # off (search-d1-allystay) vs on (search-d1-megacmp), paired, 4 games per opponent
Protocol: benchmarks/preregistered/mega_compare_protocol.md"""
import json, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2])); sys.path.insert(0, str(Path(__file__).resolve().parent))
from teamfinder import battle, showdown                                         # noqa: E402
from teamfinder.bot.greedy import GreedyPolicy                                  # noqa: E402
from teamfinder.bot.search import SearchPolicy                                  # noqa: E402
from teamfinder.evaluate import Evaluator, OpponentPool, ResultCache           # noqa: E402
from teamfinder.formats import get_format                                       # noqa: E402
from teamfinder.teams import TeamFile, parse_team_file                          # noqa: E402
from frag_validation import wilson                                              # noqa: E402

SEED, N, GAMES = 20261214, 180, 4
POOL_FILE = Path("benchmarks/preregistered/mega_compare_pool_20261214.txt")
TEAMS = ["Search No Species Prior/Top 1 (g7-17) (91.0%)", "Search Usage Prior/Top 3 (g8-47) (85.3%)", "Search MD Anti25/Top 9 (g6-73)",
         "Search Mono Grass/3 Top 4 (g5-9) (36.0%)", "Search Normal-NoTop10-2Megas/Normal 3 - triple Mega: Staraptor, Pyroar, Audino (held-out 57.5%)"]
ARMS = {"off": "search-d1-allystay", "on": "search-d1-megacmp"}
OUT = Path("data/runs/mega_validation.json")


def delays(rows):
    """Per battle (our pilot only): did the designated Mega evolve on its first chance, later, or never."""
    by = {}
    for r in rows:
        if r["policy"] == "search":
            by.setdefault(r["battle"], []).append(r)
    first = later = never = chances = 0
    waited_turns = 0
    for b, rs in by.items():
        rs.sort(key=lambda r: r["turn"])
        chances += 1
        done = [r for r in rs if r["now"]]
        waited_turns += sum(1 for r in rs if not r["now"] and (not done or r["turn"] < done[0]["turn"]))
        if rs[0]["now"]:
            first += 1
        elif done:
            later += 1
        else:
            never += 1
    return dict(battles_with_chance=chances, first_chance=first, delayed_then_evolved=later, never=never, waited_turns=waited_turns)


def analyse(res):
    groups = TEAMS + ["ALL"]
    for tn in groups:
        names = [tn] if tn != "ALL" else TEAMS
        arm = {v: [sum(x[0] for t in names for x in res[f"{t}|{v}"]["opp"].values()), sum(x[1] for t in names for x in res[f"{t}|{v}"]["opp"].values())] for v in ARMS}
        d = [100 * (res[f"{t}|on"]["opp"][o][0] / res[f"{t}|on"]["opp"][o][1] - res[f"{t}|off"]["opp"][o][0] / res[f"{t}|off"]["opp"][o][1]) for t in names for o in res[f"{t}|off"]["opp"]]
        m = sum(d) / len(d); sd = (sum((x - m) ** 2 for x in d) / (len(d) - 1)) ** 0.5; h = 1.96 * sd / len(d) ** 0.5
        lo0, hi0 = wilson(*arm["off"]); lo1, hi1 = wilson(*arm["on"])
        print(f"{tn[:44]:44} off {100 * arm['off'][0] / arm['off'][1]:5.1f} [{lo0:.1f},{hi0:.1f}]  on {100 * arm['on'][0] / arm['on'][1]:5.1f} [{lo1:.1f},{hi1:.1f}]  paired {m:+.1f} [{m - h:+.1f},{m + h:+.1f}] (n={len(d)})")
    for v in ARMS:
        tot = {k: sum(res[f"{t}|{v}"]["delays"][k] for t in TEAMS) for k in res[f"{TEAMS[0]}|{v}"]["delays"]}
        sec = sum(res[f"{t}|{v}"]["decision_seconds"] for t in TEAMS); dec = sum(res[f"{t}|{v}"]["decisions"] for t in TEAMS)
        games = sum(res[f"{t}|{v}"]["games"] for t in TEAMS)
        print(f"{v:4} delays {tot}  decision seconds/game {sec / games:.2f} ({dec / games:.1f} decisions/game)")


def main():
    spec = get_format("doubles-md"); ctx = battle.policy_context(spec); showdown.ensure_server()
    if sys.argv[1] == "make-pool":
        if POOL_FILE.exists():
            sys.exit("pool already frozen")
        pool = OpponentPool.sample(ctx, N, seed=SEED, format_id=spec.sim_format)
        POOL_FILE.write_text("\n\n".join(f"=== [{spec.sim_format}] Preregistered/{t.name} ===\n\n{t.to_showdown()}" for t in pool.teams) + "\n")
        print("wrote", len(pool.teams)); return
    opps = parse_team_file(POOL_FILE.read_text()); assert len(opps) == N
    tf = TeamFile.load("my_teams.txt")
    res = json.loads(OUT.read_text()) if OUT.exists() else {}
    cache = ResultCache(OUT.with_suffix(".sqlite"))
    GreedyPolicy.MEGA_LOG = []
    for tn in TEAMS:
        for v, pol in ARMS.items():
            if f"{tn}|{v}" in res:
                continue
            GreedyPolicy.MEGA_LOG.clear(); s0, d0 = SearchPolicy.TOTAL; t0 = time.perf_counter()
            ev = Evaluator(spec, ctx, OpponentPool(opps, seed=0), policy=pol, opponent_policy="greedy", games_per_opponent=GAMES,
                           concurrency=2, cache=cache, crn=1)
            ms = ev.evaluate_sync([tf.get(tn)])[0].matchups
            games = sum(m.games for m in ms)
            res[f"{tn}|{v}"] = {"opp": {m.opponent.name: [m.wins, m.games] for m in ms}, "delays": delays(GreedyPolicy.MEGA_LOG), "games": games,
                                "decision_seconds": SearchPolicy.TOTAL[0] - s0, "decisions": SearchPolicy.TOTAL[1] - d0, "wall": time.perf_counter() - t0,
                                "events": [r for r in GreedyPolicy.MEGA_LOG if r["policy"] == "search"]}
            print(f"{tn[:40]:40} {v:4} {100 * sum(m.wins for m in ms) / games:5.1f}%  {res[f'{tn}|{v}']['delays']}  {res[f'{tn}|{v}']['wall']:.0f}s", flush=True)
            OUT.write_text(json.dumps(res))
    analyse(res)


if __name__ == "__main__":
    main()
