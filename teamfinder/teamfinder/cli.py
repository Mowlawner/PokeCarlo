"""Command line: python -m teamfinder {teams,pool,battle,bench} ..."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time
import warnings
from dataclasses import replace
from pathlib import Path

from . import localconfig, showdown
from .constraints import Constraints
from .dex import Dex, to_id
from .formats import CUTOFFS, DEFAULT_FORMAT, FORMATS, STATS_SOURCES, get_format
from .pool import CandidatePool
from .stats import UsageStats, cite, load_rank_stats, load_usage, stats_record
from .teams import ScaleWarning, TeamFile

DEFAULT_TEAMS = showdown.PACKAGE_ROOT / "my_teams.txt"


def _format_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--format", default=None, help=f"one of {', '.join(FORMATS)} (default {DEFAULT_FORMAT}, "
                                                 "or the config file's)")
    p.add_argument("--month", help="stats month YYYY-MM")
    p.add_argument("--cutoff", type=int, choices=CUTOFFS, help="stats rating cutoff")
    p.add_argument("--stats-format", help="override the Smogon metagame id used for stats")
    p.add_argument("--stats-source", choices=STATS_SOURCES,
                   help="usage stats source (default smogon, or the config file's)")


def _constraint_args(p: argparse.ArgumentParser) -> None:
    g = p.add_argument_group("constraints")
    g.add_argument("--exclude-top-n", type=int, default=0)
    g.add_argument("--exclude-rank", choices=["smogon", "pikalytics"], default="smogon",
                   help="usage source that ranks the species --exclude-top-n drops: smogon (the stats source) or "
                        "pikalytics (its Reg M-D usage, Smogon M-C only for species Pikalytics doesn't cover)")
    g.add_argument("--allowed-types", nargs="+", default=[])
    g.add_argument("--type-forme", default="base", choices=["base", "battle", "both", "either"])
    g.add_argument("--type-match", default="any", choices=["any", "all"])
    g.add_argument("--build-around", nargs="+", default=[],
                   help="species names, or Team/Species to take a full set from the team file")
    for kind in ("species", "items", "moves"):
        g.add_argument(f"--ban-{kind}", nargs="+", default=[])
        g.add_argument(f"--require-{kind}", nargs="+", default=[])
    g.add_argument("--min-megas", type=int, default=0)
    g.add_argument("--min-usage", type=float, default=0.0)


def _constraints(a) -> Constraints:
    from .config import resolve_build_around
    tf = TeamFile.load(a.file) if getattr(a, "file", None) else TeamFile.load(DEFAULT_TEAMS)
    return Constraints(
        exclude_top_n=a.exclude_top_n, exclude_rank=a.exclude_rank, allowed_types=frozenset(a.allowed_types), type_forme=a.type_forme,
        type_match=a.type_match, build_around=resolve_build_around(a.build_around, tf),
        banned_species=frozenset(a.ban_species), required_species=frozenset(a.require_species),
        banned_items=frozenset(a.ban_items), required_items=frozenset(a.require_items),
        banned_moves=frozenset(a.ban_moves), required_moves=frozenset(a.require_moves),
        min_megas=a.min_megas, min_usage=a.min_usage,
    )


def _spec(a):
    if getattr(a, "config", None):
        return _run_config(a).spec
    return get_format(a.format or DEFAULT_FORMAT).with_stats(a.month, a.cutoff, a.stats_format,
                                                             getattr(a, "stats_source", None))


def _run_config(a):
    """--config file (if any) merged with CLI flags; CLI format/stats flags override the file."""
    from dataclasses import replace
    from .config import RunConfig
    tf = TeamFile.load(getattr(a, "file", None) or DEFAULT_TEAMS)
    cfg = RunConfig.load(a.config, tf) if getattr(a, "config", None) else RunConfig()
    over = {k: v for k, v in (("format", a.format), ("month", a.month), ("cutoff", a.cutoff),
                              ("stats_format", a.stats_format),
                              ("stats_source", getattr(a, "stats_source", None))) if v is not None}
    if getattr(a, "seed", None) is not None and hasattr(a, "prior_free_rate"):
        over["seed"] = a.seed
    if getattr(a, "prior_free_rate", None) is not None:
        over["prior_free_rate"] = a.prior_free_rate
    if getattr(a, "include_unused", False):
        over["include_unused"] = True
    cfg = replace(cfg, **over)
    if hasattr(a, "exclude_top_n"):
        cfg = cfg.with_constraints(_constraints(a))
    return cfg


def _pool_for(cfg):
    dex = Dex.load(cfg.spec.sim_format)
    return CandidatePool.build(load_usage(cfg.spec), dex, cfg.constraints, rank_stats=load_rank_stats(cfg.spec, cfg.constraints),
                               include_unused=cfg.include_unused)


def _team_line(t, dex) -> str:
    megas = set(t.megas(dex))
    return ", ".join(s.species + ("*" if dex.mega_forme(s.species, s.item) in megas else "") for s in t.sets)


def cmd_generate(a) -> int:
    import random
    from .generator import TeamSampler
    cfg = _run_config(a)
    pool = _pool_for(cfg)
    sampler = TeamSampler(pool, prior_free_rate=0.0 if not a.prior_free else cfg.prior_free_rate)
    rng = random.Random(cfg.seed)
    t0 = time.perf_counter()
    teams = sampler.generate(rng, a.n, prefix=a.name)
    dt = time.perf_counter() - t0
    dex = pool.dex
    print(f"{len(teams)} teams for {cfg.spec.sim_format} (config: {cfg.source}; pool {len(pool)} formes) "
          f"in {dt:.1f}s - all pass constraints and Showdown validation.  * = Mega")
    print(cite(pool.stats.provenance))
    from collections import Counter
    print("Megas per team:", dict(sorted(Counter(len(t.megas(dex)) for t in teams).items())))
    for t in teams:
        print(f"  {t.name}: {_team_line(t, dex)}")
        if a.show_sets:
            print("    " + t.to_showdown().replace("\n", "\n    "))
    if a.save:
        tf = TeamFile.load(a.file)
        tf.append([type(t)(t.sets, name=t.name, format=cfg.spec.sim_format, folder=a.save) for t in teams])
        print(f"appended {len(teams)} teams to {tf.path} under folder {a.save!r}")
    return 0


def _sampler_for_existing(a):
    import random
    from .generator import TeamSampler
    cfg = _run_config(a)
    pool = _pool_for(cfg)
    tf = TeamFile.load(a.file)
    return TeamSampler(pool, prior_free_rate=cfg.prior_free_rate), tf.get(a.team), random.Random(cfg.seed), pool.dex


def cmd_neighbors(a) -> int:
    sampler, team, rng, dex = _sampler_for_existing(a)
    print(f"{team.name}: {_team_line(team, dex)}")
    for i in range(a.n):
        nb = sampler.neighbor(team, rng, k=a.k, name=f"{team.name} ~{i}")
        kept = {s.key() for s in team.sets}
        print(f"  ~{i}: " + ", ".join(s.species if s.key() in kept else f"+{s.species}" for s in nb.sets))
    return 0


def cmd_mutate(a) -> int:
    sampler, team, rng, dex = _sampler_for_existing(a)
    print(f"{team.name}: {_team_line(team, dex)}")
    for _ in range(a.n):
        _, desc = sampler.mutate(team, rng, kind=a.kind)
        print(f"  {desc}")
    return 0


def _search_config(a):
    from .search import SearchConfig
    return SearchConfig(population=a.population, offspring=a.offspring, immigrants=a.immigrants,
                        generations=a.generations, opponents_per_round=a.opponents_per_round, games=a.games,
                        eta=a.eta, final_top=a.final_top, heldout_opponents=a.heldout_opponents,
                        heldout_games=a.heldout_games, heldout_seed=a.heldout_seed,
                        seed=a.seed if a.seed is not None else 0, workers=a.workers,
                        diversity_penalty=a.diversity_penalty, diversity_overlap=a.diversity_overlap,
                        distinct_finalists=a.distinct_finalists, archetype_share=a.archetype_share,
                        dead_slot_threshold=a.dead_slot_threshold, item_threshold=a.item_threshold, item_focus=a.item_focus, item_matter_bias=a.item_matter_bias,
                        tech_rate=a.tech_rate,
                        opponent_pool=a.opponent_pool, lab_bring_share=a.lab_bring_share, lab_bring_beta=a.lab_bring_beta,
                        policy=a.policy,
                        dead_member_rate=a.dead_member_rate, dead_member_penalty=a.dead_member_penalty)


def _print_estimate(sc, n_base, ablate_n, exploit_n) -> dict:
    from .search import estimate
    e = estimate(sc, n_base, ablate_n, exploit_n)
    src = "measured on the last run" if e["measured"] else "default guess - no run measured yet"
    print(f"compute estimate ({e['battles_per_second']:.0f} battles/s, {src}; {sc.workers} worker processes):")
    print(f"  search      {sc.generations} generations x {sc.games_per_generation():,} games = {e['search']:,}")
    print(f"  held-out    {sc.final_top} finalists + {n_base} baselines x {sc.heldout_games_per_team()} = {e['heldout']:,}")
    print(f"  ablation    top {ablate_n} team(s) x 6 members = {e['ablation']:,}")
    print(f"  exploit     top {exploit_n} + baselines vs {4} bot variants = {e['exploit_check']:,}")
    print(f"  total       {e['total']:,} games ~ {e['minutes']:.1f} minutes")
    return e


def _island(spec: str) -> tuple[int, int]:
    i, n = (int(x) for x in spec.split("/"))
    if not 1 <= i <= n:
        raise SystemExit(f"--island {spec}: expected I/N with 1 <= I <= N")
    return i, n


def cmd_calibrate(a) -> int:
    """Copy vs real lab per opponent for teams with real lab numbers; known-off cells; rank dependence of every team."""
    import json as _json
    from . import benchmark, calibration as cal
    for path in a.files:
        data = _json.loads(Path(path).read_text(encoding="utf-8"))
        teams = data["teams"]
        print(f"\n{path}: {data.get('policy', '?')}, {data.get('games_per_opponent', '?')} games per opponent, sheets {data.get('sheets', '?')}")
        real = {n: ref for n in teams if (ref := benchmark.lab_reference(n))}
        diffs = {n: cal.cell_diffs(teams[n]["by_opponent"], ref["by_opponent"], data.get("games_per_opponent", 400),
                                   ref.get("games_per_opponent", 100)) for n, ref in real.items()}
        off = cal.known_off(diffs)
        for n, ref in real.items():
            print("\n".join(cal.table_lines(n, teams[n]["by_opponent"], ref["by_opponent"], off)))
        print("\nsuspect cells (departure from a real-lab team's average gap beyond 2.5 sd, for at least one team): "
              + (", ".join(f"{k} ({'copy too optimistic' if v > 0 else 'copy too pessimistic' if v < 0 else 'both ways'})" for k, v in off.items()) or "none"))
        rows = cal.rank_flags({n: t["by_opponent"] for n, t in teams.items()}, off)
        for r in rows:
            print(f"  {r['team'][:44]:44} rank {r['rank_all']} -> {r['rank_kept']} without them "
                  f"({r['mean_all']:.1f} -> {r['mean_kept']:.1f}){'  <- rank depends on them' if r['flag'] else ''}")
    return 0


def cmd_synergy(a) -> int:
    """Pair win-rate lift over what each member does without the other, from search checkpoints and earlier logs."""
    from .synergy import from_checkpoint, from_logs, pair_synergy, report
    rows = []
    for d in map(Path, a.dirs):
        cps = [d / "checkpoint.pkl"] if (d / "checkpoint.pkl").exists() else sorted(d.glob("*/checkpoint.pkl"))
        for cp in cps:
            rows += from_checkpoint(cp)
        if not cps and (d / "logs").is_dir():
            rows += from_logs(d, a.file)
    for d in map(Path, a.logs):
        rows += from_logs(d, a.file)
    if not rows:
        print("no team results found")
        return 1
    stats, meta = pair_synergy(rows, min_teams=a.min_teams, min_apart=a.min_apart)
    text = report(stats, meta, top=a.top, min_teams=a.min_teams)
    print(text)
    if a.out:
        Path(a.out).write_text(text + "\n", encoding="utf-8")
    return 0


def cmd_search_merge(a) -> int:
    """Combine the finalists of several search islands (each already scored on the shared held-out pool)."""
    import json as _json
    rows, base, seen = [], {}, 0
    for d in a.dirs:
        d = Path(d)
        held = _json.loads((d / "heldout.json").read_text(encoding="utf-8"))
        teams = {t.name: t for t in TeamFile.load(d / "finalists.txt").teams}
        cfg = _json.loads((d / "search_config.json").read_text(encoding="utf-8"))
        seen += 1
        for r in held:
            if r["kind"] == "baseline":
                base.setdefault(r["team"], r)
            else:
                rows.append((r, d.name, cfg["seed"], teams.get(r["team"])))
    rows.sort(key=lambda x: -x[0]["heldout_rate"])
    print(f"{seen} island(s), {len(rows)} finalists (held-out pool shared; selected inside each island on fresh opponents)")
    for r, name, seed, _ in rows:
        print(f"  {r['heldout_rate']:6.1%} [{r['ci'][0]:.1%}, {r['ci'][1]:.1%}]  n={r['games']}  {name} seed {seed}: {r['team']}")
    for r in base.values():
        print(f"  baseline {r['heldout_rate']:6.1%} [{r['ci'][0]:.1%}, {r['ci'][1]:.1%}]  {r['team']}")
    print("note: these finalists were chosen by the search, not on this pool, but the top of the list is still the best of "
          f"{len(rows)} (a mild best-of-N optimism); re-score the ones you keep on a fresh pool or seed.")
    if a.save:
        tf = TeamFile.load(a.file)
        top = rows[: a.top]
        new = []
        for k, (r, name, seed, t) in enumerate(top, 1):
            if t is not None:
                new.append(type(t)(t.sets, name=f"{name.split('-island')[-1]} {t.name} ({r['heldout_rate']:.1%})",
                                   format=t.format, folder=a.save))
        tf.append(new)
        print(f"appended {len(new)} finalists to {tf.path} under folder {a.save!r}")
    return 0


def cmd_search(a) -> int:
    import datetime
    import json as _json
    from .ablation import ablate
    from .battle import policy_context
    from .battlepool import ProcessBattlePool
    from .evaluate import OpponentPool, policy_version
    from .exploitcheck import collect_logs, profile, robustness
    from .battlelog import summary_line
    from .generator import TeamSampler
    from .search import OpponentStream, heldout_for, record_throughput, run_search, stream_for
    cfg = _run_config(a)
    sc = _search_config(a)
    if a.island:
        from dataclasses import replace as _replace
        i, n = _island(a.island)
        sc = _replace(sc, seed=sc.seed + i)          # independent search; the held-out seed stays shared
        a.name = f"{a.name}-island{i}of{n}"
        print(f"island {i} of {n}: search seed {sc.seed}, held-out seed {sc.heldout_seed} (shared by all islands)")
    tf = TeamFile.load(a.file)
    baselines = [tf.get(n) for n in a.baselines]
    e = _print_estimate(sc, len(baselines), a.ablate, a.exploit_check)
    if a.estimate:
        return 0
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    run_dir = Path(a.run_dir) if a.run_dir else localconfig.path("paths", "runs_dir") / f"{stamp}-{a.name}"
    print(f"\nmode: {cfg.source}; {cfg.constraints}\n{stats_record(cfg.spec)['citation']}\nrun dir: {run_dir}\n")
    t0 = time.perf_counter()
    run_dir.mkdir(parents=True, exist_ok=True)
    os.environ["TEAMFINDER_NAME_LOG"] = str(run_dir / "usernames.jsonl")    # worker processes log username -> team here
    res = run_search(cfg, sc, baselines=baselines, run_dir=run_dir)
    print(f"\nsearch: {res.search_games:,} games (generations restored from a checkpoint included); held-out: {res.heldout_games:,} new games; {res.seconds / 60:.1f} min")
    spec, ctx = cfg.spec, policy_context(cfg.spec)
    dex = ctx.dex
    print(f"\nHELD-OUT results ({sc.heldout_opponents} opponents x {sc.heldout_games} games, never seen by the search):")
    rows = sorted(res.finalists + res.baselines, key=lambda r: -r.rate)
    for r in rows:
        tag = "baseline" if r in res.baselines else "found   "
        print(f"  {tag} {r.summary()}  megas={len(r.team.megas(dex))}  {_team_line(r.team, dex)}")
    if res.notes:
        print("\nBring rates during the search (share of games each member was brought; under 10% = dead slot) "
              "and items that cannot trigger:")
        for n in res.notes:
            rates = ", ".join(f"{sp} {r:.0%}" for sp, r in sorted(n["bring_rate"].items(), key=lambda kv: kv[1]))
            bad = "; ".join(f"{s} {it}: {why}" for s, it, why in n["unusable_items"]) or "none"
            dead = ", ".join(n.get("dead_members", [])) or "none"
            print(f"  {n['team']}: {rates}\n      dead members (our scorer's bring under {sc.dead_member_rate:.0%}): {dead}"
                  f"\n      unusable items: {bad}")
    best_base = max((b.rate for b in res.baselines), default=0.0)
    top = sorted(res.finalists, key=lambda r: -r.rate)
    if res.baselines:
        beat = [f for f in top if f.ci[0] > best_base]
        print(f"\nbest baseline {best_base:.1%}; finalists whose 95% CI lies above it: {len(beat)}; "
              f"best finalist {top[0].rate:.1%}" if top else "")

    pool = _pool_for(cfg)
    sampler = TeamSampler(pool, prior_free_rate=cfg.prior_free_rate)
    heldout = heldout_for(ctx, sc, spec)
    pid = f"{policy_version(sc.our_policy)}/vs/{policy_version(sc.policy)}"
    report = {"stats": stats_record(cfg.spec),
              "heldout": [{"team": r.team.name, "rate": r.rate, "ci": r.ci} for r in rows]}

    if a.ablate:
        print(f"\nABLATION (held-out; delta = team minus team with that member swapped for the best alternative):")
        report["ablation"] = {}
        with ProcessBattlePool(spec, workers=sc.workers, policy=sc.our_policy, opponent_policy=sc.policy) as bp:
            for r in top[: a.ablate]:
                print(f"  {r.team.name}: {r.rate:.1%} on held-out")
                rows_a = ablate(r.team, sampler, bp, ctx, heldout.teams, pid, games=sc.heldout_games,
                                seed=sc.seed)
                report["ablation"][r.team.name] = [m.line() for m in rows_a]

    if a.exploit_check:
        teams = [r.team for r in top[: a.exploit_check]] + baselines
        print(f"\nEXPLOIT CHECK 1 - held-out win rate vs opponent-bot variants ({a.robust_opponents} opponents x 2):")
        table = robustness(spec, teams, heldout.teams[: a.robust_opponents], workers=sc.workers)
        report["robustness"] = table
        print("\nEXPLOIT CHECK 2 - behaviour per game (default opponent bot, fresh opponents):")
        logs_dir = run_dir / "logs"
        logs_dir.mkdir(parents=True, exist_ok=True)
        stream = stream_for(ctx, sc, 4242, {t.key() for t in heldout.teams})
        opps = stream.draw(a.log_games)
        report["behaviour"] = {}
        for t in teams:
            logs = collect_logs(spec, ctx, t, opps)
            prof = profile(logs)
            print(f"  {t.name[:22]:22} {summary_line(prof)}")
            report["behaviour"][t.name] = dict(prof.counts) | {"games": prof.games, "wins": prof.wins}
            safe = "".join(ch if ch.isalnum() else "_" for ch in t.name)[:40]
            with open(logs_dir / f"{safe}.txt", "w", encoding="utf-8") as fh:
                for g in logs:
                    fh.write(f"##### vs {', '.join(s.species for s in g.opponent.sets)} - "
                             f"{'WIN' if g.won else 'LOSS'}\n{g.text()}\n\n")
        print(f"  readable logs: {logs_dir}")
    (run_dir / "report.json").write_text(_json.dumps(report, indent=2, default=str), encoding="utf-8")
    record_throughput(res.search_games + res.heldout_games, res.seconds)
    print(f"\ntotal wall time {(time.perf_counter() - t0) / 60:.1f} min (estimate was {e['minutes']:.1f})")
    if a.save:
        tf.append([type(r.team)(r.team.sets, name=r.team.name, format=spec.sim_format, folder=a.save) for r in top])
        print(f"appended {len(top)} finalists to {tf.path} under folder {a.save!r}")
    return 0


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
    cfg = _run_config(a)
    spec, cons = cfg.spec, cfg.constraints
    pool = _pool_for(cfg)
    dex, stats = pool.dex, pool.stats
    print(f"format {spec.sim_format} ({dex.format.game_type}, bring {dex.format.picked_team_size}); "
          f"stats {stats.source}, {stats.n_battles:,} battles, {len(stats.species)} entries")
    print(cite(stats.provenance))
    print(f"candidate pool: {len(pool)} formes ({len(pool.megas())} Megas), dropped {len(pool.dropped)}")
    by_src: dict[str, int] = {}
    for c in pool:
        key = (c.data.field_sources.get("species", "smogon") if c.data else "dex").split(" (usage")[0]
        by_src[key] = by_src.get(key, 0) + 1
    print("pool formes by source: " + ", ".join(f"{n} {k}" for k, n in sorted(by_src.items(), key=lambda kv: -kv[1])))
    if pool.excluded_top:
        print(f"excluded top-{cons.exclude_top_n} species: {', '.join(sorted(pool.excluded_top))}")
    print(f"\n{'rank':>4} {'forme':22} {'usage':>7}  {'team sheet':28} {'types':18} top ability / item / moves")
    for c in list(pool)[: a.top]:
        sheet = c.species + (f" @ {c.mega_stone}" if c.mega_stone else "")
        ab = max(c.abilities, key=c.abilities.get)
        item = max(c.items, key=c.items.get) if not c.mega_stone else ""
        mv = ", ".join(list(c.moves)[:4])
        src = c.data.field_sources.get("species", "smogon") if c.data else "dex"
        src = src.split(" (usage")[0]
        print(f"{c.rank:>4} {c.forme:22} {c.usage:7.2%}  {sheet:28} {'/'.join(c.types):18} {ab} / {item or '-'} / {mv}"
              f"  [{src}]")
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


def _room_printer(a):
    """`--rooms`: print each battle's room id as it starts, so it can be opened with /join in the spectator client."""
    if not getattr(a, "rooms", False):
        return None
    return lambda tag, ours, theirs: print(f"  room {tag}  {ours} vs {theirs}", flush=True)


def _evaluate_pool(a, spec, ctx, teams) -> int:
    """`evaluate --pool battle-lab`: each team vs all 12 fixed Battle Lab teams, per-opponent win rates."""
    from . import benchmark
    from .evaluate import Evaluator, OpponentPool
    if a.pool == "md":
        opps, raw = _md_opponents(spec)
        if not opps:
            return 1
    else:
        opps, raw = benchmark.load_pool()
    games = a.games or 100
    if a.matrix:
        return _evaluate_matrix(a, spec, ctx, teams, opps, games)
    ev = Evaluator(spec, ctx, OpponentPool(opps, seed=0), policy=a.policy, opponent_policy=a.opponent_policy,
                   games_per_opponent=games, concurrency=a.concurrency, sheets=a.sheets, crn=a.crn, announce=_room_printer(a))
    t0 = time.perf_counter()
    results = ev.evaluate_sync(teams)
    new = sum(r.new_games for r in results)
    dt = time.perf_counter() - t0
    title = "Battle Lab benchmark" if raw else "M-D smoke pool (held out: never tune or select on it)"
    print(f"\n{title} ({spec.sim_format}): {len(teams)} team(s) x {len(opps)} opponents x {games} games, "
          f"{a.policy} vs {a.opponent_policy or a.policy}, {a.sheets} sheets; {new} new games in {dt:.0f}s")
    if raw:
        print(f"{benchmark.guessed_fields(raw)} of {sum(len(t['sets']) for t in raw['teams'])} opponent spreads are "
              f"guessed from {raw['smogon']} (see benchmarks/battle_lab_mc.json)")
    out = {"format": spec.sim_format, "games_per_opponent": games, "policy": ev.policy_id, "sheets": a.sheets,
           "teams": {}}
    for r in sorted(results, key=lambda r: -r.rate):
        full = f"{r.team.folder}/{r.team.name}" if r.team.folder else r.team.name
        lo, hi = r.ci
        mean = sum(m.rate for m in r.matchups) / len(r.matchups) * 100       # the lab's overall = mean over opponents
        print(f"\n{full}: overall {mean:.1f}%  [{lo:.1%}, {hi:.1%}]  n={r.games}")
        ours = benchmark.per_opponent(r)
        lab = benchmark.lab_reference(full)
        if lab:
            lines, summary = benchmark.lab_table(full, ours, lab)
            print("\n".join(lines))
        else:
            for n in ours:
                print(f"  {n:20} {ours[n] * 100:5.0f}%")
            summary = None
        practice = benchmark.practice_check(full, ours)
        if practice:
            print("  real practice games (benchmarks/practice_results.json):")
            for c in practice:
                print(f"    vs {c['opponent']}: real {c['record']}, bot {c['bot_rate']:.0%}, "
                      f"P(record this bad) {c['p_this_bad']:.2f}: {c['verdict']}")
        out["teams"][full] = {"overall": mean, "ci": [lo, hi], "games": r.games,
                              "by_opponent": {n: round(v * 100, 1) for n, v in ours.items()}, "vs_lab": summary,
                              "practice": practice}
    out["usernames"] = ev.usernames()
    _print_usernames(out["usernames"])
    if a.json:
        a.json.write_text(json.dumps(out, indent=2), encoding="utf-8")
        print(f"\nsaved {a.json}")
    return 0


def _md_opponents(spec):
    """(teams, None) from the user's M-D opponent folder; prints what was left out and why."""
    from . import mdpool
    loaded = mdpool.load(spec.sim_format)
    print("\n".join(loaded.lines()))
    if not loaded.teams:
        print(f"no legal teams: put Showdown pastes or multi-team files (.txt, EVs lines = stat points) in {loaded.directory}")
    return loaded.teams, None


def cmd_md_pool(a) -> int:
    from . import mdpool
    if not a.format:
        a.format = "doubles-md"
    spec = _spec(a)
    loaded = mdpool.load(spec.sim_format)
    print("\n".join(loaded.lines()))
    return 1 if loaded.rejected else 0


def cmd_sanity(a) -> int:
    """Report set-sanity problems (repaired by the generator) and advisories (report only) for named teams."""
    from .battle import policy_context
    from . import setsanity
    if not a.format:
        a.format = "doubles-md"
    spec = _spec(a)
    ctx = policy_context(spec)
    tf = TeamFile.load(a.file)
    teams = [tf.get(n) for n in a.teams] if a.teams else tf.teams
    bad = 0
    for t in teams:
        probs, notes = setsanity.check_team(t, ctx.dex), setsanity.advise_team(t, ctx.dex)
        if probs or notes:
            print(t.name)
            for code, text in probs:
                print(f"  PROBLEM  [{code}] {text}")
            for code, text in notes:
                print(f"  advisory [{code}] {text}")
        bad += bool(probs)
    print(f"{len(teams)} team(s), {bad} with problems")
    return 0


def _print_usernames(users: dict) -> None:
    """Showdown username -> team and policy, so a battle seen in the client can be traced back."""
    if users:
        print("\nShowdown usernames (battle list / --rooms):")
        for user, info in sorted(users.items()):
            print(f"  {user:18} {info['id']}  [{info['policy']}]")


def _evaluate_matrix(a, spec, ctx, teams, opps, games) -> int:
    """`--matrix P1 P2 ..`: every team with our policy x their policy for all pairs, on the Battle Lab."""
    from . import benchmark
    from .evaluate import Evaluator, OpponentPool
    pols = a.matrix
    cells: dict[tuple[str, str], list] = {}
    users: dict[str, dict] = {}
    t0 = time.perf_counter()
    for ours in pols:
        for theirs in pols:
            ev = Evaluator(spec, ctx, OpponentPool(opps, seed=0), policy=ours, opponent_policy=theirs,
                           games_per_opponent=games, concurrency=a.concurrency, sheets=a.sheets, crn=a.crn, announce=_room_printer(a))
            cells[(ours, theirs)] = ev.evaluate_sync(teams)
            users.update(ev.usernames())
            print(f"  {ours} vs {theirs} done ({time.perf_counter() - t0:.0f}s)", flush=True)
    print(f"\nPolicy matrix, Battle Lab ({spec.sim_format}), {a.sheets} sheets, {games} games per opponent "
          f"(overall win rate, mean over the 12 opponents)")
    out = {"format": spec.sim_format, "games_per_opponent": games, "sheets": a.sheets, "policies": pols, "teams": {}}
    for k, team in enumerate(teams):
        full = f"{team.folder}/{team.name}" if team.folder else team.name
        overall = {}
        by_opp = {}
        for (o, th), res in cells.items():
            r = res[k]
            by_opp[(o, th)] = benchmark.per_opponent(r)
            overall[(o, th)] = sum(by_opp[(o, th)].values()) / len(by_opp[(o, th)]) * 100
        print(f"\n{full}")
        print("\n".join(benchmark.matrix_lines(pols, pols, overall)))
        rob = benchmark.robust_scores(overall)
        print(f"  robust score (across opponent policies): mean {rob['all']['mean']:.1f}%, min {rob['all']['min']:.1f}%")
        lab = benchmark.lab_reference(full)
        rows = {}
        for (o, th), ours_rates in by_opp.items():
            sp = None
            if lab:
                _, summ = benchmark.lab_table(full, ours_rates, lab)
                sp = summ["spearman"]
            bs = ours_rates.get("Blastoise Salamence")
            rows[f"{o}|{th}"] = {"overall": overall[(o, th)], "spearman": sp, "blastoise_salamence": bs,
                                 "by_opponent": {n: round(v * 100, 1) for n, v in ours_rates.items()}}
        if lab:
            print("  Spearman vs lab / Blastoise Salamence win rate:")
            for key, r in rows.items():
                print(f"    {key:26} {r['spearman']:+.2f}   {r['blastoise_salamence'] * 100:4.0f}%")
        out["teams"][full] = {"cells": rows, "robust": rob}
    out["usernames"] = users
    _print_usernames(users)
    if a.json:
        a.json.write_text(json.dumps(out, indent=2), encoding="utf-8")
        print(f"\nsaved {a.json}")
    return 0


def cmd_spectate(a) -> int:
    """`spectate`: serve the self-hosted Showdown client over plain http for browsers on the LAN."""
    import subprocess
    client_dir = localconfig.path("spectator", "client_dir")
    port = a.port or localconfig.get("spectator", "client_port")
    host = localconfig.server_host()
    sd_port = localconfig.get("showdown", "port")
    showdown.ensure_server(sd_port)
    print(f"Showdown server on :{sd_port}. Open on any machine on the network:")
    print(f"  http://{host}:{port}/testclient-new.html?~~{host}:{sd_port}")
    print("  then 'Watch a battle' (the battle list), or /join <room id> with the ids printed by eval --rooms.")
    print("  Windows firewall (admin PowerShell, once): "
          f"New-NetFirewallRule -DisplayName 'PokeCarlo spectator' -Direction Inbound -Protocol TCP "
          f"-LocalPort {port},{sd_port} -Action Allow -Profile Private")
    return subprocess.call(["node", str(showdown.PACKAGE_ROOT / "tools" / "serve_client.js"), str(client_dir), str(port)])


def cmd_analyse(a) -> int:
    """`analyse POSITION.json`: our best joint action in a saved position, with each policy's own estimates."""
    from . import position
    from .battle import make_policy, policy_context
    from .bot.search import SearchPolicy
    spec = _spec(a)
    ctx = policy_context(spec)
    helper = make_policy("search-d1", ctx, 0)
    for path in a.positions:
        state, name = position.load_position(path, ctx, closed=a.sheets == "closed")
        print(f"\n== {name}")
        believed = position.believe(state, make_policy("mcts", ctx, a.seed)) if a.sheets == "closed" else None
        for pol in a.policies:
            p = make_policy(pol, ctx, a.seed)
            if a.iterations and hasattr(p, "iterations"):
                p.iterations = a.iterations
            st = believed if believed is not None else state      # every policy sees the same believed foes
            if hasattr(p, "sample_sets") and a.sheets == "closed":
                p.sample_sets = True
            if isinstance(p, SearchPolicy):
                res = position.analyse(st, p, a.top)
                unit = "win rate (visits)" if hasattr(p, "iterations") else "search value"
            else:
                res = position.rank_greedy(st, p, helper, a.top)
                unit = "greedy value"
            print(f"\n  {pol}: {unit}, {res['seconds']:.1f}s  {res['stats']}")
            for r in res["rows"]:
                est = f"{r['estimate']:.0%}" if hasattr(p, "iterations") and isinstance(p, SearchPolicy) else f"{r['estimate']:+.2f}"
                visits = f" +-{r['se']:.0%} ({r['visits']})" if r["visits"] is not None else ""
                print(f"    {est:>6}{visits:7} {r['line']}")
    return 0


def cmd_benchmark_build(a) -> int:
    from . import benchmark, pikalytics
    pool = benchmark.build_pool(pikalytics_client=pikalytics.Client())
    benchmark.save_pool(pool)
    print(f"wrote {benchmark.POOL_JSON}: {len(pool['teams'])} teams, "
          f"{sum(1 for t in pool['teams'] for s in t['sets'] if s['spread']['status'] == 'guessed')} guessed spreads")
    return 0


def cmd_evaluate(a) -> int:
    from .battle import policy_context
    from .evaluate import Evaluator, OpponentPool
    if a.pool and not a.format:
        a.format = "doubles-mc"                    # the Battle Lab is Reg M-C
    spec = _spec(a)
    ctx = policy_context(spec)
    teams = _resolve_teams(a.teams, TeamFile.load(a.file), ctx, spec)
    showdown.ensure_server(a.port)
    if a.pool:
        return _evaluate_pool(a, spec, ctx, teams)
    pools = [("opponents", a.seed)] + ([("held-out", a.heldout_seed)] if a.heldout_seed is not None else [])
    for label, seed in pools:
        opps = OpponentPool.sample(ctx, a.opponents, seed=seed, format_id=spec.sim_format)
        ev = Evaluator(spec, ctx, opps, policy=a.policy, opponent_policy=a.opponent_policy,
                       games_per_opponent=a.games or 2, concurrency=a.concurrency)
        t0 = time.perf_counter()
        results = ev.evaluate_sync(teams)
        new = sum(r.new_games for r in results)
        dt = time.perf_counter() - t0
        print(f"\n{label}: {a.opponents} usage-sampled teams (seed {seed}) x {a.games or 2} games, "
              f"{spec.sim_format}, {a.policy} vs {a.opponent_policy or a.policy}; "
              f"{new} new games in {dt:.0f}s ({new / dt if dt else 0:.1f}/s)")
        dex = ctx.dex
        for r in sorted(results, key=lambda r: -r.rate):
            print(f"  {r.summary()}  megas={len(r.team.megas(dex))}")
            if a.breakdown:
                print(r.breakdown(a.breakdown))
    return 0


SHARD_RATES = {0: None, 1: 12.0, 2: 8.0}      # games/s by number of search-d1 sides in a pair (rough, 8 workers, quiet machine)


def _shard_setup(a):
    """Common setup of `shard run` and `shard plan`: spec, teams, Battle Lab opponents, policy pairs."""
    from . import benchmark
    from .battle import policy_context
    if not a.format:
        a.format = "doubles-md"
    a.out_given = a.out
    a.out = a.out or str(localconfig.path("paths", "runs_dir") / "shards")
    spec = _spec(a)
    ctx = policy_context(spec)
    teams = _resolve_teams(a.teams, TeamFile.load(a.file), ctx, spec)
    opps, groups = [], []
    if a.pool in ("battle-lab", "both"):
        lab, _ = benchmark.load_pool()
        opps += lab
        groups += ["battle-lab"] * len(lab)
    if a.pool in ("md", "both"):
        md, _ = _md_opponents(spec)
        if not md:
            raise SystemExit(1)
        opps += md
        groups += ["md"] * len(md)
    a.groups = groups
    pairs = [tuple(p.split(":", 1)) for p in a.pairs]
    for p in pairs:
        if len(p) != 2:
            raise SystemExit(f"--pairs wants ours:theirs, e.g. search-d1:greedy (got {p})")
    return spec, ctx, teams, opps, pairs


def cmd_shard(a) -> int:
    from . import shards
    from .search import measured_throughput
    try:
        if a.shard_cmd == "merge":
            files = []
            for f in a.files:
                f = Path(f)
                files += sorted(f.glob("shard-*.jsonl")) if f.is_dir() else [f]
            m = shards.merge_files(files, allow_dirty=a.allow_dirty)
            rg = {r["team"]: r for r in json.loads(a.regret.read_text(encoding="utf-8"))} if a.regret else None
            print("\n".join(shards.table_lines(m, rg)))
            for n in m.notes:
                print("note:", n)
            if a.json:
                cfg = m.meta["config"]
                a.json.write_text(json.dumps({"commit": m.meta["commit"], "config": cfg, "summary": shards.summarize(m),
                                              "complete": m.ok, "problems": m.problems}, indent=2), encoding="utf-8")
                print(f"saved {a.json}")
            if m.problems:
                print("\nINCOMPLETE MERGE:")
                for pr in m.problems:
                    print("  -", pr)
                return 1
            return 0
        spec, ctx, teams, opps, pairs = _shard_setup(a)
        if a.shard_cmd == "plan":
            n_cells = len(pairs) * len(teams) * len(opps)
            rate0, _ = measured_throughput()
            tot_min = 0.0
            for p in pairs:
                d1 = sum(x == "search-d1" for x in p)
                rate = a.rate or (SHARD_RATES[d1] or rate0)
                m = len(teams) * len(opps) * a.games / rate / 60
                tot_min += m
                print(f"  {p[0]} vs {p[1]}: {len(teams) * len(opps) * a.games:,} games at ~{rate:.0f}/s = ~{m:.0f} min")
            need = max(1, -(-int(tot_min) // a.max_minutes))
            print(f"{n_cells} cells, ~{tot_min:.0f} min of play in total; to keep every piece under {a.max_minutes} min "
                  f"split at least {need} ways (rough rates; override with --rate GAMES_PER_SEC)")
            n = a.ways or need
            base = (f"python -m teamfinder shard run {' '.join(repr(t) if ' ' in t else t for t in a.teams)} "
                    f"{'' if a.file == DEFAULT_TEAMS else f'--file {a.file} '}"
                    f"--format {a.format} --games {a.games} --crn {a.crn} --pairs {' '.join(a.pairs)}{'' if a.pool == 'battle-lab' else f' --pool {a.pool}'} --by {a.by}{f' --out {a.out_given}' if a.out_given else ''}")
            print(f"\nOne command per machine (any order; re-running resumes where it stopped):")
            for i in range(1, n + 1):
                print(f"  {base} --shard {i}/{n}")
            where = a.out_given or "<runs_dir>/shards"
            print(f"then, with all {n} files in one folder (copy them together first):\n  python -m teamfinder shard merge {where}")
            return 0
        res_path, left = shards.run_shard(
            spec, ctx, teams, opps, pairs=pairs, games=a.games, crn=a.crn, sheets=a.sheets,
            shard=shards.parse_shard(a.shard), by=a.by, out_dir=Path(a.out), concurrency=a.concurrency,
            label=a.label, budget_minutes=a.budget_minutes, groups=a.groups)
        print(f"{'finished' if not left else f'{left} cells left, run the same command again to continue'}: {res_path}")
        return 0
    except shards.ShardError as e:
        print(f"error: {e}")
        return 2


def cmd_regret(a) -> int:
    """Lead regret on finalists: plan (game cost), picks, run (one stage, one shard), report."""
    from . import benchmark, regret, shards
    from .battle import policy_context
    out = Path(a.out or str(localconfig.path("paths", "runs_dir") / "regret"))
    if a.regret_cmd == "plan":
        c = regret.game_cost(12)
        print("per team (90 bring+lead options x 12 Battle Lab opponents, opponents replay the lab's lineups):")
        for k, v in c.items():
            print(f"  {k}: {v:,} games")
        rate = a.rate
        print(f"  = about {c['total'] / rate / 60:.0f} min per team at {rate:g} games/s; stage 1 is the widest ({c['stage1'] / rate / 60:.0f} min), "
              f"so split each stage into --shard I/N pieces to keep every piece under 90 min.")
        return 0
    spec = _spec(a)
    ctx = policy_context(spec)
    tf = TeamFile.load(a.file)
    team = tf.get(a.team) if a.regret_cmd != "report" else None
    opps = benchmark.load_pool()[0]
    if a.regret_cmd == "picks":
        from . import showdown
        showdown.ensure_server()
        picks = regret.policy_picks(spec, ctx, team, opps, policy=a.policy)
        p = regret.picks_path(out, a.team)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps({str(k): v for k, v in picks.items()}, indent=1), encoding="utf-8")
        print(f"{len(picks)} picks -> {p}")
        return 0
    if a.regret_cmd == "run":
        path, left = regret.run_stage(spec, ctx, team, a.team, opps, stage=a.stage, shard=shards.parse_shard(a.shard), out=out,
                                      concurrency=a.concurrency, budget_minutes=a.budget_minutes)
        print(f"{'finished' if not left else f'{left} cells left, run the same command again'}: {path}")
        return 0
    res = [regret.analyse(out, t, [o.name for o in opps]) for t in a.teams]
    print(chr(10).join(regret.table_lines(res)))
    if a.json:
        a.json.write_text(json.dumps(res, indent=1), encoding="utf-8")
        print(f"saved {a.json}")
    return 0


def cmd_tech(a) -> int:
    """`tech report TEAM...` lists rare options and writes ablation teams; `tech verdict DIR` judges merged shard results."""
    from . import shards, tech
    from .generator import TeamSampler
    out_dir = localconfig.path("paths", "runs_dir") / "tech"
    if a.tech_cmd == "verdict":
        plan = json.loads((out_dir / f"{a.label}.json").read_text(encoding="utf-8"))
        m = shards.merge_files(sorted(Path(a.dir).glob("shard-*.jsonl")), allow_dirty=a.allow_dirty)
        if m.problems:
            print("INCOMPLETE:", "; ".join(m.problems))
            return 1
        for row in plan:
            v = tech.verdict(m, row["base"], row["ablated"])
            lo, hi = v["ci"]
            pp = ", ".join(f"{k} {d:+.1f}" for k, d in v["per_pair"].items())
            print(f"{row['base']}: {row['option']}\n   vs standard {row['standard']}: {v['delta']:+.1f} points "
                  f"[{lo:+.1f}, {hi:+.1f}] ({pp}) -> {v['label']}")
        return 0
    cfg = _run_config(a)
    pool = _pool_for(cfg)
    sampler = TeamSampler(pool, validate=False)
    tf = TeamFile.load(a.file)
    plan, teams = [], []
    for name in a.teams:
        team = tf.get(name)
        full = f"{team.folder}/{team.name}" if team.folder else team.name
        team = replace(team, name=f"{team.folder} {team.name}" if team.folder else team.name, folder="Tech")
        opts = tech.find_tech(team, sampler, a.threshold, a.min_species_usage,
                              frozenset(to_id(x) for x in a.force))
        print(f"{full}: " + ("no rare move or ability" if not opts else ""))
        if opts:
            teams.append(team)
        for o in opts:
            ab = tech.ablation(team, o)
            print("  -", o.describe())
            teams.append(ab)
            plan.append({"base": f"Tech/{team.name}", "ablated": f"Tech/{ab.name}", "option": f"{o.kind} {o.name}",
                         "standard": o.standard})
    if plan:
        out_dir.mkdir(parents=True, exist_ok=True)
        scratch = out_dir / f"{a.label}.txt"
        scratch.write_text("", encoding="utf-8")
        uniq = {(t.folder, t.name): t for t in teams}
        TeamFile.load(scratch).append(list(uniq.values()))
        (out_dir / f"{a.label}.json").write_text(json.dumps(plan, indent=2), encoding="utf-8")
        names = " ".join(repr(n) for n in sorted({r['base'] for r in plan} | {r['ablated'] for r in plan}))
        print(f"\nscratch team file (not my_teams.txt): {scratch}\nrobust check, e.g.:\n  python -m teamfinder shard plan {names} "
              f"--file {scratch} --games 400 --pairs search-d1:greedy search-d1:search-d1\nthen `tech verdict <shard folder> --label {a.label}`")
    return 0


def cmd_stats_compare(a) -> int:
    """Pikalytics vs Smogon on M-C (how far to trust it), then what Reg M-D adds. Network on a cold cache."""
    from . import pikalytics, statscompare
    client = pikalytics.Client(min_delay=a.delay)
    mc_spec = get_format("doubles-mc").with_stats(a.month, a.cutoff)
    smogon = UsageStats.load(mc_spec.stats)
    only = set(a.only) if a.only else None
    mc_index, mc_pages, mc_missing = pikalytics.fetch_all(client, mc_spec.sim_format, only)
    cmp = statscompare.compare(mc_index, mc_pages, smogon, str(mc_spec.stats))
    print(chr(10).join(cmp.lines()))
    print(f"  (Pikalytics data updated {mc_index.data_updated}; pages missing: {mc_missing or '-'})")
    if not a.skip_md:
        md_fmt = get_format("doubles-md").sim_format
        md_index, md_pages, md_missing = pikalytics.fetch_all(client, md_fmt, only)
        print()
        print(chr(10).join(statscompare.newly_legal(md_index, md_pages, smogon, mc_index).lines()))
        print(f"  (Pikalytics {md_index.format_name} data updated {md_index.data_updated}; "
              f"pages missing: {md_missing or '-'})")
    print(f"{chr(10)}{client.network_requests} network requests this run (rest from cache, {client.cache_dir})")
    print("According to Pikalytics (Pokemon Champions VGC 2026 Reg M-C / M-D).")
    return 0


def cmd_calc_check(a) -> int:
    from .calccheck import run_check
    spec = _spec(a)
    pool = CandidatePool.build(load_usage(spec), Dex.load(spec.sim_format))
    t0 = time.perf_counter()
    rep = run_check(pool, n=a.n, seed=a.seed, parental_bond=a.parental_bond)
    print(f"{spec.sim_format}: {rep.exact}/{rep.n} scenarios match Showdown roll-for-roll ({rep.rate:.2%}); "
          f"stat mismatches {rep.stats_mismatch}; errors {len(rep.errors)}; "
          f"skipped as unmodeled {sum(rep.unmodeled.values())}; Parental Bond two-hit totals {rep.parental_bond} "
          f"({time.perf_counter() - t0:.1f}s)")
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
    p.add_argument("--config", type=Path, help="TOML run config (merged with flags)")
    p.add_argument("--include-unused", action="store_true", help="add legal species with no usage data")
    p.add_argument("--file", type=Path, default=DEFAULT_TEAMS)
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

    p = sub.add_parser("evaluate", aliases=["eval"],
                       help="win rates vs usage-sampled opponents (with CI and held-out pool)")
    _format_args(p)
    p.add_argument("--pool", choices=["battle-lab", "md"],
                   help="play a fixed benchmark pool instead (12 Battle Lab teams, Reg M-C; 100 games each by default)")
    p.add_argument("--json", type=Path, help="with --pool: save per-opponent rates here")
    p.add_argument("teams", nargs="+", help="team names from the file, or sample:N / weak:N baselines")
    p.add_argument("--opponents", type=int, default=150)
    p.add_argument("--games", type=int, default=None, help="games per opponent (default 2; 100 with --pool)")
    p.add_argument("--seed", type=int, default=1, help="opponent pool seed")
    p.add_argument("--heldout-seed", type=int, help="also evaluate on a held-out pool with this seed")
    p.add_argument("--policy", default="greedy")
    p.add_argument("--opponent-policy")
    p.add_argument("--rooms", action="store_true",
                   help="print each battle's room id as it starts (watch it with `spectate`: /join <room id>)")
    p.add_argument("--crn", type=int, metavar="SEED",
                   help="common random numbers: game k of each matchup gets the same battle PRNG and policy seeds under "
                        "every policy (needs forcewin for the default group in Showdown's config.js; see the README)")
    p.add_argument("--matrix", nargs="+", metavar="POLICY",
                   help="with --pool: cross-play, our policy x their policy for every pair of these policies")
    p.add_argument("--sheets", choices=["open", "closed"], default="open",
                   help="open: both sides see each other's team sheets (the VGC default); closed: species only, "
                        "the bots keep a belief over the rest from the usage stats")
    p.add_argument("--breakdown", type=int, default=0, help="show N worst/best matchups per team")
    p.add_argument("--file", type=Path, default=DEFAULT_TEAMS)
    p.add_argument("--concurrency", type=int, default=10)
    p.add_argument("--port", type=int, default=8000)
    p.set_defaults(fn=cmd_evaluate)

    p = sub.add_parser("analyse", help="our best joint action in saved positions (benchmarks/positions/*.json)")
    _format_args(p)
    p.add_argument("positions", nargs="+", type=Path)
    p.add_argument("--policies", nargs="+", default=["greedy", "search-d1", "mcts"])
    p.add_argument("--iterations", type=int, help="MCTS iterations per decision (default: the policy's)")
    p.add_argument("--top", type=int, default=6, help="lines to show per policy")
    p.add_argument("--sheets", choices=["open", "closed"], default="open",
                   help="closed: foes keep only their `revealed_*` facts; MCTS plans over sampled sets")
    p.add_argument("--seed", type=int, default=0)
    p.set_defaults(fn=cmd_analyse)

    p = sub.add_parser("benchmark-build", help="(re)build benchmarks/battle_lab_mc.json from the team sheets")
    p.set_defaults(fn=cmd_benchmark_build)

    p = sub.add_parser("shard", help="sharded, resumable benchmark runs for splitting long jobs across machines")
    ssub = p.add_subparsers(dest="shard_cmd", required=True)

    def _shard_common(q):
        _format_args(q)
        q.add_argument("teams", nargs="+", help="team names from the file (Folder/Name), sample:N or weak:N")
        q.add_argument("--file", type=Path, default=DEFAULT_TEAMS)
        q.add_argument("--games", type=int, default=100, help="games per (team, opponent) cell")
        q.add_argument("--crn", type=int, default=1, help="common random numbers seed (required: it is what makes shards "
                                                           "machine-independent)")
        q.add_argument("--pairs", nargs="+", default=["greedy:greedy"], metavar="OURS:THEIRS",
                       help="policy pairs, e.g. search-d1:greedy search-d1:search-d1 (robust score)")
        q.add_argument("--sheets", choices=["open", "closed"], default="open")
        q.add_argument("--pool", choices=["battle-lab", "md", "both"], default="battle-lab",
                       help="opponents: the Battle Lab, your M-D smoke pool (held out), or both (reported separately)")
        q.add_argument("--by", choices=["cell", "team", "opponent", "pair", "games"], default="cell",
                       help="what a shard is a slice of (default cell: every n-th team x opponent x pair cell)")
        q.add_argument("--out", help="folder for the shard files (default: <runs_dir>/shards from local.toml)")
        q.add_argument("--port", type=int, default=8000)

    q = ssub.add_parser("run", help="play one shard (i/n); re-run the same command to resume")
    _shard_common(q)
    q.add_argument("--shard", default="1/1", metavar="I/N")
    q.add_argument("--concurrency", type=int, default=10)
    q.add_argument("--label", default="", help="name in the shard file names (default: a config hash)")
    q.add_argument("--budget-minutes", type=float, help="stop cleanly after this long; finished cells are kept")
    q = ssub.add_parser("plan", help="how long the run takes, how many shards keep each piece short, and the command per machine")
    _shard_common(q)
    q.add_argument("--max-minutes", type=int, default=90, help="longest acceptable piece (default 90)")
    q.add_argument("--ways", type=int, help="number of shards (default: just enough for --max-minutes)")
    q.add_argument("--rate", type=float, help="games per second to assume (default: measured / rough per-policy rates)")
    q = ssub.add_parser("merge", help="combine shard files into the usual per-team table (refuses mixed commits/configs)")
    q.add_argument("files", nargs="+", help="shard files and/or folders containing shard-*.jsonl")
    q.add_argument("--json", type=Path)
    q.add_argument("--regret", type=Path, help="`regret report --json` file: show lead regret and forgiveness beside the robust score")
    q.add_argument("--allow-dirty", action="store_true", help="accept shard files made from a modified working tree")
    p.set_defaults(fn=cmd_shard)

    p = sub.add_parser("regret", help="lead regret and forgiveness of finalists (bring+lead of every option, staged, sharded)")
    rsub = p.add_subparsers(dest="regret_cmd", required=True)
    for nm in ("plan", "picks", "run"):
        q = rsub.add_parser(nm)
        _format_args(q)
        q.add_argument("--out")
        q.add_argument("--file", type=Path, default=DEFAULT_TEAMS)
        if nm != "plan":
            q.add_argument("team")
        if nm == "picks":
            q.add_argument("--policy", default="search-d1", help="the scorer whose picks are measured (default search-d1)")
        if nm == "plan":
            q.add_argument("--rate", type=float, default=12.0, help="games per second to assume (default 12, three processes)")
        if nm == "run":
            q.add_argument("--stage", type=int, choices=[1, 2, 3], required=True)
            q.add_argument("--shard", default="1/1", metavar="I/N")
            q.add_argument("--concurrency", type=int, default=8)
            q.add_argument("--budget-minutes", type=float)
    q = rsub.add_parser("report")
    _format_args(q)
    q.add_argument("teams", nargs="+")
    q.add_argument("--out")
    q.add_argument("--file", type=Path, default=DEFAULT_TEAMS)
    q.add_argument("--json", type=Path)
    p.set_defaults(fn=cmd_regret)

    p = sub.add_parser("tech", help="rare moves/abilities (<5%% usage) of a team: list them, ablate to the standard option, judge")
    tsub = p.add_subparsers(dest="tech_cmd", required=True)
    q = tsub.add_parser("report", help="list the team's rare options and write the ablation teams to a scratch file")
    _format_args(q)
    q.add_argument("teams", nargs="+")
    q.add_argument("--file", type=Path, default=DEFAULT_TEAMS)
    q.add_argument("--config", type=Path)
    q.add_argument("--threshold", type=float, default=0.05)
    q.add_argument("--force", nargs="*", default=[], metavar="NAME",
                   help="also ablate these moves/abilities whatever their usage (e.g. --force 'Topsy-Turvy')")
    q.add_argument("--min-species-usage", type=float, default=0.01,
                   help="skip species used less than this (too few sets in the stats to call an option rare)")
    q.add_argument("--label", default="tech")
    q = tsub.add_parser("verdict", help="judge the options from merged shard results of the report's teams")
    q.add_argument("dir")
    q.add_argument("--label", default="tech")
    q.add_argument("--allow-dirty", action="store_true")
    p.set_defaults(fn=cmd_tech)

    p = sub.add_parser("md-pool", help="validate the user's Reg M-D opponent pool (held-out smoke test teams)")
    _format_args(p)
    p.set_defaults(fn=cmd_md_pool)

    p = sub.add_parser("calibrate", help="our Battle Lab copy vs the real lab per opponent (from `eval --json` files)")
    p.add_argument("files", nargs="+")
    p.set_defaults(fn=cmd_calibrate)

    p = sub.add_parser("search-merge", help="combine the finalists of several search islands")
    p.add_argument("dirs", nargs="+", help="island run directories")
    p.add_argument("--file", type=Path, default=DEFAULT_TEAMS)
    p.add_argument("--save", metavar="FOLDER", help="append the top finalists to the team file under this folder")
    p.add_argument("--top", type=int, default=5)
    p.set_defaults(fn=cmd_search_merge)

    p = sub.add_parser("synergy", help="species pairs: win-rate lift over what each member does without the other")
    p.add_argument("dirs", nargs="*", default=[], help="run directories (or parents of island dirs) with checkpoint.pkl")
    p.add_argument("--logs", nargs="*", default=[], help="earlier run directories whose logs/ (+ finalists.txt) to add")
    p.add_argument("--file", type=Path, default=DEFAULT_TEAMS, help="team file for log names not in finalists.txt")
    p.add_argument("--min-teams", type=int, default=30)
    p.add_argument("--min-apart", type=int, default=10, help="teams each member needs without the other for a lift")
    p.add_argument("--top", type=int, default=20)
    p.add_argument("--out", help="also write the report to this file")
    p.set_defaults(fn=cmd_synergy)

    p = sub.add_parser("sanity", help="report set-sanity problems and advisories (e.g. 0 Atk points on a physical set)")
    _format_args(p)
    p.add_argument("teams", nargs="*", help="team names (default: every team in the file)")
    p.add_argument("--file", type=Path, default=DEFAULT_TEAMS)
    p.set_defaults(fn=cmd_sanity)

    p = sub.add_parser("spectate", help="serve the self-hosted Showdown client on the LAN to watch bot battles")
    p.add_argument("--port", type=int, help="client http port (default: local.toml [spectator] client_port)")
    p.set_defaults(fn=cmd_spectate)

    p = sub.add_parser("stats-compare", help="Pikalytics vs Smogon on Reg M-C, then list what Reg M-D adds")
    p.add_argument("--month", help="Smogon month for the M-C comparison (default 2026-11)")
    p.add_argument("--cutoff", type=int, choices=CUTOFFS)
    p.add_argument("--delay", type=float, default=1.5, help="seconds between network requests (min 1)")
    p.add_argument("--only", nargs="+", help="restrict to these Pikalytics species (debugging)")
    p.add_argument("--skip-md", action="store_true")
    p.set_defaults(fn=cmd_stats_compare)

    p = sub.add_parser("calc-check", help="compare the damage calc with Showdown roll-for-roll")
    _format_args(p)
    p.add_argument("-n", type=int, default=2000)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--show", type=int, default=10)
    p.add_argument("--parental-bond", action="store_true", help="only Parental Bond Mega attackers (two-hit totals)")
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

    def gen_common(p):
        _format_args(p)
        _constraint_args(p)
        p.add_argument("--config", type=Path, help="TOML run config (merged with flags)")
        p.add_argument("--seed", type=int)
        p.add_argument("--prior-free-rate", type=float, help="share of resampling that ignores the usage prior")
        p.add_argument("--include-unused", action="store_true", help="add legal species with no usage data")
        p.add_argument("--file", type=Path, default=DEFAULT_TEAMS)

    p = sub.add_parser("generate", help="sample teams from usage stats under the configured modes")
    gen_common(p)
    p.add_argument("-n", type=int, default=10)
    p.add_argument("--name", default="Gen", help="name prefix for generated teams")
    p.add_argument("--prior-free", action="store_true",
                   help="apply prior_free_rate to fresh generation too (default: usage prior only)")
    p.add_argument("--show-sets", action="store_true")
    p.add_argument("--save", metavar="FOLDER", help="append the teams to the team file under this folder")
    p.set_defaults(fn=cmd_generate)

    p = sub.add_parser("neighbors", help="keep k members of a team and resample the rest")
    gen_common(p)
    p.add_argument("team")
    p.add_argument("-k", type=int, help="members to keep (default: random 3-5)")
    p.add_argument("-n", type=int, default=5)
    p.set_defaults(fn=cmd_neighbors)

    p = sub.add_parser("mutate", help="small changes to a team (member/item/move/spread/ability)")
    gen_common(p)
    p.add_argument("team")
    p.add_argument("-n", type=int, default=8)
    p.add_argument("--kind", choices=["member", "item", "move", "spread", "ability", "tech"])
    p.set_defaults(fn=cmd_mutate)

    p = sub.add_parser("search", help="evolutionary search + successive halving, held-out report, ablation, exploit check")
    gen_common(p)
    p.add_argument("--name", default="search", help="run name (run directory suffix)")
    p.add_argument("--island", metavar="I/N", help="run search island I of N: an independent search with its own seed "
                   "(base seed + I) and a checkpoint after every generation; rerun the same command with the same "
                   "--run-dir to resume; combine islands with `search-merge`")
    p.add_argument("--population", type=int, default=16)
    p.add_argument("--offspring", type=int, default=24)
    p.add_argument("--immigrants", type=int, default=4)
    p.add_argument("--generations", type=int, default=5)
    p.add_argument("--opponents-per-round", type=int, default=16, help="fresh opponents per halving round")
    p.add_argument("--games", type=int, default=1, help="games per (team, opponent) during search")
    p.add_argument("--eta", type=float, default=2.0)
    p.add_argument("--final-top", type=int, default=5)
    p.add_argument("--diversity-penalty", type=float, default=0.0,
                   help="keep the population from collapsing onto one core: score points subtracted per better kept "
                        "team that shares a core (default 0 = off; 0.04 is a reasonable start)")
    p.add_argument("--diversity-overlap", type=int, default=4, help="species two teams share to count as one core")
    p.add_argument("--distinct-finalists", action="store_true",
                   help="finalists: no two share a core while other teams remain")
    p.add_argument("--tech-rate", type=float, default=0.05,
                   help="share of mutations that draw a rare (<5%% usage) move or ability from the species' full legal "
                        "learnset (default 0.05; 0 = off)")
    p.add_argument("--item-threshold", type=float, default=0.0,
                   help="mutate first the items that did something in fewer than this share of the games their holder was brought (0 = off)")
    p.add_argument("--item-matter-bias", type=float, default=0.0,
                   help="item mutations pick slots holding rarely-mattering items more often and draw such replacement items less often "
                        "(exponent on the pooled item-matter rates in benchmarks/item_matter_rates.json; 0 = off)")
    p.add_argument("--item-focus", type=float, default=0.5, help="chance an offspring of a parent with such items mutates one of them")
    p.add_argument("--dead-slot-threshold", type=float, default=0.0,
                   help="mutate members brought in fewer than this share of their games first (default 0 = off; 0.10 "
                        "is a reasonable start)")
    p.add_argument("--archetype-share", type=float, default=0.0,
                   help="share of fresh opponents built around a Snow or Trick Room setter (default 0 = off)")
    p.add_argument("--lab-bring-share", type=float, default=0.5,
                   help="share of our games played with the lab-like team preview fitted on real Battle Lab reports "
                        "(bot/labbring.py; default 0.5, which predicted the real lab better; 0 = our own bring only)")
    p.add_argument("--lab-bring-beta", type=float, default=None,
                   help="explicit beta for the lab-like preview (singles needs one: 0 = uniform random bring of 3 and lead, "
                        "so --lab-bring-share 0.5 --lab-bring-beta 0 is the singles blend)")
    p.add_argument("--policy", default="greedy-mt", help="pilot for both sides in the search (default greedy-mt)")
    p.add_argument("--dead-member-rate", type=float, default=0.10,
                   help="members our scorer brings in fewer than this share of games are flagged (default 0.10)")
    p.add_argument("--dead-member-penalty", type=float, default=0.0,
                   help="score points subtracted per flagged member during the search (default 0 = flag only)")
    p.add_argument("--heldout-opponents", type=int, default=150)
    p.add_argument("--heldout-games", type=int, default=2)
    p.add_argument("--heldout-seed", type=int, default=9001)
    p.add_argument("--opponent-pool", default="", choices=["", "singles", "md-usage"],
                   help="singles: opponents are the singles pool's teams (select third in the search, held-out third for the "
                        "held-out evaluation); default: usage-sampled teams")
    p.add_argument("--workers", type=int, default=8)
    p.add_argument("--baselines", nargs="*", default=["Sand", "Pest Control"])
    p.add_argument("--ablate", type=int, default=1, help="ablate the top N teams")
    p.add_argument("--exploit-check", type=int, default=3, help="robustness + logs for the top N teams")
    p.add_argument("--robust-opponents", type=int, default=60)
    p.add_argument("--log-games", type=int, default=12, help="games logged per team for reading")
    p.add_argument("--estimate", action="store_true", help="print the compute estimate and stop")
    p.add_argument("--run-dir")
    p.add_argument("--save", metavar="FOLDER", help="append finalists to the team file under this folder")
    p.set_defaults(fn=cmd_search)

    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
