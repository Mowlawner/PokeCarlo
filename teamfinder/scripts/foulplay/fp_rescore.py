"""Step 5: re-score five singles teams vs the 184 held-out teams with Foul Play on both sides (addendum 1 of
benchmarks/preregistered/foul_play_singles_protocol.md), and the same games with our bot on both sides.

  fp_rescore.py fp MS OUT [--seeds S] [--first-seed K]     # Foul Play (MS ms) pilots both sides
  fp_rescore.py ours OUT [--seeds S] [--first-seed K]      # search-d1-allystay pilots both sides, same seeds
  fp_rescore.py report FP_OUT OURS_OUT
  fp_rescore.py fp|ours ... --control   # seat-bias control: 184 held-out pairs x both seat orders, same seed (p1 rate)

Game (team T, opponent O, seed k): the battle seed is sha256("fpduel|rescore|T|O|k"); T's side challenges and reseeds.
2 games at a time, nice 19.
"""
from __future__ import annotations

import asyncio, gzip, json, math, os, random, sys, time, traceback
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "scripts" / "experiments")); sys.path.insert(0, str(Path(__file__).parent))
from poke_env import LocalhostServerConfiguration                               # noqa: E402
from teamfinder import showdown                                                 # noqa: E402
from teamfinder.battle import PolicyPlayer, make_policy, _account, policy_context  # noqa: E402
from teamfinder.formats import get_format                                       # noqa: E402
from fp_match import FMT, FPWorker, RUNS, seed_for, heldout, OUR                # noqa: E402
from md_inventory import five_teams                                             # noqa: E402

GAME_TIMEOUT = float(os.environ.get("FP_GAME_TIMEOUT", "900"))


def control_jobs(seeds: int, first: int):
    """Seat-bias control: the 184 held-out duel pairs, each in both seat orders with the same seed. The team side is
    always p1 (challenges, reseeds), as in the rescore, so the 'team' win rate pooled over both orders is the p1 rate."""
    from fp_match import duel_jobs
    out = []
    for jid, x, y, s in duel_jobs(None, seeds, first):
        out.append((f"ctl|{jid}", "control", x, y, s))
    return out


def jobs(seeds: int, first: int, control: bool = False):
    if control:
        return control_jobs(seeds, first)
    five = five_teams(); opps = heldout(); out = []
    for k in range(first, first + seeds):
        for short, t in five.items():
            for o in opps:
                out.append((f"{short}|{o.name}|{k}", short, t, o, seed_for(f"rescore|{t.name}|{o.name}", k)))
    return out


class FPPair:
    """Two Foul Play workers: A plays the team (challenges, reseeds), B the opponent."""
    def __init__(self, idx, ms):
        self.idx, self.ms = idx, ms
        self.a = self.b = None

    def _new(self, side):
        name = f"fr{side}{self.idx}{random.randrange(36**4):04x}"
        return FPWorker(name, self.ms, RUNS / f"{name}.log")

    async def start(self):
        self.a, self.b = self._new("a"), self._new("b")
        await self.a.start(); await self.b.start()

    async def restart(self):
        for w in (self.a, self.b):
            await w.stop()
        await self.start()

    async def play(self, team, opp, seed):
        row = {"seed": seed}
        t0 = time.perf_counter()
        try:
            await self.b.send({"team": opp.to_showdown()})
            assert (await self.b.read(60)).get("ready")
            await self.a.send({"team": team.to_showdown(), "challenge": self.b.name, "seed": seed, "want_log": True})
            assert (await self.a.read(60)).get("ready")
            ra, rb = await asyncio.wait_for(asyncio.gather(self.a.read(GAME_TIMEOUT), self.b.read(GAME_TIMEOUT)), GAME_TIMEOUT + 30)
        except Exception as e:
            row.update(outcome="timeout" if isinstance(e, asyncio.TimeoutError) else "harness_error",
                       error=traceback.format_exc()[-500:], wall=round(time.perf_counter() - t0, 1))
            await self.restart()
            return row, None
        row["wall"] = round(time.perf_counter() - t0, 2)
        if "crash" in ra or "crash" in rb:
            row.update(outcome="fp_crash", crash=(ra.get("crash") or rb.get("crash"))[-800:])
            await self.restart()
            return row, None
        w = ra["winner"]
        row.update(outcome="team_win" if w == self.a.name else "opp_win" if w == self.b.name else "tie",
                   decisions=ra["decisions"] + rb["decisions"], think_s=ra["think_s"] + rb["think_s"],
                   errors=ra["errors"] + rb["errors"], error_lines=(ra["error_lines"] + rb["error_lines"])[:4],
                   team_side="p1")
        return row, ra.get("log")

    async def stop(self):
        for w in (self.a, self.b):
            if w:
                await w.stop()


class OursPair:
    def __init__(self, idx, ctx):
        self.idx, self.ctx = idx, ctx

    async def start(self):
        dex = self.ctx.dex
        mk = lambda tag, seed: PolicyPlayer(make_policy(OUR, self.ctx, seed=seed), bring=dex.format.picked_team_size, dex=dex,
                                            battle_format=FMT, server_configuration=LocalhostServerConfiguration,
                                            account_configuration=_account(tag), max_concurrent_battles=1, log_level=40)
        self.a, self.b = mk(f"tra{self.idx}", 2 * self.idx), mk(f"trb{self.idx}", 2 * self.idx + 1)
        self.a.tracking.log = {}

    async def play(self, team, opp, seed):
        a, b = self.a, self.b
        a.update_team(team.to_showdown()); b.update_team(opp.to_showdown())
        a.policy.on_team(team); b.policy.on_team(opp)
        a.crn, a.crn_salt, a.crn_reseed = (lambda tag: seed), 0x5A5A5A, True
        b.crn, b.crn_salt, b.crn_reseed = (lambda tag: seed), 0xA5A5A5, False
        before = set(a.battles)
        t0 = time.perf_counter()
        try:
            await asyncio.wait_for(a.battle_against(b, n_battles=1), GAME_TIMEOUT)
        except asyncio.TimeoutError:
            return {"seed": seed, "outcome": "timeout"}, None
        tag = [t for t in a.battles if t not in before][0]
        bt = a.battles[tag]
        row = {"seed": seed, "wall": round(time.perf_counter() - t0, 2), "turns": bt.turn,
               "outcome": "team_win" if bt.won else "opp_win" if bt.won is False else "tie",
               "errors": len(a.tracking.errors.get(tag, [])) + len(b.tracking.errors.get(tag, [])),
               "team_side": bt.player_role}
        log = ["|".join(m) for m in a.tracking.log.pop(tag, [])]
        for p in (a, b):
            p.battles.pop(tag, None)
            for d in (p.tracking.think, p.tracking.errors, p.tracking.played, p.tracking.preview, p.tracking.brought):
                d.pop(tag, None)
        return row, log

    async def stop(self):
        pass


async def run(kind, ms, out: Path, seeds, first, limit=None, control=False):
    done = set()
    if out.exists():
        done = {json.loads(l)["job"] for l in out.read_text().splitlines()}
    todo = [j for j in jobs(seeds, first, control) if j[0] not in done][:limit]
    print(f"{len(todo)} games to play ({kind})", flush=True)
    if not todo:
        return
    ctx = policy_context(get_format("singles-md")) if kind == "ours" else None
    slots = [FPPair(i, ms) if kind == "fp" else OursPair(i, ctx) for i in range(2)]
    for s in slots:
        await s.start()
    q = list(todo); n = 0; t_start = time.perf_counter()

    async def worker(slot):
        nonlocal n
        while q:
            jid, short, team, opp, seed = q.pop(0)
            try:
                row, log = await slot.play(team, opp, seed)
            except Exception:
                row, log = {"outcome": "harness_error", "error": traceback.format_exc()[-800:]}, None
            row.update(job=jid, team=short, opp=opp.name, ms=ms)
            with out.open("a") as fh:
                fh.write(json.dumps(row) + "\n")
            if log is not None:
                with gzip.open(str(out) + ".logs.gz", "at") as fh:
                    fh.write(json.dumps({"job": jid, "log": log}) + "\n")
            n += 1
            if n % 25 == 0 or n == len(todo):
                el = time.perf_counter() - t_start
                print(f"  {n}/{len(todo)}  {el / 60:.1f} min  {3600 * n / el:.0f} games/h", flush=True)
    await asyncio.gather(*(worker(s) for s in slots))
    for s in slots:
        await s.stop()


def report(fp_out: Path, ours_out: Path):
    from noprior_judge import wilson, t_quantile
    A = {json.loads(l)["job"]: json.loads(l) for l in fp_out.read_text().splitlines()}
    B = {json.loads(l)["job"]: json.loads(l) for l in ours_out.read_text().splitlines()}
    ok = ("team_win", "opp_win", "tie")
    sc = lambda o: {"team_win": 1.0, "tie": 0.5, "opp_win": 0.0}[o]
    print("failures: Foul Play", Counter(r["outcome"] for r in A.values() if r["outcome"] not in ok),
          "ours", Counter(r["outcome"] for r in B.values() if r["outcome"] not in ok))
    print("| team | Foul Play both sides: win % [95% Wilson] | our bot both sides, same seeds | FP − ours, paired [95%] | real 34: FP / ours |")
    print("|---|---|---|---|---|")
    res = {}
    for short in five_teams():
        keys = [k for k in A if A[k]["team"] == short and k in B and A[k]["outcome"] in ok and B[k]["outcome"] in ok]
        fa = [sc(A[k]["outcome"]) for k in keys]; fb = [sc(B[k]["outcome"]) for k in keys]
        d = [x - y for x, y in zip(fa, fb)]; n = len(d); m = sum(d) / n
        se = math.sqrt(sum((x - m) ** 2 for x in d) / (n - 1) / n); q = t_quantile(n - 1)
        wa, wb = wilson(sum(fa), n), wilson(sum(fb), n)
        real = [k for k in keys if A[k]["opp"].startswith("pkmn-")]
        ra = 100 * sum(sc(A[k]["outcome"]) for k in real) / len(real); rb = 100 * sum(sc(B[k]["outcome"]) for k in real) / len(real)
        res[short] = (wa[0], wb[0])
        print(f"| {short} | {wa[0]:.1f} [{wa[1]:.1f}, {wa[2]:.1f}] | {wb[0]:.1f} [{wb[1]:.1f}, {wb[2]:.1f}] "
              f"| {100 * m:+.1f} [{100 * (m - q * se):+.1f}, {100 * (m + q * se):+.1f}] | {ra:.0f} / {rb:.0f} ({len(real)}) |")
    print("ranking, Foul Play:", " > ".join(sorted(res, key=lambda s: -res[s][0])))
    print("ranking, ours:     ", " > ".join(sorted(res, key=lambda s: -res[s][1])))
    return res


if __name__ == "__main__":
    a = sys.argv[1:]
    opt = lambda k, d: int(a[a.index(k) + 1]) if k in a else d
    if a[0] == "report":
        report(Path(a[1]), Path(a[2]))
    else:
        showdown.ensure_server()
        if a[0] == "fp":
            asyncio.run(run("fp", int(a[1]), Path(a[2]), opt("--seeds", 1), opt("--first-seed", 0), opt("--limit", None),
                            "--control" in a))
        else:
            asyncio.run(run("ours", 0, Path(a[1]), opt("--seeds", 1), opt("--first-seed", 0), opt("--limit", None),
                            "--control" in a))
