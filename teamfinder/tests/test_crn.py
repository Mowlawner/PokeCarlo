"""Common random numbers: the same (matchup, seed, game index) replays the same game, whatever the concurrency."""

from __future__ import annotations

import asyncio


from teamfinder.battle import MatchRunner, make_policy, policy_context
from teamfinder.formats import get_format

from .conftest import needs_server, needs_showdown

pytestmark = [needs_showdown, needs_server]


def play(sand, pest, seed: int, concurrency: int, first_game: int = 0, n: int = 6):
    spec = get_format("doubles-mc")
    ctx = policy_context(spec)

    async def go():
        r = MatchRunner(spec.sim_format, make_policy("greedy", ctx, 5), make_policy("greedy", ctx, 6),
                        concurrency=concurrency)
        m = await r.play(sand, pest, n, crn=seed, first_game=first_game)
        return sorted((g.turns, g.winner, g.brought_a, g.mega_a) for g in m.games)
    return asyncio.run(go())


def test_same_seed_replays_the_same_games_at_any_concurrency(sand, pest):
    a = play(sand, pest, 11, concurrency=1)
    b = play(sand, pest, 11, concurrency=6)
    assert a == b


def test_other_seed_or_game_offset_gives_other_games(sand, pest):
    a = play(sand, pest, 11, concurrency=6, n=10)
    assert play(sand, pest, 12, concurrency=6, n=10) != a
    assert play(sand, pest, 11, concurrency=6, first_game=10, n=10) != a


def test_policy_battle_generators_are_independent_per_battle():
    from teamfinder.battle import make_policy, policy_context
    ctx = policy_context(get_format("doubles-mc"))
    p = make_policy("greedy", ctx, 0)
    p.begin_battle("b1", 7)
    p.begin_battle("b2", 7)
    p.focus("b1")
    first = [p.rng.random() for _ in range(3)]
    p.focus("b2")
    p.rng.random()          # drawing in b2 doesn't move b1's stream
    p.focus("b1")
    assert [p.rng.random() for _ in range(3)] != first        # b1 continues, it doesn't restart
    q = make_policy("greedy", ctx, 0)
    q.begin_battle("b1", 7)
    q.focus("b1")
    assert [q.rng.random() for _ in range(3)] == first


def test_unfocused_policy_is_unchanged():
    ctx = policy_context(get_format("doubles-mc"))
    p = make_policy("greedy", ctx, 3)
    r = p.rng
    p.focus("never-registered")
    assert p.rng is r


def test_curly_apostrophe_species_survive_poke_env_parsing():
    from poke_env.teambuilder import ConstantTeambuilder
    from teamfinder.teams import parse_set
    s = parse_set("Sirfetch\u2019d @ Leek\nAbility: Steadfast\n- Protect", scale="sp")
    tb = ConstantTeambuilder(s.to_showdown())
    assert tb.team[0].species == "Sirfetch'd" or "fetch" in (tb.team[0].nickname or "").lower()
    assert "\ufffd" not in tb.team[0].nickname


# ---- our own Zoroark-Hisui disguised as our Mimikyu: the opponent's view builds a temporary Disguise-busted Mimikyu and a
# temporary hidden Zoroark every decision. Their calcs once shared a memo keyed on id(), so identical-seed runs could play
# different games depending on memory reuse (tests/test_calc_memo_ids.py, results/2026-12-15-choice-lock.md).
ILLUSION_TEAM = """Mimikyu @ Bright Powder
Ability: Disguise
EVs: 29 HP / 30 Atk / 7 Def
Adamant Nature
- Play Rough
- Shadow Sneak
- Swords Dance
- Shadow Claw

Zoroark-Hisui @ Silk Scarf
Ability: Illusion
EVs: 32 HP / 32 SpA / 2 Spe
Bold Nature
- Dark Pulse
- Sludge Bomb
- Flamethrower
- Extrasensory

Volcarona @ Lum Berry
Ability: Flame Body
EVs: 32 HP / 12 Def / 15 SpA / 7 Spe
Timid Nature
- Giga Drain
- Overheat
- U-turn
- Fiery Dance

Starmie @ Starminite
Ability: Natural Cure
EVs: 4 HP / 32 Atk / 30 Spe
Adamant Nature
- Aqua Jet
- Flip Turn
- Psycho Cut
- Ice Spinner

Archaludon @ Expert Belt
Ability: Stamina
EVs: 30 HP / 25 SpA / 1 SpD / 10 Spe
Modest Nature
- Draco Meteor
- Flash Cannon
- Stealth Rock
- Dragon Tail

Goodra-Hisui @ Life Orb
Ability: Sap Sipper
EVs: 20 HP / 32 SpA / 14 Spe
Modest Nature
- Thunderbolt
- Heavy Slam
- Flamethrower
- Draco Meteor"""
SAND_FOE = """Hippowdon @ Leftovers
Ability: Sand Stream
EVs: 32 HP / 2 Atk / 32 Def
Impish Nature
- Earthquake
- Slack Off
- Stealth Rock
- Yawn

Garchomp @ Lum Berry
Ability: Rough Skin
EVs: 1 HP / 32 Atk / 1 Def / 32 Spe
Jolly Nature
- Earthquake
- Rock Tomb
- Scale Shot
- Swords Dance

Meowscarada @ Choice Scarf
Ability: Protean
EVs: 1 HP / 32 Atk / 1 Def / 32 Spe
Jolly Nature
- Flower Trick
- Knock Off
- Triple Axel
- U-turn

Corviknight @ Sitrus Berry
Ability: Pressure
EVs: 32 HP / 28 SpD / 6 Spe
Careful Nature
- Defog
- Iron Head
- Roost
- U-turn

Charizard @ Charizardite Y
Ability: Blaze
EVs: 2 HP / 32 SpA / 32 Spe
Timid Nature
- Overheat
- Roost
- Solar Beam
- Weather Ball

Basculegion @ Focus Sash
Ability: Adaptability
EVs: 1 HP / 32 Atk / 1 Def / 32 Spe
Adamant Nature
- Agility
- Aqua Jet
- Last Respects
- Wave Crash"""


def play_illusion(concurrency: int, n: int = 6):
    from teamfinder.bot.forced import ForcedSearch
    from teamfinder.teams import parse_team
    spec = get_format("singles-md")
    ctx = policy_context(spec)
    ours = ForcedSearch(ctx.dex, ctx.prior, seed=5, depth=1, ally_cost=True, ally_stay=True)
    ours.force = ("Zoroark-Hisui", "Volcarona", "Mimikyu")      # Zoroark leads disguised as the last brought member
    a = parse_team(ILLUSION_TEAM, name="illusion", format=spec.sim_format)
    b = parse_team(SAND_FOE, name="sandfoe", format=spec.sim_format)

    async def go():
        r = MatchRunner(spec.sim_format, ours, make_policy("search-d1-allystay", ctx, 6), concurrency=concurrency)
        m = await r.play(a, b, n, crn=3)
        return sorted((g.turns, g.winner, g.brought_a, g.brought_b) for g in m.games)
    return asyncio.run(go())


def test_illusion_and_disguise_team_replays_identically():
    first = play_illusion(concurrency=1)
    assert play_illusion(concurrency=2) == first
    assert play_illusion(concurrency=1) == first


def test_damage_memo_matches_fresh_calcs_in_illusion_battles(monkeypatch):
    """Real battles with our Zoroark disguised as our Mimikyu: every damage the views hand out (memo hit or not) must equal a
    fresh calc for the Pokemon actually asked about. Catches the id-reuse memo bug within a few games, where divergent
    replays only show up after thousands of games of allocator history."""
    from dataclasses import replace
    from teamfinder.bot.state import BattleView
    from teamfinder.calc import total_damage
    orig = BattleView.dmg
    bad = []

    def checked(self, atk, dfn, move, *, atk_mega=False, dfn_mega=False, spread=False, helping=False):
        got = orig(self, atk, dfn, move, atk_mega=atk_mega, dfn_mega=dfn_mega, spread=spread, helping=helping)
        if self.shared_cache is None and move in self.dex.moves:
            a = atk.as_calc(atk_mega)
            if helping:
                a = replace(a, helping_hand=True)
            fresh = total_damage(self.dex, a, dfn.as_calc(dfn_mega), move, self.field_against(dfn), spread=spread)
            if fresh.rolls != got.rolls:
                bad.append((atk.calc.species, dfn.calc.species, move))
        return got
    monkeypatch.setattr(BattleView, "dmg", checked)
    play_illusion(concurrency=2)
    assert not bad, f"memo served another Pokemon's damage: {bad[:5]}"


def test_force_include_always_brings_the_named_member():
    """ForcedSearch.force_include: the scorer's best bring among those containing the member (choice_lock_power protocol)."""
    from teamfinder.bot.forced import ForcedSearch
    from teamfinder.teams import parse_team
    spec = get_format("singles-md")
    ctx = policy_context(spec)
    ours = ForcedSearch(ctx.dex, ctx.prior, seed=5, depth=1, ally_cost=True, ally_stay=True)
    ours.force_include = ("Archaludon",)
    a = parse_team(ILLUSION_TEAM, name="illusion", format=spec.sim_format)
    b = parse_team(SAND_FOE, name="sandfoe", format=spec.sim_format)

    async def go():
        r = MatchRunner(spec.sim_format, ours, make_policy("search-d1-allystay", ctx, 6), concurrency=2)
        return await r.play(a, b, 4, crn=3)
    games = asyncio.run(go()).games
    assert all("archaludon" in g.brought_a and len(g.brought_a) == 3 for g in games)
