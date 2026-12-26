"""Lab-like team preview (bot/labbring.py): the softmax model, the `+lab<pct>` policy suffix, and own-bring tracking."""

import asyncio
import itertools
import random
from collections import Counter

import pytest

from teamfinder.bot import labbring
from teamfinder.bot.search import SearchPolicy

from .conftest import needs_server, needs_showdown
from .test_bot_rules import ctx  # noqa: F401


def table(values=None):
    subs = list(itertools.combinations(range(6), 4))
    sv = values or [float(i) for i in range(len(subs))]
    leads = [[(pr, float(sum(pr))) for pr in itertools.combinations(s, 2)] for s in subs]
    return subs, sv, leads


def test_beta_zero_is_a_uniform_random_bring():
    dist = labbring.distribution(*table(), 0, 0)
    assert len(dist) == 90 and sum(p for *_, p in dist) == pytest.approx(1.0)
    b, ld = labbring.marginals(dist, 6)
    assert all(x == pytest.approx(4 / 6) for x in b) and all(x == pytest.approx(2 / 6) for x in ld)


def test_large_beta_is_our_argmax():
    subs, sv, leads = table()
    dist = labbring.distribution(subs, sv, leads, 200, 200)
    s, pr, p = max(dist, key=lambda x: x[2])
    assert p > 0.99 and s == subs[-1] and pr == max(itertools.combinations(s, 2), key=sum)


def test_sampling_follows_the_distribution():
    dist = labbring.distribution(*table(), 0.2, 0.5)
    rng = random.Random(1)
    got = Counter(labbring.sample(dist, rng) for _ in range(20000))
    for s, pr, p in sorted(dist, key=lambda x: -x[2])[:5]:
        assert got[(s, pr)] / 20000 == pytest.approx(p, abs=0.01)


def test_fitted_betas_are_set():
    assert labbring.BETA_BRING > 0 and labbring.BETA_LEAD > 0     # the fit beat uniform out of sample (protocol fallback not taken)


@needs_showdown
def test_policy_suffix_builds_a_lab_bring_variant(ctx):
    from teamfinder.battle import make_policy
    p = make_policy("search-d1-allystay+lab50", ctx, 1)
    assert isinstance(p, SearchPolicy) and isinstance(p, labbring.LabBringMixin)
    assert p.lab_share == 0.5 and p.ally_stay and p.label == "search-d1-allystay+lab50"
    assert not isinstance(make_policy("search-d1-allystay", ctx, 1), labbring.LabBringMixin)
    with pytest.raises(KeyError):
        make_policy("search-d1-allystay+lab150", ctx, 1)


@needs_server
def test_lab_bring_games_record_our_own_bring(sand, pest):
    from teamfinder.battle import MatchRunner, make_policy, policy_context
    from teamfinder.formats import get_format
    ctx = policy_context(get_format("doubles-mc"))
    r = MatchRunner(get_format("doubles-mc").sim_format, make_policy("search-d1-allystay+lab100", ctx, 3),
                    make_policy("greedy", ctx, 4), concurrency=2, validate=False)
    res = asyncio.run(r.play(sand, pest, 4, crn=1))
    pol = r.player_a.policy
    assert len(res.games) == 4
    for g in res.games:
        own = pol.own_bring[g.battle_tag]
        assert tuple(g.brought_a) == own              # bring rates follow our scorer's choice
        cmd = r.player_a.tracking.preview[g.battle_tag]
        assert len([c for c in cmd.split()[-1] if c.isdigit()]) == 4


def test_search_config_lab_share_and_dead_member_penalty(sand):
    from teamfinder.search import Record, SearchConfig, dead_member_penalty
    assert SearchConfig().lab_bring_share == 0.5                              # default since the six-team validation
    assert SearchConfig(policy="search-d1-allystay").our_policy == "search-d1-allystay+lab50"
    assert SearchConfig(lab_bring_share=0).our_policy == SearchConfig().policy
    rec = Record(sand, wins=30, games=40)
    names = [s.species for s in sand.sets]
    rec.brought = {n.lower().replace("-", ""): 38 for n in names[:4]}
    rec.brought[names[4].lower().replace("-", "")] = 3                       # 7.5%: flagged
    rec.brought[names[5].lower().replace("-", "")] = 6                       # 15%: fine
    assert dead_member_penalty(rec, SearchConfig()) == 0.0                     # flag only by default
    sc = SearchConfig(dead_member_penalty=3.0)
    rec.penalty = dead_member_penalty(rec, sc)
    assert rec.penalty == pytest.approx(0.03)
    assert rec.score == pytest.approx(31 / 42 - 0.03)
    young = Record(sand, wins=10, games=20, brought={})
    assert dead_member_penalty(young, sc) == 0.0                               # too few games to judge


# ---------------------------------------------------------------- singles (bring 3, lead 1)
def singles_lp(values):
    """A minimal `last_preview` for singles: member i is worth values[i]; the lead value is the member's value."""
    return {"names": [f"m{i}" for i in range(6)], "parts": lambda s: {"v": sum(values[i] for i in s)},
            "lead_value": lambda one, s=None: values[one[0]], "lead_size": 1}


def test_singles_option_table_has_single_member_leads():
    subs, sv, leads = labbring.option_table(singles_lp([0, 1, 2, 3, 4, 5]), 3)
    assert len(subs) == 20 and all(len(s) == 3 for s in subs)
    assert all(len(ls) == 3 and all(len(pr) == 1 for pr, _ in ls) for ls in leads)
    dist = labbring.distribution(subs, sv, leads, 0, 0)
    b, ld = labbring.marginals(dist, 6)
    assert all(x == pytest.approx(0.5) for x in b) and all(x == pytest.approx(1 / 6) for x in ld)    # uniform: 3/6 brought, 1/6 leads
    s, pr, p = max(labbring.distribution(subs, sv, leads, 200, 200), key=lambda x: x[2])
    assert p > 0.99 and s == (3, 4, 5) and pr == (5,)


@needs_showdown
def test_policy_suffix_with_explicit_beta(ctx):
    from teamfinder.battle import make_policy
    p = make_policy("search-d1-allystay+lab100b0", ctx, 1)
    assert isinstance(p, labbring.LabBringMixin) and p.lab_share == 1.0 and p.beta_bring == 0.0 and p.beta_lead == 0.0
    q = make_policy("search-d1-allystay+lab50b2.5", ctx, 1)
    assert q.lab_share == 0.5 and q.beta_bring == 2.5
    assert make_policy("search-d1-allystay+lab50", ctx, 1).beta_bring is None       # the fitted doubles values
    with pytest.raises(KeyError):
        make_policy("search-d1-allystay+lab50bx", ctx, 1)


def _singles_games(sand, pest, name, n=6):
    from teamfinder.battle import MatchRunner, make_policy, policy_context
    from teamfinder.formats import get_format
    spec = get_format("singles-md")
    ctx = policy_context(spec)
    r = MatchRunner(spec.sim_format, make_policy(name, ctx, 3), make_policy("greedy", ctx, 4), concurrency=2, validate=False)
    res = asyncio.run(r.play(sand, pest, n, crn=1))
    return r, res


@needs_server
def test_singles_without_explicit_beta_keeps_our_own_bring(sand, pest):
    r, res = _singles_games(sand, pest, "search-d1-allystay+lab100")
    pol = r.player_a.policy
    for g in res.games:
        assert r.player_a.tracking.played[g.battle_tag] == pol.own_bring[g.battle_tag]     # no singles model: a no-op
        assert len(pol.own_bring[g.battle_tag]) == 3
    assert pol.last_preview["lead_size"] == 1


@needs_server
def test_singles_random_bring_varies_and_tracks_own_choice(sand, pest):
    r, res = _singles_games(sand, pest, "search-d1-allystay+lab100b0", 8)
    pol, tr = r.player_a.policy, r.player_a.tracking
    played = [tr.played[g.battle_tag] for g in res.games]
    assert all(len(p) == 3 for p in played)
    assert all(tuple(g.brought_a) == pol.own_bring[g.battle_tag] for g in res.games)     # bring rates follow our scorer
    own = {pol.own_bring[g.battle_tag] for g in res.games}
    assert len({frozenset(p) for p in played}) > len({frozenset(o) for o in own})        # uniform: far more brings than ours
