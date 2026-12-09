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


_CTX: dict = {}


def _policy(name: str, spec=None):
    from .battle import make_policy, policy_context
    spec = spec or get_format(DEFAULT_FORMAT)
    if spec.key not in _CTX:
        _CTX[spec.key] = policy_context(spec)
    return make_policy(name, _CTX[spec.key])


def cmd_battle(a) -> int:
    from .battle import MatchRunner
    spec = _spec(a)
    tf = TeamFile.load(a.file)
    ta, tb = tf.get(a.team_a), tf.get(a.team_b)
    showdown.ensure_server(a.port)

    async def go():
        runner = MatchRunner(spec.sim_format, _policy(a.policy_a, spec), _policy(a.policy_b, spec), concurrency=a.concurrency)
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
            runner = MatchRunner(spec.sim_format, _policy(a.policy, spec), _policy(a.policy, spec), concurrency=c)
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


def _resolve_teams(names: list[str], tf: TeamFile, ctx, spec) -> list:
    """Team names from the file, plus baselines: sample:N (usage-sampled), weak:N (outside the top 150)."""
    import random
    from .generator import TeamSampler
    out = []
    for name in names:
        kind, _, n = name.partition(":")
        if kind in ("sample", "weak") and n.isdigit():
            pool = ctx.prior if kind == "sample" else CandidatePool.build(ctx.prior.stats, ctx.dex,
                                                                          Constraints(exclude_top_n=150))
            sampler, rng = TeamSampler(pool), random.Random(1000 if kind == "sample" else 2000)
            made = []
            while len(made) < int(n):
                t = sampler.sample(rng, name=f"{kind.title()} {len(made)}")
                if not showdown.validate_teams(spec.sim_format, [t.to_showdown()])[0]:
                    made.append(t)
            out += made
        else:
            out.append(tf.get(name))
    return out


def cmd_evaluate(a) -> int:
    from .battle import policy_context
    from .evaluate import Evaluator, OpponentPool
    spec = _spec(a)
    ctx = policy_context(spec)
    teams = _resolve_teams(a.teams, TeamFile.load(a.file), ctx, spec)
    pools = [("opponents", a.seed)] + ([("held-out", a.heldout_seed)] if a.heldout_seed is not None else [])
    showdown.ensure_server(a.port)
    for label, seed in pools:
        opps = OpponentPool.sample(ctx, a.opponents, seed=seed, format_id=spec.sim_format)
        ev = Evaluator(spec, ctx, opps, policy=a.policy, opponent_policy=a.opponent_policy,
                       games_per_opponent=a.games, concurrency=a.concurrency)
        t0 = time.perf_counter()
        results = ev.evaluate_sync(teams)
        new = sum(r.new_games for r in results)
        dt = time.perf_counter() - t0
        print(f"\n{label}: {a.opponents} usage-sampled teams (seed {seed}) x {a.games} games, "
              f"{spec.sim_format}, {a.policy} vs {a.opponent_policy or a.policy}; "
              f"{new} new games in {dt:.0f}s ({new / dt if dt else 0:.1f}/s)")
        dex = ctx.dex
        for r in sorted(results, key=lambda r: -r.rate):
            print(f"  {r.summary()}  megas={len(r.team.megas(dex))}")
            if a.breakdown:
                print(r.breakdown(a.breakdown))
    return 0


def cmd_calc_check(a) -> int:
    from .calccheck import run_check
    spec = _spec(a)
    pool = CandidatePool.build(UsageStats.load(spec.stats), Dex.load(spec.sim_format))
    t0 = time.perf_counter()
    rep = run_check(pool, n=a.n, seed=a.seed)
    print(f"{spec.sim_format}: {rep.exact}/{rep.n} scenarios match Showdown roll-for-roll ({rep.rate:.2%}); "
          f"stat mismatches {rep.stats_mismatch}; errors {len(rep.errors)}; "
          f"skipped as unmodeled {sum(rep.unmodeled.values())} ({time.perf_counter() - t0:.1f}s)")
    if rep.unmodeled:
        print("  unmodeled:", ", ".join(f"{k} x{v}" for k, v in rep.unmodeled.most_common()))
    for sc, mine, theirs in rep.mismatches[: a.show]:
        print(f"  MISMATCH {sc.describe()}\n    calc {mine}\n    sim  {theirs}")
    return 0 if rep.rate >= 0.998 else 1


def cmd_calc(a) -> int:
    from .calc import CalcField, damage, mon_from_set
    spec = _spec(a)
    dex = Dex.load(spec.sim_format)
    tf = TeamFile.load(a.file)

    def find(team: str, species: str):
        t = tf.get(team)
        return next(s for s in t.sets if s.species.lower().startswith(species.lower()))

    atk_set, def_set = find(a.attacker_team, a.attacker), find(a.defender_team, a.defender)
    atk = mon_from_set(dex, atk_set, mega=a.mega_attacker)
    dfn = mon_from_set(dex, def_set, mega=a.mega_defender)
    for mon, boosts in ((atk, a.atk_boost), (dfn, a.def_boost)):
        for b in boosts:
            stat, _, val = b.partition("=")
            mon.boosts[stat] = int(val)
    if a.def_hp < 1:
        dfn.hp = max(1, int(dfn.max_hp * a.def_hp))
    f = CalcField(doubles=dex.format.doubles, weather=a.weather or "", terrain=a.terrain or "",
                  defender_screens=frozenset(a.screens))
    move = a.move.lower().replace(" ", "").replace("-", "")
    res = damage(dex, atk, dfn, move, f, spread=a.spread, crit=a.crit)
    print(f"{atk.species} {a.move} -> {dfn.species} ({dfn.cur_hp}/{dfn.max_hp} HP)")
    if not res.rolls:
        print("  no damage (immune or blocked)")
        return 0
    lo, hi = min(res.rolls), max(res.rolls)
    print(f"  rolls (100%..85%): {res.rolls}")
    print(f"  {lo}-{hi} = {lo / dfn.max_hp:.1%}-{hi / dfn.max_hp:.1%} of max HP; "
          f"KO chance from current HP {res.ko_chance(dfn.cur_hp):.0%}" + (f"; hits x{res.hits}" if res.hits > 1 else ""))
    if res.unmodeled:
        print(f"  note: not exact ({', '.join(res.unmodeled)})")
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

    p = sub.add_parser("evaluate", help="win rates vs usage-sampled opponents (with CI and held-out pool)")
    _format_args(p)
    p.add_argument("teams", nargs="+", help="team names from the file, or sample:N / weak:N baselines")
    p.add_argument("--opponents", type=int, default=150)
    p.add_argument("--games", type=int, default=2, help="games per opponent")
    p.add_argument("--seed", type=int, default=1, help="opponent pool seed")
    p.add_argument("--heldout-seed", type=int, help="also evaluate on a held-out pool with this seed")
    p.add_argument("--policy", default="greedy")
    p.add_argument("--opponent-policy")
    p.add_argument("--breakdown", type=int, default=0, help="show N worst/best matchups per team")
    p.add_argument("--file", type=Path, default=DEFAULT_TEAMS)
    p.add_argument("--concurrency", type=int, default=10)
    p.add_argument("--port", type=int, default=8000)
    p.set_defaults(fn=cmd_evaluate)

    p = sub.add_parser("calc-check", help="compare the damage calc with Showdown roll-for-roll")
    _format_args(p)
    p.add_argument("-n", type=int, default=2000)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--show", type=int, default=10)
    p.set_defaults(fn=cmd_calc_check)

    p = sub.add_parser("calc", help="damage rolls between two sets in the team file")
    _format_args(p)
    p.add_argument("attacker_team")
    p.add_argument("attacker")
    p.add_argument("move")
    p.add_argument("defender_team")
    p.add_argument("defender")
    p.add_argument("--mega-attacker", action="store_true")
    p.add_argument("--mega-defender", action="store_true")
    p.add_argument("--weather", choices=["sunnyday", "raindance", "sandstorm", "snowscape"])
    p.add_argument("--terrain", choices=["electricterrain", "grassyterrain", "psychicterrain", "mistyterrain"])
    p.add_argument("--spread", action="store_true", help="spread move hitting two targets (doubles)")
    p.add_argument("--crit", action="store_true")
    p.add_argument("--atk-boost", nargs="*", default=[], help="e.g. atk=1")
    p.add_argument("--def-boost", nargs="*", default=[], help="e.g. def=-1")
    p.add_argument("--screens", nargs="*", default=[], choices=["reflect", "lightscreen", "auroraveil"])
    p.add_argument("--def-hp", type=float, default=1.0, help="defender's current HP fraction")
    p.add_argument("--file", type=Path, default=DEFAULT_TEAMS)
    p.set_defaults(fn=cmd_calc)

    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
