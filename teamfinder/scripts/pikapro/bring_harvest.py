"""Our bot's team preview (bring and leads) for the NET's team, harvested through Showdown (teamfinder venv, repo root; a Showdown server must be on :8000).

  bring_harvest.py --pair-set validation --pairs 100 --jobs 8 --out OUT.json

For each pair (a, b) of the pair set and each orientation (net team a vs bot team b, and b vs a) two copies of our bot play one battle: one with the net's team, one with the bot's team. The first copy's team-preview
choice ('/team 3412': the four it brings, the first two lead) is what our bot would choose for the net's team against that opponent. OUT.json maps "NETTEAM|BOTTEAM" to the choice. The bot's choice at preview depends
only on the two teams (and its own seeded tie-breaks); the battle itself is not used."""
from __future__ import annotations
import argparse, asyncio, json, sys, time, random
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import dbl_pairs as P
import bridge_run as br
from bridge_run import *   # noqa

async def one(args, net_team, bot_team):
    from poke_env import AccountConfiguration, LocalhostServerConfiguration
    from teamfinder import battle
    from teamfinder.battle import PolicyPlayer
    from teamfinder.dex import Dex
    from teamfinder.formats import get_format
    from teamfinder.teams import parse_team
    fmt = "gen9championsvgc2026regmd"; dex = Dex.load(fmt); ctx = battle.policy_context(get_format("doubles-md"))
    tx = {n: parse_team((P.TEAM_DIR / f"{n}.txt").read_text(encoding="utf-8")) for n in (net_team, bot_team)}
    sfx = f"{random.randrange(36**3):03x}"; players = []
    for nm, tn in ((f"hx{sfx}", net_team), (f"hy{sfx}", bot_team)):
        pol = battle.make_policy(args.policy, ctx, args.seed)
        if hasattr(pol, "on_team"): pol.on_team(tx[tn])
        players.append(PolicyPlayer(pol, bring=dex.format.picked_team_size, dex=dex, battle_format=fmt, server_configuration=LocalhostServerConfiguration,
                                    account_configuration=AccountConfiguration(nm, None), max_concurrent_battles=1, team=tx[tn].to_showdown(), accept_open_team_sheet=False, log_level=40))
        players[-1].tracking.log = {}
    x, y = players
    t_y = asyncio.ensure_future(y.accept_challenges(x.username, 1)); await asyncio.sleep(1.0)
    t_x = asyncio.ensure_future(x.send_challenges(y.username, 1))
    deadline = time.perf_counter() + 90
    while time.perf_counter() < deadline and not x.tracking.preview: await asyncio.sleep(0.2)
    order = next(iter(x.tracking.preview.values()), None)
    for t in (t_x, t_y): t.cancel()
    for p in (x, y):
        try: await p.ps_client.stop_listening()
        except Exception: pass
    return order

async def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--pair-set", default="validation"); ap.add_argument("--pairs", type=int, default=None); ap.add_argument("--jobs", type=int, default=8)
    ap.add_argument("--policy", default="search-d1-allystay"); ap.add_argument("--seed", type=int, default=0); ap.add_argument("--out", required=True); ap.add_argument("--worker", default=None)
    args = ap.parse_args(); pairs = P.pair_set(args.pair_set)
    if args.pairs: pairs = pairs[:args.pairs]
    if args.worker:
        n, b = args.worker.split(","); o = await one(args, n, b); Path(args.out).write_text(json.dumps({"net": n, "bot": b, "order": o}), encoding="utf-8"); return
    out = Path(args.out); jd = out.with_name(out.stem + "_jobs"); jd.mkdir(parents=True, exist_ok=True); sem = asyncio.Semaphore(args.jobs); res = {}; t0 = time.perf_counter()
    todo = sorted({(a, b) for a, b in pairs} | {(b, a) for a, b in pairs}); done = 0
    async def run(n, b):
        nonlocal done
        jf = jd / f"{n}_{b}.json"
        async with sem:
            if not jf.exists():
                cmd = [sys.executable, "-u", str(Path(__file__).resolve()), "--worker", f"{n},{b}", "--out", str(jf), "--policy", args.policy, "--seed", str(args.seed), "--pair-set", args.pair_set]
                proc = await asyncio.create_subprocess_exec(*cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
                try: await asyncio.wait_for(proc.communicate(), 150)
                except asyncio.TimeoutError: proc.kill()
        if jf.exists():
            r = json.loads(jf.read_text(encoding="utf-8"))
            if r.get("order"): res[f"{n}|{b}"] = r["order"]
        done += 1
        if done % 25 == 0: print(f"{done}/{len(todo)}, {len(res)} orders, {time.perf_counter() - t0:.0f}s", flush=True)
    await asyncio.gather(*[run(n, b) for n, b in todo])
    out.write_text(json.dumps(res, indent=1), encoding="utf-8"); print(f"DONE {len(res)}/{len(todo)} orders in {time.perf_counter() - t0:.0f}s")

if __name__ == "__main__":
    asyncio.run(main())
