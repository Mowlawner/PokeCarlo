"""Log reading for the 2026-12-25 Reg M-D singles no-prior finalists (results/2026-12-25-singles-md-noprior.md).

  noprior_logs.py run GAMES PASTE [PASTE ...]   # logged games vs the 184 held-out opponents (CRN 1), one json per team
  noprior_logs.py report PASTE [PASTE ...]      # event counts: Parental Bond second hits, Megas used, Disguise,
                                                #   Dragon Dance, Illusion / Choice-lock opponents, our wasted moves

Pilots: search-d1-allystay on both sides (the judge's bot bring). Nice 19, 2 concurrent battles.
Output: data/runs/noprior/logs/<paste stem>.json. Not part of the pass rule (protocol: log reading is information only).
"""
from __future__ import annotations

import asyncio, json, sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2])); sys.path.insert(0, str(Path(__file__).resolve().parent))
from teamfinder import battle, showdown                                         # noqa: E402
from teamfinder.evaluate import Evaluator, OpponentPool, ResultCache            # noqa: E402
from teamfinder.formats import get_format                                       # noqa: E402
from noprior_judge import get_team, heldout_all                                 # noqa: E402

DIR = Path("data/runs/noprior/logs")
PILOT = "search-d1-allystay"


def run(games: int, paths: list[str]):
    showdown.ensure_server(); DIR.mkdir(parents=True, exist_ok=True)
    spec = get_format("singles-md"); ctx = battle.policy_context(spec)
    opps = heldout_all()
    for p in paths:
        team = get_team(p)

        async def go():
            ev = Evaluator(spec, ctx, OpponentPool(opps, seed=0), policy=PILOT, opponent_policy=PILOT, games_per_opponent=games,
                           concurrency=2, cache=ResultCache(DIR / "logs.sqlite"), crn=1, crn_shared=True)
            runner = await ev._get_runner()
            runner.player_a.tracking.log = {}
            r = await ev.evaluate(team)
            tr = runner.player_a.tracking
            return {"opp": {m.opponent.name: [m.wins, m.games] for m in r.matchups}, "logs": tr.log,
                    "played": {k: list(v) for k, v in tr.played.items()}}
        d = asyncio.run(go())
        (DIR / f"{Path(p).stem}.json").write_text(json.dumps(d))
        w = sum(v[0] for v in d["opp"].values()); g = sum(v[1] for v in d["opp"].values())
        print(f"{Path(p).stem}: {w}/{g} won, {len(d['logs'])} logs", flush=True)


def _our_side(lines) -> str | None:
    for m in lines:
        if len(m) > 2 and m[1] == "request" and m[2].startswith("{"):
            try:
                return json.loads(m[2])["side"]["id"]
            except (KeyError, ValueError):
                continue
    return None


def _winner_side(lines) -> str | None:
    names = {m[2]: m[3] for m in lines if len(m) > 3 and m[1] == "player"}
    for m in lines:
        if len(m) > 2 and m[1] == "win":
            return next((s for s, n in names.items() if n == m[2]), None)
    return None


def analyse(lines, me):
    """Counters for one game. Lines are protocol messages with a leading '' field."""
    c = Counter()
    msgs = [m[1:] for m in lines if len(m) > 1]
    species = {}                                     # ident ('p1a: Nick') -> current species
    foe_species = set()
    i = 0
    while i < len(msgs):
        m = msgs[i]
        k = m[0]
        if k in ("switch", "drag", "replace") and len(m) > 2:
            species[m[1].split(":")[0][:2] + ":" + m[1].split(":", 1)[1]] = m[2].split(",")[0]
            if not m[1].startswith(me):
                foe_species.add(m[2].split(",")[0])
        if k == "detailschange" and len(m) > 2:
            species[m[1].split(":")[0][:2] + ":" + m[1].split(":", 1)[1]] = m[2].split(",")[0]
        if k == "poke" and len(m) > 2 and m[1] != me:
            foe_species.add(m[2].split(",")[0])
        side = lambda who: "ours" if who.startswith(me) else "foe"            # noqa: E731
        if k == "-mega" and len(m) > 2:
            c[("mega", side(m[1]), m[2])] += 1
        if k == "replace":
            c[("illusion-revealed", side(m[1]))] += 1
        if k == "-activate" and len(m) > 2 and "Disguise" in m[2]:
            c[("disguise", side(m[1]))] += 1
        if k == "-immune" and len(m) > 1:
            c[("immune-hit-on", side(m[1]))] += 1      # a move went into an immunity; the mover is the other side
        if k == "-fail" and len(m) > 1:
            c[("move-failed", side(m[1]))] += 1
        if k == "move" and len(m) > 3:
            atk, mv, tgt = m[1], m[2], m[3]
            key = atk.split(":")[0][:2] + ":" + atk.split(":", 1)[1]
            sp = species.get(key, "")
            if mv == "Dragon Dance":
                c[("dragondance", side(atk), sp)] += 1
            # collect this move's direct-hit damage lines on the target until the next action
            j, hits, sash = i + 1, [], False
            while j < len(msgs) and msgs[j][0] not in ("move", "switch", "drag", "turn", "upkeep", ""):
                x = msgs[j]
                if x[0] == "-damage" and len(x) > 2 and x[1] == tgt and len(x) == 3:
                    hits.append(x[2])
                if x[0] in ("-enditem", "-activate") and len(x) > 2 and x[1] == tgt and ("Focus Sash" in x[2] or "Sturdy" in x[2]):
                    sash = True
                if x[0] == "-hitcount" and len(x) > 2 and x[1] == tgt:
                    c[("hitcount", side(atk), sp, x[2])] += 1
                j += 1
            if sp == "Kangaskhan-Mega" and hits:
                s = side(atk)
                c[("kanga-attack", s)] += 1
                if len(hits) == 2 and hits[1].startswith("0") and not hits[0].startswith("0"):
                    c[("kanga-2nd-hit-ko", s)] += 1
                    if sash:
                        c[("kanga-2nd-hit-ko-through-sash/sturdy", s)] += 1
                if hits[-1].startswith("0"):
                    c[("kanga-ko", s)] += 1
        i += 1
    return c, foe_species


ILLUSION = {"Zoroark", "Zoroark-Hisui", "Zorua", "Zorua-Hisui"}


def report(paths: list[str]):
    for p in paths:
        stem = Path(p).stem
        d = json.loads((DIR / f"{stem}.json").read_text())
        tot, games, wins = Counter(), 0, 0
        illu = [0, 0]; dd_games = [0, 0]
        for tag, lines in d["logs"].items():
            me = _our_side(lines)
            if me is None:
                continue
            c, foes = analyse(lines, me)
            won = _winner_side(lines) == me
            games += 1; wins += won
            tot.update(c)
            if foes & ILLUSION:
                illu[0] += 1; illu[1] += won
            if any(k[0] == "dragondance" and k[1] == "ours" for k in c):
                dd_games[0] += 1; dd_games[1] += won
        print(f"\n== {stem}: {games} logged games, won {100 * wins / max(games, 1):.1f}%")
        ka, k2, kk = tot[("kanga-attack", "ours")], tot[("kanga-2nd-hit-ko", "ours")], tot[("kanga-ko", "ours")]
        if ka:
            print(f"  our Mega Kangaskhan: {ka} attacks, {kk} KOs, {k2} KOs landed by the 2nd Parental Bond hit "
                  f"({100 * k2 / max(kk, 1):.0f}% of its KOs; {tot[('kanga-2nd-hit-ko-through-sash/sturdy', 'ours')]} through Sash/Sturdy)")
        fa, f2 = tot[("kanga-attack", "foe")], tot[("kanga-2nd-hit-ko", "foe")]
        if fa:
            print(f"  opposing Mega Kangaskhan: {fa} attacks, {tot[('kanga-ko', 'foe')]} KOs, {f2} by the 2nd hit")
        megas = {k[2]: v for k, v in tot.items() if k[0] == "mega" and k[1] == "ours"}
        print(f"  our Mega Evolutions (per game): " + ", ".join(f"{s} {100 * v / games:.0f}%" for s, v in sorted(megas.items(), key=lambda x: -x[1])))
        dd = {k[2]: v for k, v in tot.items() if k[0] == "dragondance" and k[1] == "ours"}
        if dd:
            print(f"  our Dragon Dance: {dd}; games with one: {dd_games[0]} (won {100 * dd_games[1] / max(dd_games[0], 1):.0f}%)")
        print(f"  Disguise: ours busted {tot[('disguise', 'ours')]}, foe's {tot[('disguise', 'foe')]}")
        print(f"  opponents with Illusion: {illu[0]} games (won {100 * illu[1] / max(illu[0], 1):.0f}%); "
              f"Illusion revealed: ours {tot[('illusion-revealed', 'ours')]}, foe {tot[('illusion-revealed', 'foe')]}")
        print(f"  moves into an immunity: by us {tot[('immune-hit-on', 'foe')]}, by the foe {tot[('immune-hit-on', 'ours')]}; "
              f"failed moves: ours {tot[('move-failed', 'ours')]}, foe {tot[('move-failed', 'foe')]}  (per game "
              f"{tot[('immune-hit-on', 'foe')] / games:.2f} / {tot[('immune-hit-on', 'ours')] / games:.2f})")


if __name__ == "__main__":
    if sys.argv[1] == "run":
        run(int(sys.argv[2]), sys.argv[3:])
    else:
        report(sys.argv[2:])
