"""The 2026-12-25 singles M-D no-prior study: usage-built opponent pools, the usage-free candidate pool, shared CRN seeds."""

from __future__ import annotations

import asyncio
import random
from pathlib import Path

import pytest

from teamfinder import mdusage
from teamfinder.battle import MatchRunner, make_policy, policy_context
from teamfinder.dex import to_id
from teamfinder.formats import get_format

from .conftest import needs_server, needs_showdown

ROOT = Path(__file__).resolve().parents[1]
MD = ROOT / "benchmarks" / "sources" / "singles-usage-reg-md.md"
MC = ROOT / "benchmarks" / "sources" / "gen9championsbssregmc-1500-2026-11.json"


def test_md_page_parser_reads_all_37_ranks_with_shares():
    rows = mdusage.parse_md(MD)
    assert [r["rank"] for r in rows] == list(range(1, 38))
    prim = rows[0]
    assert prim["species"] == "Primarina" and prim["moves"]["Moonblast"] == 99.1
    assert prim["items"]["Assault Vest"] == 62.2 and prim["spreads"][0] == (None, (32, 0, 20, 14, 0, 0), 15.0)
    assert "Garchomp" in prim["listed"]
    assert next(r for r in rows if r["rank"] == 24)["species"] == "Greninja"      # "Greninja (Battle Bond)"
    assert next(r for r in rows if r["rank"] == 17)["spreads"] == []              # "?" on the page


def test_pools_keep_the_split_and_the_clauses():
    train, held = mdusage.load_pool("train"), mdusage.load_pool("held_out")
    assert len(train) == 300 and len(held) == 150
    assert not {frozenset(t.species) for t in train} & {frozenset(t.species) for t in held}
    for t in train + held:
        bases = [to_id(s.species.split("-")[0]) for s in t.sets]
        items = [to_id(s.item) for s in t.sets if s.item]
        assert len(set(t.species)) == 6 and len(set(items)) == len(items)
        assert sum(1 for s in t.sets if s.item and "ite" in to_id(s.item)[-4:] or (s.item or "").endswith((" X", " Y", " Z"))) <= mdusage.MAX_STONES + 1
    assert len(mdusage.load_pool("held_out", with_real=True)) == 184
    with pytest.raises(AssertionError):
        mdusage.load_pool("train", with_real=True)           # the real teams are held-out only


def test_rank_weights_follow_the_mc_curve():
    ctx = policy_context(get_format("singles-md"))
    usage, mc = mdusage.build_usage(MD, MC, ctx.dex)
    w = [u.weight for u in usage]
    assert w == sorted(w, reverse=True)
    assert [u.source for u in usage[:37]] == ["md"] * 37 and all(u.source == "mc" for u in usage[37:])
    curve = sorted((e["usage"] for e in mc.values()), reverse=True)
    assert all(u.weight == curve[u.rank - 1] for u in usage)                       # rank r gets the M-C usage of rank r
    assert all(mc[u.species]["usage"] >= mdusage.MIN_MC_USAGE for u in usage[37:])  # M-C extras: own usage >= 1%


def test_spreads_fit_the_nature():
    assert mdusage._fits("Calm", (32, 0, 2, 0, 32, 0)) and not mdusage._fits("Calm", (32, 0, 0, 32, 0, 2))
    assert mdusage._fits("Hardy", (32, 0, 0, 32, 0, 2))
    ctx = policy_context(get_format("singles-md"))
    assert mdusage._default_spread("Bold", {}, ctx.dex) == (32, 0, 32, 0, 2, 0)


def test_usage_free_pool_reads_no_usage():
    from teamfinder.pool import CandidatePool
    from teamfinder.stats import load_usage
    spec = get_format("singles-md")
    ctx = policy_context(spec)
    pool = CandidatePool.build(load_usage(spec), ctx.dex, usage_free=True, rb_sets=True)
    assert {c.source for c in pool} == {"dex"} and all(c.usage == 0 and not c.teammates for c in pool)
    assert any(c.species == "Orthworm" for c in pool) and any(c.mega_stone for c in pool)


def test_search_policy_string_for_the_singles_blend():
    from teamfinder.search import SearchConfig
    sc = SearchConfig(policy="search-d1-allystay", lab_bring_share=0.5, lab_bring_beta=0.0)
    assert sc.our_policy == "search-d1-allystay+lab50b0"
    assert SearchConfig(policy="search-d1-allystay", lab_bring_share=0.5).our_policy == "search-d1-allystay+lab50"


@needs_showdown
@needs_server
def test_shared_crn_gives_every_team_of_ours_the_same_battle_seeds():
    spec = get_format("singles-md")
    ctx = policy_context(spec)
    opp = mdusage.load_pool("held_out")[0]
    a, b = mdusage.load_pool("train")[:2]

    def seeds(ours, shared):
        async def go():
            r = MatchRunner(spec.sim_format, make_policy("greedy", ctx, 1), make_policy("greedy", ctx, 2), concurrency=1)
            r.player_a.tracking.log = {}
            await r.play(ours, opp, 2, crn=1, crn_shared=shared)
            return sorted(next(m[-1] for m in lg if len(m) > 1 and "Reseeded" in m[-1]) for lg in r.player_a.tracking.log.values())
        return asyncio.run(go())
    assert seeds(a, True) == seeds(b, True)
    assert seeds(a, False) != seeds(b, False)
