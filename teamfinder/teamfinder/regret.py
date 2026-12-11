"""Lead regret: how much a team loses to the bring and lead our policy picks, per opponent.

For one of our teams and a Battle Lab opponent the options are every bring of 4 and lead pair: C(6,4) x C(4,2) = 90. Regret is
(win rate of the best option) - (win rate of the option our policy picked). "Forgiveness" is how spread out the options' win rates are
(a flat spread: the team wins whatever is brought; a wide one: the preview matters).

Cost control (per team, 12 opponents): successive halving with common random numbers (every option sees the same game seeds).
  stage 1: all 90 options x 10 games (games 0-10)                      = 10,800 games
  stage 2: the 10 best of stage 1 + the policy's pick x 50 more games   =  6,600 games (games 10-60)
  stage 3: the 3 best of stages 1+2 + the pick x 100 fresh games       =  4,800 games (games 60-160)
About 22,200 games per team.  Selection bias: the "best" option is chosen on stages 1-2 and *re-measured* on the fresh games of
stage 3, together with the pick, so the regret is not inflated by taking a maximum of noisy rates; it is a lower bound on the true
regret (the true best option may not be among those kept). Stage-1 spread is corrected for binomial noise.

Our side plays search-d1 with the preview forced (`search-d1-forced`); the opponent is `search-d1-labopp` (the lab's lineups).
Everything is resumable (JSONL, one row per cell) and sharded by cell (`--shard I/N`)."""

from __future__ import annotations

import asyncio
import itertools
import json
import math
import time
from pathlib import Path

from . import shards, showdown
from .battle import make_policy
from .evaluate import Evaluator, OpponentPool

STAGES = {1: (0, 10), 2: (10, 60), 3: (60, 160)}
KEEP = {2: 10, 3: 3}
OPP_POLICY = "search-d1-labopp"


def options(names: list[str]) -> list[tuple[tuple[str, ...], tuple[str, ...]]]:
    """Every (leads, backs): bring 4 of the names, 2 of them lead."""
    out = []
    for bring in itertools.combinations(names, 4):
        for lead in itertools.combinations(bring, 2):
            out.append((lead, tuple(x for x in bring if x not in lead)))
    return out


def okey(o) -> str:
    return ",".join(o[0]) + "|" + ",".join(o[1])


def parse_okey(k: str):
    a, b = k.split("|")
    return tuple(a.split(",")), tuple(b.split(","))


def slug(name: str) -> str:
    return "".join(c if c.isalnum() else "-" for c in name).strip("-")


# ------------------------------------------------------------------------------------------------- files
def _path(out: Path, team: str, stage: int, shard: tuple[int, int]) -> Path:
    return out / slug(team) / f"stage{stage}-shard-{shard[0]}of{shard[1]}.jsonl"


def read_rows(out: Path, team: str, stage: int) -> list[dict]:
    rows = []
    for f in sorted((out / slug(team)).glob(f"stage{stage}-shard-*.jsonl")):
        for line in f.read_text(encoding="utf-8").splitlines()[1:]:
            rows.append(json.loads(line))
    return rows


def rates(rows: list[dict]) -> dict[tuple[str, int], list[int]]:
    """(option key, opponent) -> [wins, games]."""
    acc: dict[tuple[str, int], list[int]] = {}
    for r in rows:
        a = acc.setdefault((r["opt"], r["opp"]), [0, 0])
        a[0] += r["w"] + 0.5 * r["t"]
        a[1] += r["w"] + r["l"] + r["t"]
    return acc


def picks_path(out: Path, team: str) -> Path:
    return out / slug(team) / "picks.json"


# ------------------------------------------------------------------------------------------------- selection
def survivors(out: Path, team: str, stage: int, n_opps: int, all_keys: list[str]) -> dict[int, list[str]]:
    """Options to play in `stage` per opponent: stage 1 all; later the best of the earlier stages plus the policy's pick."""
    if stage == 1:
        return {o: list(all_keys) for o in range(n_opps)}
    picks = json.loads(picks_path(out, team).read_text(encoding="utf-8"))
    pooled = rates([r for s in range(1, stage) for r in read_rows(out, team, s)])
    res = {}
    for o in range(n_opps):
        ranked = sorted(all_keys, key=lambda k: (-(pooled[(k, o)][0] / max(pooled[(k, o)][1], 1)) if (k, o) in pooled else 1, k))
        # only options that played the whole previous stage compete: a 10-game stage-1 rate must not crowd out a 60-game one
        full = STAGES[stage - 1][1]
        keep = [k for k in ranked if (k, o) in pooled and pooled[(k, o)][1] >= full][:KEEP[stage]]
        pk = picks[str(o)]
        if pk not in keep:
            keep.append(pk)
        res[o] = keep
    return res


def cells_for(stage: int, surv: dict[int, list[str]], shard: tuple[int, int]) -> list[tuple[str, int, int, int]]:
    lo, hi = STAGES[stage]
    cells = [(k, o, lo, hi) for o in sorted(surv) for k in surv[o]]
    i, n = shard
    return [c for j, c in enumerate(cells) if j % n == i - 1]


def game_cost(n_opps: int = 12, n_options: int = 90) -> dict[str, int]:
    s1 = n_options * n_opps * (STAGES[1][1] - STAGES[1][0])
    s2 = (KEEP[2] + 1) * n_opps * (STAGES[2][1] - STAGES[2][0])
    s3 = (KEEP[3] + 1) * n_opps * (STAGES[3][1] - STAGES[3][0])
    return {"stage1": s1, "stage2": s2, "stage3": s3, "total": s1 + s2 + s3}


# ------------------------------------------------------------------------------------------------- play
def policy_picks(spec, ctx, team, opponents, policy: str = "search-d1", opponent_policy: str = OPP_POLICY) -> dict[int, str]:
    """The option our policy picks at preview against each opponent (read from one real game each)."""
    from . import battle as battle_mod
    from .exploitcheck import collect_logs
    seen: list = []
    orig = battle_mod.preview_order

    def spy(b, order):
        seen.append(([p.species for p in b.team.values()], [i - 1 for i in order]))
        return orig(b, order)
    battle_mod.preview_order = spy
    try:
        out = {}
        mine = [s.species for s in team.sets]
        for o, opp in enumerate(opponents):
            seen.clear()
            collect_logs(spec, ctx, team, [opp], games=1, seed=33, policy=policy, opponent_policy=opponent_policy)
            for species, order in seen:                       # our side is the preview whose six match our team
                if not _is_ours(species, mine):
                    continue
                names = [next((m for m in mine if _same_species(m, species[i])), None) for i in order]
                if all(names) and len(set(names)) == 4:
                    srt = lambda pair: tuple(sorted(pair, key=mine.index))     # the same order as options()
                    out[o] = okey((srt(names[:2]), srt(names[2:])))
                    break
        return out
    finally:
        battle_mod.preview_order = orig


def _same_species(lab: str, species: str) -> bool:
    from .bot.lablineup import _same
    return _same(lab, species)


def _is_ours(species: list[str], mine: list[str]) -> bool:
    uniq = list(dict.fromkeys(species))
    return len(uniq) == len(mine) and all(any(_same_species(m, s) for s in uniq) for m in mine)


def run_stage(spec, ctx, team, team_name: str, opponents, *, stage: int, shard: tuple[int, int], out: Path, crn: int = 1,
              concurrency: int = 8, budget_minutes: float | None = None, log=print) -> tuple[Path, int]:
    names = [s.species for s in team.sets]
    all_keys = [okey(o) for o in options(names)]
    surv = survivors(out, team_name, stage, len(opponents), all_keys)
    cells = cells_for(stage, surv, shard)
    path = _path(out, team_name, stage, shard)
    path.parent.mkdir(parents=True, exist_ok=True)
    meta = {"kind": "lead-regret", "stage": stage, "team": team_name, "crn": crn, "opponent_policy": OPP_POLICY,
            "games": STAGES[stage], **{k: v for k, v in shards.git_state().items() if k in ("commit", "dirty")}}
    done = set()
    if path.exists():
        lines = path.read_text(encoding="utf-8").splitlines()
        old = json.loads(lines[0])
        if (old["commit"], old["dirty"], old["crn"]) != (meta["commit"], meta["dirty"], crn):
            raise shards.ShardError(f"{path} was written by a different commit/working tree; move it away")
        done = {(r["opt"], r["opp"], r["lo"], r["hi"]) for r in map(json.loads, lines[1:])}
    else:
        path.write_text(json.dumps(meta) + "\n", encoding="utf-8")
    todo = [c for c in cells if c not in done]
    log(f"stage {stage} shard {shard[0]}/{shard[1]}: {len(cells)} cells, {len(cells) - len(todo)} done, {len(todo)} to play -> {path}")
    if not todo:
        return path, 0
    showdown.ensure_server()

    async def go() -> int:
        ev = Evaluator(spec, ctx, OpponentPool([], seed=0), policy="search-d1-forced", opponent_policy=OPP_POLICY,
                       games_per_opponent=STAGES[stage][1], concurrency=concurrency, sheets="open", crn=crn)
        runner = await ev._get_runner()
        runner.check_teams(team)
        pol = runner.player_a.policy
        t0 = time.perf_counter()
        left = len(todo)
        for k, (key, o, lo, hi) in enumerate(todo):
            if budget_minutes and (time.perf_counter() - t0) / 60 >= budget_minutes:
                log(f"time budget reached; {left} cells left")
                return left
            pol.force = parse_okey(key)[0] + parse_okey(key)[1]
            m = await runner.play(team, opponents[o], hi - lo, timeout=60 + ev.seconds_per_game * (hi - lo), crn=crn, first_game=lo)
            row = {"opt": key, "opp": o, "lo": lo, "hi": hi, "w": m.wins_a, "l": m.wins_b, "t": m.ties}
            with path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(row) + "\n")
            left -= 1
            if (k + 1) % 50 == 0:
                log(f"  {k + 1}/{len(todo)} cells ({time.perf_counter() - t0:.0f}s)")
        return left
    return path, asyncio.run(go())


# ------------------------------------------------------------------------------------------------- report
def wilson_diff(w1, n1, w2, n2) -> tuple[float, float, float]:
    """Difference p1 - p2 of two independent rates and its 95% half-width (normal approximation)."""
    p1, p2 = w1 / n1, w2 / n2
    se = math.sqrt(p1 * (1 - p1) / n1 + p2 * (1 - p2) / n2)
    return p1 - p2, 1.96 * se, se


def analyse(out: Path, team: str, opp_names: list[str]) -> dict:
    """Regret and forgiveness per opponent and overall, plus the best bring+lead found per opponent."""
    picks = json.loads(picks_path(out, team).read_text(encoding="utf-8"))
    r1, r2, r3 = (rates(read_rows(out, team, s)) for s in (1, 2, 3))
    pooled12 = rates(read_rows(out, team, 1) + read_rows(out, team, 2))
    res = {"team": team, "opponents": {}, "cost": game_cost(len(opp_names))}
    reg, spread, rate_pick = [], [], []
    for o, oname in enumerate(opp_names):
        keys = [k for (k, oo) in r1 if oo == o]
        p1 = [r1[(k, o)][0] / r1[(k, o)][1] for k in keys if r1[(k, o)][1]]
        n1 = STAGES[1][1] - STAGES[1][0]
        mean = sum(p1) / len(p1)
        obs_var = sum((p - mean) ** 2 for p in p1) / (len(p1) - 1)
        noise = sum(p * (1 - p) / n1 for p in p1) / len(p1)
        sd = math.sqrt(max(0.0, obs_var - noise))
        cand = [(k, v) for (k, oo), v in pooled12.items() if oo == o and v[1] >= 60]
        best12 = max(cand, key=lambda kv: (kv[1][0] / kv[1][1], kv[0]))[0] if cand else picks[str(o)]
        pk = picks[str(o)]
        b3, p3 = r3.get((best12, o)), r3.get((pk, o))
        entry = {"opponent": oname, "pick": pk, "best": best12, "forgiveness_sd": round(100 * sd, 1),
                 "all_options_mean": round(100 * mean, 1)}
        if b3 and p3 and b3[1] and p3[1]:
            d, hw, _ = wilson_diff(b3[0], b3[1], p3[0], p3[1])
            entry.update({"best_rate": round(100 * b3[0] / b3[1], 1), "pick_rate": round(100 * p3[0] / p3[1], 1),
                          "regret": round(100 * d, 1), "regret_halfwidth": round(100 * hw, 1)})
            reg.append(d)
            rate_pick.append(p3[0] / p3[1])
        spread.append(sd)
        res["opponents"][oname] = entry
    if reg:
        n = len(reg)
        res["mean_regret"] = round(100 * sum(reg) / n, 1)
        # opponents are independent samples; each regret has se ~ hw/1.96
        ses = [e["regret_halfwidth"] / 1.96 for e in res["opponents"].values() if "regret" in e]
        res["mean_regret_halfwidth"] = round(1.96 * math.sqrt(sum(s * s for s in ses)) / n, 1)
        res["forgiveness_sd"] = round(100 * sum(spread) / len(spread), 1)
        res["pick_rate_mean"] = round(100 * sum(rate_pick) / n, 1)
    return res


def table_lines(results: list[dict]) -> list[str]:
    lines = ["lead regret (information and tiebreak, not a ranking factor): regret = best bring+lead - policy's pick, fresh games; "
             "forgiveness = SD of option win rates (lower = more forgiving)"]
    for r in results:
        if "mean_regret" in r:
            lines.append(f"  {r['team']}: regret {r['mean_regret']:+.1f} +/- {r['mean_regret_halfwidth']:.1f}  "
                         f"forgiveness SD {r['forgiveness_sd']:.1f}  (pick wins {r['pick_rate_mean']:.1f}% in the confirmation games)")
    return lines


def guide(out: Path, team: str, opp_names: list[str], top: int = 3) -> list[dict]:
    """Team-preview guide: per opponent the `top` bring+lead options by pooled win rate over all stages (options with the
    most games only), with the games behind each rate and the policy's own pick for comparison. Selected on the same games
    it reports, so the rates are optimistic; read the order among close options as a tie."""
    picks = json.loads(picks_path(out, team).read_text(encoding="utf-8"))
    pooled = rates([r for s in (1, 2, 3) for r in read_rows(out, team, s)])
    rows = []
    for o, name in enumerate(opp_names):
        cells = [(k, v) for (k, oo), v in pooled.items() if oo == o]
        deep = max((v[1] for _, v in cells), default=0)
        best = sorted((c for c in cells if c[1][1] >= 0.5 * deep), key=lambda kv: -kv[1][0] / kv[1][1])[:top]
        pk = picks[str(o)]
        pv = pooled.get((pk, o))
        rows.append({"opponent": name,
                     "options": [{"lead": k.split("|")[0], "back": k.split("|")[1], "wins": v[0], "games": v[1],
                                  "rate": round(100 * v[0] / v[1], 1)} for k, v in best],
                     "pick": {"lead": pk.split("|")[0], "back": pk.split("|")[1],
                              "rate": round(100 * pv[0] / pv[1], 1) if pv else None, "games": pv[1] if pv else 0}})
    return rows


def guide_lines(team: str, rows: list[dict]) -> list[str]:
    lines = [f"### {team}", "", "| opponent | best bring (lead pair / back pair) | next | our scorer's pick |", "| --- | --- | --- | --- |"]
    fmt = lambda o: f"{o['lead'].replace(',', ' + ')} / {o['back'].replace(',', ' + ')} ({o['rate']:.0f}%, n={o['games']})"
    for r in rows:
        opts = r["options"]
        pk = r["pick"]
        lines.append(f"| {r['opponent']} | {fmt(opts[0])} | " + "<br>".join(fmt(o) for o in opts[1:]) + " | "
                     + (fmt(pk) if pk["rate"] is not None else f"{pk['lead']} / {pk['back']}") + " |")
    return lines
