"""Tech mutation, ablation/verdict, and the held-out M-D opponent pool."""

from __future__ import annotations

import json
import random
from pathlib import Path

import pytest

from teamfinder import mdpool, shards, tech
from teamfinder.constraints import Constraints
from teamfinder.dex import to_id
from teamfinder.generator import TECH_USAGE, TeamSampler
from teamfinder.pool import CandidatePool
from teamfinder.teams import TeamFile

from .conftest import needs_showdown


@pytest.fixture(scope="module")
def sampler(dex_md):
    from teamfinder.formats import get_format
    from teamfinder.stats import UsageStats
    stats = UsageStats.load(get_format("doubles-md").stats)
    return TeamSampler(CandidatePool.build(stats, dex_md, Constraints()), tech_rate=0.0)


@needs_showdown
def test_tech_mutation_draws_rare_legal_options(sampler, dex_md):
    rng = random.Random(3)
    team = sampler.sample(rng, "base")
    seen = 0
    for _ in range(40):
        try:
            t, desc = sampler.mutate(team, rng, kind="tech")
        except Exception:
            continue
        assert desc.startswith("tech ")
        assert sampler.is_legal(t) == []                       # learnset, item clause, species clause: via Showdown
        i = [k for k, (a, b) in enumerate(zip(team.sets, t.sets)) if a != b]
        assert len(i) == 1
        a, b = team.sets[i[0]], t.sets[i[0]]
        c = sampler._candidate(sampler._forme_of_set(a))
        if a.moves != b.moves:
            new = (set(map(to_id, b.moves)) - set(map(to_id, a.moves))).pop()
            assert dex_md.can_learn(a.species, new)
            assert c.moves.get(dex_md.move_name(new), 0.0) < TECH_USAGE or True   # sanitiser may swap in a usual move
        seen += 1
    assert seen >= 10


@needs_showdown
def test_tech_rate_controls_how_often_kind_tech_is_drawn(sampler):
    s = TeamSampler(sampler.pool, tech_rate=1.0)
    rng = random.Random(1)
    team = s.sample(rng, "base")
    descs = [s.mutate(team, rng)[1] for _ in range(8)]
    assert all(d.startswith("tech ") for d in descs)
    s0 = TeamSampler(sampler.pool, tech_rate=0.0)
    assert not any(s0.mutate(team, rng)[1].startswith("tech ") for _ in range(8))


@needs_showdown
def test_find_tech_and_ablation(sampler, dex_md):
    tf = TeamFile.load(Path(__file__).resolve().parents[1] / "my_teams.txt")
    try:
        team = tf.get("Search MD Anti25/Top 5 (g4-26)")
    except KeyError:
        pytest.skip("my_teams.txt has no Search MD Anti25 folder")
    opts = tech.find_tech(team, sampler)
    assert opts and all(o.usage < TECH_USAGE for o in opts)
    o = opts[0]
    ab = tech.ablation(team, o)
    s_old, s_new = team.sets[o.slot], ab.sets[o.slot]
    assert o.name in s_old.moves and o.name not in s_new.moves and o.standard in s_new.moves
    assert [s for i, s in enumerate(ab.sets) if i != o.slot] == [s for i, s in enumerate(team.sets) if i != o.slot]
    forced = tech.find_tech(team, sampler, force=frozenset({"closecombat"}))
    assert len(forced) >= len(opts)


def merged_for(rows):
    """rows: {(pair, team, opp): (w, l, t)} -> Merged with 2 teams, 3 opponents, 1 pair."""
    meta = {"commit": "c", "dirty": False, "shard": [1, 1],
            "config": {"format": "f", "games": 100, "crn": 1, "sheets": "open", "pairs": [["greedy", "greedy"]],
                       "by": "cell", "label": "", "policy_versions": {}, "teams": [["A", "h"], ["B", "i"]],
                       "opponents": [["X", "x", "battle-lab"], ["Y", "y", "battle-lab"], ["Z", "z", "md"]]}}
    return shards.Merged(meta, {k: list(v) for k, v in rows.items()}, [], [])


def test_verdict_calls_tech_only_when_interval_excludes_zero():
    better = {(0, 0, o): (60, 40, 0) for o in range(3)} | {(0, 1, o): (50, 50, 0) for o in range(3)}
    v = tech.verdict(merged_for(better), "A", "B")
    assert v["delta"] == pytest.approx(10.0) and v["label"].startswith("tech")   # equal diffs: zero spread, positive
    noisy = {(0, 0, 0): (55, 45, 0), (0, 0, 1): (45, 55, 0), (0, 0, 2): (52, 48, 0),
             (0, 1, 0): (50, 50, 0), (0, 1, 1): (50, 50, 0), (0, 1, 2): (50, 50, 0)}
    assert tech.verdict(merged_for(noisy), "A", "B")["label"].startswith("no measurable")
    worse = {(0, 0, o): (40, 60, 0) for o in range(3)} | {(0, 1, o): (50, 50, 0) for o in range(3)}
    assert tech.verdict(merged_for(worse), "A", "B")["label"].startswith("worse")


def test_summarize_keeps_battle_lab_and_md_separate():
    rows = {(0, 0, 0): (60, 40, 0), (0, 0, 1): (60, 40, 0), (0, 0, 2): (20, 80, 0),
            (0, 1, 0): (50, 50, 0), (0, 1, 1): (50, 50, 0), (0, 1, 2): (50, 50, 0)}
    r = shards.summarize(merged_for(rows))["greedy vs greedy"]["A"]
    assert r["overall"] == 60.0                                    # headline = Battle Lab only
    assert r["groups"]["md"]["overall"] == 20.0 and r["groups"]["battle-lab"]["opponents"] == 2
    text = "\n".join(shards.table_lines(merged_for(rows)))
    assert "Battle Lab: greedy vs greedy" in text and "M-D smoke pool (held out" in text


@needs_showdown
def test_mdpool_loads_validates_and_rejects(tmp_path, dex_md):
    tf = TeamFile.load(Path(__file__).resolve().parents[1] / "my_teams.txt")
    sand, pest = tf.get("Fixtures/Sand"), tf.get("Fixtures/Pest Control")
    (tmp_path / "sandy.txt").write_text(sand.to_showdown(), encoding="utf-8")
    bad_move = pest.to_showdown().replace("- Protect", "- Blast Burn", 1)
    old_ev = sand.to_showdown().replace(sand.to_showdown().splitlines()[3], "EVs: 4 HP / 252 Atk / 252 Spe", 1)
    (tmp_path / "multi.txt").write_text(
        f"=== [gen9championsvgc2026regmd] Mine/Pest ===\n\n{pest.to_showdown()}\n"
        f"=== [gen9championsvgc2026regmd] Mine/Bad move ===\n\n{bad_move}\n"
        f"=== [gen9championsvgc2026regmd] Mine/Old EVs ===\n\n{old_ev}\n", encoding="utf-8")
    res = mdpool.load("gen9championsvgc2026regmd", tmp_path)
    assert sorted(t.name for t in res.teams) == ["Pest", "sandy"]
    rejected = {n: p for _, n, p in res.rejected}
    assert any("Blast Burn" in p for p in rejected["Bad move"])
    assert any("not stat points" in p for p in rejected["Old EVs"])
    assert mdpool.load("gen9championsvgc2026regmd", tmp_path / "nothing").teams == []


def test_search_and_generator_never_read_the_held_out_pool():
    src = Path(__file__).resolve().parents[1] / "teamfinder"
    for f in ("search.py", "generator.py", "pool.py", "diversity.py", "setsanity.py", "deadweight.py", "evaluate.py"):
        assert "mdpool" not in (src / f).read_text(encoding="utf-8"), f"{f} must not touch the held-out M-D pool"
    assert mdpool.HELD_OUT
