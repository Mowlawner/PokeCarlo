"""Shard slicing and merge checks (synthetic shard files, no Showdown)."""

from __future__ import annotations

import json

import pytest

from teamfinder import shards


def test_parse_shard():
    assert shards.parse_shard("2/3") == (2, 3)
    for bad in ("0/3", "4/3", "x", "1-2"):
        with pytest.raises(shards.ShardError):
            shards.parse_shard(bad)


@pytest.mark.parametrize("by", ["cell", "team", "opponent", "pair", "games"])
def test_shards_partition_the_grid_exactly(by):
    n = 3
    seen = {}
    for i in range(1, n + 1):
        for c in shards.shard_cells(2, 4, 5, 10, (i, n), by):
            for g in range(c.lo, c.hi):
                key = (c.pair, c.team, c.opp, g)
                assert key not in seen, f"{key} in two shards"
                seen[key] = i
    assert len(seen) == 2 * 4 * 5 * 10


def write(path, meta, rows):
    path.write_text("\n".join(json.dumps(x) for x in [meta, *rows]) + "\n", encoding="utf-8")


def meta(shard, n, commit="abc", dirty=False, games=10, crn=1):
    return {"kind": "eval-shard", "version": 1, "commit": commit, "dirty": dirty, "shard": [shard, n],
            "config": {"format": "f", "games": games, "crn": crn, "sheets": "open", "pairs": [["greedy", "greedy"]],
                       "by": "cell", "label": "", "policy_versions": {"greedy": "g-1"},
                       "teams": [["A", "ha"], ["B", "hb"]], "opponents": [["X", "hx"], ["Y", "hy"]]}}


def rows_for(shard, n):
    return [{"pair": 0, "team": c.team, "opp": c.opp, "lo": c.lo, "hi": c.hi, "w": 6, "l": 4, "t": 0}
            for c in shards.shard_cells(1, 2, 2, 10, (shard, n), "cell")]


def test_merge_complete(tmp_path):
    for i in (1, 2):
        write(tmp_path / f"s{i}.jsonl", meta(i, 2), rows_for(i, 2))
    m = shards.merge_files([tmp_path / "s1.jsonl", tmp_path / "s2.jsonl"])
    assert m.ok and sum(c[0] for c in m.cells.values()) == 24
    assert shards.summarize(m)["greedy vs greedy"]["A"]["overall"] == 60.0


def test_merge_refuses_mixed_commits_and_configs(tmp_path):
    write(tmp_path / "a.jsonl", meta(1, 2), rows_for(1, 2))
    write(tmp_path / "b.jsonl", meta(2, 2, commit="def"), rows_for(2, 2))
    with pytest.raises(shards.ShardError, match="commit"):
        shards.merge_files([tmp_path / "a.jsonl", tmp_path / "b.jsonl"])
    write(tmp_path / "b.jsonl", meta(2, 2, crn=2), rows_for(2, 2))
    with pytest.raises(shards.ShardError, match="config"):
        shards.merge_files([tmp_path / "a.jsonl", tmp_path / "b.jsonl"])


def test_merge_reports_missing_duplicate_and_unfinished(tmp_path):
    write(tmp_path / "a.jsonl", meta(1, 3), rows_for(1, 3))
    m = shards.merge_files([tmp_path / "a.jsonl"])
    assert not m.ok and any("missing shard(s): 2/3, 3/3" in p for p in m.problems)
    write(tmp_path / "a2.jsonl", meta(1, 3), rows_for(1, 3))
    m = shards.merge_files([tmp_path / "a.jsonl", tmp_path / "a2.jsonl"])
    assert any("duplicate shard 1/3" in p for p in m.problems)
    write(tmp_path / "u.jsonl", meta(1, 1), rows_for(1, 1)[:-1])       # killed run: last cell missing
    m = shards.merge_files([tmp_path / "u.jsonl"])
    assert any("1 of 4 cells are incomplete" in p for p in m.problems)


def test_dirty_trees_are_refused_unless_allowed(tmp_path):
    write(tmp_path / "d.jsonl", meta(1, 1, dirty=True), rows_for(1, 1))
    with pytest.raises(shards.ShardError, match="modified working tree"):
        shards.merge_files([tmp_path / "d.jsonl"])
    assert shards.merge_files([tmp_path / "d.jsonl"], allow_dirty=True).ok
