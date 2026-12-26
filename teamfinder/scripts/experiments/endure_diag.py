"""How often do the new calc rules change the doubles bot's chosen move? (2026-12-26 doubles calc check, protocol
benchmarks/preregistered/doubles_calc_check_protocol.md, item 2.)

At every decision of both players (new calc, `search-d1-allystay`) the policy is asked three times with identical random
generator states: with Focus Sash / Sturdy modelling switched off, with Parental Bond switched off, with nothing
switched off (a control that must match the played order), and as played. A
decision counts as changed by a rule when the order with the rule off differs from the order played. Only the played
order is sent, so the games themselves are ordinary new-calc games.

  endure_diag.py run [GAMES]     # default 1000 pairs from the doubles training pool, 1 game each; writes
                                 # data/runs/endure_diag.json (in-process, 2 concurrent battles; run under nice)
  endure_diag.py report
"""
from __future__ import annotations

import asyncio, json, sys, time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2])); sys.path.insert(0, str(Path(__file__).resolve().parent))
from teamfinder import battle, showdown                                    # noqa: E402
from teamfinder.battlepool import BattlePool, Job                          # noqa: E402
from teamfinder.calc import calc_rules, rules_off, rules_on                # noqa: E402
from teamfinder.formats import get_format                                  # noqa: E402
import bot_ab                                                              # noqa: E402

OUT = Path("data/runs/endure_diag.json")
PILOT = "search-d1-allystay"
REC: dict = {"decisions": 0, "changed": Counter(), "games_changed": {}, "examples": {"endure": [], "pb": [], "control": []}}


def _install(policy):
    orig = policy.choose_move

    def choose_move(b):
        policy.focus(b.battle_tag)
        rngs = [r for r in (getattr(policy, "rng", None), getattr(getattr(policy, "guesser", None), "rng", None),
                            getattr(policy, "sim_rng", None)) if r is not None]
        states = [r.getstate() for r in rngs]
        off, on = rules_off(), rules_on()
        alt = {}
        for rule in ("endure", "pb", "control"):        # control: the same rules again (must never differ)
            with calc_rules(off | ({rule} - {"control"}), on):
                alt[rule] = orig(b).message
            for r, s in zip(rngs, states):
                r.setstate(s)
        order = orig(b)
        REC["decisions"] += 1
        for rule, msg in alt.items():
            if msg != order.message:
                REC["changed"][rule] += 1
                REC["games_changed"].setdefault(rule, set()).add(b.battle_tag)
                if len(REC["examples"][rule]) < 40:
                    REC["examples"][rule].append({
                        "battle": b.battle_tag, "turn": b.turn, "played": order.message, f"without_{rule}": msg,
                        "mine": [p.species if p else None for p in b.active_pokemon],
                        "foes": [p.species if p else None for p in b.opponent_active_pokemon],
                        "foe_items": [p.item if p else None for p in b.opponent_active_pokemon],
                        "foe_hp": [round(p.current_hp_fraction, 2) if p else None for p in b.opponent_active_pokemon]})
        return order
    policy.choose_move = choose_move
    return policy


battle.BEHAVIOUR_OPTS["cfcount"] = _install


def run(games: int = 1000):
    showdown.ensure_server()
    teams = bot_ab.load_teams(True)
    pairs = bot_ab.pairs_for(games, 7)        # seed 7: not the A/B's pairs (seed 0)
    spec = get_format("doubles-md")
    t0 = time.perf_counter()
    pol = PILOT + "~cfcount"

    async def go():
        bp = BattlePool(spec, policy=pol, opponent_policy=pol, pairs=2, concurrency=1, seed=7)
        res = []
        for st in range(0, games, 100):
            chunk = pairs[st:st + 100]
            res += await bp.run([Job(teams[x], teams[y], 1, tag=i, crn=bot_ab.CRN + 7) for i, (x, y) in enumerate(chunk)])
            print(f"{st + len(chunk)}/{games} games, {REC['decisions']} decisions, changed {dict(REC['changed'])} "
                  f"({time.perf_counter() - t0:.0f}s)", flush=True)
        return res, bp.failed_jobs
    res, failed = asyncio.run(go())
    out = {"games": sum(r.wins + r.losses + r.ties for r in res), "failed_jobs": failed, "decisions": REC["decisions"],
           "changed": dict(REC["changed"]), "games_changed": {k: len(v) for k, v in REC["games_changed"].items()},
           "examples": REC["examples"], "wall": time.perf_counter() - t0}
    OUT.write_text(json.dumps(out, indent=1))
    report()


def report():
    d = json.loads(OUT.read_text())
    n, g = d["decisions"], d["games"]
    print(f"{g} games ({d['failed_jobs']} failed jobs), {n} decisions (both players)")
    for rule, label in (("endure", "Focus Sash / Sturdy"), ("pb", "Parental Bond"), ("control", "control (no change)")):
        c, gc = d["changed"].get(rule, 0), d["games_changed"].get(rule, 0)
        print(f"  {label:20} changed the order in {c} decisions ({100 * c / n:.2f}%), in {gc} of {g} games "
              f"({100 * gc / g:.1f}%)")


if __name__ == "__main__":
    if sys.argv[1] == "run":
        run(int(sys.argv[2]) if len(sys.argv) > 2 else 1000)
    else:
        report()
