"""Step 1 of the pikapro trial: where does a game's time go on our current singles setup?

  pikapro_profile.py [concurrency] [games_per_opponent] [n_opponents]

Takeout vs the first n pkmn singles M-D teams, search-d1-allystay on both sides, our Showdown server (poke-env 0.17, websocket).
Measures: wall time; the Python process's CPU (the bot and poke-env/messaging share it); the time inside the bot's
choose_move/teampreview (both sides); the CPU of the Showdown server's process tree (the simulator). Run from teamfinder/.
"""
from __future__ import annotations

import asyncio, os, subprocess, sys, tempfile, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2])); sys.path.insert(0, str(Path(__file__).resolve().parent))
from teamfinder import battle, pkmnteams, showdown                              # noqa: E402
from teamfinder.evaluate import Evaluator, OpponentPool, ResultCache            # noqa: E402
from teamfinder.formats import get_format                                       # noqa: E402
from teamfinder.teams import TeamFile                                           # noqa: E402
from singles_bring import TEAMS                                                 # noqa: E402

PIDFILE = Path("data/runs/pikapro_server.pid")
PSUTIL_PY = Path("../vendor/pikapro/venv/Scripts/python.exe")


def server_cpu() -> float:
    pid = PIDFILE.read_text().strip()
    code = ("import psutil,sys\n"
            "p=psutil.Process(int(sys.argv[1]));t=0.0\n"
            "for x in [p]+p.children(recursive=True):\n"
            "    try:\n"
            "        c=x.cpu_times();t+=c.user+c.system\n"
            "    except Exception: pass\n"
            "print(t)")
    return float(subprocess.check_output([str(PSUTIL_PY.resolve()), "-I", "-c", code, pid], text=True, env={k: v for k, v in os.environ.items() if k not in ("PYTHONHOME", "PYTHONPATH", "VIRTUAL_ENV", "__PYVENV_LAUNCHER__")}))


def main(conc=2, games=10, n_opp=8):
    showdown.ensure_server()
    spec = get_format("singles-md"); ctx = battle.policy_context(spec)
    opps = [t for _, _, t in pkmnteams.held_out("singles-md")][:n_opp]
    team = TeamFile.load("my_teams.txt").get(TEAMS[8])            # Takeout
    bot = {"t": 0.0, "calls": 0}
    for name in ("choose_move", "teampreview"):
        orig = getattr(battle.PolicyPlayer, name)

        def timed(self, b, _o=orig):
            t = time.perf_counter()
            try:
                return _o(self, b)
            finally:
                bot["t"] += time.perf_counter() - t; bot["calls"] += 1
        setattr(battle.PolicyPlayer, name, timed)

    async def go():
        ev = Evaluator(spec, ctx, OpponentPool(opps, seed=0), policy="search-d1-allystay", opponent_policy="search-d1-allystay",
                       games_per_opponent=games, concurrency=conc, cache=ResultCache(Path(tempfile.mkdtemp()) / "c.sqlite"), crn=1)
        await ev._get_runner()
        c0, s0, t0, w0 = time.process_time(), server_cpu(), time.perf_counter(), 0
        r = await ev.evaluate(team)
        return r, time.process_time() - c0, server_cpu() - s0, time.perf_counter() - t0
    r, py_cpu, srv_cpu, wall = asyncio.run(go())
    n = r.games
    print(f"concurrency {conc}: {n} games, wall {wall:.1f}s = {n / wall:.2f} games/s ({wall / n * 1000:.0f} ms/game wall)")
    print(f"  per game: python CPU {py_cpu / n * 1000:.0f} ms | of which bot decisions {bot['t'] / n * 1000:.0f} ms ({bot['calls'] / n:.0f} calls) "
          f"| poke-env/messaging (rest of python) {(py_cpu - bot['t']) / n * 1000:.0f} ms | Showdown server CPU {srv_cpu / n * 1000:.0f} ms")
    print(f"  shares of python CPU: bot {100 * bot['t'] / py_cpu:.0f}%, messaging {100 * (py_cpu - bot['t']) / py_cpu:.0f}%")
    print(f"  upper bound if simulator + messaging were free: wall/(bot time) = {wall / bot['t']:.2f}x  (python is one thread: bot time is serial)")
    print(f"  (bot time / wall = {bot['t'] / wall:.2f}; python CPU / wall = {py_cpu / wall:.2f}; server CPU / wall = {srv_cpu / wall:.2f} cores)")


if __name__ == "__main__":
    main(*[int(a) for a in sys.argv[1:]])
