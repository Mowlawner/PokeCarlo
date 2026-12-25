"""Can the bot pilot The Last in Line? Logged games vs the 34 real pkmn singles teams, then event counts from the logs.

  lil_pilot_check.py run [games]   # default 4 games per opponent, CRN 1, our pilot = opponents' = search-d1-allystay
  lil_pilot_check.py report        # counts of Trick / Shed Tail / Volt Switch / Protect use, ability and item triggers

Nice 19, 2 concurrent battles. Output: data/runs/noprior/lil_pilot.json.
"""
from __future__ import annotations

import asyncio, json, sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from teamfinder import battle, pkmnteams, showdown                    # noqa: E402
from teamfinder.evaluate import Evaluator, OpponentPool, ResultCache  # noqa: E402
from teamfinder.formats import get_format                            # noqa: E402
from teamfinder.teams import TeamFile                                 # noqa: E402

OUT = Path("data/runs/noprior/lil_pilot.json")
TEAM = "User Singles/The Last in Line"
PILOT = "search-d1-allystay"
INCLUDE = {"orthworm": ("Orthworm",), "rotom": ("Rotom-Mow",), "chandelure": ("Chandelure",)}


def _inc(names):
    from teamfinder.bot.forced import ForcedSearch

    def make(ctx, seed=None):
        p = ForcedSearch(ctx.dex, ctx.prior, seed=seed, depth=1, ally_cost=True, ally_stay=True)
        p.force_include = names
        return p
    return make


for _k, _v in INCLUDE.items():
    battle.POLICIES[f"lil-inc-{_k}"] = _inc(_v)


def run(games: int = 4, policy: str = PILOT):
    showdown.ensure_server(); OUT.parent.mkdir(parents=True, exist_ok=True)
    out = OUT if policy == PILOT else OUT.with_name(f"lil_pilot_{policy}.json")
    spec = get_format("singles-md"); ctx = battle.policy_context(spec)
    opps = [t for _, _, t in pkmnteams.held_out("singles-md")]

    async def go():
        ev = Evaluator(spec, ctx, OpponentPool(opps, seed=0), policy=policy, opponent_policy=PILOT, games_per_opponent=games,
                       concurrency=2, cache=ResultCache(out.with_suffix(".sqlite")), crn=1)
        runner = await ev._get_runner()
        runner.player_a.tracking.log = {}
        r = await ev.evaluate(TeamFile.load("my_teams.txt").get(TEAM))
        tr = runner.player_a.tracking
        return {"opp": {m.opponent.name: [m.wins, m.games] for m in r.matchups}, "username": runner.player_a.username,
                "logs": tr.log, "played": {k: list(v) for k, v in tr.played.items()}}
    out.write_text(json.dumps(asyncio.run(go())))


def _side(lines, user):
    for m in lines:
        if len(m) > 3 and m[1] == "poke" and m[3].startswith("Sceptile"):
            return m[2]


def report(path=OUT):
    d = json.loads(Path(path).read_text())
    n = len(d["logs"]); w = sum(v[0] for v in d["opp"].values()); g = sum(v[1] for v in d["opp"].values())
    print(f"{g} games, our win rate {100 * w / g:.1f}%, {n} logs")
    brought, chances, used, trig, games_with = Counter(), Counter(), Counter(), Counter(), Counter()
    for tag, lines in d["logs"].items():
        me = _side(lines, d["username"])
        mine = lambda who: who.startswith(me)                      # noqa: E731
        seen_game = set()
        on_field = None
        for m in lines:
            m = m[1:]
            if not m:
                continue
            k = m[0]
            if k == "switch" and mine(m[1]):
                on_field = m[2].split(",")[0]
            if k == "move" and mine(m[1]):
                used[(m[1].split(": ")[1], m[2])] += 1
                seen_game.add(("move", m[2]))
            if len(m) > 1 and k in ("-immune", "-heal", "-boost", "-start", "-ability", "-enditem", "-item", "-activate", "-fail", "detailschange"):
                txt = "|".join(m)
                for key in ("Flash Fire", "Earth Eater", "Lightning Rod", "Focus Sash", "Trick", "Unaware", "Sceptile-Mega",
                            "Shed Tail", "Substitute", "Choice Scarf"):
                    if key in txt:
                        side = "ours" if mine(m[1]) else "foe"
                        trig[(key, k, side)] += 1
                        seen_game.add((key, k, side))
        for s in seen_game:
            games_with[s] += 1
        for sp in d["played"].get(tag, []):
            brought[sp] += 1
    print("\nbring rate:", {k: f"{100 * v / n:.0f}%" for k, v in brought.most_common()})
    print("\nour move uses (total uses; games with the move):")
    per_mon = {}
    for (mon, mv), c in sorted(used.items()):
        per_mon.setdefault(mon, []).append(f"{mv} {c} ({games_with[('move', mv)]}g)")
    for mon, lst in per_mon.items():
        print(f"  {mon}: " + ", ".join(lst))
    print("\nability/item/forme events (event, protocol line, side): count lines; games")
    for key, c in sorted(trig.items()):
        print(f"  {key}: {c}; {games_with[key]}g")


if __name__ == "__main__":
    if sys.argv[1] == "run":
        run(int(sys.argv[2]) if len(sys.argv) > 2 else 4, sys.argv[3] if len(sys.argv) > 3 else PILOT)
    else:
        report(sys.argv[2] if len(sys.argv) > 2 else OUT)
