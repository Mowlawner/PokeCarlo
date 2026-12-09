"""Closed team sheets: a sampled belief over each foe's set, kept per game and corrected by reveals."""

from teamfinder.bot.state import SetGuesser
from teamfinder.battle import MatchRunner

from .conftest import needs_showdown
from .test_bot_rules import ctx  # noqa: F401


def guess(g, tag, species="Kingambit", *, item=None, ability=None, moves=(), mega_used=False, forme=None):
    return g.guess(forme or species, species=species, nature=None, item=item, ability=ability, moves=moves,
                   key=(tag, species.lower()), mega_used=mega_used)


def test_a_sampled_set_is_stable_within_a_game_and_varies_across_games(ctx):
    g = SetGuesser(ctx.prior, seed=1)
    a = guess(g, "game1")
    assert guess(g, "game1") == a                       # the same determinization all game
    assert len(a.moves) == 4 and a.item and a.ability
    seen = {(guess(g, f"g{i}").item, guess(g, f"g{i}").nature) for i in range(60)}
    assert len(seen) > 5                                 # but not one fixed guess


def test_reveals_override_the_sample_and_keep_the_rest(ctx):
    g = SetGuesser(ctx.prior, seed=2)
    before = guess(g, "t")
    after = guess(g, "t", item="sitrusberry", ability="supremeoverlord", moves=("suckerpunch", "swordsdance"))
    assert after.item == "sitrusberry" and after.ability == "supremeoverlord"
    assert {"suckerpunch", "swordsdance"} <= set(after.moves) and len(after.moves) == 4
    assert after.nature == before.nature and after.evs == before.evs      # the spread is not resampled
    only = guess(g, "t2", moves=("suckerpunch",))
    assert "suckerpunch" in only.moves


def test_mega_stone_share_follows_usage_and_a_revealed_item_or_a_used_mega_removes_it(ctx):
    g = SetGuesser(ctx.prior, seed=3)
    megas = sum(guess(g, f"m{i}", "Salamence").mega_forme(ctx.dex) is not None for i in range(200))
    assert megas > 150                                   # almost every Salamence in the stats holds Salamencite
    assert guess(g, "used", "Salamence", mega_used=True).mega_forme(ctx.dex) is None
    assert guess(g, "item", "Salamence", item="lifeorb").mega_forme(ctx.dex) is None
    stone = guess(g, "stone", "Salamence", item="salamencite")
    assert stone.mega_forme(ctx.dex) is not None


def test_mode_belief_keeps_the_old_most_likely_guess(ctx):
    g = SetGuesser(ctx.prior, belief="mode", seed=4)
    a = guess(g, "x")
    assert a == guess(g, "y")                            # no sampling: the same set every game


@needs_showdown
def test_closed_runner_rejects_open_team_sheets(ctx):
    r = MatchRunner(ctx.dex.format.sim_format if hasattr(ctx.dex.format, "sim_format") else "gen9championsvgc2026regmc",
                    sheets="closed")
    assert r.player_a.accept_open_team_sheet is False and r.player_b.accept_open_team_sheet is False
    assert MatchRunner("gen9championsvgc2026regmc").player_a.accept_open_team_sheet is True
