"""Command line: python -m teamfinder {teams,pool,battle,bench} ..."""

from __future__ import annotations

import argparse
import asyncio
import sys
import time
import warnings
from pathlib import Path

from . import showdown
from .constraints import Constraints
from .dex import Dex
from .formats import CUTOFFS, DEFAULT_FORMAT, FORMATS, get_format
from .pool import CandidatePool
from .stats import UsageStats
from .teams import ScaleWarning, TeamFile

DEFAULT_TEAMS = showdown.PACKAGE_ROOT / "my_teams.txt"


def _format_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--format", default=DEFAULT_FORMAT, help=f"one of {', '.join(FORMATS)} (default {DEFAULT_FORMAT})")
    p.add_argument("--month", help="stats month YYYY-MM")
    p.add_argument("--cutoff", type=int, choices=CUTOFFS, help="stats rating cutoff")
    p.add_argument("--stats-format", help="override the Smogon metagame id used for stats")


def _constraint_args(p: argparse.ArgumentParser) -> None:
    g = p.add_argument_group("constraints")
    g.add_argument("--exclude-top-n", type=int, default=0)
    g.add_argument("--allowed-types", nargs="+", default=[])
    g.add_argument("--type-forme", default="base", choices=["base", "battle", "both", "either"])
    g.add_argument("--type-match", default="any", choices=["any", "all"])
    g.add_argument("--build-around", nargs="+", default=[], help="species names")
    for kind in ("species", "items", "moves"):
        g.add_argument(f"--ban-{kind}", nargs="+", default=[])
        g.add_argument(f"--require-{kind}", nargs="+", default=[])
    g.add_argument("--min-megas", type=int, default=0)
    g.add_argument("--min-usage", type=float, default=0.0)


def _constraints(a) -> Constraints:
    return Constraints(
        exclude_top_n=a.exclude_top_n, allowed_types=frozenset(a.allowed_types), type_forme=a.type_forme,
        type_match=a.type_match, build_around=tuple(a.build_around),
        banned_species=frozenset(a.ban_species), required_species=frozenset(a.require_species),
        banned_items=frozenset(a.ban_items), required_items=frozenset(a.require_items),
        banned_moves=frozenset(a.ban_moves), required_moves=frozenset(a.require_moves),
        min_megas=a.min_megas, min_usage=a.min_usage,
    )


def _spec(a):
    return get_format(a.format).with_stats(a.month, a.cutoff, a.stats_format)


def cmd_teams(a) -> int:
    spec = _spec(a)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always", ScaleWarning)
        tf = TeamFile.load(a.file)
    for w in caught:
        print(f"note: {w.message}")
    dex = Dex.load(spec.sim_format)
    results = showdown.validate_teams(spec.sim_format, [t.to_showdown() for t in tf.teams])
    print(f"{len(tf.teams)} teams in {tf.path}  (validating for {spec.sim_format})")
    for t, probs in zip(tf.teams, results):
        megas = t.megas(dex)
        status = "legal" if not probs else f"ILLEGAL: {'; '.join(probs)}"
        print(f"  {t.header()}\n    {', '.join(t.species)}\n    megas ({len(megas)}): {', '.join(megas) or '-'}\n    {status}")
    return 0 if not any(results) else 1


def cmd_pool(a) -> int:
    spec = _spec(a)
    dex = Dex.load(spec.sim_format)
    stats = UsageStats.load(spec.stats)
    cons = _constraints(a)
    pool = CandidatePool.build(stats, dex, cons)
    print(f"format {spec.sim_format} ({dex.format.game_type}, bring {dex.format.picked_team_size}); "
          f"stats {stats.source}, {stats.n_battles:,} battles, {len(stats.species)} entries")
    print(f"candidate pool: {len(pool)} formes ({len(pool.megas())} Megas), dropped {len(pool.dropped)}")
    if pool.excluded_top:
        print(f"excluded top-{cons.exclude_top_n} species: {', '.join(sorted(pool.excluded_top))}")
    print(f"\n{'rank':>4} {'forme':22} {'usage':>7}  {'team sheet':28} {'types':18} top ability / item / moves")
    for c in list(pool)[: a.top]:
        sheet = c.species + (f" @ {c.mega_stone}" if c.mega_stone else "")
        ab = max(c.abilities, key=c.abilities.get)
        item = max(c.items, key=c.items.get) if not c.mega_stone else ""
        mv = ", ".join(list(c.moves)[:4])
        print(f"{c.rank:>4} {c.forme:22} {c.usage:7.2%}  {sheet:28} {'/'.join(c.types):18} {ab} / {item or '-'} / {mv}")
    if a.show_dropped and pool.dropped:
        print("\ndropped:")
        for f, why in pool.dropped:
            print(f"  {f}: {why}")
    return 0


def _policy(name: str):
    from .battle import POLICIES
    return POLICIES[name]()


def cmd_battle(a) -> int:
    from .battle import MatchRunner
    spec = _spec(a)
    tf = TeamFile.load(a.file)
    ta, tb = tf.get(a.team_a), tf.get(a.team_b)
    showdown.ensure_server(a.port)

    async def go():
        runner = MatchRunner(spec.sim_format, _policy(a.policy_a), _policy(a.policy_b), concurrency=a.concurrency)
        t0 = time.perf_counter()
        res = await runner.play(ta, tb, a.n)
        return res, time.perf_counter() - t0

    res, dt = asyncio.run(go())
    print(res.summary())
    print(f"{len(res.games) / dt:.1f} battles/s")
    for g in res.games[: a.show]:
        print(f"  {g.battle_tag}: winner={g.winner} turns={g.turns}\n"
              f"    A brought {', '.join(g.brought_a)}; mega {g.mega_a or '-'}\n"
              f"    B revealed {', '.join(g.brought_b)}; mega {g.mega_b or '-'}"
              + (f"\n    errors: {g.errors}" if g.errors else ""))
    return 0


def cmd_bench(a) -> int:
    from .battle import MatchRunner
    spec = _spec(a)
    tf = TeamFile.load(a.file)
    ta, tb = tf.teams[0], tf.teams[1 % len(tf.teams)]
    showdown.ensure_server(a.port)

    async def go():
        rows = []
        for c in a.concurrency:
            runner = MatchRunner(spec.sim_format, _policy(a.policy), _policy(a.policy), concurrency=c)
            await runner.play(ta, tb, min(c, 4))            # warm-up / login
            t0 = time.perf_counter()
            res = await runner.play(ta, tb, a.n)
            dt = time.perf_counter() - t0
            turns = sum(g.turns for g in res.games) / len(res.games)
            rows.append((c, len(res.games) / dt, turns))
        return rows

    print(f"{spec.sim_format}, {a.n} games per setting, policy={a.policy}")
    for c, bps, turns in asyncio.run(go()):
        print(f"  concurrency {c:3}: {bps:6.1f} battles/s  (avg {turns:.1f} turns)")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="teamfinder")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("teams", help="list and validate the multi-team file")
    _format_args(p)
    p.add_argument("--file", type=Path, default=DEFAULT_TEAMS)
    p.set_defaults(fn=cmd_teams)

    p = sub.add_parser("pool", help="show the candidate pool for a format + constraints")
    _format_args(p)
    _constraint_args(p)
    p.add_argument("--top", type=int, default=40)
    p.add_argument("--show-dropped", action="store_true")
    p.set_defaults(fn=cmd_pool)

    p = sub.add_parser("battle", help="play team A vs team B from the team file")
    _format_args(p)
    p.add_argument("team_a")
    p.add_argument("team_b")
    p.add_argument("-n", type=int, default=1)
    p.add_argument("--file", type=Path, default=DEFAULT_TEAMS)
    p.add_argument("--policy-a", default="random")
    p.add_argument("--policy-b", default="random")
    p.add_argument("--concurrency", type=int, default=10)
    p.add_argument("--port", type=int, default=8000)
    p.add_argument("--show", type=int, default=3, help="print details for this many games")
    p.set_defaults(fn=cmd_battle)

    p = sub.add_parser("bench", help="battles/s at several concurrency levels")
    _format_args(p)
    p.add_argument("-n", type=int, default=200)
    p.add_argument("--concurrency", type=int, nargs="+", default=[1, 4, 10, 20])
    p.add_argument("--policy", default="random")
    p.add_argument("--file", type=Path, default=DEFAULT_TEAMS)
    p.add_argument("--port", type=int, default=8000)
    p.set_defaults(fn=cmd_bench)

    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
