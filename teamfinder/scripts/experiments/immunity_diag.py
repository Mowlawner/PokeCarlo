"""Why does the bot attack into an immunity (Ground into an on-field Gyarados, and others)? (2026-12-26 bot fixes)

Every decision of either side where the chosen move does nothing to the target *in its current forme* by the bot's own
calc (type immunity, Levitate / Earth Eater / Flash Fire / Water Absorb ... as the bot believes them) is recorded with:
  - locked: Choice-locked (one move available) -- the alternative was a switch
  - the chosen option's value and the best alternative's value (and what it was)
  - the bot's belief about the target: a sampled Mega forme it scores against instead (and that forme's types)
  - the predicted foe switch: the greedy scorer's foe weights / target probabilities
  - whether the move would hit the believed Mega forme, and whether the target's *real* set is immune (diag knows it)

  immunity_diag.py run GAMES TEAM [TEAM ...]   # TEAM = .txt paste; vs the 300-team training pool, both sides diagnosed
  immunity_diag.py report

Policies: search-d1-allystay (singles: the greedy scorer) on both sides, current calc rules unless --old.
Output: data/runs/immunity/events.jsonl, data/runs/immunity/decisions.json (decision counts).
"""
from __future__ import annotations

import asyncio, json, sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2])); sys.path.insert(0, str(Path(__file__).resolve().parent))
from teamfinder import battle, mdusage, showdown                              # noqa: E402
from teamfinder.bot.greedy import GreedyPolicy                                # noqa: E402
from teamfinder.bot.state import BattleView                                   # noqa: E402
from teamfinder.dex import to_id                                              # noqa: E402
from teamfinder.evaluate import Evaluator, OpponentPool, ResultCache          # noqa: E402
from teamfinder.formats import get_format                                     # noqa: E402

OUT = Path("data/runs/immunity")
BASE = "search-d1-allystay"
COUNTS = Counter()


def _desc(o) -> str:
    if o.kind == "move":
        return o.move + ("+mega" if o.mega else "")
    if o.kind == "switch":
        return "switch:" + to_id(getattr(o.order.order, "species", "?"))
    return o.kind


def diagnose(policy, battle_obj, order, real_teams: dict):
    COUNTS["decisions"] += 1
    scored = getattr(policy, "_diag_scored", None)
    mv = getattr(order, "order", None)
    move_id = getattr(mv, "id", None)
    if scored is None or not move_id or move_id not in policy.dex.moves:
        return
    data = policy.dex.moves[move_id]
    if data["category"] == "Status":
        return
    COUNTS["attacks"] += 1
    view = BattleView.build(battle_obj, policy.dex, policy.guesser, policy.own_sets)
    me, foe = (view.me[0] if view.me else None), (view.opp[0] if view.opp else None)
    if me is None or foe is None:
        return
    mega = bool(getattr(order, "mega", False))
    cur = view.dmg(me, foe, move_id, atk_mega=mega, dfn_mega=False)
    if cur.rolls:
        return
    COUNTS["into_immunity"] += 1
    as_mega = view.dmg(me, foe, move_id, atk_mega=mega, dfn_mega=True) if foe.mega_calc else None
    ranked = sorted(scored, key=lambda x: -x[0])
    chosen_v = next((v for v, o in ranked if o.order is order or (o.kind == "move" and o.move == move_id)), None)
    alt = [(v, o) for v, o in ranked if not (o.kind == "move" and o.move == move_id)]
    locked = len(battle_obj.available_moves) == 1
    # the real target: is its real set immune too? (types are visible, so this is about abilities / items)
    real = None
    foe_species = to_id(foe.poke.species)
    for s in real_teams.get(id(policy), ()):
        if to_id(s.species) == foe_species or to_id(policy.dex.out_of_battle(foe.poke.species)) == to_id(s.species):
            real = {"ability": to_id(s.ability or ""), "item": to_id(s.item or "")}
    rec = {
        "tag": battle_obj.battle_tag, "turn": battle_obj.turn, "user": me.calc.species, "move": move_id,
        "move_type": data["type"], "target": foe.calc.species, "target_types": list(foe.calc.types),
        "target_ability_believed": foe.calc.ability, "target_real": real,
        "locked": locked, "chosen_value": chosen_v,
        "best_alt": (alt[0][0], _desc(alt[0][1])) if alt else None,
        "top": [(round(v, 3), _desc(o)) for v, o in ranked[:5]],
        "believed_mega": foe.mega_calc.species if foe.mega_calc else None,
        "believed_mega_types": list(foe.mega_calc.types) if foe.mega_calc else None,
        "hits_believed_mega": bool(as_mega and as_mega.rolls),
        "foe_weights": getattr(policy, "_diag_weights", None),
        "policy": getattr(policy, "label", None),
    }
    with (OUT / "events.jsonl").open("a") as fh:
        fh.write(json.dumps(rec, default=str) + "\n")


def install(real_teams: dict):
    """Wrap GreedyPolicy so every singles decision keeps its scored options, then diagnose after choosing."""
    orig_pick, orig_choose = GreedyPolicy._pick, GreedyPolicy.choose_move
    orig_singles = GreedyPolicy._choose_singles

    def _pick(self, scored):
        self._diag_scored = list(scored)
        return orig_pick(self, scored)

    def _choose_singles(self, battle_obj, view):
        self._diag_scored = None
        order = orig_singles(self, battle_obj, view)
        return order

    def choose_move(self, battle_obj):
        order = orig_choose(self, battle_obj)
        try:
            diagnose(self, battle_obj, order, real_teams)
        except Exception as e:      # diagnostics must not change games
            COUNTS["diag_errors"] += 1
            COUNTS[f"err:{type(e).__name__}:{e}"[:120]] += 1
        return order
    GreedyPolicy._pick, GreedyPolicy.choose_move, GreedyPolicy._choose_singles = _pick, choose_move, _choose_singles


def run(games: int, paths: list[str], old: bool = False):
    showdown.ensure_server(); OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "events.jsonl").write_text("")
    spec = get_format("singles-md"); ctx = battle.policy_context(spec)
    opps = mdusage.load_pool("train")
    from noprior_judge import get_team
    real_teams: dict = {}
    install(real_teams)
    pol = BASE + ("~oldcalc" if old else "")
    for p in paths:
        team = get_team(p)

        async def go():
            ev = Evaluator(spec, ctx, OpponentPool(opps, seed=0), policy=pol, opponent_policy=pol, games_per_opponent=games,
                           concurrency=2, cache=None, crn=1)
            runner = await ev._get_runner()
            # each side's diagnosis needs the other side's real team (both sides share battle tags: key by policy)
            orig_play = runner.play

            async def play(ta, tb, *a, **k):
                real_teams[id(runner.player_a.policy)] = tb.sets
                real_teams[id(runner.player_b.policy)] = ta.sets
                return await orig_play(ta, tb, *a, **k)
            runner.play = play
            r = await ev.evaluate(team)
            return sum(m.wins for m in r.matchups), sum(m.games for m in r.matchups)
        w, g = asyncio.run(go())
        print(f"{Path(p).stem}: won {w}/{g}", flush=True)
    (OUT / "decisions.json").write_text(json.dumps(dict(COUNTS)))
    print(dict(COUNTS))


def report():
    ev = [json.loads(x) for x in (OUT / "events.jsonl").read_text().splitlines() if x.strip()]
    counts = json.loads((OUT / "decisions.json").read_text())
    print(f"decisions {counts.get('decisions')}, attacks {counts.get('attacks')}, into an immunity {len(ev)}")
    kinds = Counter()
    for e in ev:
        if e["locked"]:
            k = "locked"
        elif e["believed_mega"] and e["hits_believed_mega"]:
            k = "free: scored vs a believed Mega forme it hits"
        else:
            k = "free: other"
        kinds[k] += 1
    print("by cause:", dict(kinds))
    by_pair = Counter((e["move_type"], e["target"], "locked" if e["locked"] else ("mega-belief" if e["hits_believed_mega"] else "free"))
                      for e in ev)
    for k, v in by_pair.most_common(15):
        print(f"  {v:4d}  {k}")
    free = [e for e in ev if not e["locked"]]
    print("\nexamples (free choices):")
    for e in free[:8]:
        print(f"  {e['user']} {e['move']} -> {e['target']} {e['target_types']} (believed ability {e['target_ability_believed']}, "
              f"real {e['target_real']}); believed Mega {e['believed_mega']} {e['believed_mega_types']}; "
              f"chosen {e['chosen_value']}, best alternative {e['best_alt']}; top {e['top'][:3]}")
    other = [e for e in free if not e["hits_believed_mega"]]
    print(f"\nfree, not explained by a Mega belief: {len(other)}")
    for e in other[:10]:
        print(f"  {e['user']} {e['move']} ({e['move_type']}) -> {e['target']} {e['target_types']} believed ability "
              f"{e['target_ability_believed']} real {e['target_real']}; chosen {e['chosen_value']}, best alt {e['best_alt']}")


if __name__ == "__main__":
    if sys.argv[1] == "run":
        old = "--old" in sys.argv
        run(int(sys.argv[2]), [a for a in sys.argv[3:] if a != "--old"], old)
    else:
        report()
