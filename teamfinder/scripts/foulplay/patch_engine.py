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
    followup(root)
    print("patched", root)


def ensure(path: Path, anchor: str, replacement: str, marker: str, count: int = 1):
    """Replace `anchor` by `replacement` unless `marker` is already in the file (idempotent insertions)."""
    s = path.read_text()
    if marker in s:
        return
    n = s.count(anchor)
    if n != count:
        raise SystemExit(f"{path.name}: expected {count} match(es) of {anchor[:60]!r}, found {n}")
    path.write_text(s.replace(anchor, replacement))


def followup(root: Path):
    """Mega-audit follow-up (2026-12-31 evening), each checked against Showdown 59d1ddf:
    - Aura Guard (Lucario-Mega-Z): contact damage taken x0.5, ignored by Mold Breaker (data/abilities.ts auraguard).
    - Stance Change: Aegislash takes Blade forme before a damaging move and Shield forme before King's Shield, with stats
      recalculated; it returns to Shield forme on switch-out. Base stats for both formes added (engine had none).
    - King's Shield protects (it was a volatile nothing read) and lowers a contact attacker's Attack by 1.
    - Shed Tail: fails with no teammate able to switch in or a Substitute already up, needs HP > ceil(maxhp/2) and costs
      ceil(maxhp/2) (engine: floor); a Shed Tail that must fail is dropped from the move options unless it is the only one.
    """
    ab = root / "src/genx/abilities.rs"
    bs = root / "src/genx/base_stats.rs"
    gi = root / "src/genx/generate_instructions.rs"
    ce = root / "src/genx/choice_effects.rs"
    st = root / "src/genx/state.rs"

    # --- Aura Guard
    sub(ab, "        FIREMANE,\n    },\n    default = NONE", "        FIREMANE,\n        AURAGUARD,\n    },\n    default = NONE")
    sub(ab, "        | Abilities::FLUFFY\n        | Abilities::QUEENLYMAJESTY",
        "        | Abilities::FLUFFY\n        | Abilities::AURAGUARD\n        | Abilities::QUEENLYMAJESTY")
    ensure(ab, "        Abilities::FLUFFY => {\n            if attacker_choice.flags.contact {",
           """        Abilities::AURAGUARD => {
            // Champions Aura Guard (Showdown 59d1ddf): contact damage taken x0.5
            if attacker_choice.flags.contact {
                attacker_choice.base_power *= 0.5;
            }
        }
        Abilities::FLUFFY => {
            if attacker_choice.flags.contact {""", "Champions Aura Guard")
    s = bs.read_text()
    key = "(PokemonName::LUCARIO, Items::LUCARIONITEZ) => Some(MegaEvolveData {"
    i = s.index(key); j = s.index("}),", i); block = s[i:j]
    if "Abilities::AURAGUARD," not in block:
        assert "Abilities::ADAPTABILITY," in block, block
        bs.write_text(s[:i] + block.replace("Abilities::ADAPTABILITY,", "Abilities::AURAGUARD,") + s[j:])

    # --- Stance Change
    ensure(bs, "            PokemonName::PALAFINHERO => (100, 160, 97, 106, 87, 100),\n",
           "            PokemonName::PALAFINHERO => (100, 160, 97, 106, 87, 100),\n"
           "            PokemonName::AEGISLASH => (60, 50, 140, 50, 140, 60),\n"
           "            PokemonName::AEGISLASHBLADE => (60, 140, 50, 140, 50, 60),\n", "PokemonName::AEGISLASHBLADE =>")
    ensure(ab, "        Abilities::GORILLATACTICS => {\n            let ins = get_choice_move_disable_instructions(active_pkmn, side_ref, &choice.move_id);",
           """        Abilities::STANCECHANGE => {
            // Stance Change (Champions, Showdown 59d1ddf onModifyMove): Blade forme before a damaging move,
            // Shield forme before King's Shield; stats are recalculated from the new forme's base stats
            let target = if choice.move_id == Choices::KINGSSHIELD {
                Some(PokemonName::AEGISLASH)
            } else if choice.category != MoveCategory::Status {
                Some(PokemonName::AEGISLASHBLADE)
            } else {
                None
            };
            if let Some(target) = target {
                if (active_pkmn.id == PokemonName::AEGISLASH
                    || active_pkmn.id == PokemonName::AEGISLASHBLADE)
                    && active_pkmn.id != target
                {
                    instructions.instruction_list.push(Instruction::FormeChange(
                        FormeChangeInstruction {
                            side_ref: *side_ref,
                            name_change: target as i16 - active_pkmn.id as i16,
                        },
                    ));
                    active_pkmn.id = target;
                    active_pkmn.recalculate_stats(side_ref, instructions);
                }
            }
        }
        Abilities::GORILLATACTICS => {
            let ins = get_choice_move_disable_instructions(active_pkmn, side_ref, &choice.move_id);""", "Stance Change (Champions")
    ensure(ab, "        Abilities::ZEROTOHERO => {\n            if active_pkmn.id == PokemonName::PALAFIN {",
           """        Abilities::STANCECHANGE => {
            // Stance Change: back to Shield forme on switch-out
            if active_pkmn.id == PokemonName::AEGISLASHBLADE {
                instructions.instruction_list.push(Instruction::FormeChange(
                    FormeChangeInstruction {
                        side_ref: *side_ref,
                        name_change: PokemonName::AEGISLASH as i16 - active_pkmn.id as i16,
                    },
                ));
                active_pkmn.id = PokemonName::AEGISLASH;
                active_pkmn.recalculate_stats(side_ref, instructions);
            }
        }
        Abilities::ZEROTOHERO => {
            if active_pkmn.id == PokemonName::PALAFIN {""", "Stance Change: back to Shield")

    # --- King's Shield
    sub(gi, "const PROTECT_VOLATILES: [PokemonVolatileStatus; 6] = [\n    PokemonVolatileStatus::PROTECT,",
        "const PROTECT_VOLATILES: [PokemonVolatileStatus; 7] = [\n    PokemonVolatileStatus::PROTECT,\n    PokemonVolatileStatus::KINGSSHIELD,")
    sub(gi, """        || defending_side
            .volatile_statuses
            .contains(&PokemonVolatileStatus::SILKTRAP))
        && choice.flags.protect""", """        || defending_side
            .volatile_statuses
            .contains(&PokemonVolatileStatus::SILKTRAP)
        || defending_side
            .volatile_statuses
            .contains(&PokemonVolatileStatus::KINGSSHIELD))
        && choice.flags.protect""")
    ensure(gi, """            })
        }
    }
}

fn generate_instructions_from_existing_status_conditions(""", """            })
        } else if defending_side
            .volatile_statuses
            .contains(&PokemonVolatileStatus::KINGSSHIELD)
            && choice.flags.contact
        {
            // King's Shield (Showdown 59d1ddf): a blocked contact move lowers the attacker's Attack by 1
            choice.boost = Some(Boost {
                target: MoveTarget::User,
                boosts: StatBoosts {
                    attack: -1,
                    defense: 0,
                    special_attack: 0,
                    special_defense: 0,
                    speed: 0,
                    accuracy: 0,
                },
            })
        }
    }
}

fn generate_instructions_from_existing_status_conditions(""", "King's Shield (Showdown 59d1ddf)")
    sub(gi, """            PokemonVolatileStatus::SILKTRAP,
            PokemonVolatileStatus::ENDURE,
        ];

        let mut protect_vs = None;""", """            PokemonVolatileStatus::SILKTRAP,
            PokemonVolatileStatus::ENDURE,
            PokemonVolatileStatus::KINGSSHIELD,
        ];

        let mut protect_vs = None;""")

    # --- Shed Tail
    sub(ce, """            let sub_current_health = attacking_side.substitute_health;
            let active_pkmn = attacking_side.get_active();
            let sub_target_health = active_pkmn.maxhp / 4;
            let pkmn_health_reduction = if choice.move_id == Choices::SHEDTAIL {
                active_pkmn.maxhp / 2
            } else {
                sub_target_health
            };
            if active_pkmn.hp > pkmn_health_reduction {""", """            let sub_current_health = attacking_side.substitute_health;
            // Shed Tail (Showdown 59d1ddf): fails with no teammate able to switch in; costs ceil(maxhp / 2)
            let shed_tail_fails =
                choice.move_id == Choices::SHEDTAIL && attacking_side.shed_tail_must_fail();
            let active_pkmn = attacking_side.get_active();
            let sub_target_health = active_pkmn.maxhp / 4;
            let pkmn_health_reduction = if choice.move_id == Choices::SHEDTAIL {
                (active_pkmn.maxhp + 1) / 2
            } else {
                sub_target_health
            };
            if !shed_tail_fails && active_pkmn.hp > pkmn_health_reduction {""")
    ensure(st, "impl Side {\n    // generates BSS team preview options\n", """impl Side {
    // Shed Tail must fail (Showdown 59d1ddf): HP <= ceil(maxhp / 2), a Substitute already up, or no teammate able to
    // switch in
    pub fn shed_tail_must_fail(&self) -> bool {
        let active = self.get_active_immutable();
        if active.hp <= (active.maxhp + 1) / 2
            || self
                .volatile_statuses
                .contains(&PokemonVolatileStatus::SUBSTITUTE)
        {
            return true;
        }
        let mut iter = self.pokemon.into_iter();
        while let Some(p) = iter.next() {
            if p.hp > 0 && iter.pokemon_index != self.active_index {
                return false;
            }
        }
        true
    }

    // drop a Shed Tail that must fail from the move options, unless nothing else is left
    pub fn drop_failing_shed_tail(&self, options: &mut Vec<MoveChoice>) {
        if !self.shed_tail_must_fail() {
            return;
        }
        let active = self.get_active_immutable();
        let kept: Vec<MoveChoice> = options
            .iter()
            .cloned()
            .filter(|m| match m {
                MoveChoice::Move(i) | MoveChoice::MoveTera(i) | MoveChoice::MoveMega(i) => {
                    active.moves[i].id != Choices::SHEDTAIL
                }
                _ => true,
            })
            .collect();
        if !kept.is_empty() {
            *options = kept;
        }
    }

    // generates BSS team preview options
""", "fn shed_tail_must_fail")
    ensure(st, "        if side_one_options.len() == 0 {\n            side_one_options.push(MoveChoice::None);\n        }",
           "        self.side_one.drop_failing_shed_tail(&mut side_one_options);\n"
           "        self.side_two.drop_failing_shed_tail(&mut side_two_options);\n"
           "        if side_one_options.len() == 0 {\n            side_one_options.push(MoveChoice::None);\n        }",
           "drop_failing_shed_tail(&mut side_one_options)")
    ensure(st, "        if s1_options.len() == 0 {\n            s1_options.push(MoveChoice::None);\n        }\n        if s2_options.len() == 0 {",
           "        self.side_one.drop_failing_shed_tail(&mut s1_options);\n"
           "        self.side_two.drop_failing_shed_tail(&mut s2_options);\n"
           "        if s1_options.len() == 0 {\n            s1_options.push(MoveChoice::None);\n        }\n        if s2_options.len() == 0 {",
           "drop_failing_shed_tail(&mut s1_options)")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
