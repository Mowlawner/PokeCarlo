"""Foul Play vs our bot on the LOCAL Showdown server (results/2026-12-31-foul-play-singles.md).

  fp_match.py smoke N MS                 # N games, FP (MS ms per decision) vs search-d1-allystay, held-out teams
  fp_match.py duel MS OUT [--pairs P] [--seeds S] [--fp-both]
                                         # duplicate match on held-out team pairs (protocol foul_play_singles_protocol.md)

Each slot = one Foul Play worker process (its own venv, fp_worker.py) + one poke-env player of ours. 2 slots (the
two-worker rule), everything under nice 19. A game: FP gets its team over stdin, our player challenges it with the
other team. Our player reseeds the battle (`/editbattle reseed`, CRN) so both seatings of a pair start from the
same battle seed. Per game we record the winner, decisions and think time on both sides, Showdown `|error|` lines on
both sides (illegal choices), crashes and timeouts.
"""
from __future__ import annotations

import asyncio, gzip, hashlib, json, os, random, sys, time, traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "scripts" / "experiments"))
from poke_env import LocalhostServerConfiguration                               # noqa: E402
from teamfinder import battle, showdown                                         # noqa: E402
from teamfinder.battle import PolicyPlayer, make_policy, _account, policy_context  # noqa: E402
from teamfinder.formats import get_format                                       # noqa: E402

FMT = "gen9championsbssregmd"
FP_PY = ROOT.parent / "vendor" / "fp" / os.environ.get("FP_VENV", ".venv-latest") / "bin" / "python"   # .venv = engine v0.0.48, .venv-latest = 61a305a
ENGINE_SUFFIX = "" if os.environ.get("FP_VENV") == ".venv" else "_latest"
WORKER = Path(__file__).with_name("fp_worker.py")
OUR = os.environ.get("FP_OUR_POLICY", "search-d1-allystay")
GAME_TIMEOUT = float(os.environ.get("FP_GAME_TIMEOUT", "900"))
RUNS = ROOT / "data" / "runs" / "foulplay"


class FPWorker:
    def __init__(self, name: str, ms: int, log: Path):
        self.name, self.ms, self.log = name, ms, log
        self.proc = None

    async def start(self):
        self.proc = await asyncio.create_subprocess_exec(
            "nice", "-n", "19", str(FP_PY), "-u", str(WORKER), self.name, FMT, str(self.ms), str(self.ms), str(self.log),
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=open(str(self.log) + ".err", "a"))
        msg = await self.read(60)
        assert msg.get("login") == self.name, msg

    async def read(self, timeout):
        line = await asyncio.wait_for(self.proc.stdout.readline(), timeout)
        if not line:
            raise RuntimeError(f"worker {self.name} exited")
        return json.loads(line)

    async def send(self, obj):
        self.proc.stdin.write((json.dumps(obj) + "\n").encode())
        await self.proc.stdin.drain()

    async def stop(self):
        if self.proc and self.proc.returncode is None:
            self.proc.kill()
            await self.proc.wait()


class Slot:
    def __init__(self, idx: int, ms: int, ctx, tag: str):
        self.idx, self.ms, self.ctx = idx, ms, ctx
        RUNS.mkdir(parents=True, exist_ok=True)
        self.fp_name = f"fp{tag}{idx}{random.randrange(36**3):03x}"[:18]
        self.worker = FPWorker(self.fp_name, ms, RUNS / f"{self.fp_name}.log")
        self.player = None

    async def start(self):
        await self.worker.start()
        dex = self.ctx.dex
        self.player = PolicyPlayer(make_policy(OUR, self.ctx, seed=self.idx), bring=dex.format.picked_team_size, dex=dex,
                                   battle_format=FMT, server_configuration=LocalhostServerConfiguration,
                                   account_configuration=_account(f"tfq{self.idx}"), max_concurrent_battles=1,
                                   log_level=40)

    async def restart_worker(self):
        await self.worker.stop()
        self.fp_name = self.fp_name[:-3] + f"{random.randrange(36**3):03x}"
        self.worker = FPWorker(self.fp_name, self.ms, RUNS / f"{self.fp_name}.log")
        await self.worker.start()

    async def play(self, fp_team, our_team, seed: int) -> dict:
        """One game: Foul Play pilots fp_team, our bot pilots our_team. Returns a result row."""
        p = self.player
        await self.worker.send({"team": fp_team.to_showdown()})
        r = await self.worker.read(60)
        assert r.get("ready"), r
        p.update_team(our_team.to_showdown())
        if hasattr(p.policy, "on_team"):
            p.policy.on_team(our_team)
        p.crn, p.crn_salt, p.crn_reseed = (lambda tag: seed), 0x5A5A5A, True
        if p.tracking.log is None:
            p.tracking.log = {}
        before = set(p.battles)
        t0 = time.perf_counter()
        row = {"seed": seed, "fp_team": fp_team.name, "our_team": our_team.name, "ms": self.ms}
        # race the game against the worker's report: a Foul Play crash mid-battle must not wait for the game timeout
        chal = asyncio.ensure_future(asyncio.wait_for(p.send_challenges(self.fp_name, 1), GAME_TIMEOUT))
        rep = asyncio.ensure_future(self.worker.read(GAME_TIMEOUT + 60))
        res = None
        try:
            await asyncio.wait({chal, rep}, return_when=asyncio.FIRST_COMPLETED)
            if rep.done() and not chal.done():
                res = rep.result()                       # the worker reported before the game ended: a crash
                for t in [t for t in p.battles if t not in before]:
                    await p.ps_client.send_message("/forfeit", room=t)
                try:
                    await asyncio.wait_for(chal, 60)
                except asyncio.TimeoutError:
                    pass
            else:
                await chal
                res = await asyncio.wait_for(rep, 60)
        except (asyncio.TimeoutError, RuntimeError, json.JSONDecodeError) as e:
            for f in (chal, rep):
                f.cancel()
            row.update(outcome="timeout" if isinstance(e, asyncio.TimeoutError) else "worker_died",
                       wall=round(time.perf_counter() - t0, 2), turns=max((getattr(b, "turn", 0) for t, b in p.battles.items()
                                                                          if t not in before), default=None))
            for t in [t for t in p.battles if t not in before]:
                await p.ps_client.send_message("/forfeit", room=t)
                p.battles.pop(t, None)
            await self.restart_worker()
            return row
        row["wall"] = round(time.perf_counter() - t0, 2)
        new = [t for t in p.battles if t not in before]
        tag = new[0] if new else None
        b = p.battles.get(tag) if tag else None
        th = p.tracking.think.get(tag, [0, 0.0, 0.0, 0]) if tag else [0, 0.0, 0.0, 0]
        row.update(tag=tag, turns=getattr(b, "turn", None), our_decisions=th[0], our_think_s=round(th[1], 3),
                   our_errors=p.tracking.errors.get(tag, [])[:5] if tag else [],
                   our_brought=list(p.tracking.played.get(tag, ())) if tag else [])
        if "crash" in res:
            row.update(outcome="fp_crash", crash=res["crash"], fp_errors=res.get("errors"), fp_error_lines=res.get("error_lines"))
            await self.restart_worker()
            return row
        won = b.won if b is not None else None
        row.update(outcome="fp_win" if won is False else "our_win" if won else "tie",
                   fp_decisions=res["decisions"], fp_think_s=res["think_s"], fp_max_think_s=res["max_think_s"],
                   fp_errors=res["errors"], fp_error_lines=res["error_lines"])
        row["log"] = ["|".join(m) for m in p.tracking.log.get(tag, [])]
        row["our_side"] = getattr(b, "player_role", None)
        # tidy poke-env state (long runs)
        p.battles.pop(tag, None)
        p.tracking.log.pop(tag, None)
        for d in (p.tracking.think, p.tracking.errors, p.tracking.played, p.tracking.preview, p.tracking.brought):
            d.pop(tag, None)
        return row

    async def stop(self):
        await self.worker.stop()
        if self.player:
            await self.player.ps_client.stop_listening()


def seed_for(pair_key: str, k: int) -> int:
    return int(hashlib.sha256(f"fpduel|{pair_key}|{k}".encode()).hexdigest()[:12], 16)


async def run_jobs(jobs, ms: int, out: Path, tag: str, n_slots: int = 2):
    """jobs: list of (job_id, fp_team, our_team, seed). Appends rows to OUT (jsonl); skips job ids already there."""
    done = set()
    if out.exists():
        for line in out.read_text().splitlines():
            done.add(json.loads(line)["job"])
    todo = [j for j in jobs if j[0] not in done]
    print(f"{len(todo)} of {len(jobs)} jobs to play at {ms} ms", flush=True)
    if not todo:
        return
    ctx = policy_context(get_format("singles-md"))
    slots = [Slot(i, ms, ctx, tag) for i in range(n_slots)]
    for s in slots:
        await s.start()
    queue = asyncio.Queue()
    for j in todo:
        queue.put_nowait(j)
    t_start = time.perf_counter()
    n = 0

    async def run(slot):
        nonlocal n
        while not queue.empty():
            jid, fp_team, our_team, seed = queue.get_nowait()
            try:
                row = await slot.play(fp_team, our_team, seed)
            except Exception:
                row = {"outcome": "harness_error", "error": traceback.format_exc()[-2000:]}
                try:
                    await slot.restart_worker()
                except Exception:
                    pass
            row["job"] = jid
            log = row.pop("log", None)
            with out.open("a") as fh:
                fh.write(json.dumps(row) + "\n")
            if log is not None:
                with gzip.open(str(out) + ".logs.gz", "at") as fh:
                    fh.write(json.dumps({"job": jid, "log": log}) + "\n")
            n += 1
            if n % 20 == 0 or n == len(todo):
                el = time.perf_counter() - t_start
                print(f"  {n}/{len(todo)}  {el / 60:.1f} min  {3600 * n / el:.0f} games/h", flush=True)
    await asyncio.gather(*(run(s) for s in slots))
    for s in slots:
        await s.stop()


def heldout():
    from md_opponents import heldout_all
    return heldout_all()


def cmd_smoke(n: int, ms: int):
    showdown.ensure_server()
    teams = heldout()
    rng = random.Random(1)
    jobs = []
    for k in range(n):
        a, b = rng.sample(teams, 2)
        jobs.append((f"smoke-{ms}-{k}", a, b, seed_for(f"smoke{k}", 0)))
    out = RUNS / f"smoke_{ms}{ENGINE_SUFFIX}.jsonl"
    asyncio.run(run_jobs(jobs, ms, out, "s"))
    for line in out.read_text().splitlines():
        r = json.loads(line)
        print(r["job"], r["outcome"], r.get("turns"), "fp", r.get("fp_decisions"), r.get("fp_think_s"), "our",
              r.get("our_decisions"), r.get("our_think_s"), "err", r.get("fp_errors"), r.get("our_errors"), r.get("wall"))


def duel_jobs(pairs: int | None, seeds: int, first_seed: int = 0):
    """Pair held-out team i with team (i + offset) in a fixed shuffled order: 184 pairs. Each pair x seed is played
    twice: FP on team X vs ours on team Y, then FP on Y vs ours on X, with the same battle seed."""
    teams = heldout()
    order = list(range(len(teams)))
    random.Random(20261231).shuffle(order)
    n = len(order)
    pair_list = [(teams[order[i]], teams[order[(i + 1) % n]]) for i in range(n)]
    if pairs:
        pair_list = pair_list[:pairs]
    jobs = []
    for pi, (x, y) in enumerate(pair_list):
        for k in range(first_seed, first_seed + seeds):
            s = seed_for(f"{x.name}|{y.name}", k)
            jobs.append((f"p{pi}-s{k}-fpX", x, y, s))
            jobs.append((f"p{pi}-s{k}-fpY", y, x, s))
    return jobs


def is_stone(item) -> bool:
    from teamfinder.dex import to_id
    return bool(item) and to_id(item) not in ("eviolite",) and to_id(item).endswith(("ite", "itex", "itey", "itez"))


def cmd_megacheck(ms: int, seeds: int):
    """Foul Play pilots every held-out team with two Mega Stones (vs a random other held-out team), `seeds` games each."""
    showdown.ensure_server()
    teams = heldout()
    two = [t for t in teams if sum(is_stone(s.item) for s in t.sets) >= 2]
    rng = random.Random(7)
    jobs = []
    for t in two:
        for k in range(seeds):
            o = rng.choice([x for x in teams if x is not t])
            jobs.append((f"mega-{t.name}-{k}", t, o, seed_for(f"mega{t.name}", k)))
    print(f"{len(two)} held-out teams with two Mega Stones")
    asyncio.run(run_jobs(jobs, ms, RUNS / f"megacheck_{ms}{ENGINE_SUFFIX}.jsonl", "m"))


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "megacheck":
        cmd_megacheck(int(sys.argv[2]), int(sys.argv[3]))
    if cmd == "smoke":
        cmd_smoke(int(sys.argv[2]), int(sys.argv[3]))
    elif cmd == "duel":
        ms, out = int(sys.argv[2]), Path(sys.argv[3])
        args = sys.argv[4:]
        pairs = int(args[args.index("--pairs") + 1]) if "--pairs" in args else None
        seeds = int(args[args.index("--seeds") + 1]) if "--seeds" in args else 1
        first = int(args[args.index("--first-seed") + 1]) if "--first-seed" in args else 0
        showdown.ensure_server()
        asyncio.run(run_jobs(duel_jobs(pairs, seeds, first), ms, out, "d"))
    else:
        raise SystemExit(__doc__)
