import json

from teamfinder import pkmnteams as P
from teamfinder.teams import parse_team


def _pools():
    return json.loads(P.POOLS_JSON.read_text())


def test_pools_frozen_and_consistent():
    teams = P.load_teams(); pools = _pools()
    assert set(pools) == {"doubles-md", "doubles-mc", "singles-md"}
    for name, p in pools.items():
        ids = p["held_out_ids"]
        assert ids == sorted(ids) and len(set(ids)) == len(ids) == p["size"] <= 180
        assert p["size"] == min(180, p["full_pool_size"])
        assert all(i in teams and teams[i]["pools"].get(name) for i in ids)
        assert sum(p["held_out_by_source_regulation"].values()) == p["size"]


def test_team_ids_are_content_ids_and_texts_parse():
    teams = P.load_teams()
    for tid in list(teams)[:25]:
        t = parse_team(teams[tid]["text"], name="x")
        assert P.team_id(t) == tid and len(t.sets) == 6


def test_cumulative_pools_nest():
    teams = P.load_teams()
    mc = {i for i, e in teams.items() if e["pools"].get("doubles-mc")}
    md = {i for i, e in teams.items() if e["pools"].get("doubles-md")}
    assert mc <= md                       # M-A..M-C teams are a subset of M-A..M-D (all valid under M-D)
    assert all(not teams[i]["source"].endswith("regmd") for i in mc)


def test_readme_is_not_a_team():
    assert "README.md" in P.NON_TEAM_FILES
