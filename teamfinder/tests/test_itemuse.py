"""Item activation diagnostic: protocol events -> did the holder's item do something (no server needed)."""
from types import SimpleNamespace as NS

from teamfinder.itemuse import ItemObserver, observable, rare_items

MOVES = {"flamethrower": {"type": "Fire", "category": "Special"}, "closecombat": {"type": "Fighting", "category": "Physical"},
         "protect": {"type": "Normal", "category": "Status"}}
DEX = NS(base_species=lambda x: x.split("-")[0], moves=MOVES, is_mega_stone=lambda i: str(i).lower().endswith("ite") and str(i).lower() not in ("eviolite",))


def team(*pairs):
    return NS(sets=[NS(species=sp, item=it, ability="") for sp, it in pairs])


def play(events):
    o = ItemObserver(DEX)
    for e in events:
        o.feed(["", *e])
    return o


def test_logged_items():
    t = team(("Charizard", "Life Orb"), ("Tyranitar", "Shuca Berry"), ("Rillaboom", "Leftovers"), ("Mimikyu", "Sitrus Berry"))
    o = play([("move", "p1a: Charizard", "Flamethrower", "p2a: Foo"),
              ("-damage", "p1a: Charizard", "88/100", "[from] item: Life Orb"),
              ("-enditem", "p1a: Tyranitar", "Shuca Berry", "[eat]", "[weaken]"),
              ("-enditem", "p1a: Mimikyu", "Sitrus Berry", "[from] move: Knock Off", "[of] p2a: Foo")])
    f = o.fired("p1", t)
    assert f["charizard"] is True and f["tyranitar"] is True
    assert f["rillaboom"] is False                    # Leftovers never healed
    assert f["mimikyu"] is False                      # knocked off: lost, not used


def test_passive_items_and_unobservable():
    t = team(("Zoroark", "Choice Scarf"), ("Empoleon", "Expert Belt"), ("Charizard", "Charcoal"), ("Goodra", "Assault Vest"),
             ("Garchomp", "Light Clay"), ("Sneasler", None))
    o = play([("move", "p1a: Zoroark", "Flamethrower", "p2a: Foo"),
              ("move", "p1a: Charizard", "Protect"),
              ("move", "p2a: Foo", "Flamethrower", "p1a: Goodra"),
              ("-damage", "p1a: Goodra", "60/100"),
              ("move", "p1a: Empoleon", "Closecombat", "p2a: Foo"), ("-supereffective", "p2a: Foo")])
    f = o.fired("p1", t)
    assert f["zoroark"] is True and f["empoleon"] is True and f["goodra"] is True
    assert f["charizard"] is False                     # only Protect: no Fire attack used
    assert f["garchomp"] is None and f["sneasler"] is None
    assert not observable("Light Clay", DEX) and observable("Sitrus Berry", DEX)


def test_rocky_helmet_credits_the_wearer():
    t = team(("Tyranitar", "Rocky Helmet"))
    o = play([("move", "p2a: Foo", "Closecombat", "p1a: Tyranitar"),
              ("-damage", "p2a: Foo", "80/100", "[from] item: Rocky Helmet", "[of] p1a: Tyranitar")])
    assert o.fired("p1", t)["tyranitar"] is True
    assert o.fired("p2", NS(sets=[NS(species="Foo", item="Rocky Helmet", ability="")]))["foo"] is False


def test_rare_items_needs_games_and_skips_mega_stones():
    t = team(("Charizard", "Charizardite Y"), ("Tyranitar", "Shuca Berry"), ("Rillaboom", "Leftovers"), ("Mimikyu", "Light Clay"))
    brought = {"charizard": 100, "tyranitar": 100, "rillaboom": 100, "mimikyu": 100}
    fired = {"charizard": 0, "tyranitar": 3, "rillaboom": 90, "mimikyu": 0}
    assert rare_items(t, fired, brought, DEX, 0.10) == [1]           # berry rarely eaten; Mega stone and unobservable item skipped
    assert rare_items(t, fired, {**brought, "tyranitar": 10}, DEX, 0.10) == []      # too few games
    assert rare_items(t, fired, brought, DEX, 0.0) == []              # off


def test_forme_labels_and_illusion():
    t = NS(sets=[NS(species="Gourgeist-Small", item="Expert Belt", ability="pickup"),
                 NS(species="Zoroark-Hisui", item="Choice Scarf", ability="illusion")])
    o = play([("move", "p1a: Gourgeist", "Closecombat", "p2a: Foo"), ("-supereffective", "p2a: Foo"),
              ("move", "p1a: Zoroark", "Flamethrower", "p2a: Foo")])
    f = o.fired("p1", t)
    assert f["gourgeistsmall"] is True            # logged under the base species name
    assert f["zoroarkhisui"] is None              # Illusion: unobservable


from .conftest import needs_showdown      # noqa: E402


@needs_showdown
def test_item_mutation_targets_the_rare_item_slot():
    import random
    from teamfinder.battle import policy_context
    from teamfinder.formats import get_format
    from teamfinder.generator import GenerationError, TeamSampler
    ctx = policy_context(get_format("doubles-md"))
    sampler = TeamSampler(ctx.prior)
    rng = random.Random(5)
    base = sampler.sample(rng, name="base")
    slot = next(i for i, s in enumerate(base.sets) if not ctx.dex.is_mega_stone(s.item) and s.item)
    for _ in range(4):
        try:
            child, desc = sampler.mutate(base, rng, kind="item", targets=[slot])
        except GenerationError:
            continue
        changed = [i for i, (a, b) in enumerate(zip(base.sets, child.sets)) if a.item != b.item]
        assert changed == [slot], desc
