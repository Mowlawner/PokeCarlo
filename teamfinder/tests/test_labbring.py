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
