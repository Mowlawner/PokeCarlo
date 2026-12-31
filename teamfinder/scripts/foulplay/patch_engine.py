"""Small Reg M-D data fixes to poke-engine 61a305a (step 2), so its Champions data matches our Showdown 59d1ddf.

  python3 patch_engine.py ENGINE_DIR      # edits a `git archive 61a305a` export in place (idempotent); then rebuild

Every value below was checked against Showdown's Champions dex (Dex.forFormat('gen9championsbssregmd')).
- Mega abilities in mega_evolve_target: Golisopod-Mega Tough Claws (engine Emergency Exit), Garchomp-Mega-Z Levitate
  (Sand Force), Absol-Mega-Z Sharpness (Magic Bounce), Heatran-Mega Water Compaction (Flash Fire).
- Starmie-Mega base Attack 100 (engine 140, which Huge Power then doubles).
- Champions move overrides: Make It Rain 120 BP / 95% (engine override 95 BP / 100%), Rock Slide 95% with a 20% flinch
  (90% / 30%), Freeze-Dry has no freeze chance (10%), Armor Cannon lowers the user's Def and SpD by 1 (no drop).
- Toxic Boost in Champions: 2x, physical moves only (engine 1.5x on any move; other generations keep the engine's value).
"""
from __future__ import annotations

import sys
from pathlib import Path


def sub(path: Path, old: str, new: str, count: int = 1):
    s = path.read_text()
    if new in s and old not in s:
        return                                   # already applied
    n = s.count(old)
    if n != count:
        raise SystemExit(f"{path.name}: expected {count} match(es) of {old[:60]!r}, found {n}")
    path.write_text(s.replace(old, new))


def main(root: Path):
    bs = root / "src/genx/base_stats.rs"
    for poke, item, old_ab, new_ab in (("GOLISOPOD", "GOLISOPITE", "EMERGENCYEXIT", "TOUGHCLAWS"),
                                       ("GARCHOMP", "GARCHOMPITEZ", "SANDFORCE", "LEVITATE"),
                                       ("ABSOL", "ABSOLITEZ", "MAGICBOUNCE", "SHARPNESS"),
                                       ("HEATRAN", "HEATRANITE", "FLASHFIRE", "WATERCOMPACTION")):
        s = bs.read_text()
        key = f"(PokemonName::{poke}, Items::{item}) => Some(MegaEvolveData {{"
        i = s.index(key)
        j = s.index("}),", i)
        block = s[i:j]
        if f"Abilities::{new_ab}," in block:
            continue
        assert f"Abilities::{old_ab}," in block, (poke, block)
        bs.write_text(s[:i] + block.replace(f"Abilities::{old_ab},", f"Abilities::{new_ab},") + s[j:])
    sub(bs, "PokemonName::STARMIEMEGA => (60, 140, 105, 130, 105, 120)", "PokemonName::STARMIEMEGA => (60, 100, 105, 130, 105, 120)")
    sub(bs, """                ability: Abilities::HUGEPOWER,
                base_stats: (60, 140, 105, 130, 105, 120),""", """                ability: Abilities::HUGEPOWER,
                base_stats: (60, 100, 105, 130, 105, 120),""")

    ch = root / "src/choices.rs"
    sub(ch, "    moves.get_mut(&Choices::MAKEITRAIN).unwrap().base_power = 95.0;\n",
        """    moves.get_mut(&Choices::MAKEITRAIN).unwrap().base_power = 120.0; // Showdown 59d1ddf champions: 120 BP, 95%
    moves.get_mut(&Choices::MAKEITRAIN).unwrap().accuracy = 95.0;
    // Reg M-D data fixes (teamfinder scripts/foulplay/patch_engine.py), checked against Showdown 59d1ddf
    moves.get_mut(&Choices::ROCKSLIDE).unwrap().accuracy = 95.0;
    moves.get_mut(&Choices::ROCKSLIDE).unwrap().secondaries = Some(vec![Secondary {
        chance: 20.0,
        target: MoveTarget::Opponent,
        effect: Effect::VolatileStatus(PokemonVolatileStatus::FLINCH),
    }]);
    moves.get_mut(&Choices::FREEZEDRY).unwrap().secondaries = None;
    moves.get_mut(&Choices::ARMORCANNON).unwrap().boost = Some(Boost {
        target: MoveTarget::User,
        boosts: StatBoosts {
            attack: 0,
            defense: -1,
            special_attack: 0,
            special_defense: -1,
            speed: 0,
            accuracy: 0,
        },
    });
""")

    ab = root / "src/genx/abilities.rs"
    sub(ab, """        Abilities::TOXICBOOST => {
            if attacking_pkmn.status == PokemonStatus::POISON
                || attacking_pkmn.status == PokemonStatus::TOXIC
            {
                attacker_choice.base_power *= 1.5;
            }
        }""", """        Abilities::TOXICBOOST => {
            if attacking_pkmn.status == PokemonStatus::POISON
                || attacking_pkmn.status == PokemonStatus::TOXIC
            {
                if cfg!(feature = "champions") {
                    // Champions: 2x, physical moves only (Showdown 59d1ddf data/mods/champions/abilities.ts)
                    if attacker_choice.category == MoveCategory::Physical {
                        attacker_choice.base_power *= 2.0;
                    }
                } else {
                    attacker_choice.base_power *= 1.5;
                }
            }
        }""")
    print("patched", root)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
