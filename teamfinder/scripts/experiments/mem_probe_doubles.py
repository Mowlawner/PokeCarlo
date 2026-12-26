"""Memory over a long doubles run (2026-12-26 doubles calc check, protocol
benchmarks/preregistered/doubles_calc_check_protocol.md, item 4): in-process BattlePool, 6 player pairs, 4 concurrent
battles, 8 x 1000 one-game doubles jobs from the doubles training pool. Prints resident memory (ps) and battles kept."""
import asyncio, os, random, subprocess, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2])); sys.path.insert(0, str(Path(__file__).resolve().parent))
from teamfinder import showdown                          # noqa: E402
from teamfinder.battlepool import BattlePool, Job       # noqa: E402
from teamfinder.formats import get_format               # noqa: E402
import bot_ab                                           # noqa: E402


def rss_mb() -> float:
    return int(subprocess.check_output(["ps", "-o", "rss=", "-p", str(os.getpid())]).strip()) / 1024


def main(steps: int = 8):
    showdown.ensure_server()
    spec = get_format("doubles-md")
    teams = bot_ab.load_teams(True)
    rng = random.Random(1)

    async def go():
        pool = BattlePool(spec, policy="search-d1-allystay", pairs=6, concurrency=4)
        for step in range(steps):
            jobs = [Job(rng.choice(teams), rng.choice(teams), 1) for _ in range(1000)]
            t = time.perf_counter()
            res = await pool.run(jobs)
            kept = sum(len(r.player_a._battles) + len(r.player_b._battles) for r in pool.runners)
            players = [p for r in pool.runners for p in (r.player_a, r.player_b)]
            rngs = sum(len(getattr(p.policy, "_battle_rngs", {})) for p in players)
            stray = sum(getattr(p.tracking, "stray", 0) for p in players)
            print(f"after {1000 * (step + 1)} games: rss {rss_mb():.0f} MB, battles kept {kept}, "
                  f"games {sum(r.wins + r.losses + r.ties for r in res)}, failed jobs {pool.failed_jobs}, "
                  f"policy battle rngs {rngs}, stray messages ignored {stray}, "
                  f"{time.perf_counter() - t:.0f}s", flush=True)
    asyncio.run(go())


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 8)
