"""Fixed-seed check for the stray-message fix (2026-12-26): the same CRN jobs on the code with and without the fix must
give identical per-job results. In-process BattlePool (6 pairs, 4 concurrent), singles and doubles training pools,
1-game and 5-game jobs. Also counts late messages for battles already dropped (strays) and their first lines.
Usage: leak_determinism.py OUT.json"""
import asyncio, json, random, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2])); sys.path.insert(0, str(Path(__file__).resolve().parent))
from teamfinder import battle, showdown                  # noqa: E402
from teamfinder.battlepool import BattlePool, Job       # noqa: E402
from teamfinder.formats import get_format               # noqa: E402
import bot_ab                                           # noqa: E402

STRAYS: list = []
_orig = battle.PolicyPlayer._handle_battle_message


async def _spy(self, split_messages):
    tag = split_messages[0][0][1:] if split_messages and split_messages[0] else ""
    fin = getattr(self, "_finished_seen", None)
    if fin is None:
        fin = self._finished_seen = set()
    if tag and tag in fin and tag not in self._battles:
        STRAYS.append("|".join("|".join(m) for m in split_messages[1:3])[:200])
    for t, b in list(self._battles.items()):
        if b.finished:
            fin.add(t)
    return await _orig(self, split_messages)
battle.PolicyPlayer._handle_battle_message = _spy


def main(out: str):
    showdown.ensure_server()
    res = {}
    for doubles in (False, True):
        spec = get_format("doubles-md" if doubles else "singles-md")
        teams = bot_ab.load_teams(doubles)
        rng = random.Random(7)
        jobs = [Job(rng.choice(teams), rng.choice(teams), 1 if k % 4 else 5, tag=k, crn=4242) for k in range(240)]

        async def go():
            pool = BattlePool(spec, policy="greedy-mt", pairs=6, concurrency=4)
            r = await pool.run(jobs)
            stray = sum(getattr(p.tracking, "stray", 0) for x in pool.runners for p in (x.player_a, x.player_b))
            rngs = sum(len(getattr(p.policy, "_battle_rngs", {})) for x in pool.runners for p in (x.player_a, x.player_b))
            return r, pool.failed_jobs, stray, rngs
        r, failed, stray, rngs = asyncio.run(go())
        key = "doubles" if doubles else "singles"
        res[key] = {"jobs": [[z.tag, z.wins, z.losses, z.ties, z.turns] for z in r], "failed": failed,
                    "ignored_strays": stray, "battle_rngs_left": rngs}
        print(key, "games", sum(z.games for z in r), "failed", failed, "ignored", stray, "rngs left", rngs, flush=True)
    res["strays_seen"] = len(STRAYS)
    res["stray_examples"] = STRAYS[:10]
    Path(out).write_text(json.dumps(res))
    print("strays seen", len(STRAYS), STRAYS[:5])


if __name__ == "__main__":
    main(sys.argv[1])
