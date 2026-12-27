"""Doubles parity, step 1 (pikapro venv): play N random-legal-choice games in pikapro's championsvgc (Reg M-D) on random proven-team pairs with
Showdown's Gen 5 PRNG seeds, and save teams, seed, choices (in order), winner, turns and the spectator log.
  dbl_parity_gen.py N OUT.json [seed]"""
import json, random, sys
from pathlib import Path
import pikapro
N = int(sys.argv[1]); out = sys.argv[2]; S = int(sys.argv[3]) if len(sys.argv) > 3 else 1
pool = json.loads(Path("teamfinder/data/runs/pikapro_doubles/pool.json").read_text(encoding="utf-8"))
rng = random.Random(S); games = []; mega_games = 0
for g in range(N):
    a, b = rng.sample(pool, 2); seed = [rng.randrange(1, 65536) for _ in range(4)]
    bt = pikapro.Battle("championsvgc", [a["text"], b["text"]], seed=seed, log=True)
    choices = []; pol = random.Random(rng.random())
    for _ in range(2000):
        if bt.over: break
        for side in ("p1", "p2"):
            if bt.request_kind(side) == "wait": continue
            ch = pol.choice(bt.legal_choices(side)); s = str(ch)
            bt.submit(side, ch); choices.append((side, s))
    games.append({"a": a["id"], "b": b["id"], "teams": [a["text"], b["text"]], "seed": seed, "choices": choices, "over": bt.over, "winner": bt.winner,
                  "turns": bt.turn, "log": bt.log("spectator"), "mega_used": any("mega" in c[1] for c in choices)})
Path(out).write_text(json.dumps(games), encoding="utf-8")
print(len(games), "games;", sum(x["over"] for x in games), "finished;", sum(x["mega_used"] for x in games), "with a Mega choice; mean turns", sum(x["turns"] for x in games) / len(games))
