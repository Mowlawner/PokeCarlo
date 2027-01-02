"""Tests for the follow-up engine patches (patch_engine.followup): Aura Guard, Stance Change + King's Shield, Shed Tail.

  vendor/fp/.venv-md2/bin/python teamfinder/scripts/foulplay/engine_followup_test.py

States are built through Foul Play's own conversion (battle_to_poke_engine_state), as in a real search. Expected values
come from Showdown 59d1ddf's rules (data/abilities.ts auraguard / stancechange, data/moves.ts kingsshield / shedtail).
Exits non-zero on any failure.
"""
from __future__ import annotations

import math, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import fp_worker as W                                                   # noqa: E402

W.configure("enginetest", "gen9championsbssregmd", 30, 30, None)
from fp.battle.state import Battle, Pokemon                             # noqa: E402
from fp.search.poke_engine_helpers import battle_to_poke_engine_state   # noqa: E402
from poke_engine import generate_instructions, monte_carlo_tree_search  # noqa: E402

FAILS = []


def check(name, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + name + (f"  ({detail})" if detail else ""))
    if not cond:
        FAILS.append(name)


def mon(name, moves, item="", ability=None, nature="serious", sp=(0, 0, 0, 0, 0, 0), hp_frac=1.0):
    p = Pokemon(name, 50)
    p.item = item
    for m in moves:
        p.add_move(m)
    p.set_spread(nature, list(sp))
    if ability:
        p.ability = ability
    p.hp = max(1, math.floor(p.max_hp * hp_frac)) if hp_frac > 0 else 0
    return p


def battle(me, foe, my_reserve=(), foe_reserve=()):
    b = Battle("enginetest")
    b.pokemon_format = "gen9championsbssregmd"
    b.generation = b.format_spec.generation
    b.battle_type = b.format_spec.battle_type
    b.user.active, b.opponent.active = me, foe
    b.user.reserve, b.opponent.reserve = list(my_reserve), list(foe_reserve)
    return battle_to_poke_engine_state(b)


def outcomes(state, m1, m2):
    """[(percentage, state_after)] for all branches."""
    return [(ins.percentage, state.apply_instructions(ins)) for ins in generate_instructions(state, m1, m2)]


def mean_hp_lost(state, m1, m2, side="side_two"):
    tot = 0.0
    for pct, after in outcomes(state, m1, m2):
        before = getattr(state, side).pokemon[0].hp
        tot += pct / 100 * (before - getattr(after, side).pokemon[0].hp)
    return tot


def options(state):
    res = monte_carlo_tree_search(state, 20)
    return sorted(o.move_choice for o in res.side_one)


# ---------------- Aura Guard: contact damage taken x0.5, Mold Breaker ignores it
def aura_guard():
    def lucario(ab):
        return mon("lucariomegaz", ["splash"], "lucarionitez", ab, sp=(32, 0, 0, 0, 0, 0))
    atk = lambda ab="intimidate": mon("garchomp", ["dragonclaw", "dragonpulse"], "", ab, "adamant", (0, 32, 0, 32, 0, 0))
    base_c = mean_hp_lost(battle(atk(), lucario("innerfocus")), "dragonclaw", "splash", "side_two")
    ag_c = mean_hp_lost(battle(atk(), lucario("auraguard")), "dragonclaw", "splash", "side_two")
    base_s = mean_hp_lost(battle(atk(), lucario("innerfocus")), "dragonpulse", "splash", "side_two")
    ag_s = mean_hp_lost(battle(atk(), lucario("auraguard")), "dragonpulse", "splash", "side_two")
    mb_c = mean_hp_lost(battle(atk("moldbreaker"), lucario("auraguard")), "dragonclaw", "splash", "side_two")
    check("Aura Guard halves contact damage", abs(ag_c / base_c - 0.5) < 0.06, f"{ag_c:.1f} vs {base_c:.1f}")
    check("Aura Guard leaves non-contact damage", abs(ag_s - base_s) < 0.5, f"{ag_s:.1f} vs {base_s:.1f}")
    check("Mold Breaker ignores Aura Guard", abs(mb_c - base_c) < 0.5, f"{mb_c:.1f} vs {base_c:.1f}")
    # Mega Evolving Lucario with Lucarionite Z now gives Aura Guard
    st = battle(mon("lucario", ["splash"], "lucarionitez", "innerfocus"), mon("pikachu", ["splash"]))
    after = outcomes(st, "splash-mega", "splash")[0][1].side_one.pokemon[0]
    check("Lucario-Mega-Z gets Aura Guard", after.ability.lower() == "auraguard", after.ability)


# ---------------- Stance Change + King's Shield
def stance_change():
    sp = (32, 32, 0, 0, 0, 2)
    shield = lambda: mon("aegislash", ["shadowclaw", "kingsshield", "shadowball", "swordsdance"], "", "stancechange", "adamant", sp)
    blade = lambda: mon("aegislashblade", ["shadowclaw", "kingsshield", "shadowball", "swordsdance"], "", "stancechange", "adamant", sp)
    foe = lambda: mon("gengar", ["shadowball", "splash", "drainpunch"], "", "cursedbody", "serious", (32, 0, 0, 0, 0, 0))
    # Shield forme attacking: becomes Blade before the hit and deals Blade-forme damage
    st = battle(shield(), foe())
    after = outcomes(st, "shadowclaw", "splash")[0][1].side_one.pokemon[0]
    want_atk = math.floor((140 + 20 + 32) * 1.1); want_def = 50 + 20
    check("attacking turns Aegislash to Blade", after.id.lower() == "aegislashblade", after.id)
    check("Blade stats after the change", (after.attack, after.defense) == (want_atk, want_def),
          f"{(after.attack, after.defense)} vs {(want_atk, want_def)}")
    d_shield = mean_hp_lost(battle(shield(), foe()), "shadowclaw", "splash")
    d_blade = mean_hp_lost(battle(blade(), foe()), "shadowclaw", "splash")
    check("Shield-forme attack hits as hard as Blade forme", abs(d_shield - d_blade) < 0.5, f"{d_shield:.1f} vs {d_blade:.1f}")
    # status move other than King's Shield: no change
    after = outcomes(battle(shield(), foe()), "swordsdance", "splash")[0][1].side_one.pokemon[0]
    check("Swords Dance keeps Shield forme", after.id.lower() == "aegislash", after.id)
    # King's Shield from Blade: back to Shield, blocks the hit, contact attacker -1 Atk
    st = battle(blade(), mon("lucario", ["crunch", "darkpulse"], "", "innerfocus", "adamant", (0, 32, 0, 32, 0, 0)))
    res = outcomes(st, "kingsshield", "crunch")
    a = res[0][1]
    check("King's Shield returns to Shield forme", a.side_one.pokemon[0].id.lower() == "aegislash", a.side_one.pokemon[0].id)
    check("King's Shield blocks the hit", all(r[1].side_one.pokemon[0].hp == st.side_one.pokemon[0].hp for r in res))
    check("blocked contact move: attacker Atk -1", all(r[1].side_two.attack_boost == -1 for r in res),
          str([r[1].side_two.attack_boost for r in res]))
    hit = outcomes(battle(blade(), mon("lucario", ["crunch", "darkpulse"], "", "innerfocus", "adamant", (0, 32, 0, 32, 0, 0))),
                   "swordsdance", "crunch")
    check("control: Crunch does hit Aegislash without King's Shield",
          any(r[1].side_one.pokemon[0].hp < st.side_one.pokemon[0].hp for r in hit))
    res = outcomes(st, "kingsshield", "darkpulse")
    check("blocked non-contact move: no Atk drop, no damage",
          all(r[1].side_two.attack_boost == 0 and r[1].side_one.pokemon[0].hp == st.side_one.pokemon[0].hp for r in res))
    # switching out from Blade: back to Shield
    st = battle(blade(), foe(), my_reserve=[mon("pikachu", ["splash"])])
    a = outcomes(st, "pikachu", "splash")[0][1]
    check("switching out returns Aegislash to Shield", a.side_one.pokemon[0].id.lower() == "aegislash", a.side_one.pokemon[0].id)


# ---------------- Shed Tail
def shed_tail():
    worm = lambda frac: mon("orthworm", ["shedtail", "bodypress", "irondefense", "stealthrock"], "leftovers", "eartheater",
                           "impish", (32, 0, 32, 0, 0, 0), frac)
    mate = lambda: mon("skeledirge", ["torchsong", "slackoff"], "", "unaware")
    foe = lambda: mon("garchomp", ["earthquake", "splash"])
    full = battle(worm(1.0), foe(), my_reserve=[mate()])
    check("Shed Tail offered at full HP with a teammate", "shedtail" in options(full), str(options(full)))
    alone = battle(worm(1.0), foe(), my_reserve=[mon("skeledirge", ["torchsong"], hp_frac=0)])
    check("Shed Tail dropped with no teammate left", "shedtail" not in options(alone), str(options(alone)))
    a = outcomes(alone, "shedtail", "splash")[0][1]
    check("Shed Tail with no teammate: no HP cost, no Substitute",
          a.side_one.pokemon[0].hp == alone.side_one.pokemon[0].hp and "substitute" not in str(a.side_one.volatile_statuses).lower())
    maxhp = full.side_one.pokemon[0].maxhp
    half_up = (maxhp + 1) // 2
    at = battle(worm(half_up / maxhp + 1e-9), foe(), my_reserve=[mate()])
    check("HP exactly ceil(max/2): Shed Tail dropped", at.side_one.pokemon[0].hp == half_up and "shedtail" not in options(at),
          f"hp {at.side_one.pokemon[0].hp}/{maxhp}")
    above = battle(worm((half_up + 1) / maxhp + 1e-9), foe(), my_reserve=[mate()])
    check("HP ceil(max/2)+1: Shed Tail offered", "shedtail" in options(above), f"hp {above.side_one.pokemon[0].hp}")
    a = outcomes(full, "shedtail", "splash")[0][1]
    check("Shed Tail costs ceil(maxhp/2)", full.side_one.pokemon[0].hp - a.side_one.pokemon[0].hp == half_up,
          f"{full.side_one.pokemon[0].hp - a.side_one.pokemon[0].hp} vs {half_up}")


# ---------------- FIX 6: Mega twin merge (fp_worker._mega_merged_select)
def mega_merge():
    from types import SimpleNamespace as NS
    import random

    def res(opts):          # opts: {choice: (visits, mean score)}
        side = [NS(move_choice=k, visits=v, total_score=v * sc) for k, (v, sc) in opts.items()]
        return [(NS(side_one=side, total_visits=sum(v for v, _ in opts.values())), 1.0, 0)]

    def picks(opts, n=400):
        random.seed(1)
        out = {}
        for _ in range(n):
            c = W._mega_merged_select(res(opts))
            out[c] = out.get(c, 0) + 1
        return out
    # split twins: the plain switch wins Foul Play's own pick 100% of the time... but the family wins after merging
    split = {"switch garchomp": (160, 0.15), "icepunch": (150, 0.16), "icepunch-mega": (148, 0.16), "earthquake": (40, 0.1)}
    random.seed(1)
    orig = [W._orig_select_main(res(split)) for _ in range(400)]
    check("unmerged: twins lose to the switch", orig.count("switch garchomp") > orig.count("icepunch-mega"), str({k: orig.count(k) for k in set(orig)}))
    pk = picks(split)
    check("merged: the Ice Punch family is picked, with Mega", pk.get("icepunch-mega", 0) > 0.6 * 400 and "icepunch" not in pk, str(pk))
    # near-equal twins: Mega
    pk = picks({"blazekick": (70, 0.531), "blazekick-mega": (20, 0.518)})
    check("tie between twins (score within 0.02): Mega", pk == {"blazekick-mega": 400}, str(pk))
    # search clearly prefers waiting: keep waiting
    pk = picks({"powerwhip": (97, 0.733), "powerwhip-mega": (3, 0.575)})
    check("search clearly prefers waiting: waits", pk == {"powerwhip": 400}, str(pk))
    # more visits but no better score: Mega
    pk = picks({"dragondance": (64, 0.489), "dragondance-mega": (40, 0.480)})
    check("more visits, score not 0.02 better: Mega", pk == {"dragondance-mega": 400}, str(pk))
    # no Mega option at all: Foul Play's own rule unchanged
    random.seed(1); a = [W._orig_select_main(res({"a": (60, .5), "b": (50, .5)})) for _ in range(200)]
    random.seed(1); b = [W._mega_merged_select(res({"a": (60, .5), "b": (50, .5)})) for _ in range(200)]
    check("no Mega option: identical to Foul Play's pick", a == b)


# ---------------- FIX 7: Illusion guard (fp_worker._sample_remove_guarded)
def illusion_guard():
    from fp.battle.state import Battler, Pokemon
    import fp.search.bss as SB
    import random
    b = Battler()
    b.active = Pokemon("zoroarkhisui", 50); b.active.revealed = True
    names = ["heatran", "golisopod", "clefable"]
    b.reserve = [Pokemon(n, 50) for n in names]
    aff = {n: 1.0 for n in names}
    for p in b.reserve:
        p.revealed = True
    try:
        W._orig_sample_remove(b, aff); crashed = False
    except IndexError:
        crashed = True
    check("unguarded: all reserve revealed -> IndexError", crashed)
    random.seed(2)
    got = {SB.sample_pkmn_to_remove(b, aff).name for _ in range(60)}
    check("guarded: samples from the reserve instead", got == set(names), str(got))
    b.reserve[2].revealed = False
    random.seed(3); a = [W._orig_sample_remove(b, aff).name for _ in range(50)]
    random.seed(3); c = [SB.sample_pkmn_to_remove(b, aff).name for _ in range(50)]
    check("guarded: identical to Foul Play when an unrevealed Pokemon is left", a == c and set(a) == {"clefable"}, str(set(a)))


# ---------------- FIX 8: zero-visit guard (fp_worker._guard_zero_visits), the Revival Blessing crash
def zero_visit_guard():
    from types import SimpleNamespace as NS
    import random
    import fp.search.main as SM

    def res(opts, total=None):
        side = [NS(move_choice=k, visits=v, total_score=v * 0.5) for k, v in opts.items()]
        return NS(side_one=side, total_visits=sum(opts.values()) if total is None else total)
    dead = [(res({"switch pawmot": 0, "switch metagross": 0}, total=1000), 1.0, 0)]
    try:
        W._orig_select_main(dead); crashed = False
    except ZeroDivisionError:
        crashed = True
    check("unguarded: a sample with no visited option -> ZeroDivisionError", crashed)
    random.seed(4)
    got = {SM.select_move_from_mcts_results(dead) for _ in range(60)}
    check("guarded: picks one of the listed options", got == {"switch pawmot", "switch metagross"}, str(got))
    good = (res({"a": 60, "b": 50, "c": 5}), 0.7, 1)
    random.seed(5); x = [SM.select_move_from_mcts_results([good, dead[0]]) for _ in range(100)]
    random.seed(5); y = [W._wrap_select(W._mega_merged_select)([good]) for _ in range(100)]
    check("guarded: a dead sample is left out, the rest is Foul Play's pick", x == y, str(set(x)))
    both = [good, (res({"a": 10, "b": 40}), 0.3, 2)]
    random.seed(6); x = [SM.select_move_from_mcts_results(both) for _ in range(100)]
    random.seed(6); y = [W._wrap_select(W._mega_merged_select)(both) for _ in range(100)]
    check("guarded: identical to Foul Play when every sample has visits", x == y)


if __name__ == "__main__":
    aura_guard(); stance_change(); shed_tail(); mega_merge(); illusion_guard(); zero_visit_guard()
    print(f"{len(FAILS)} failures")
    sys.exit(1 if FAILS else 0)
