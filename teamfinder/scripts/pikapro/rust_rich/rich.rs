//! The `rich` observation: [`Basic`] followed by what a player would know and work out.
//!
//! Nothing here reads a hidden fact: like every encoder it sees only a [`PlayerView`] (the public record plus the
//! player's own request and team). For the player's own side everything is visible. For the foe it uses the
//! species (public at team preview), what the log has shown (HP, status, boosts, Mega Evolution, revealed moves, items and
//! abilities that were revealed) and the dex. A foe's spread, nature, unrevealed moves, item and ability, and which of its
//! six it brings, are never read: its Speed and its damage are *estimates* from the species' base stats. Open Team Sheet
//! entries are not read directly (the public record may hold what a sheet showed, and then it is public).
//!
//! Layout (after the `basic` block):
//! - twelve Pokémon rows (own six, then foe six), [`MON_X`] values each: base stats and Mega form, Speed range after
//!   boosts, Tailwind, paralysis, weather and items, the ability and item described by what they do ([`AB`], [`IT`]),
//!   the Protect chain, and four move slots each described by what the move does ([`MV`]);
//! - damage matrices: every own move into every foe row, and every revealed foe move into every own row
//!   (type effectiveness and estimated damage as a fraction of the target's current HP, at the highest roll);
//! - Speed order of the active Pokémon (sure / possible, with Trick Room);
//! - per-side team summaries (order-free counts) and the turns field effects have run.
//!
//! No ids are encoded: a species, item or ability is its numbers and flags, so a team the net has not seen is
//! made of the same kinds of numbers as one it has.

use std::sync::{Mutex, OnceLock};

use pikapro::MAX_MOVES;
use pikapro::state::{SideCondition, Terrain, Weather};
use pikapro_data::{AbilityId, Dex, ItemId, MoveCategory, MoveFlags, MoveId, MoveTarget, SpeciesId, StatusId, Type};
use pikapro_view::{ItemState, PlayerView};

use super::basic::Basic;
use super::ctx::{MonRef, ROWS, Types, ViewCtx};
use super::{Encoder, flag};
use crate::tables::Tables;

const TYPES: usize = Type::COUNT;

// ---- what an ability does: (flag, abilities that have it) ---------------------------------------------------------
/// Ability flags. Indices are named by the `ab::` constants (a test pins them).
const AB_FLAGS: &[(&str, &[&str])] = &[
    ("intimidate", &["Intimidate"]),
    ("rain_speed", &["Swift Swim"]),
    ("sun_speed", &["Chlorophyll"]),
    ("sand_speed", &["Sand Rush"]),
    ("snow_speed", &["Slush Rush"]),
    ("unburden", &["Unburden"]),
    ("terrain_speed", &["Surge Surfer"]),
    ("quick_feet", &["Quick Feet"]),
    ("sets_rain", &["Drizzle", "Primordial Sea"]),
    ("sets_sun", &["Drought", "Orichalcum Pulse", "Desolate Land"]),
    ("sets_sand", &["Sand Stream", "Sand Spit"]),
    ("sets_snow", &["Snow Warning"]),
    ("sets_terrain", &["Electric Surge", "Grassy Surge", "Misty Surge", "Psychic Surge", "Hadron Engine", "Seed Sower"]),
    ("atk_x2", &["Huge Power", "Pure Power"]),
    ("guts", &["Guts"]),
    ("technician", &["Technician"]),
    ("sheer_force", &["Sheer Force"]),
    ("stab_boost", &["Adaptability"]),
    ("contact_boost", &["Tough Claws"]),
    ("move_class_boost", &["Strong Jaw", "Iron Fist", "Sharpness", "Mega Launcher", "Punk Rock", "Steelworker", "Transistor", "Dragon's Maw", "Rocky Payload"]),
    ("tinted_lens", &["Tinted Lens"]),
    ("reduces_super_effective", &["Solid Rock", "Filter", "Prism Armor"]),
    ("halves_at_full_hp", &["Multiscale", "Shadow Shield"]),
    ("fur_coat", &["Fur Coat"]),
    ("thick_fat", &["Thick Fat"]),
    ("priority_status", &["Prankster"]),
    ("priority_flying", &["Gale Wings"]),
    ("stat_drop_reaction", &["Defiant", "Competitive", "Contrary"]),
    ("stat_drop_immune", &["Clear Body", "White Smoke", "Full Metal Body", "Hyper Cutter", "Mirror Armor", "Inner Focus", "Oblivious", "Own Tempo", "Scrappy"]),
    ("mold_breaker", &["Mold Breaker", "Teravolt", "Turboblaze"]),
    ("magic_bounce", &["Magic Bounce"]),
    ("magic_guard", &["Magic Guard"]),
    ("protean", &["Protean", "Libero"]),
    ("switch_heal", &["Regenerator", "Natural Cure"]),
    ("contact_punish", &["Rough Skin", "Iron Barbs", "Flame Body", "Static", "Poison Point", "Effect Spore", "Cute Charm", "Gooey", "Tangling Hair", "Mummy", "Pickpocket"]),
    ("redirects", &["Lightning Rod", "Storm Drain"]),
    ("ally_support", &["Friend Guard", "Telepathy", "Healer", "Hospitality", "Costar", "Power Spot"]),
];
/// Absorbing / immunity abilities by the type they nullify: one flag per type after [`AB_FLAGS`].
const AB_IMMUNE: &[(Type, &[&str])] = &[
    (Type::Ground, &["Levitate", "Earth Eater"]),
    (Type::Fire, &["Flash Fire", "Well-Baked Body"]),
    (Type::Water, &["Water Absorb", "Storm Drain", "Dry Skin"]),
    (Type::Electric, &["Volt Absorb", "Lightning Rod", "Motor Drive"]),
    (Type::Grass, &["Sap Sipper"]),
];
/// Indices into an ability's row.
pub(crate) mod ab {
    pub const INTIMIDATE: usize = 0;
    pub const RAIN_SPEED: usize = 1;
    pub const SUN_SPEED: usize = 2;
    pub const SAND_SPEED: usize = 3;
    pub const SNOW_SPEED: usize = 4;
    pub const UNBURDEN: usize = 5;
    pub const TERRAIN_SPEED: usize = 6;
    pub const QUICK_FEET: usize = 7;
    pub const SETS_RAIN: usize = 8;
    pub const SETS_SUN: usize = 9;
    pub const SETS_SAND: usize = 10;
    pub const SETS_SNOW: usize = 11;
    pub const SETS_TERRAIN: usize = 12;
    pub const ATK_X2: usize = 13;
    pub const GUTS: usize = 14;
    pub const STAB_BOOST: usize = 17;
    pub const TINTED_LENS: usize = 20;
    pub const REDUCES_SE: usize = 21;
    pub const HALVES_FULL: usize = 22;
    pub const FUR_COAT: usize = 23;
    pub const THICK_FAT: usize = 24;
}
/// Values in an ability's row: the flags, then the 18 immunity types.
const AB: usize = AB_FLAGS.len() + TYPES;

// ---- what an item does --------------------------------------------------------------------------------------------
const IT_FLAGS: &[(&str, &[&str])] = &[
    ("choice_atk", &["Choice Band"]),
    ("choice_spa", &["Choice Specs"]),
    ("choice_spe", &["Choice Scarf"]),
    ("life_orb", &["Life Orb"]),
    ("focus_sash", &["Focus Sash"]),
    ("leftovers", &["Leftovers", "Black Sludge"]),
    ("assault_vest", &["Assault Vest"]),
    ("eviolite", &["Eviolite"]),
    ("rocky_helmet", &["Rocky Helmet"]),
    ("expert_belt", &["Expert Belt"]),
    ("weakness_policy", &["Weakness Policy"]),
    ("covert_cloak", &["Covert Cloak"]),
    ("clear_amulet", &["Clear Amulet"]),
    ("safety_goggles", &["Safety Goggles"]),
    ("air_balloon", &["Air Balloon"]),
    ("slow_speed", &["Iron Ball", "Macho Brace"]),
    ("herb", &["Mental Herb", "White Herb", "Power Herb"]),
    ("light_clay", &["Light Clay"]),
    ("weather_rock", &["Damp Rock", "Heat Rock", "Smooth Rock", "Icy Rock"]),
    ("terrain_extender", &["Terrain Extender"]),
    ("shell_bell", &["Shell Bell"]),
    ("crit_item", &["Scope Lens", "Razor Claw"]),
    ("quick_claw", &["Quick Claw"]),
    ("status_orb", &["Flame Orb", "Toxic Orb"]),
    ("booster_energy", &["Booster Energy"]),
    ("misc_offense", &["Wide Lens", "Zoom Lens", "Loaded Dice", "Punching Glove", "Muscle Band", "Wise Glasses", "King's Rock", "Razor Fang"]),
];
/// Items that raise one type's moves (x1.2): one flag per type after the named flags and the dex flags.
const IT_TYPE: &[(Type, &[&str])] = &[
    (Type::Normal, &["Silk Scarf"]),
    (Type::Fire, &["Charcoal"]),
    (Type::Water, &["Mystic Water"]),
    (Type::Electric, &["Magnet"]),
    (Type::Grass, &["Miracle Seed"]),
    (Type::Ice, &["Never-Melt Ice"]),
    (Type::Fighting, &["Black Belt"]),
    (Type::Poison, &["Poison Barb"]),
    (Type::Ground, &["Soft Sand"]),
    (Type::Flying, &["Sharp Beak"]),
    (Type::Psychic, &["Twisted Spoon"]),
    (Type::Bug, &["Silver Powder"]),
    (Type::Rock, &["Hard Stone"]),
    (Type::Ghost, &["Spell Tag"]),
    (Type::Dragon, &["Dragon Fang"]),
    (Type::Dark, &["Black Glasses"]),
    (Type::Steel, &["Metal Coat"]),
    (Type::Fairy, &["Fairy Feather"]),
];
pub(crate) mod it {
    pub const CHOICE_ATK: usize = 0;
    pub const CHOICE_SPA: usize = 1;
    pub const CHOICE_SPE: usize = 2;
    pub const LIFE_ORB: usize = 3;
    pub const ASSAULT_VEST: usize = 6;
    pub const EVIOLITE: usize = 7;
    pub const EXPERT_BELT: usize = 9;
    pub const SLOW_SPEED: usize = 15;
}
/// Named flags + the four dex-derived flags (berry, gem, choice, Mega Stone) + 18 type-boost flags.
const IT_NAMED: usize = IT_FLAGS.len();
const IT: usize = IT_NAMED + 4 + TYPES;

// ---- what a move does ---------------------------------------------------------------------------------------------
const MV_NAMES: [&str; MV] = [
    "priority", "accuracy", "target_foe", "target_ally", "target_spread_foes", "target_spread_all", "target_user", "target_ally_side", "target_field",
    "contact", "protectable", "sound", "crit", "multihit", "drain", "recoil", "heal", "inflicts_brn", "inflicts_par", "inflicts_slp", "inflicts_frz",
    "inflicts_psn", "inflicts_tox", "flinch", "confusion", "drops_atk", "drops_def", "drops_spa", "drops_spd", "drops_spe", "raises_atk", "raises_def",
    "raises_spa", "raises_spd", "raises_spe", "self_switch", "force_switch", "ohko", "self_destruct", "charge", "recharge", "protect_like", "redirect",
    "first_turn_only", "tailwind", "screen", "guard_side", "hazard", "weather_sun", "weather_rain", "weather_sand", "weather_snow", "terrain_electric",
    "terrain_grassy", "terrain_misty", "terrain_psychic", "trick_room", "helping_hand", "variable_power", "secondary_chance",
];
const MV: usize = 60;
pub(crate) mod mv {
    pub const PRIORITY: usize = 0;
    pub const TARGET_SPREAD_FOES: usize = 4;
    pub const TARGET_SPREAD_ALL: usize = 5;
    pub const PROTECT_LIKE: usize = 41;
    pub const REDIRECT: usize = 42;
    pub const FIRST_TURN: usize = 43;
    pub const TAILWIND: usize = 44;
    pub const SCREEN: usize = 45;
    pub const GUARD_SIDE: usize = 46;
    pub const HAZARD: usize = 47;
    pub const WEATHER: usize = 48; // four flags: sun, rain, sand, snow
    pub const TERRAIN: usize = 52; // four flags: electric, grassy, misty, psychic
    pub const TRICK_ROOM: usize = 56;
    pub const HELPING_HAND: usize = 57;
    pub const VARIABLE_POWER: usize = 58;
}

/// What is worked out once per dex: the descriptor rows of every move, ability and item, and the Mega forme of each species.
pub(crate) struct RichData {
    pub(crate) moves: Vec<[f32; MV]>,
    /// Highest number of hits (1 for a single-hit move).
    pub(crate) hits: Vec<f32>,
    pub(crate) abilities: Vec<[f32; AB]>,
    pub(crate) items: Vec<[f32; IT]>,
    /// Species id -> the species it Mega Evolves into (the first of its stones).
    pub(crate) mega_of: Vec<Option<SpeciesId>>,
    /// Item id -> the species it Mega Evolves, with their Mega formes: `(species, mega)`.
    pub(crate) stone_pairs: Vec<&'static [(SpeciesId, SpeciesId)]>,
}

fn by_names<T: Copy>(names: &[&str], lookup: impl Fn(&str) -> Option<T>) -> Vec<T> {
    names.iter().filter_map(|n| lookup(n)).collect()
}

impl RichData {
    fn build(dex: &'static Dex) -> RichData {
        let mut abilities = vec![[0.0f32; AB]; dex.abilities.len()];
        for (k, (_, names)) in AB_FLAGS.iter().enumerate() {
            for id in by_names(names, |n| dex.ability_by_name(n)) {
                abilities[id.index()][k] = 1.0;
            }
        }
        for (t, names) in AB_IMMUNE {
            for id in by_names(names, |n| dex.ability_by_name(n)) {
                abilities[id.index()][AB_FLAGS.len() + *t as usize] = 1.0;
            }
        }
        let mut items = vec![[0.0f32; IT]; dex.items.len()];
        for (k, (_, names)) in IT_FLAGS.iter().enumerate() {
            for id in by_names(names, |n| dex.item_by_name(n)) {
                items[id.index()][k] = 1.0;
            }
        }
        for (t, names) in IT_TYPE {
            for id in by_names(names, |n| dex.item_by_name(n)) {
                items[id.index()][IT_NAMED + 4 + *t as usize] = 1.0;
            }
        }
        let mut mega_of = vec![None; dex.species.len()];
        let mut stone_pairs: Vec<&'static [(SpeciesId, SpeciesId)]> = vec![&[]; dex.items.len()];
        for (i, d) in dex.items.iter().enumerate() {
            items[i][IT_NAMED] = flag(d.is_berry);
            items[i][IT_NAMED + 1] = flag(d.is_gem);
            items[i][IT_NAMED + 2] = flag(d.is_choice);
            items[i][IT_NAMED + 3] = flag(!d.mega.is_empty());
            stone_pairs[i] = d.mega;
            for &(sp, mega) in d.mega {
                if mega_of[sp.index()].is_none() {
                    mega_of[sp.index()] = Some(mega);
                }
            }
        }
        let protect_like = by_names(
            &["Protect", "Detect", "King's Shield", "Spiky Shield", "Baneful Bunker", "Obstruct", "Silk Trap", "Burning Bulwark"],
            |n| dex.move_by_name(n),
        );
        let redirect = by_names(&["Follow Me", "Rage Powder"], |n| dex.move_by_name(n));
        let first_turn = by_names(&["Fake Out", "First Impression"], |n| dex.move_by_name(n));
        let mut moves = vec![[0.0f32; MV]; dex.moves.len()];
        let mut hits = vec![1.0f32; dex.moves.len()];
        for (i, m) in dex.moves.iter().enumerate() {
            let r = &mut moves[i];
            let id = MoveId(i as u16);
            r[mv::PRIORITY] = f32::from(m.priority.clamp(-3, 3)) / 3.0;
            r[1] = f32::from(m.accuracy.unwrap_or(100)) / 100.0;
            let t = match m.target {
                MoveTarget::Normal | MoveTarget::AdjacentFoe | MoveTarget::Any | MoveTarget::RandomNormal => 2,
                MoveTarget::AdjacentAlly | MoveTarget::AdjacentAllyOrSelf => 3,
                MoveTarget::AllAdjacentFoes => 4,
                MoveTarget::AllAdjacent => 5,
                MoveTarget::User => 6,
                MoveTarget::AllySide | MoveTarget::Allies | MoveTarget::AllyTeam => 7,
                MoveTarget::FoeSide | MoveTarget::All | MoveTarget::Scripted => 8,
            };
            r[t] = 1.0;
            let has = |f: MoveFlags| flag(m.flags.0 & f.0 != 0);
            r[9] = has(MoveFlags::CONTACT);
            r[10] = has(MoveFlags::PROTECT);
            r[11] = has(MoveFlags::SOUND);
            r[12] = flag(m.crit_ratio > 1);
            r[13] = flag(m.multihit.is_some());
            hits[i] = m.multihit.map_or(1.0, |(_, hi)| f32::from(hi.max(1)));
            let frac = |f: pikapro_data::Fraction| f32::from(f.numerator) / f32::from(f.denominator.max(1));
            r[14] = m.drain.map_or(0.0, frac);
            r[15] = m.recoil.map_or(0.0, frac);
            r[16] = m.heal.map_or(0.0, frac);
            let mut chance = 0.0f32;
            let status = |s: StatusId, p: f32, r: &mut [f32; MV]| {
                let k = match s {
                    StatusId::Burn => 17,
                    StatusId::Paralysis => 18,
                    StatusId::Sleep => 19,
                    StatusId::Freeze => 20,
                    StatusId::Poison => 21,
                    StatusId::Toxic => 22,
                };
                r[k] = r[k].max(p);
            };
            if let Some(s) = m.status {
                status(s, 1.0, r);
            }
            let user_target = matches!(m.target, MoveTarget::User);
            // `drops_*`: what it does to the foe; `raises_*`: the user's own change, signed (Close Combat is negative).
            let stages = |b: &pikapro_data::StatBoosts, own: bool, p: f32, r: &mut [f32; MV]| {
                for (k, s) in b.stages.iter().take(5).enumerate() {
                    let v = p * f32::from(*s) / 6.0;
                    if own {
                        if v.abs() > r[30 + k].abs() {
                            r[30 + k] = v;
                        }
                    } else if *s < 0 {
                        r[25 + k] = r[25 + k].max(-v);
                    }
                }
            };
            if let Some(b) = &m.boosts {
                stages(b, user_target, 1.0, r);
            }
            if let Some(b) = &m.self_boosts {
                stages(b, true, 1.0, r);
            }
            for s in m.secondaries {
                let p = f32::from(s.chance) / 100.0;
                if let Some(st) = s.status {
                    status(st, p, r);
                }
                match s.volatile_status {
                    Some("flinch") => r[23] = r[23].max(p),
                    Some("confusion") => r[24] = r[24].max(p),
                    _ => {}
                }
                if let Some(b) = &s.boosts {
                    stages(b, false, p, r);
                }
                if let Some(b) = &s.self_boosts {
                    stages(b, true, p, r);
                }
                chance = chance.max(p);
            }
            r[59] = chance;
            r[35] = flag(m.self_switch.is_some());
            r[36] = flag(m.force_switch);
            r[37] = flag(m.ohko);
            r[38] = flag(m.self_destruct);
            r[39] = has(MoveFlags::CHARGE);
            r[40] = has(MoveFlags::RECHARGE);
            r[mv::PROTECT_LIKE] = flag(protect_like.contains(&id));
            r[mv::REDIRECT] = flag(redirect.contains(&id));
            r[mv::FIRST_TURN] = flag(first_turn.contains(&id));
            match m.side_condition.map(str::to_ascii_lowercase).as_deref() {
                Some("tailwind") => r[mv::TAILWIND] = 1.0,
                Some("reflect" | "lightscreen" | "auroraveil") => r[mv::SCREEN] = 1.0,
                Some("wideguard" | "quickguard") => r[mv::GUARD_SIDE] = 1.0,
                Some("stealthrock" | "spikes" | "toxicspikes" | "stickyweb") => r[mv::HAZARD] = 1.0,
                _ => {}
            }
            match m.weather.map(str::to_ascii_lowercase).as_deref() {
                Some("sunnyday" | "desolateland") => r[mv::WEATHER] = 1.0,
                Some("raindance" | "primordialsea") => r[mv::WEATHER + 1] = 1.0,
                Some("sandstorm") => r[mv::WEATHER + 2] = 1.0,
                Some("snowscape" | "hail") => r[mv::WEATHER + 3] = 1.0,
                _ => {}
            }
            match m.terrain.map(str::to_ascii_lowercase).as_deref() {
                Some("electricterrain") => r[mv::TERRAIN] = 1.0,
                Some("grassyterrain") => r[mv::TERRAIN + 1] = 1.0,
                Some("mistyterrain") => r[mv::TERRAIN + 2] = 1.0,
                Some("psychicterrain") => r[mv::TERRAIN + 3] = 1.0,
                _ => {}
            }
            r[mv::TRICK_ROOM] = flag(m.pseudo_weather.is_some_and(|p| p.eq_ignore_ascii_case("trickroom")));
            r[mv::HELPING_HAND] = flag(m.volatile_status == Some("helpinghand"));
            r[mv::VARIABLE_POWER] = flag(m.category != MoveCategory::Status && m.base_power == 0);
        }
        RichData { moves, hits, abilities, items, mega_of, stone_pairs }
    }
}

pub(crate) fn data_for(dex: &'static Dex) -> &'static RichData {
    static CACHE: OnceLock<Mutex<Vec<(usize, &'static RichData)>>> = OnceLock::new();
    let key = dex as *const Dex as usize;
    let cache = CACHE.get_or_init(|| Mutex::new(Vec::new()));
    let mut cache = cache.lock().unwrap_or_else(|e| e.into_inner());
    if let Some(&(_, d)) = cache.iter().find(|(k, _)| *k == key) {
        return d;
    }
    let d: &'static RichData = Box::leak(Box::new(RichData::build(dex)));
    cache.push((key, d));
    d
}


// ---- one Pokémon, as far as the player can tell ---------------------------------------------------------------------
/// What the encoder works from for one row. Own rows hold exact facts; foe rows hold what is public and estimates from the
/// species' base stats (see [`foe_row`]).
#[derive(Clone, Copy, Debug, Default)]
struct Row {
    present: bool,
    own: bool,
    species: Option<SpeciesId>,
    types: Option<Types>,
    hp_cur: f32,
    hp_max: f32,
    /// Stats with stat stages applied (own: exact; foe: an estimate).
    atk: f32,
    def: f32,
    spa: f32,
    spd: f32,
    /// Speed after stages, Tailwind, paralysis, weather, terrain and known items: own exact (`lo == hi`); foe the range
    /// over every spread and nature.
    spe_lo: f32,
    spe_hi: f32,
    ability: Option<AbilityId>,
    item: Option<ItemId>,
    consumed: bool,
    status: usize,
    mega: bool,
    mega_to: Option<SpeciesId>,
    mega_avail: bool,
    moves: [Option<MoveId>; MAX_MOVES],
    uses: [u8; MAX_MOVES],
    revealed: [bool; MAX_MOVES],
    protect_chain: u8,
    turns_active: u8,
    choice_locked: bool,
}

fn stage(n: i8) -> f32 {
    let n = f32::from(n.clamp(-6, 6));
    if n >= 0.0 { (2.0 + n) / 2.0 } else { 2.0 / (2.0 - n) }
}

fn base_stats(tables: &Tables, sp: Option<SpeciesId>) -> [f32; 6] {
    sp.map_or([0.0; 6], |s| tables.dex.species[s.index()].base_stats.0.map(f32::from))
}

/// Speed multiplier from everything public or own: stages, Tailwind, paralysis, a weather/terrain Speed ability, Unburden,
/// Choice Scarf and Iron Ball. Used by both sides, from the ability and item *as known*.
fn speed_mult(ctx: &ViewCtx<'_>, rd: &RichData, side: usize, r: &Row, spe_stage: i8) -> f32 {
    let mut x = stage(spe_stage);
    if ctx.sides[side].conditions[SideCondition::Tailwind as usize].layers > 0 {
        x *= 2.0;
    }
    let field = ctx.view.field();
    let mut par = r.status == 3;
    if let Some(a) = r.ability.map(|a| &rd.abilities[a.index()]) {
        let w = field.weather;
        if a[ab::RAIN_SPEED] > 0.0 && matches!(w, Some(Weather::Rain | Weather::HeavyRain)) {
            x *= 2.0;
        }
        if a[ab::SUN_SPEED] > 0.0 && matches!(w, Some(Weather::Sun | Weather::HarshSun)) {
            x *= 2.0;
        }
        if a[ab::SAND_SPEED] > 0.0 && matches!(w, Some(Weather::Sand)) {
            x *= 2.0;
        }
        if a[ab::SNOW_SPEED] > 0.0 && matches!(w, Some(Weather::Snow)) {
            x *= 2.0;
        }
        if a[ab::TERRAIN_SPEED] > 0.0 && matches!(field.terrain, Some(Terrain::Electric)) {
            x *= 2.0;
        }
        if a[ab::UNBURDEN] > 0.0 && r.consumed {
            x *= 2.0;
        }
        if a[ab::QUICK_FEET] > 0.0 && r.status > 0 {
            x *= 1.5;
            par = false;
        }
    }
    if par {
        x *= 0.5;
    }
    if let Some(i) = r.item.map(|i| &rd.items[i.index()]) {
        if i[it::CHOICE_SPE] > 0.0 {
            x *= 1.5;
        }
        if i[it::SLOW_SPEED] > 0.0 {
            x *= 0.5;
        }
    }
    x
}

fn known_item(m: &MonRef<'_>) -> (Option<ItemId>, bool) {
    match m.item() {
        ItemState::Known(i) => (Some(i), false),
        ItemState::Gone { .. } => (None, true),
        _ => (None, false),
    }
}

/// The player's own Pokémon: everything exact.
fn own_row(ctx: &ViewCtx<'_>, rd: &RichData, side: usize, m: &MonRef<'_>) -> Row {
    let tables = ctx.tables;
    let mut r = Row { present: true, own: true, species: m.species(), types: m.types(tables), ..Row::default() };
    let base = base_stats(tables, r.species);
    let st = m.exact_stats().map_or([0.0, 0.0, 0.0, 0.0, 0.0, 0.0], |s| s.map(f32::from));
    let exact = |k: usize, est: f32| if st[k] > 0.0 { st[k] } else { est };
    let (hp, max) = m.hp();
    r.hp_cur = f32::from(hp);
    r.hp_max = f32::from(max.max(1));
    let b = m.boosts();
    r.atk = exact(1, base[1] + 20.0) * stage(b[0]);
    r.def = exact(2, base[2] + 20.0) * stage(b[1]);
    r.spa = exact(3, base[3] + 20.0) * stage(b[2]);
    r.spd = exact(4, base[4] + 20.0) * stage(b[3]);
    r.status = m.status() as usize;
    r.mega = m.is_mega();
    (r.item, r.consumed) = known_item(m);
    r.ability = m.ability().known();
    // The Mega forme its stone would give it (own item is known).
    if let (Some(i), Some(sp)) = (r.item, r.species) {
        r.mega_to = rd.stone_pairs[i.index()].iter().find(|(s, _)| *s == sp).map(|(_, mega)| *mega);
    }
    r.mega_avail = r.mega_to.is_some() && !r.mega && !ctx.sides[side].mega_used;
    for (i, mi) in m.moves().iter().enumerate() {
        r.moves[i] = mi.slot.id();
        r.uses[i] = mi.uses;
        r.revealed[i] = mi.revealed;
    }
    if let Some(a) = m.active {
        r.protect_chain = a.counters.protect_chain;
        r.turns_active = a.turns_active;
        r.choice_locked = a.choice_move.is_some();
    }
    let spe = exact(5, base[5] + 20.0) * speed_mult(ctx, rd, side, &r, b[4]);
    r.spe_lo = spe;
    r.spe_hi = spe;
    r
}

// FOE-ROW-BEGIN (a lexical test checks this function reads only public fields)
/// A foe: what the public record shows (species, HP shown, status, boosts, Mega, revealed moves, items and abilities that were
/// revealed) and estimates from the species' base stats: attack stats with the most points and no stat modifier, defences
/// and HP with half the points, Speed as the range over every spread.
fn foe_row(ctx: &ViewCtx<'_>, rd: &RichData, side: usize, m: &MonRef<'_>) -> Row {
    let tables = ctx.tables;
    let Some(p) = m.public else { return Row::default() };
    let mut r = Row { present: true, own: false, species: m.species(), types: m.types(tables), ..Row::default() };
    let base = base_stats(tables, r.species);
    let max = base[0] + 75.0 + 16.0;
    r.hp_max = max;
    r.hp_cur = m.hp_frac() * max;
    let b = m.boosts();
    r.atk = (base[1] + 20.0 + 32.0) * stage(b[0]);
    r.def = (base[2] + 20.0 + 16.0) * stage(b[1]);
    r.spa = (base[3] + 20.0 + 32.0) * stage(b[2]);
    r.spd = (base[4] + 20.0 + 16.0) * stage(b[3]);
    r.status = m.status() as usize;
    r.mega = m.is_mega();
    (r.item, r.consumed) = known_item(m);
    r.ability = m.ability().known();
    r.mega_to = r.species.and_then(|s| rd.mega_of[s.index()]);
    r.mega_avail = r.mega_to.is_some() && !r.mega && !ctx.sides[side].mega_used;
    for i in 0..MAX_MOVES {
        if let Some(rv) = p.moves.get(i) {
            r.moves[i] = Some(rv.id);
            r.uses[i] = rv.uses;
            r.revealed[i] = true;
        }
    }
    if let Some(a) = m.active {
        r.protect_chain = a.counters.protect_chain;
        r.turns_active = a.turns_active;
        r.choice_locked = a.choice_move.is_some();
    }
    let mult = speed_mult(ctx, rd, side, &r, b[4]);
    r.spe_lo = (base[5] + 20.0) * 0.9 * mult;
    r.spe_hi = (base[5] + 20.0 + 32.0) * 1.1 * mult;
    r
}
// FOE-ROW-END

// ---- damage ---------------------------------------------------------------------------------------------------------
/// `(effectiveness, estimated damage)` of `mv` from `a` into `d`: effectiveness as the multiplier over 4 (immune 0, neutral
/// 0.25, double 0.5, quadruple 1), damage as a fraction of the target's current HP at the highest roll (capped at 2),
/// with STAB, weather, spread, burn, stat stages and the known items and abilities of both. 0 for a status move; a move of
/// variable power gets its effectiveness only.
fn damage(ctx: &ViewCtx<'_>, rd: &RichData, a: &Row, mv: MoveId, d: &Row) -> (f32, f32) {
    let t = ctx.tables;
    let f = t.move_facts(mv);
    if f.category == 2 {
        return (0.0, 0.0);
    }
    let Some(dt) = d.types else { return (0.0, 0.0) };
    let ty = usize::from(f.ty);
    let mut e16 = dt.effect16(f.move_type(), t) as f32;
    let d_ab = d.ability.map(|x| &rd.abilities[x.index()]);
    if let Some(x) = d_ab {
        if ty < TYPES && x[AB_FLAGS.len() + ty] > 0.0 {
            e16 = 0.0;
        }
    }
    let eff = e16 / 64.0;
    if f.base_power == 0 || e16 == 0.0 {
        return (eff, 0.0);
    }
    let phys = f.category == 0;
    let a_ab = a.ability.map(|x| &rd.abilities[x.index()]);
    let a_it = a.item.map(|x| &rd.items[x.index()]);
    let d_it = d.item.map(|x| &rd.items[x.index()]);
    let mut atk = if phys { a.atk } else { a.spa };
    let mut def = if phys { d.def } else { d.spd };
    let mut m = 1.0f32;
    if let Some(x) = a_ab {
        if phys && x[ab::ATK_X2] > 0.0 {
            atk *= 2.0;
        }
        if phys && x[ab::GUTS] > 0.0 && a.status > 0 {
            atk *= 1.5;
        }
        if e16 < 16.0 && x[ab::TINTED_LENS] > 0.0 {
            m *= 2.0;
        }
    }
    if let Some(x) = a_it {
        if (phys && x[it::CHOICE_ATK] > 0.0) || (!phys && x[it::CHOICE_SPA] > 0.0) {
            atk *= 1.5;
        }
        if x[it::LIFE_ORB] > 0.0 {
            m *= 1.3;
        }
        if x[it::EXPERT_BELT] > 0.0 && e16 > 16.0 {
            m *= 1.2;
        }
        if ty < TYPES && x[IT_NAMED + 4 + ty] > 0.0 {
            m *= 1.2;
        }
    }
    if let Some(x) = d_it {
        if !phys && x[it::ASSAULT_VEST] > 0.0 {
            def *= 1.5;
        }
        if x[it::EVIOLITE] > 0.0 && d.species.is_some_and(|s| t.dex.species[s.index()].nfe) {
            def *= 1.5;
        }
    }
    if let Some(x) = d_ab {
        if e16 > 16.0 && x[ab::REDUCES_SE] > 0.0 {
            m *= 0.75;
        }
        if x[ab::HALVES_FULL] > 0.0 && d.hp_cur >= d.hp_max {
            m *= 0.5;
        }
        if phys && x[ab::FUR_COAT] > 0.0 {
            def *= 2.0;
        }
        if x[ab::THICK_FAT] > 0.0 && (f.move_type() == Type::Fire || f.move_type() == Type::Ice) {
            m *= 0.5;
        }
    }
    if ty < TYPES && a.types.is_some_and(|x| (x.bits() >> ty) & 1 == 1) {
        m *= if a_ab.is_some_and(|x| x[ab::STAB_BOOST] > 0.0) { 2.0 } else { 1.5 };
    }
    if phys && a.status == 1 && !a_ab.is_some_and(|x| x[ab::GUTS] > 0.0) {
        m *= 0.5;
    }
    match ctx.view.field().weather {
        Some(Weather::Sun | Weather::HarshSun) => {
            m *= if f.move_type() == Type::Fire { 1.5 } else if f.move_type() == Type::Water { 0.5 } else { 1.0 };
        }
        Some(Weather::Rain | Weather::HeavyRain) => {
            m *= if f.move_type() == Type::Water { 1.5 } else if f.move_type() == Type::Fire { 0.5 } else { 1.0 };
        }
        _ => {}
    }
    if matches!(t.dex.moves[mv.index()].target, MoveTarget::AllAdjacentFoes | MoveTarget::AllAdjacent) {
        m *= 0.75;
    }
    let raw = (22.0 * f32::from(f.base_power) * atk / def.max(1.0) / 50.0 + 2.0) * m * (e16 / 16.0) * rd.hits[mv.index()];
    (eff, (raw / d.hp_cur.max(1.0)).min(2.0))
}

// ---- the layout -------------------------------------------------------------------------------------------------------
pub(crate) const SPECIES_X: usize = 9 + 6 + 1;
/// Values per Pokémon row: species and Mega (16), Speed range (2), ability (+known), item (+known, consumed),
/// Protect chain / turns on field / Choice-locked (3), four move slots (descriptor, revealed, uses).
pub(crate) const MON_X: usize = SPECIES_X + 2 + (AB + 1) + (IT + 2) + 3 + MAX_MOVES * (MV + 2);
/// Per (attacker row, move, target row): effectiveness and damage; both directions.
const DAMAGE_X: usize = 2 * ROWS * MAX_MOVES * ROWS * 2;
const SPEED_X: usize = 2 * 2 * 3;
const TEAM_X: usize = 16;
const FIELD_X: usize = 11;
const EXT: usize = 2 * ROWS * MON_X + DAMAGE_X + SPEED_X + 2 * TEAM_X + FIELD_X;

struct W<'a> {
    o: &'a mut [f32],
    at: usize,
}

impl W<'_> {
    fn v(&mut self, x: f32) {
        self.o[self.at] = x;
        self.at += 1;
    }
    fn s(&mut self, xs: &[f32]) {
        self.o[self.at..self.at + xs.len()].copy_from_slice(xs);
        self.at += xs.len();
    }
    fn skip(&mut self, n: usize) {
        self.at += n;
    }
}

/// Mean of an ability row over a species' possible abilities (primary, second, hidden): what a foe's unrevealed ability
/// could be, from the dex alone.
fn possible_ability(tables: &Tables, rd: &RichData, sp: SpeciesId, out: &mut [f32; AB]) {
    let slots = tables.dex.species[sp.index()].abilities;
    let ids = [Some(slots.primary), slots.secondary, slots.hidden];
    let list: Vec<AbilityId> = ids.iter().flatten().copied().collect();
    if list.is_empty() {
        return;
    }
    for id in &list {
        for (o, x) in out.iter_mut().zip(rd.abilities[id.index()].iter()) {
            *o += x / list.len() as f32;
        }
    }
}

fn mon_ext(w: &mut W<'_>, ctx: &ViewCtx<'_>, rd: &RichData, side: usize, r: &Row) {
    if !r.present {
        w.skip(MON_X);
        return;
    }
    let t = ctx.tables;
    let base = base_stats(t, r.species);
    let sd = r.species.map(|s| &t.dex.species[s.index()]);
    for k in 0..6 {
        w.v(base[k] / 255.0);
    }
    w.v(base.iter().sum::<f32>() / 720.0);
    w.v(sd.map_or(0.0, |s| (f32::from(s.weight_hg) / 5000.0).min(1.0)));
    w.v(flag(r.mega_to.is_some() || r.mega));
    match r.mega_to {
        Some(mg) => {
            let mb = base_stats(t, Some(mg));
            for k in 0..6 {
                w.v(mb[k] / 255.0);
            }
        }
        None => w.skip(6),
    }
    w.v(flag(r.mega_avail));
    w.v(r.spe_lo / 400.0);
    w.v(r.spe_hi / 400.0);
    match r.ability {
        Some(a) => {
            w.s(&rd.abilities[a.index()]);
            w.v(1.0);
        }
        None => {
            let mut avg = [0.0f32; AB];
            if let Some(sp) = r.species {
                possible_ability(t, rd, sp, &mut avg);
            }
            w.s(&avg);
            w.v(0.0);
        }
    }
    match r.item {
        Some(i) => w.s(&rd.items[i.index()]),
        None => w.skip(IT),
    }
    w.v(flag(r.item.is_some()));
    w.v(flag(r.consumed));
    w.v(f32::from(r.protect_chain.min(6)) / 6.0);
    w.v(f32::from(r.turns_active.min(5)) / 5.0);
    w.v(flag(r.choice_locked));
    let _ = side;
    for i in 0..MAX_MOVES {
        match r.moves[i] {
            Some(id) => {
                w.s(&rd.moves[id.index()]);
                w.v(flag(r.revealed[i]));
                w.v(f32::from(r.uses[i].min(4)) / 4.0);
            }
            None => w.skip(MV + 2),
        }
    }
}

fn team_ext(w: &mut W<'_>, ctx: &ViewCtx<'_>, rd: &RichData, rows: &[Row; ROWS]) {
    let t = ctx.tables;
    let mut c = [0.0f32; TEAM_X];
    let mut n = 0.0f32;
    for r in rows.iter().filter(|r| r.present) {
        n += 1.0;
        let base = base_stats(t, r.species);
        c[1] += flag(r.hp_cur > 0.0);
        c[2] += flag(r.mega_to.is_some() || r.mega);
        let mut spread = false;
        let mut prio = false;
        let mut weather = false;
        let mut terrain = false;
        for id in r.moves.iter().flatten() {
            let x = &rd.moves[id.index()];
            if x[mv::PROTECT_LIKE] > 0.0 { c[3] += 1.0; }
            if x[mv::REDIRECT] > 0.0 { c[4] += 1.0; }
            if x[mv::FIRST_TURN] > 0.0 { c[5] += 1.0; }
            if x[mv::TAILWIND] > 0.0 { c[6] += 1.0; }
            if x[mv::TRICK_ROOM] > 0.0 { c[7] += 1.0; }
            weather |= x[mv::WEATHER..mv::WEATHER + 4].iter().any(|v| *v > 0.0);
            terrain |= x[mv::TERRAIN..mv::TERRAIN + 4].iter().any(|v| *v > 0.0);
            spread |= x[mv::TARGET_SPREAD_FOES] > 0.0 || x[mv::TARGET_SPREAD_ALL] > 0.0;
            prio |= x[mv::PRIORITY] > 0.0;
        }
        if let Some(a) = r.ability {
            let x = &rd.abilities[a.index()];
            weather |= x[ab::SETS_RAIN..=ab::SETS_SNOW].iter().any(|v| *v > 0.0);
            terrain |= x[ab::SETS_TERRAIN] > 0.0;
            c[12] += x[ab::INTIMIDATE];
        }
        c[8] += flag(weather);
        c[9] += flag(terrain);
        c[10] += flag(spread);
        c[11] += flag(prio);
        c[13] += flag(base[5] >= 100.0);
        c[14] += base[5] / 150.0;
        c[15] += base.iter().sum::<f32>() / 600.0;
    }
    // counts over six, the last two as means
    let denom = n.max(1.0);
    for k in 1..13 {
        c[k] /= 6.0;
    }
    c[13] /= 6.0;
    c[14] /= denom;
    c[15] /= denom;
    c[0] = n / 6.0;
    w.s(&c);
}

impl Rich {
    /// Values per player.
    pub const SIZE: usize = Basic::SIZE + EXT;

    /// The name of every value, in order (the `basic` names first).
    pub fn columns() -> Vec<String> {
        let tn = |k: usize| Type::ALL[k].name().to_ascii_lowercase();
        let mut names = Basic::columns();
        for who in ["own", "foe"] {
            for row in 0..ROWS {
                let p = format!("{who}{row}.x");
                for n in ["hp", "atk", "def", "spa", "spd", "spe"] {
                    names.push(format!("{p}.base_{n}"));
                }
                names.extend(["bst", "weight", "has_mega_forme"].map(|n| format!("{p}.{n}")));
                for n in ["hp", "atk", "def", "spa", "spd", "spe"] {
                    names.push(format!("{p}.mega_base_{n}"));
                }
                names.extend(["mega_available", "speed_lo", "speed_hi"].map(|n| format!("{p}.{n}")));
                names.extend(AB_FLAGS.iter().map(|(n, _)| format!("{p}.ability_{n}")));
                names.extend((0..TYPES).map(|k| format!("{p}.ability_immune_{}", tn(k))));
                names.push(format!("{p}.ability_known"));
                names.extend(IT_FLAGS.iter().map(|(n, _)| format!("{p}.item_{n}")));
                names.extend(["berry", "gem", "choice", "mega_stone"].map(|n| format!("{p}.item_{n}")));
                names.extend((0..TYPES).map(|k| format!("{p}.item_boosts_{}", tn(k))));
                names.extend(["item_known", "item_consumed", "protect_chain", "turns_active", "choice_locked"].map(|n| format!("{p}.{n}")));
                for k in 0..MAX_MOVES {
                    names.extend(MV_NAMES.iter().map(|n| format!("{p}.move{k}_{n}")));
                    names.push(format!("{p}.move{k}_revealed"));
                    names.push(format!("{p}.move{k}_uses"));
                }
            }
        }
        for (who, tgt) in [("own", "foe"), ("foe", "own")] {
            for a in 0..ROWS {
                for j in 0..MAX_MOVES {
                    for t in 0..ROWS {
                        names.push(format!("dmg.{who}{a}.move{j}_into_{tgt}{t}.eff"));
                        names.push(format!("dmg.{who}{a}.move{j}_into_{tgt}{t}.frac"));
                    }
                }
            }
        }
        for o in 0..2 {
            for f in 0..2 {
                for n in ["sure_first", "maybe_first"] {
                    names.push(format!("speed.own_slot{o}_vs_foe_slot{f}.{n}"));
                }
                names.push(format!("speed.own_slot{o}_vs_foe_slot{f}.trick_room"));
            }
        }
        for who in ["own", "foe"] {
            names.extend(
                ["present", "alive", "mega", "protect", "redirect", "first_turn", "tailwind", "trick_room", "weather", "terrain", "spread", "priority", "intimidate", "fast", "mean_base_spe", "mean_bst"]
                    .map(|n| format!("team.{who}.{n}")),
            );
        }
        names.extend(
            ["weather_turns", "terrain_turns", "trick_room_turns", "tailwind_own", "tailwind_foe", "reflect_own", "reflect_foe", "light_screen_own", "light_screen_foe", "aurora_veil_own", "aurora_veil_foe"]
                .map(|n| format!("field.{n}")),
        );
        names
    }
}

/// The `rich` observation (see the module documentation): [`Basic`] then [`EXT`] values.
#[derive(Clone, Copy, Debug, Default)]
pub struct Rich;

impl Encoder for Rich {
    fn size(&self) -> usize {
        Rich::SIZE
    }

    fn encode(&self, view: &PlayerView<'_>, tables: &Tables, out: &mut [f32]) {
        Basic.encode(view, tables, &mut out[..Basic::SIZE]);
        let ext = &mut out[Basic::SIZE..];
        ext.fill(0.0);
        let ctx = ViewCtx::new(view, tables);
        let rd = data_for(tables.dex);
        let mut rows = [[Row::default(); ROWS]; 2];
        for (side, rs) in rows.iter_mut().enumerate() {
            for (k, r) in rs.iter_mut().enumerate() {
                let m = ctx.mon(side, k);
                if m.present() {
                    *r = if side == 0 { own_row(&ctx, rd, side, m) } else { foe_row(&ctx, rd, side, m) };
                }
            }
        }
        let mut w = W { o: ext, at: 0 };
        for side in 0..2 {
            for k in 0..ROWS {
                mon_ext(&mut w, &ctx, rd, side, &rows[side][k]);
            }
        }
        // damage: own moves into foe rows, then foe's revealed moves into own rows
        for (att, tgt) in [(0usize, 1usize), (1, 0)] {
            for a in 0..ROWS {
                for j in 0..MAX_MOVES {
                    for t in 0..ROWS {
                        let (ra, rt) = (&rows[att][a], &rows[tgt][t]);
                        match ra.moves[j] {
                            Some(id) if ra.present && rt.present => {
                                let (e, f) = damage(&ctx, rd, ra, id, rt);
                                w.v(e);
                                w.v(f);
                            }
                            _ => w.skip(2),
                        }
                    }
                }
            }
        }
        // Speed order of the active Pokémon: sure / possible first, and whether Trick Room is up
        let tr = ctx.view.field().trick_room.is_some();
        for o in 0..2 {
            for f in 0..2 {
                let (ro, rf) = (ctx.slot_rows[0][o], ctx.slot_rows[1][f]);
                if let (Some(ro), Some(rf)) = (ro, rf) {
                    let (a, b) = (&rows[0][ro as usize], &rows[1][rf as usize]);
                    let (sure, maybe) = if tr { (a.spe_hi < b.spe_lo, a.spe_lo < b.spe_hi) } else { (a.spe_lo > b.spe_hi, a.spe_hi > b.spe_lo) };
                    w.v(flag(sure));
                    w.v(flag(maybe));
                    w.v(flag(tr));
                } else {
                    w.skip(3);
                }
            }
        }
        for side in 0..2 {
            team_ext(&mut w, &ctx, rd, &rows[side]);
        }
        let f = ctx.view.field();
        let turns = |side: usize, c: SideCondition, cap: f32| {
            let cv = ctx.sides[side].conditions[c as usize];
            if cv.layers > 0 { (f32::from(cv.turns) / cap).min(1.0) } else { 0.0 }
        };
        w.v(if f.weather.is_some() { (f32::from(f.weather_turns) / 8.0).min(1.0) } else { 0.0 });
        w.v(if f.terrain.is_some() { (f32::from(f.terrain_turns) / 8.0).min(1.0) } else { 0.0 });
        w.v(f.trick_room.map_or(0.0, |n| (f32::from(n) / 5.0).min(1.0)));
        for c in [SideCondition::Tailwind] {
            w.v(turns(0, c, 4.0));
            w.v(turns(1, c, 4.0));
        }
        for c in [SideCondition::Reflect, SideCondition::LightScreen, SideCondition::AuroraVeil] {
            w.v(turns(0, c, 5.0));
            w.v(turns(1, c, 5.0));
        }
        debug_assert_eq!(w.at, EXT);
    }
}

// =====================================================================================================================
// `richer`: `rich` plus what a good player works out at a decision (see the module notes in the results file of 2026-12-29).
//
//  IDS    twelve rows x 7 identity tokens (species, item, ability, four moves) as `id + 1` (0 = not known), for an embedding layer. Own: exact. Foe: species
//         (public at team preview), and items / abilities / moves only once revealed (or shown on an Open Team Sheet, then they are in the public record).
//  RISK   per own active slot: how much the foe's known (revealed) and likely (usage-stat) moves would do to it this turn, with Speed order and priority.
//  BENCH  per own Pokemon x foe active: what it would do back, and whether it moves first (Speed); and what the foe's known / likely moves would do to it if it came in.
//  LATER  per own Pokemon x every foe Pokemon (also the unseen ones): best damage each way; and means over the foes that are alive and not on the field.
//  PRIOR  per foe Pokemon: usage-weighted mean descriptors of its likely unrevealed moves, and of its likely item (Smogon usage, a table read from the file named
//         by the env var PIKAPRO_USAGE; absent -> zeros).
// Likely moves are the usage table's moves with probability >= 0.15 that have not been revealed. Estimates use the same foe stat estimates as `rich`.
// =====================================================================================================================

struct SpUse {
    moves: Vec<(MoveId, f32)>,
    items: Vec<(ItemId, f32)>,
}

pub(crate) struct Usage {
    by_species: Vec<Option<SpUse>>,
}

fn usage_for(dex: &'static Dex) -> &'static Usage {
    static CACHE: OnceLock<Mutex<Vec<(usize, &'static Usage)>>> = OnceLock::new();
    let key = dex as *const Dex as usize;
    let cache = CACHE.get_or_init(|| Mutex::new(Vec::new()));
    let mut cache = cache.lock().unwrap_or_else(|e| e.into_inner());
    if let Some(&(_, d)) = cache.iter().find(|(k, _)| *k == key) {
        return d;
    }
    let mut by_species: Vec<Option<SpUse>> = (0..dex.species.len()).map(|_| None).collect();
    if let Ok(path) = std::env::var("PIKAPRO_USAGE") {
        if let Ok(text) = std::fs::read_to_string(&path) {
            for line in text.lines() {
                let f: Vec<&str> = line.split('\t').collect();
                if f.len() < 3 {
                    continue;
                }
                let Some(sp) = dex.species_by_name(f[0]) else { continue };
                let pairs = |s: &str| -> Vec<(String, f32)> {
                    s.split(';').filter_map(|kv| kv.rsplit_once(':').and_then(|(k, v)| v.parse::<f32>().ok().map(|p| (k.to_string(), p)))).collect()
                };
                let moves = pairs(f[1]).into_iter().filter_map(|(n, p)| dex.move_by_name(&n).map(|m| (m, p))).collect();
                let items = pairs(f[2]).into_iter().filter_map(|(n, p)| dex.item_by_name(&n).map(|i| (i, p))).collect();
                by_species[sp.index()] = Some(SpUse { moves, items });
            }
        }
    }
    let d: &'static Usage = Box::leak(Box::new(Usage { by_species }));
    cache.push((key, d));
    d
}

const IDS_X: usize = 2 * ROWS * 7;
const RISK_X: usize = 2 * 12;
const BENCH_X: usize = ROWS * 2 * 3 + ROWS * 2 * 2;
const LATER_X: usize = 2 * ROWS * ROWS + 2 * ROWS;
const PRIOR_X: usize = ROWS * (MV + IT);
/// Values the `richer` block adds to `rich`.
pub(crate) const EXT2: usize = IDS_X + RISK_X + BENCH_X + LATER_X + PRIOR_X;

/// Damage fraction of the best of `a`'s revealed moves into `d` (0 if it has none that hurt).
fn best_known(ctx: &ViewCtx<'_>, rd: &RichData, a: &Row, d: &Row) -> f32 {
    let mut best = 0.0f32;
    for mv in a.moves.iter().flatten() {
        best = best.max(damage(ctx, rd, a, *mv, d).1);
    }
    best
}

/// The same over the usage table's likely moves (p >= 0.15) the row has not revealed (a foe row only).
fn best_likely(ctx: &ViewCtx<'_>, rd: &RichData, us: &Usage, a: &Row, d: &Row) -> f32 {
    let Some(sp) = a.species else { return 0.0 };
    let base = species_base(ctx, sp);
    let Some(Some(u)) = us.by_species.get(base.index()) else { return 0.0 };
    let mut best = 0.0f32;
    for (mv, p) in &u.moves {
        if *p >= 0.15 && !a.moves.iter().flatten().any(|x| x == mv) {
            best = best.max(damage(ctx, rd, a, *mv, d).1);
        }
    }
    best
}

/// A Mega forme's usage is its base species' (the stats table folds them).
fn species_base(ctx: &ViewCtx<'_>, sp: SpeciesId) -> SpeciesId {
    let name = ctx.tables.dex.species[sp.index()].name;
    if let Some(i) = name.find("-Mega") {
        if let Some(b) = ctx.tables.dex.species_by_name(&name[..i]) {
            return b;
        }
    }
    sp
}

fn first_flags(tr: bool, a: &Row, b: &Row) -> (f32, f32) {
    let (sure, maybe) = if tr { (a.spe_hi < b.spe_lo, a.spe_lo < b.spe_hi) } else { (a.spe_lo > b.spe_hi, a.spe_hi > b.spe_lo) };
    (flag(sure), flag(maybe))
}

fn rows_of(ctx: &ViewCtx<'_>, rd: &RichData) -> [[Row; ROWS]; 2] {
    let mut rows = [[Row::default(); ROWS]; 2];
    for (side, rs) in rows.iter_mut().enumerate() {
        for (k, r) in rs.iter_mut().enumerate() {
            let m = ctx.mon(side, k);
            if m.present() {
                *r = if side == 0 { own_row(ctx, rd, side, m) } else { foe_row(ctx, rd, side, m) };
            }
        }
    }
    rows
}

impl Richer {
    pub const SIZE: usize = Rich::SIZE + EXT2;

    pub fn columns() -> Vec<String> {
        let mut names = Rich::columns();
        for who in ["own", "foe"] {
            for r in 0..ROWS {
                for n in ["species", "item", "ability", "move0", "move1", "move2", "move3"] {
                    names.push(format!("id.{who}{r}.{n}"));
                }
            }
        }
        for s in 0..2 {
            for n in ["hp", "max_known", "sum_known", "max_likely", "sum_likely", "ko_known", "ko_likely", "ko_sum_known", "foe_first_sure", "foe_first_maybe", "prio_known", "prio_likely_ko"] {
                names.push(format!("risk.own_slot{s}.{n}"));
            }
        }
        for t in 0..ROWS {
            for f in 0..2 {
                for n in ["best_into_foe_slot", "first_sure", "first_maybe"] {
                    names.push(format!("bench.own{t}.{n}{f}"));
                }
            }
        }
        for t in 0..ROWS {
            for f in 0..2 {
                names.push(format!("bench.own{t}.known_in_from_foe_slot{f}"));
                names.push(format!("bench.own{t}.likely_in_from_foe_slot{f}"));
            }
        }
        for t in 0..ROWS {
            for g in 0..ROWS {
                names.push(format!("later.own{t}_best_into_foe{g}"));
            }
        }
        for t in 0..ROWS {
            for g in 0..ROWS {
                names.push(format!("later.foe{g}_best_into_own{t}"));
            }
        }
        for t in 0..ROWS {
            names.push(format!("later.own{t}_mean_value_vs_remaining"));
        }
        for t in 0..ROWS {
            names.push(format!("later.own{t}_mean_threat_from_remaining"));
        }
        for g in 0..ROWS {
            for n in MV_NAMES {
                names.push(format!("prior.foe{g}.likely_move_{n}"));
            }
            for k in 0..IT {
                names.push(format!("prior.foe{g}.likely_item_{k}"));
            }
        }
        names
    }
}

/// The `richer` observation: [`Rich`] then [`EXT2`] values.
#[derive(Clone, Copy, Debug, Default)]
pub struct Richer;

impl Encoder for Richer {
    fn size(&self) -> usize {
        Richer::SIZE
    }

    fn encode(&self, view: &PlayerView<'_>, tables: &Tables, out: &mut [f32]) {
        Rich.encode(view, tables, &mut out[..Rich::SIZE]);
        let x = &mut out[Rich::SIZE..];
        x.fill(0.0);
        let ctx = ViewCtx::new(view, tables);
        let rd = data_for(tables.dex);
        let us = usage_for(tables.dex);
        let rows = rows_of(&ctx, rd);
        let tr = ctx.view.field().trick_room.is_some();
        let mut w = W { o: x, at: 0 };
        // IDS
        for side in 0..2 {
            for k in 0..ROWS {
                let r = &rows[side][k];
                if !r.present {
                    w.skip(7);
                    continue;
                }
                w.v(r.species.map_or(0.0, |s| s.index() as f32 + 1.0));
                w.v(r.item.map_or(0.0, |i| i.index() as f32 + 1.0));
                w.v(r.ability.map_or(0.0, |a| a.index() as f32 + 1.0));
                for i in 0..MAX_MOVES {
                    w.v(r.moves[i].filter(|_| r.revealed[i] || r.own).map_or(0.0, |m| m.index() as f32 + 1.0));
                }
            }
        }
        // RISK (own active slots)
        let foe_act: [Option<usize>; 2] = [ctx.slot_rows[1][0].map(usize::from), ctx.slot_rows[1][1].map(usize::from)];
        for s in 0..2 {
            let Some(ro) = ctx.slot_rows[0][s].map(usize::from) else {
                w.skip(12);
                continue;
            };
            let me = &rows[0][ro];
            let (mut mk, mut sk, mut ml, mut sl) = (0.0f32, 0.0f32, 0.0f32, 0.0f32);
            let (mut fs, mut fm) = (0.0f32, 0.0f32);
            let (mut prio_known, mut prio_ko) = (0.0f32, 0.0f32);
            for f in foe_act.iter().flatten() {
                let foe = &rows[1][*f];
                let kn = best_known(&ctx, rd, foe, me);
                let li = kn.max(best_likely(&ctx, rd, us, foe, me));
                sk += kn;
                sl += li;
                if li > ml {
                    ml = li;
                    (fs, fm) = {
                        let (a, b) = first_flags(tr, foe, me);
                        (a, b)
                    };
                }
                mk = mk.max(kn);
                for mv in foe.moves.iter().flatten() {
                    if rd.moves[mv.index()][mv::PRIORITY] > 0.0 && damage(&ctx, rd, foe, *mv, me).1 > 0.0 {
                        prio_known = 1.0;
                        if damage(&ctx, rd, foe, *mv, me).1 >= 1.0 {
                            prio_ko = 1.0;
                        }
                    }
                }
            }
            w.v((me.hp_cur / me.hp_max.max(1.0)).min(1.0));
            w.v((mk / 2.0).min(1.0));
            w.v((sk / 2.0).min(1.0));
            w.v((ml / 2.0).min(1.0));
            w.v((sl / 2.0).min(1.0));
            w.v(flag(mk >= 1.0));
            w.v(flag(ml >= 1.0));
            w.v(flag(sk >= 1.0));
            w.v(fs);
            w.v(fm);
            w.v(prio_known);
            w.v(prio_ko);
        }
        // BENCH: what each own Pokémon does back to the foe actives and whether it moves first; what the foe's moves would do to it
        for t in 0..ROWS {
            for fi in 0..2 {
                match (rows[0][t].present && rows[0][t].hp_cur > 0.0, foe_act[fi]) {
                    (true, Some(f)) => {
                        let (me, foe) = (&rows[0][t], &rows[1][f]);
                        w.v((best_known(&ctx, rd, me, foe) / 2.0).min(1.0));
                        let (a, b) = first_flags(tr, me, foe);
                        w.v(a);
                        w.v(b);
                    }
                    _ => w.skip(3),
                }
            }
        }
        for t in 0..ROWS {
            for fi in 0..2 {
                match (rows[0][t].present && rows[0][t].hp_cur > 0.0, foe_act[fi]) {
                    (true, Some(f)) => {
                        let (me, foe) = (&rows[0][t], &rows[1][f]);
                        let kn = best_known(&ctx, rd, foe, me);
                        w.v((kn / 2.0).min(1.0));
                        w.v((kn.max(best_likely(&ctx, rd, us, foe, me)) / 2.0).min(1.0));
                    }
                    _ => w.skip(2),
                }
            }
        }
        // LATER: every own x every foe (also the ones not seen yet, whose revealed moves are none: their threat is the usage-likely part)
        let mut later = [[(0.0f32, 0.0f32); ROWS]; ROWS];
        for t in 0..ROWS {
            for g in 0..ROWS {
                let (me, foe) = (&rows[0][t], &rows[1][g]);
                if me.present && foe.present {
                    later[t][g] = ((best_known(&ctx, rd, me, foe) / 2.0).min(1.0), (best_known(&ctx, rd, foe, me).max(best_likely(&ctx, rd, us, foe, me)) / 2.0).min(1.0));
                }
            }
        }
        for t in 0..ROWS {
            for g in 0..ROWS {
                w.v(later[t][g].0);
            }
        }
        for t in 0..ROWS {
            for g in 0..ROWS {
                w.v(later[t][g].1);
            }
        }
        let remaining: Vec<usize> = (0..ROWS).filter(|g| rows[1][*g].present && rows[1][*g].hp_cur > 0.0 && !foe_act.contains(&Some(*g))).collect();
        for pass in 0..2 {
            for t in 0..ROWS {
                if !rows[0][t].present || rows[0][t].hp_cur <= 0.0 || remaining.is_empty() {
                    w.v(0.0);
                    continue;
                }
                let s: f32 = remaining.iter().map(|g| if pass == 0 { later[t][*g].0 } else { later[t][*g].1 }).sum();
                w.v(s / remaining.len() as f32);
            }
        }
        // PRIOR: usage-weighted descriptors of the likely unrevealed moves, and of the likely item
        for g in 0..ROWS {
            let r = &rows[1][g];
            let u = r.species.and_then(|s| us.by_species.get(species_base(&ctx, s).index())).and_then(|u| u.as_ref());
            let Some(u) = u.filter(|_| r.present) else {
                w.skip(MV + IT);
                continue;
            };
            let mut acc = [0.0f32; MV];
            let mut tot = 0.0f32;
            for (mvid, p) in &u.moves {
                if !r.moves.iter().flatten().any(|x| x == mvid) {
                    for (a, b) in acc.iter_mut().zip(rd.moves[mvid.index()].iter()) {
                        *a += p * b;
                    }
                    tot += p;
                }
            }
            for a in acc {
                w.v(if tot > 0.0 { a / tot } else { 0.0 });
            }
            if r.item.is_some() || r.consumed {
                w.skip(IT);
            } else {
                let mut ia = [0.0f32; IT];
                let mut it_tot = 0.0f32;
                for (iid, p) in &u.items {
                    for (a, b) in ia.iter_mut().zip(rd.items[iid.index()].iter()) {
                        *a += p * b;
                    }
                    it_tot += p;
                }
                for a in ia {
                    w.v(if it_tot > 0.0 { a / it_tot } else { 0.0 });
                }
            }
        }
        debug_assert_eq!(w.at, EXT2);
    }
}
