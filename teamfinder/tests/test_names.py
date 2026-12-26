"""Readable bot usernames (names.py) and renaming on a live server."""

from __future__ import annotations

import asyncio

from teamfinder import names
from teamfinder.battle import MatchRunner, make_policy, policy_context
from teamfinder.dex import to_id
from teamfinder.formats import get_format
from teamfinder.teams import Team, parse_set

from .conftest import needs_server, needs_showdown


def team(name, *specs, folder=None, items=None):
    sets = [parse_set(f"{s} @ {(items or {}).get(s, 'Leftovers')}\nAbility: Pressure\n- Protect", scale="sp") for s in specs]
    return Team(sets, name=name, folder=folder)


def test_known_teams_get_fixed_tags():
    for nm, tag in (("Pest Control", "PestCtl"), ("Sand", "Sand"), ("Top 1 (g8-82)", "Top1"),
                    ("Blastoise Salamence", "BlastSala"), ("Gengar Perish", "GengarPer")):
        assert names.team_tag(team(nm, "Garchomp")) == tag


def test_unnamed_candidates_use_mega_or_lead_and_number():
    t = team("g8-142", "Garchomp", "Beedrill", items={"Beedrill": "Beedrillite"})
    assert names.team_tag(t) == "Bdrl#142"
    assert names.team_tag(team("opp9001-7", "Dragonite", "Garchomp")) == "Drgn#7"
    assert names.abbreviate("Beedrill") == "Bdrl" and names.abbreviate("Zoroark-Hisui") == "Zrrk"


def test_usernames_fit_and_are_valid_userids():
    t = team("Blastoise Salamence", "Blastoise")
    for pol in ("greedy", "search-d1", "mcts", "mcts-search", "something-new"):
        n = names.username(t, pol, "k2", 7)
        assert len(n) <= 18 and to_id(n) and n == n.strip(), n
    assert names.username(t, "greedy", "k2", 7) == "BlastSala gr k207"
    assert names.username(t, "search-d1", "k2", 7) != names.username(t, "search-d1", "k2", 8)
    assert names.username(t, "greedy", "k2", 7) != names.username(t, "greedy", "w1", 7)


@needs_showdown
@needs_server
def test_players_rename_per_matchup_without_collisions(sand, pest):
    spec = get_format("doubles-mc")
    ctx = policy_context(spec)
    seen = []

    async def go():
        runners = [MatchRunner(spec.sim_format, make_policy("greedy", ctx, i), make_policy("search-d1", ctx, i + 9),
                               concurrency=2) for i in range(3)]
        for r in runners:                         # three runners play the same two teams at once: same tags
            r.announce = lambda tag, a, b: seen.append((tag, a, b))
        res = await asyncio.gather(*(r.play(sand, pest, 2, crn=3) for r in runners))
        return runners, res
    runners, res = asyncio.run(go())
    users = [u for r in runners for u in r.names]
    assert len(users) == 6 and len({to_id(u) for u in users}) == 6, users
    assert all(len(g.errors) == 0 for m in res for g in m.games) and all(len(m.games) == 2 for m in res)
    assert all(g.winner is not None for m in res for g in m.games)       # results still resolve under the new names
    assert any(u.startswith("Sand gr ") for u in users) and any(u.startswith("PestCtl sd1 ") for u in users)
    assert seen and "[Fixtures/Sand]" in seen[0][1] + seen[0][2] + seen[0][1]
