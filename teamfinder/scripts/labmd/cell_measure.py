"""Move use, KOs and bring per Pokemon for chosen (our team, lab opponent) cells, in the real report's terms (per 100 battles).

Plays GAMES games per cell with our side half `greedy-mt` and half `greedy-mt+lab100` (the 50/50 blend; opponents
`greedy-mt`), CRN, and parses the raw protocol: `|move|` lines per side (calls from other moves excluded), faints credited
to the last opposing Pokemon whose move damaged the fainted one (the lab does not publish its crediting rule, so KOs are an
approximation), brought = species that entered the field. Compares with data/lab-md reports.

    cell_measure.py OUT.json team_key:Opponent Name [...]      (team keys as in lab_md_check.TEAMS)
"""
from __future__ import annotations

import asyncio, json, re, sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(Path(__file__).resolve().parent))
from teamfinder import battle, labreport, showdown          # noqa: E402
from teamfinder.dex import to_id                            # noqa: E402
from teamfinder.formats import get_format                   # noqa: E402
from teamfinder.teams import TeamFile                       # noqa: E402
import lab_md_check as C                                    # noqa: E402

GAMES = 200


def parse_game(lines: list[list[str]], me: str) -> dict:
    """me = 'p1' or 'p2'. Returns per side ('ours'/'opp'): moves {species: {move: uses}}, ko {species: n}, brought set."""
    side = lambda ident: "ours" if ident[:2] == me else "opp"
    names: dict = {}                     # ident 'p1a: Nick' -> species
    out = {s: {"moves": defaultdict(lambda: defaultdict(int)), "ko": defaultdict(int), "brought": set()} for s in ("ours", "opp")}
    last_hit: dict = {}                  # target ident key -> attacker (side, species)
    mover = None
    for m in lines:
        kind = m[1] if len(m) > 1 else ""
        if kind in ("switch", "drag", "replace") and len(m) > 3:
            key = m[2].split(":")[0][:2] + ":" + m[2].split(":", 1)[1].strip()
            sp = m[3].split(",")[0].replace("-Mega-Y", "").replace("-Mega-X", "").replace("-Mega", "")
            names[key] = sp
            out[side(m[2])]["brought"].add(sp)
        elif kind == "move" and len(m) > 3:
            if any(x.startswith("[from]") for x in m[4:]):
                continue
            key = m[2].split(":")[0][:2] + ":" + m[2].split(":", 1)[1].strip()
            sp = names.get(key, key)
            out[side(m[2])]["moves"][sp][m[3]] += 1
            mover = (side(m[2]), sp)
        elif kind == "-damage" and len(m) > 3 and mover is not None and not any(x.startswith("[from]") for x in m[4:]):
            key = m[2].split(":")[0][:2] + ":" + m[2].split(":", 1)[1].strip()
            if side(m[2]) != mover[0]:
                last_hit[key] = mover
        elif kind == "faint" and len(m) > 2:
            key = m[2].split(":")[0][:2] + ":" + m[2].split(":", 1)[1].strip()
            att = last_hit.get(key)
            if att is not None:
                out[att[0]]["ko"][att[1]] += 1
        elif kind == "turn":
            mover = None
    return out


async def measure_cell(spec, team, opp, games: int) -> dict:
    ctx = battle.policy_context(spec)
    agg = {s: {"moves": defaultdict(lambda: defaultdict(int)), "ko": defaultdict(int), "brought": defaultdict(int)}
           for s in ("ours", "opp")}
    wins = n = 0
    for half, pol in enumerate(("greedy-mt", "greedy-mt+lab100")):
        r = battle.MatchRunner(spec.sim_format, battle.make_policy(pol, ctx, 1), battle.make_policy("greedy-mt", ctx, 2),
                               concurrency=2, validate=False)
        r.player_a.tracking.log = {}
        res = await r.play(team, opp, games // 2, crn=C.CRN + 77 + half)
        wins += sum(1 for g in res.games if g.winner == "a"); n += len(res.games)
        for tag, b in r.player_a.battles.items():
            g = parse_game(r.player_a.tracking.log.get(tag, []), b.player_role)
            for s in ("ours", "opp"):
                for sp, mv in g[s]["moves"].items():
                    for k, v in mv.items():
                        agg[s]["moves"][sp][k] += v
                for sp, v in g[s]["ko"].items():
                    agg[s]["ko"][sp] += v
                for sp in g[s]["brought"]:
                    agg[s]["brought"][sp] += 1
    return {"wins": wins, "games": n,
            **{s: {"moves": {k: dict(v) for k, v in agg[s]["moves"].items()}, "ko": dict(agg[s]["ko"]),
                   "brought": dict(agg[s]["brought"])} for s in agg}}


def main(out: str, cells: list[str]):
    showdown.ensure_server()
    spec = get_format("doubles-md")
    tf = TeamFile.load(str(ROOT / "my_teams.txt"))
    pool = {t.name: t for t in C.lab_pool()}
    res = json.loads(Path(out).read_text()) if Path(out).exists() else {}
    for cell in cells:
        if cell in res:
            continue
        tk, opp = cell.split(":", 1)
        res[cell] = asyncio.run(measure_cell(spec, tf.get(C.TEAMS[tk]), pool[opp], GAMES))
        Path(out).write_text(json.dumps(res))
        print(cell, f"{100 * res[cell]['wins'] / res[cell]['games']:.1f}%", flush=True)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
