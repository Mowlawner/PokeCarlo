"""Evolutionary team search with successive halving against fresh opponents.

Each generation:
  * offspring from tournament-selected parents, via `neighbor` or `mutate`, plus a few
    fresh immigrants from the generator;
  * successive halving: every round draws *fresh* usage-sampled opponents (never the
    held-out pool), all surviving candidates play the same opponents 1-2 games each,
    the top 1/eta survive, until the population size is reached.
Scores accumulate over every game a team has played (opponents are i.i.d. draws from the
usage distribution, so records from different rounds are comparable). Final results
are reported on a held-out pool that the search never saw.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import pickle
import random
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

from . import showdown
from .battle import PolicyContext, policy_context
from .battlepool import Job, ProcessBattlePool
from .config import RunConfig
from .constraints import NO_CONSTRAINTS, Constraints
from .deadweight import bring_rates, dead_slots, unusable_items
from .dex import to_id
from .itemuse import observable, rare_items
from .diversity import archetype_anchors, clusters, core_species, diverse_select
from .evaluate import EvalResult, MatchupStat, OpponentPool, ResultCache, policy_version, team_hash
from .generator import GenerationError, TeamSampler
from .pool import CandidatePool
from .stats import load_rank_stats, load_usage, stats_record
from .teams import Team, format_team_file


@dataclass
class SearchConfig:
    population: int = 16
    offspring: int = 24
    immigrants: int = 4
    generations: int = 5
    opponents_per_round: int = 16     # fresh opponents per halving round
    games: int = 1                    # games per (team, opponent) during search
    eta: float = 2.0                  # halving factor
    neighbor_share: float = 0.4       # offspring via neighbor (rest via mutate)
    tournament: int = 3
    final_top: int = 5
    heldout_opponents: int = 150
    heldout_games: int = 2
    heldout_seed: int = 9001
    seed: int = 0
    workers: int = 8
    pairs: int = 6
    policy: str = "greedy-mt"
    dead_slot_threshold: float = 0.0  # members brought in fewer games than this share are mutated first (0 = off)
    item_threshold: float = 0.0       # observable items that did something in fewer than this share of the games their holder was brought are mutated first (0 = off)
    item_matter_bias: float = 0.0     # item mutations lean away from items the item-matter diagnostic found rarely matter (exponent on a per-item weight; 0 = off; never enters the score)
    item_focus: float = 0.5           # chance an offspring of a parent with such items mutates one of them (diagnostic-guided; never enters the score)
    dead_slot_focus: float = 0.8      # chance an offspring of a parent with dead slots mutates one of them
    diversity_penalty: float = 0.0    # score points per better kept team sharing a core (0 = plain truncation)
    diversity_overlap: int = 4        # species two teams must share to count as the same core
    distinct_finalists: bool = False  # finalists: no two share a core while alternatives remain
    archetype_share: float = 0.0      # share of fresh opponents built around a Snow or Trick Room setter
    tech_rate: float = 0.05           # share of mutations drawing a rare move/ability from the full legal M-D learnset
    opponent_pool: str = ""           # "singles": fresh opponents come from the singles pool's select teams, held-out from its held-out third
    lab_bring_beta: float | None = None  # explicit beta for the lab-like preview (needed in singles; 0 = uniform random bring)
    lab_bring_share: float = 0.5      # share of our games played with the lab-like team preview (bot/labbring.py; opponents keep `policy`).
                                      # 0.5 since 2026-12-14: predicted the real lab better on six teams (results/2026-12-14-bring-robust.md)
    dead_member_rate: float = 0.10    # members our scorer brings in fewer than this share of games are flagged (notes, finalists)
    dead_member_penalty: float = 0.0  # score points (0-100 scale) subtracted per flagged member once a team has dead_member_min_games
    dead_member_min_games: int = 32
    seed_mutants: bool = False        # fill the initial population with one-step mutations of the seed teams (not random teams)

    @property
    def our_policy(self) -> str:
        """Our side's policy: `policy`, plus the lab-like preview in `lab_bring_share` of games."""
        pct = round(100 * self.lab_bring_share)
        beta = "" if self.lab_bring_beta is None else f"b{self.lab_bring_beta:g}"
        return f"{self.policy}+lab{pct}{beta}" if pct > 0 else self.policy

    def games_per_generation(self) -> int:
        n = self.population + self.offspring + self.immigrants
        total = 0
        while True:
            total += n * self.opponents_per_round * self.games
            if n <= self.population:
                return total
            n = max(self.population, math.ceil(n / self.eta))

    def heldout_games_per_team(self) -> int:
        return self.heldout_opponents * self.heldout_games


@dataclass
class Record:
    team: Team
    wins: float = 0.0
    games: int = 0
    born: int = 0
    origin: str = "init"
    brought: dict = field(default_factory=dict)    # species id -> games brought (our side, during the search)
    fired: dict = field(default_factory=dict)      # species id -> games its item did something (itemuse.py)
    penalty: float = 0.0                           # dead-member penalty (share units), see SearchConfig.dead_member_penalty
    ext_wins: float = 0.0                          # external check games (e.g. Foul Play on the opponent), see shrunk_score
    ext_games: int = 0
    ext_offset: float = 0.0                        # mean (search score - external score) over the checked teams

    @property
    def score(self) -> float:
        base = (self.wins + 1) / (self.games + 2)  # Beta(1,1) posterior mean
        eg = getattr(self, "ext_games", 0)
        if eg:
            base = shrunk_score(self.wins, self.games, self.ext_wins, eg, self.ext_offset)
        return base - getattr(self, "penalty", 0.0)    # minus the dead-member penalty


EXT_SD = 0.05     # prior sd (share units) of how much more a team is tuned to our bot than the average checked team


def shrunk_score(wins: float, games: int, ext_wins: float, ext_games: int, offset: float, sd: float = EXT_SD) -> float:
    """Search score corrected by an external check (scripts/foulplay/fp_safeguard.py explains it).

    s_o = (wins + 1) / (games + 2); s_f = ext_wins / ext_games. b = s_o - s_f - offset estimates how much more this team is
    tuned to our bot than the average checked team; it is shrunk toward 0 with w = sd^2 / (sd^2 + 0.25/ext_games +
    0.25/(games + 2)), and the score is s_o - w * b.
    """
    so = (wins + 1) / (games + 2)
    if not ext_games:
        return so
    sf = ext_wins / ext_games
    w = sd ** 2 / (sd ** 2 + 0.25 / ext_games + 0.25 / (games + 2))
    return so - w * (so - sf - offset)


def dead_member_penalty(rec: "Record", sc: "SearchConfig") -> float:
    """sc.dead_member_penalty points per member our scorer brings in under sc.dead_member_rate of the record's games."""
    if sc.dead_member_penalty <= 0:
        return 0.0
    dead = dead_slots(rec.team, rec.brought, rec.games, sc.dead_member_rate, sc.dead_member_min_games)
    return sc.dead_member_penalty / 100 * len(dead)


class OpponentStream:
    """Fresh legal opponents from the unconstrained usage prior (top Pokémon included)."""

    def __init__(self, ctx: PolicyContext, seed: int, exclude: set = frozenset(), archetype_share: float = 0.0):
        self.sampler = TeamSampler(ctx.prior, NO_CONSTRAINTS)
        self.rng = random.Random(seed)
        self.exclude = set(exclude)
        self.drawn = 0
        self.archetype_share = archetype_share
        self.anchors = archetype_anchors(ctx.prior) if archetype_share > 0 else {}
        self._anchored: dict[str, TeamSampler] = {}
        self.counts: dict[str, int] = {}

    def _archetype_team(self) -> tuple[Team, str] | None:
        """A team that must contain a Snow or Trick Room setter (alternating archetypes, random setter)."""
        kind = self.rng.choice(sorted(self.anchors))
        sid = self.rng.choice(self.anchors[kind])
        if sid not in self._anchored:
            self._anchored[sid] = TeamSampler(self.sampler.pool, Constraints(required_species=frozenset({sid})))
        try:
            return self._anchored[sid].sample(self.rng, name=f"stream-{self.drawn}-{kind.split('-')[0]}"), kind
        except GenerationError:
            return None

    def draw(self, n: int) -> list[Team]:
        out = []
        while len(out) < n:
            kind = "usage"
            t = None
            if self.anchors and self.rng.random() < self.archetype_share:
                got = self._archetype_team()
                if got:
                    t, kind = got
            if t is None:
                t = self.sampler.sample(self.rng, name=f"stream-{self.drawn}")
            if t.key() in self.exclude:
                continue
            self.exclude.add(t.key())
            self.drawn += 1
            self.counts[kind] = self.counts.get(kind, 0) + 1
            out.append(t)
        return out


class PoolStream:
    """Fresh opponents from a fixed list (the singles pool's select third): a random subset per halving round."""

    def __init__(self, teams: list[Team], seed: int):
        self.teams, self.rng = list(teams), random.Random(seed)
        self.exclude: set = set()
        self.drawn = 0
        self.counts: dict[str, int] = {}
        self.anchors: dict = {}

    def draw(self, n: int) -> list[Team]:
        out = self.rng.sample(self.teams, min(n, len(self.teams)))
        self.drawn += len(out)
        self.counts["pool"] = self.counts.get("pool", 0) + len(out)
        return out


def heldout_for(ctx: PolicyContext, sc: "SearchConfig", spec) -> OpponentPool:
    if sc.opponent_pool == "md-usage":
        from . import mdusage
        return OpponentPool(mdusage.load_pool("held_out", with_real=True), sc.heldout_seed)
    if sc.opponent_pool == "singles":
        from . import singlespool
        return OpponentPool(singlespool.load(singlespool.HELD_OUT), sc.heldout_seed)
    return OpponentPool.sample(ctx, sc.heldout_opponents, seed=sc.heldout_seed, format_id=spec.sim_format)


def stream_for(ctx: PolicyContext, sc: "SearchConfig", seed: int, exclude=frozenset(), archetype_share: float = 0.0):
    if sc.opponent_pool == "md-usage":
        from . import mdusage
        return PoolStream(mdusage.load_pool("train"), seed)
    if sc.opponent_pool == "singles":
        from . import singlespool
        return PoolStream(singlespool.load(singlespool.SELECT), seed)
    return OpponentStream(ctx, seed=seed, exclude=exclude, archetype_share=archetype_share)


@dataclass
class SearchResult:
    finalists: list[EvalResult]
    baselines: list[EvalResult]
    history: list[dict]
    search_games: int
    heldout_games: int
    seconds: float
    records: dict = field(default_factory=dict, repr=False)
    notes: list[dict] = field(default_factory=list)     # per finalist: bring rates and items that cannot trigger


def batch_evaluate(bp: ProcessBattlePool, teams: list[Team], opponents: list[Team], games: int,
                   fmt: str, policy_id: str, cache: ResultCache | None = None) -> tuple[list[EvalResult], int]:
    """Every team vs every opponent, `games` each, in parallel; cached per (team, opponent)."""
    cache = cache or ResultCache()
    jobs, have = [], {}
    for ti, t in enumerate(teams):
        th = team_hash(t)
        for oi, o in enumerate(opponents):
            w, l, tie = cache.get(fmt, policy_id, th, team_hash(o))
            have[(ti, oi)] = [w, l, tie]
            need = games - (w + l + tie)
            if need > 0:
                jobs.append(Job(t, o, need, (ti, oi)))
    for r in bp.run(jobs) if jobs else []:
        ti, oi = r.tag
        cache.add(fmt, policy_id, team_hash(teams[ti]), team_hash(opponents[oi]), r.wins, r.losses, r.ties)
        h = have[(ti, oi)]
        h[0] += r.wins
        h[1] += r.losses
        h[2] += r.ties
    out = []
    for ti, t in enumerate(teams):
        ms = [MatchupStat(o, have[(ti, oi)][0] + 0.5 * have[(ti, oi)][2], sum(have[(ti, oi)]))
              for oi, o in enumerate(opponents)]
        out.append(EvalResult(t, ms, new_games=0))
    return out, sum(j.games for j in jobs)


def checkpoint_key(cfg: RunConfig, sc: SearchConfig, seeds) -> str:
    """What a checkpoint must match to be resumed: the configuration, the seed teams and the Showdown/stats inputs."""
    d = asdict(sc)
    if not d.get("seed_mutants"):
        d.pop("seed_mutants", None)    # added 2027-01-01: checkpoints of earlier runs keep their key
    return hashlib.sha1(repr((d, repr(cfg), [t.key() for t in seeds])).encode()).hexdigest()[:16]


def save_checkpoint(path: Path, state: dict) -> None:
    tmp = path.with_suffix(".tmp")
    with open(tmp, "wb") as fh:
        pickle.dump(state, fh)
    os.replace(tmp, path)          # a kill during the write leaves the previous generation's checkpoint intact


def load_checkpoint(path: Path, key: str) -> dict | None:
    try:
        with open(path, "rb") as fh:
            state = pickle.load(fh)
    except (OSError, pickle.PickleError, EOFError):
        return None
    return state if state.get("key") == key else None


def run_search(cfg: RunConfig, sc: SearchConfig, *, seeds: list[Team] = (), baselines: list[Team] = (),
               log=print, run_dir: Path | None = None, cache: ResultCache | None = None,
               after_generation=None) -> SearchResult:
    """after_generation(gen, population, records, log): optional check run after each generation (and saved in the
    checkpoint with it); it may set Record.ext_* to change scores. A kill during it re-runs it on resume."""
    t_start = time.perf_counter()
    spec = cfg.spec
    showdown.ensure_server()
    ctx = policy_context(spec)
    dex = ctx.dex
    pool = CandidatePool.build(load_usage(spec), dex, cfg.constraints, include_unused=cfg.include_unused,
                               rank_stats=load_rank_stats(spec, cfg.constraints), rb_sets=cfg.rb_sets,
                               usage_free=getattr(cfg, "usage_free", False))
    sampler = TeamSampler(pool, prior_free_rate=cfg.prior_free_rate, tech_rate=sc.tech_rate,
                          species_prior=cfg.species_prior, sane_sets=cfg.sane_sets, item_matter_bias=sc.item_matter_bias)
    rng = random.Random(sc.seed)
    heldout = heldout_for(ctx, sc, spec)
    stream = stream_for(ctx, sc, sc.seed * 7919 + 17, {t.key() for t in heldout.teams}, sc.archetype_share)
    if cfg.constraints.exclude_top_n:
        src = ("Pikalytics Reg M-D, Smogon M-C for species it doesn't cover" if cfg.constraints.exclude_rank == "pikalytics"
               else f"Smogon {cfg.spec.stats.month} {cfg.spec.stats.format}")
        log(f"excluded top-{cfg.constraints.exclude_top_n} species by usage ({src}): "
            f"{', '.join(sorted(pool.excluded_top))}")
    if stream.anchors:
        log("archetype opponents: " + "; ".join(f"{k}: {', '.join(v)}" for k, v in stream.anchors.items())
            + f" ({sc.archetype_share:.0%} of fresh opponents)")
    policy_id = f"{policy_version(sc.our_policy)}/vs/{policy_version(sc.policy)}"

    records: dict[tuple, Record] = {}

    def add(team: Team, gen: int, origin: str) -> Record:
        r = records.get(team.key())
        if r is None:
            r = records[team.key()] = Record(team, born=gen, origin=origin)
        return r

    population: list[Record] = []
    for s in seeds:
        if not sampler.is_legal(s):
            population.append(add(s, 0, "seed"))
        else:
            log(f"seed {s.name!r} skipped: {sampler.is_legal(s)[:2]}")
    seed_recs = list(population)
    tries = 0
    while sc.seed_mutants and seed_recs and len(population) < sc.population and tries < sc.population * 20:
        tries += 1
        parent = rng.choice(seed_recs)
        try:
            child, desc = sampler.mutate(parent.team, rng, name=f"g0-m{len(population)}")
        except GenerationError:
            continue
        if child.key() not in records:
            population.append(add(child, 0, f"seed mutant {desc} of {parent.team.name}"))
    while len(population) < sc.population:
        population.append(add(sampler.sample(rng, name=f"g0-{len(population)}"), 0, "init"))

    history: list[dict] = []
    search_games = 0
    failed_jobs = 0
    start_gen = 1
    ckpt_path = run_dir / "checkpoint.pkl" if run_dir else None
    ckey = checkpoint_key(cfg, sc, seeds)
    if run_dir:
        run_dir.mkdir(parents=True, exist_ok=True)
    state = load_checkpoint(ckpt_path, ckey) if ckpt_path else None
    if state:
        records = state["records"]
        population = [records[k] for k in state["population"]]
        rng.setstate(state["rng"])
        stream.rng.setstate(state["stream_rng"])
        stream.exclude, stream.drawn, stream.counts = state["stream_exclude"], state["stream_drawn"], state["stream_counts"]
        history, search_games, failed_jobs = state["history"], state["search_games"], state["failed_jobs"]
        start_gen = state["generation"] + 1
        if after_generation and state.get("ext_done", state["generation"]) < state["generation"]:
            log(f"generation {state['generation']}: its check did not finish, running it again")
            after_generation(state["generation"], population, records, log)
            state["ext_done"] = state["generation"]
            save_checkpoint(ckpt_path, state)
        log(f"resumed from {ckpt_path}: generations 1-{state['generation']} are done ({search_games:,} games), "
            f"continuing at {start_gen}" if start_gen <= sc.generations else
            f"resumed from {ckpt_path}: all {sc.generations} generations done, going to the held-out evaluation")
    with ProcessBattlePool(spec, workers=sc.workers, pairs=sc.pairs, policy=sc.our_policy, opponent_policy=sc.policy,
                           seed=sc.seed) as bp:
        for gen in range(start_gen, sc.generations + 1):
            t_gen = time.perf_counter()
            children: list[Record] = []
            tries = 0
            while len(children) < sc.offspring and tries < sc.offspring * 5:
                tries += 1
                parent = max(rng.sample(population, min(sc.tournament, len(population))), key=lambda r: r.score)
                dead = dead_slots(parent.team, parent.brought, parent.games, sc.dead_slot_threshold)
                try:
                    rare = rare_items(parent.team, getattr(parent, "fired", {}), parent.brought, dex, sc.item_threshold) if sc.item_threshold else []
                    if rare and not dead and rng.random() < sc.item_focus:
                        child, desc = sampler.mutate(parent.team, rng, kind="item", name=f"g{gen}-{len(children)}", targets=rare)
                        op = f"mutate rare item {desc}"
                    elif dead and rng.random() < sc.dead_slot_focus:
                        child, desc = sampler.mutate(parent.team, rng, kind=rng.choice(("member",) * 4 + ("item", "move")),
                                                     name=f"g{gen}-{len(children)}", targets=dead)
                        op = f"mutate dead slot {desc}"
                    elif rng.random() < sc.neighbor_share:
                        child, op = sampler.neighbor(parent.team, rng, name=f"g{gen}-{len(children)}"), "neighbor"
                    else:
                        child, desc = sampler.mutate(parent.team, rng, name=f"g{gen}-{len(children)}")
                        op = "mutate " + desc
                except GenerationError:
                    continue
                if child.key() in records:
                    continue
                children.append(add(child, gen, f"{op} of {parent.team.name}"))
            immigrants = [add(sampler.sample(rng, name=f"g{gen}-imm{i}"), gen, "immigrant")
                          for i in range(sc.immigrants)]
            survivors = list({r.team.key(): r for r in population + children + immigrants}.values())
            rounds = []
            while True:
                opps = stream.draw(sc.opponents_per_round)
                jobs = [Job(r.team, o, sc.games, r.team.key()) for r in survivors for o in opps]
                for res in bp.run(jobs):
                    if res.games == 0:
                        failed_jobs += 1          # battles that failed twice: excluded, not counted as losses
                        continue
                    rec = records[res.tag]
                    rec.wins += res.wins + 0.5 * res.ties
                    rec.games += res.games
                    for sp, n in res.brought.items():
                        rec.brought[sp] = rec.brought.get(sp, 0) + n
                    if not hasattr(rec, "fired"):
                        rec.fired = {}
                    for sp, n in getattr(res, "fired", {}).items():
                        rec.fired[sp] = rec.fired.get(sp, 0) + n
                search_games += len(jobs) * sc.games
                for rec in survivors:
                    rec.penalty = dead_member_penalty(rec, sc)
                rounds.append(len(survivors))
                survivors.sort(key=lambda r: -r.score)
                if len(survivors) <= sc.population:
                    break
                survivors = diverse_select(survivors, max(sc.population, math.ceil(len(survivors) / sc.eta)),
                                           overlap=sc.diversity_overlap, penalty=sc.diversity_penalty)
            population = survivors[:sc.population]
            best = population[0]
            species = {s.species for r in population for s in r.team.sets}
            h = {"generation": gen, "rounds": rounds, "best": best.team.name, "best_score": round(best.score, 3),
                 "best_games": best.games, "mean_score": round(sum(r.score for r in population) / len(population), 3),
                 "new_in_population": sum(r.born == gen for r in population), "distinct_species": len(species),
                 "cores": len(clusters([r.team for r in population], sc.diversity_overlap)),
                 "games": search_games, "failed_jobs": failed_jobs,
                 "seconds": round(time.perf_counter() - t_gen, 1)}
            history.append(h)
            log(f"gen {gen}: rounds {rounds} | best {best.team.name} {best.score:.3f} over {best.games} games | "
                f"mean {h['mean_score']:.3f} | {h['new_in_population']} new | {len(species)} species, "
                f"{h['cores']} cores | "
                f"{h['seconds']}s" + (f" | {failed_jobs} failed jobs so far" if failed_jobs else ""))
            def ckpt(ext_done):
                if ckpt_path:
                    save_checkpoint(ckpt_path, {"key": ckey, "generation": gen, "records": records,
                                                "population": [r.team.key() for r in population], "rng": rng.getstate(),
                                                "stream_rng": stream.rng.getstate(), "stream_exclude": stream.exclude,
                                                "stream_drawn": stream.drawn, "stream_counts": stream.counts,
                                                "history": history, "search_games": search_games,
                                                "failed_jobs": failed_jobs, "ext_done": ext_done})
            ckpt(gen if after_generation is None else gen - 1)
            if after_generation:
                after_generation(gen, population, records, log)
                ckpt(gen)

        # finalists: best by score among teams with a meaningful number of games
        min_games = sc.opponents_per_round * sc.games * 2
        ranked = sorted((r for r in records.values() if r.games >= min_games), key=lambda r: -r.score)
        chosen = diverse_select(ranked, sc.final_top, overlap=sc.diversity_overlap, penalty=sc.diversity_penalty,
                                hard=sc.distinct_finalists)
        finalists = [r.team for r in chosen]
        if sc.distinct_finalists or sc.diversity_penalty > 0:
            groups = clusters(finalists, sc.diversity_overlap)
            log(f"finalists: {len(groups)} distinct cores among {len(finalists)} "
                f"(share >= {sc.diversity_overlap} species = same core)")
        named = [Team(t.sets, name=f"Top {i + 1} ({t.name})", format=spec.sim_format, folder="Search")
                 for i, t in enumerate(finalists)]
        if sc.heldout_games > 0:
            log(f"held-out evaluation: {len(named)} finalists + {len(baselines)} baselines x "
                f"{sc.heldout_opponents} opponents x {sc.heldout_games} games")
            evals, new = batch_evaluate(bp, named + list(baselines), heldout.teams, sc.heldout_games,
                                        spec.sim_format, policy_id, cache)
        else:
            log("held-out evaluation skipped (heldout_games = 0)")
            evals, new = [], 0
    notes = []
    for nt, orig in zip(named, finalists):
        rec = records[orig.key()]
        rates = bring_rates(nt, rec.brought, rec.games)
        fired = getattr(rec, "fired", {})
        notes.append({"team": nt.name, "games": rec.games, "bring_rate": {k: round(v, 3) for k, v in rates.items()},
                      "dead_members": [k for k, v in rates.items() if rec.games and v < sc.dead_member_rate],
                      "item_fire_rate": {s.species: (round(fired.get(to_id(s.species), 0) / rec.brought[to_id(s.species)], 3)
                                                     if observable(s.item, dex) and rec.brought.get(to_id(s.species)) else None)
                                         for s in nt.sets},
                      "unusable_items": [list(x) for x in unusable_items(nt, dex)]})
    result = SearchResult(evals[:len(named)] if evals else [], evals[len(named):] if evals else [], history, search_games, new,
                          time.perf_counter() - t_start, records, notes)
    if run_dir:
        save_run(run_dir, cfg, sc, result)
    return result


THROUGHPUT_FILE = showdown.CACHE_DIR / "throughput.json"


def measured_throughput(default: float = 80.0) -> tuple[float, bool]:
    """Battles/s from the last run (True) or a default guess (False)."""
    try:
        return float(json.loads(THROUGHPUT_FILE.read_text())["battles_per_second"]), True
    except (OSError, ValueError, KeyError):
        return default, False


def record_throughput(games: int, seconds: float) -> None:
    if games and seconds > 0:
        THROUGHPUT_FILE.write_text(json.dumps({"battles_per_second": round(games / seconds, 1)}))


def estimate(sc: SearchConfig, n_baselines: int, ablate: int, exploit: int,
             selection_opponents: int = 40, n_alts: int = 10, robust_opponents: int = 60,
             robust_variants: int = 4) -> dict:
    search = sc.generations * sc.games_per_generation()
    heldout = (sc.final_top + n_baselines) * sc.heldout_games_per_team()
    abl = ablate * 6 * (n_alts * selection_opponents + sc.heldout_games_per_team())
    expl = exploit_games(exploit + n_baselines, robust_opponents, robust_variants) if exploit else 0
    rate, measured = measured_throughput()
    total = search + heldout + abl + expl
    return {"search": search, "heldout": heldout, "ablation": abl, "exploit_check": expl, "total": total,
            "battles_per_second": rate, "measured": measured, "minutes": total / rate / 60}


def exploit_games(teams: int, opponents: int, variants: int, games: int = 2) -> int:
    return teams * opponents * games * (variants + 1)


def save_run(run_dir: Path, cfg: RunConfig, sc: SearchConfig, result: SearchResult) -> None:
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "search_config.json").write_text(json.dumps(asdict(sc), indent=2), encoding="utf-8")
    (run_dir / "run_config.txt").write_text(repr(cfg), encoding="utf-8")
    (run_dir / "stats_source.json").write_text(json.dumps(stats_record(cfg.spec), indent=2), encoding="utf-8")
    (run_dir / "history.json").write_text(json.dumps(result.history, indent=2), encoding="utf-8")
    (run_dir / "finalists.txt").write_text(format_team_file([e.team for e in result.finalists]), encoding="utf-8")
    rows = [{"team": e.team.name, "heldout_rate": round(e.rate, 4), "ci": [round(x, 4) for x in e.ci],
             "games": e.games, "kind": kind}
            for kind, es in (("finalist", result.finalists), ("baseline", result.baselines)) for e in es]
    (run_dir / "heldout.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    (run_dir / "finalist_notes.json").write_text(json.dumps(result.notes, indent=2), encoding="utf-8")
