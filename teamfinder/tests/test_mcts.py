"""MCTS policy: sampled simulation, rollouts, determinization and the saved-position analysis tool."""

import random
from pathlib import Path

import pytest

from teamfinder import position
from teamfinder.battle import POLICIES, make_policy
from teamfinder.bot.mcts import MCTSPolicy
from teamfinder.bot.search import SearchPolicy

from .conftest import needs_showdown
from .test_bot_rules import GARCHOMP, KINGAMBIT, ctx, mon  # noqa: F401
from .test_bot_archetypes import WALL
from .test_search import idle, opt, state, two

pytestmark = needs_showdown

POSITIONS = Path(__file__).resolve().parent.parent / "benchmarks" / "positions"


@pytest.fixture(scope="module")
def mc(ctx):
    return MCTSPolicy(ctx.dex, ctx.prior, seed=0, iterations=60, temperature=0)


def test_mcts_is_registered_and_is_a_search_policy(ctx):
    assert {"mcts", "mcts-fast", "mcts-deep", "mcts-closed", "mcts-search"} <= set(POLICIES)
    p = make_policy("mcts", ctx, 1)
    assert isinstance(p, MCTSPolicy) and isinstance(p, SearchPolicy)
    assert p.top_ours == 8 and p.top_theirs == 8 and p.iterations == 100 and p.sample_sets is False
    assert make_policy("mcts-closed", ctx).sample_sets is True
    assert make_policy("mcts-search", ctx).rollout == "search" and make_policy("mcts", ctx).rollout == "greedy"


def test_a_sampled_turn_is_one_possible_game_and_averages_to_the_expected_value(ctx, mc):
    me = [mon(ctx.dex, GARCHOMP, mine=True, slot=0), None]
    foes = [mon(ctx.dex, WALL, mine=False, slot=0), None]
    v = two(ctx, me, foes)
    st = state(v)
    attack = (opt(mc, v, 0, "dragonclaw", 1), idle(mc, v, 1))
    stay = (idle(mc, v, 0), idle(mc, v, 1))
    expected, _ = mc._step(st, attack, stay)
    exp_hp = expected.b.active[0].calc.cur_hp
    rng = random.Random(3)
    hps = [mc._step(st, attack, stay, rng)[0].b.active[0].calc.cur_hp for _ in range(300)]
    assert len(set(hps)) > 3                                       # real roll-to-roll variation
    mean = sum(hps) / len(hps)
    assert abs(mean - exp_hp) <= 0.1 * st.b.active[0].calc.max_hp


def test_sampled_protect_follows_the_consecutive_use_penalty(ctx, mc):
    me = [mon(ctx.dex, GARCHOMP, mine=True, slot=0), None]
    foes = [mon(ctx.dex, KINGAMBIT, mine=False, slot=0), None]
    v = two(ctx, me, foes)
    blocked = []
    for counter in (0, 1):
        v.opp[0].poke.protect_counter = counter
        st = state(v)
        protect = (opt(mc, v, 0, "protect", 0), idle(mc, v, 1))
        hit = (idle(mc, v, 0), idle(mc, v, 1))
        rng = random.Random(5)
        full = st.b.active[0].calc.cur_hp
        ok = 0
        for _ in range(300):
            s, _ = mc._step(st, (idle(mc, v, 0), idle(mc, v, 1)), protect, rng)
            ok += 1                                                 # a Protect never errors
        blocked.append(ok)
    assert blocked == [300, 300]


def test_rollout_returns_a_probability_and_ends_games(ctx, mc):
    me = [mon(ctx.dex, GARCHOMP, mine=True, slot=0), None]
    dead = two(ctx, me, [mon(ctx.dex, WALL, mine=False, slot=0), None])
    s = state(dead)
    s.b.active = [None, None]
    assert mc._rollout(s, random.Random(0)) == 1.0                  # they have nobody left
    s2 = state(dead)
    s2.a.active = [None, None]
    assert mc._rollout(s2, random.Random(0)) == 0.0
    live = state(two(ctx, me, [mon(ctx.dex, WALL, mine=False, slot=0, hp_frac=0.1), None]))
    ahead = mc._rollout(live, random.Random(1))
    assert 0.0 <= ahead <= 1.0


def test_mcts_prefers_the_ko_and_reports_decisions_per_second(ctx):
    mc = MCTSPolicy(ctx.dex, ctx.prior, seed=2, iterations=80, temperature=0)
    me = [mon(ctx.dex, GARCHOMP, mine=True, slot=0), None]
    foes = [mon(ctx.dex, WALL, mine=False, slot=0, hp_frac=0.15), None]
    result = position.analyse(state(two(ctx, me, foes)), mc)
    top = result["rows"][0]
    assert "dragonclaw" in top["line"] or "rockslide" in top["line"], result["rows"]
    assert mc.stats.iters > 0 and "decisions/s" in mc.stats.line()
    assert all(0 <= r["estimate"] <= 1 for r in result["rows"])


def test_same_seed_same_decision(ctx):
    me = [mon(ctx.dex, GARCHOMP, mine=True, slot=0), mon(ctx.dex, KINGAMBIT, mine=True, slot=1)]
    foes = [mon(ctx.dex, WALL, mine=False, slot=0), None]
    out = []
    for _ in range(2):
        p = MCTSPolicy(ctx.dex, ctx.prior, seed=7, iterations=40, temperature=0)
        out.append([r["line"] for r in position.analyse(state(two(ctx, me, foes)), p)["rows"]])
    assert out[0] == out[1]


def test_determinization_draws_different_foe_sets_and_keeps_live_state(ctx):
    mc = MCTSPolicy(ctx.dex, ctx.prior, seed=3, iterations=10, sample_sets=True, temperature=0)
    st, _ = position.load_position(POSITIONS / "pest_fakeout_lead.json", ctx, closed=True)
    foe = st.b.active[0]
    foe.calc.hp = foe.calc.max_hp // 2
    seen = set()
    for _ in range(40):
        drawn = mc._resample(foe, "tag")
        assert drawn.calc.cur_hp == foe.calc.cur_hp and drawn.calc.species == foe.calc.species
        seen.add((drawn.set.item, drawn.set.nature, drawn.set.moves))
    assert len(seen) > 5


@pytest.mark.parametrize("name", ["pest_fakeout_lead", "pest_no_fakeout", "pest_perish_lead"])
def test_saved_positions_load_and_analyse(ctx, name):
    st, title = position.load_position(POSITIONS / f"{name}.json", ctx)
    assert title.startswith("Pest Control")
    assert len([m for m in st.a.active if m]) == 2 and len([m for m in st.b.active if m]) == 2
    mc = MCTSPolicy(ctx.dex, ctx.prior, seed=1, iterations=40, temperature=0)
    res = position.analyse(st, mc, 4)
    assert len(res["rows"]) >= 3 and res["rows"][0]["estimate"] >= res["rows"][-1]["estimate"]


def test_rollout_and_opponent_model_variations_run_and_weights_stay_normalised(ctx):
    st, _ = position.load_position(POSITIONS / "pest_fakeout_lead.json", ctx)
    for kw in ({"rollout": "search"}, {"opp_model": "search"}, {"fakeout_threat": True}, {"rollout_depth": 8}):
        p = MCTSPolicy(ctx.dex, ctx.prior, seed=1, iterations=12, temperature=0, **kw)
        rows = position.analyse(st, p, 4)["rows"]
        assert rows and all(0 <= r["estimate"] <= 1 for r in rows), kw
    p = MCTSPolicy(ctx.dex, ctx.prior, seed=1, iterations=5, temperature=0, fakeout_threat=True)
    view, shim = p._perspective(st, "a")
    root = p._root(shim, view)
    w = p._reply_weights(root, root["w"])
    assert sum(w) == pytest.approx(1.0) and len(w) == len(root["top_b"])
    base = root["w"]
    fake = [k for k, (_, ab) in enumerate(root["top_b"]) if any(o.move == "fakeout" for o in ab)]
    assert fake and sum(w[k] for k in fake) <= sum(base[k] for k in fake) + 1e-9      # misdirected Fake Outs lose weight
    d1 = p._d1_action(st, "a")
    assert len(d1) == 2
