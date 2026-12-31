"""Mega audit (2): Mega Evolve every Mega in our Reg M-D pools inside poke-engine (via Foul Play's own state
conversion) and compare the evolved forme's stats, types, ability and speed with Showdown 59d1ddf.

  vendor/fp/.venv-latest/bin/python teamfinder/scripts/foulplay/mega_engine_check.py SD_MEGAS.json OUT.json

SD_MEGAS.json comes from data/runs/megaaudit/sd_megas.js (Dex.forFormat('gen9championsbssregmd')). Two spreads per Mega:
neutral nature with uneven stat points, and Adamant / Modest / Jolly with 32s, so a stat swap or a nature slip shows up.
"""
from __future__ import annotations

import json, math, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import fp_worker as W                                                   # noqa: E402  (configures Foul Play, no network)

W.configure("megacheck", "gen9championsbssregmd", 100, 100, None)
from fp.battle.state import Battle, Pokemon                             # noqa: E402
from fp.battle.helpers import normalize_name                            # noqa: E402
from fp.search.poke_engine_helpers import battle_to_poke_engine_state   # noqa: E402
from poke_engine import generate_instructions                           # noqa: E402

NAT = {"hardy": {}, "adamant": {"atk": 1.1, "spa": 0.9}, "modest": {"spa": 1.1, "atk": 0.9}, "jolly": {"spe": 1.1, "spa": 0.9}}
KEYS = ["hp", "atk", "def", "spa", "spd", "spe"]


def champions_stats(base, sp, nature):
    out = {"hp": base["hp"] + 75 + sp[0]}
    for i, k in enumerate(KEYS[1:], 1):
        out[k] = math.floor((base[k] + 20 + sp[i]) * NAT[nature].get(k, 1.0))
    return out


def evolve(base_species, stone, nature, sp):
    b = Battle("megacheck")
    b.pokemon_format = "gen9championsbssregmd"
    b.generation = b.format_spec.generation
    b.battle_type = b.format_spec.battle_type
    me = Pokemon(normalize_name(base_species), 50)
    me.item = normalize_name(stone)
    me.add_move("splash")
    me.set_spread(nature, list(sp))
    foe = Pokemon("pikachu", 50)
    foe.add_move("splash")
    b.user.active, b.opponent.active = me, foe
    b.user.reserve, b.opponent.reserve = [], []
    st = battle_to_poke_engine_state(b)
    ins = generate_instructions(st, "splash-mega", "splash")
    after = st.apply_instructions(ins[0])
    p = after.side_one.pokemon[0]
    return {"id": p.id.lower(), "types": [t.lower() for t in p.types if t.lower() != "typeless"], "ability": p.ability.lower(),
            "stats": {"hp": p.maxhp, "atk": p.attack, "def": p.defense, "spa": p.special_attack,
                      "spd": p.special_defense, "spe": p.speed}, "mega_evolved": p.mega_evolved}


def main(sd_path, out_path):
    sd = json.loads(Path(sd_path).read_text())
    rows, bad = [], 0
    for mega, s in sorted(sd.items()):
        phys = s["baseStats"]["atk"] >= s["baseStats"]["spa"]
        for nature, sp in (("hardy", (7, 13, 2, 21, 9, 14)), ("jolly" if phys else "modest", (2, 32, 0, 0, 0, 32)),
                           ("adamant" if phys else "modest", (32, 32, 2, 0, 0, 0))):
            row = {"mega": mega, "nature": nature, "sp": sp}
            try:
                e = evolve(s["baseSpecies"], s["stone"], nature, sp)
            except BaseException as ex:                               # noqa: BLE001  (engine panics are BaseException)
                row.update(error=f"{type(ex).__name__}: {ex}"); rows.append(row); bad += 1; continue
            want = champions_stats(s["baseStats"], sp, nature)
            want["hp"] = champions_stats(s["base"]["baseStats"], sp, nature)["hp"]   # HP is kept from the base forme
            diffs = {}
            if normalize_name(mega) != e["id"]:
                diffs["id"] = (e["id"], normalize_name(mega))
            if not e["mega_evolved"]:
                diffs["mega_evolved"] = False
            et, wt = sorted(e["types"]), sorted(normalize_name(t) for t in s["types"])
            if et != wt:
                diffs["types"] = (et, wt)
            if e["ability"] != normalize_name(s["ability"]):
                diffs["ability"] = (e["ability"], normalize_name(s["ability"]))
            for k in KEYS:
                if e["stats"][k] != want[k]:
                    diffs[k] = (e["stats"][k], want[k])
            row.update(engine=e, showdown=want, diffs=diffs)
            bad += bool(diffs)
            rows.append(row)
    Path(out_path).write_text(json.dumps(rows, indent=1))
    for r in rows:
        if r.get("error") or r.get("diffs"):
            print(r["mega"], r["nature"], r.get("error") or r["diffs"])
    print(f"{len(rows)} checks, {bad} with differences")


if __name__ == "__main__":
    main(*sys.argv[1:3])
