"""Random-choice dataset: our pilot plays a uniformly random bring of 4 and lead pair every game.

Design: for each (our team, lab opponent) matchup the 90 options (15 brings x 6 lead pairs) are played in a balanced shuffled schedule,
N_PER_OPTION times each (20 -> 1,800 games/matchup, 120 games per bring and per lead pair). Everything after preview is the normal
search-d1-allystay play (including the designated Mega); the opponent plays `greedy` with open sheets. One JSONL row per game.

  python scripts/experiments/randchoice.py --shard 0/4 [--per-option 20] [--concurrency 4]
Resumable per matchup chunk. Rows: data/runs/randchoice/<slug>.jsonl.
"""
from __future__ import annotations

import argparse, asyncio, itertools, json, random, subprocess, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from teamfinder import battle, benchmark, showdown                              # noqa: E402
from teamfinder.bot.forced import ForcedSearch                                  # noqa: E402
from teamfinder.evaluate import Evaluator, OpponentPool                         # noqa: E402
from teamfinder.formats import get_format                                       # noqa: E402
from teamfinder.regret import slug                                              # noqa: E402
from teamfinder.teams import TeamFile                                           # noqa: E402

TEAMS = ["Search No Species Prior/Top 1 (g7-17) (91.0%)", "Fixtures/Sand", "Fixtures/Pest Control"]
OUT = Path("data/runs/randchoice")
CHUNK = 180


class RandChoice(ForcedSearch):
    queue: list = []
    log: dict = {}

    def _preview_choice(self, battle_, bring):
        lead, back = self.queue.pop() if self.queue else (None, None)
        self.force = (tuple(lead) + tuple(back)) if lead else None
        self.log[battle_.battle_tag] = (lead, back)
        return super()._preview_choice(battle_, bring)


def options(names):
    out = []
    for b in itertools.combinations(names, 4):
        for lead in itertools.combinations(b, 2):
            out.append((lead, tuple(x for x in b if x not in lead)))
    return out


def nuzbot_running() -> bool:
    return subprocess.run("pgrep -f '[p]okebot.py|[m]gba|[p]ytest'", shell=True, capture_output=True).returncode == 0


async def run_matchup(ev, team, opp, per_option, path, pol_holder):
    runner = await ev._get_runner()
    runner.check_teams(team)
    pol = runner.player_a.policy
    names = [s.species for s in team.sets]
    opts = options(names)
    rng = random.Random(f"{team.name}|{opp.name}")
    sched = [o for _ in range(per_option) for o in rng.sample(opts, len(opts))]      # each option once per block of 90, shuffled
    done = sum(1 for _ in path.open()) if path.exists() else 0
    for lo in range(done, len(sched), CHUNK):
        chunk = sched[lo:lo + CHUNK]
        pol.queue, pol.log = list(reversed(chunk)), {}
        m = await runner.play(team, opp, len(chunk), timeout=120 + ev.seconds_per_game * len(chunk), crn=1, first_game=lo)
        with path.open("a") as fh:
            for g in m.games:
                lead, back = pol.log.get(g.battle_tag, (None, None))
                fh.write(json.dumps({"team": team.name, "opp": opp.name, "lead": lead, "back": back, "winner": g.winner,
                                     "turns": g.turns, "mega": g.mega_a, "foe_brought": g.brought_b, "errors": g.errors}) + "\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--shard", default="0/1")
    ap.add_argument("--per-option", type=int, default=20)
    ap.add_argument("--concurrency", type=int, default=4)
    ap.add_argument("--only", type=int, default=0, help="play only the first K matchups (pilot)")
    a = ap.parse_args()
    i, n = map(int, a.shard.split("/"))   # (i is the shard index; cell loop var is k)
    battle.POLICIES["search-d1-randchoice"] = lambda ctx, seed=None: RandChoice(ctx.dex, ctx.prior, seed=seed, depth=1, ally_cost=True, ally_stay=True)
    spec = get_format("doubles-md")
    ctx = battle.policy_context(spec)
    tf = TeamFile.load("my_teams.txt")
    opps = benchmark.load_pool()[0]
    cells = [(tn, o) for tn in TEAMS for o in opps]
    if a.only:
        cells = cells[:a.only]
    showdown.ensure_server()
    OUT.mkdir(parents=True, exist_ok=True)
    ev = Evaluator(spec, ctx, OpponentPool([], seed=0), policy="search-d1-randchoice", opponent_policy="greedy",
                   games_per_opponent=CHUNK, concurrency=a.concurrency, sheets="open", crn=1)
    async def go():
        for k, (tn, opp) in enumerate(cells):
            if k % n != i:
                continue
            path = OUT / f"{slug(tn)}__{slug(opp.name)}.jsonl"
            t0 = time.time()
            await run_matchup(ev, tf.get(tn), opp, a.per_option, path, None)
            print(f"{tn[:24]:24} vs {opp.name:22} {sum(1 for _ in path.open())} games  {time.time() - t0:.0f}s", flush=True)
    asyncio.run(go())

if __name__ == "__main__":
    main()
