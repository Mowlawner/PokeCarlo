//! Tests of the `rich` observation: layout, ranges, determinism, no hidden foe information, and order-freeness.

use pikapro::{Battle, BattleOptions, BattleRng, Format, Seed, SideId, Team};
use pikapro::util::StackVec;
use pikapro_data::Nature;
use pikapro_view::{OwnOverlay, PlayerView, PublicTracker};

use super::ctx::ROWS;
use super::rich::{self, Rich};
use super::*;
use crate::tables::Tables;

const SEED: u64 = 5_500_000;

fn teams(format: &Format, seed: u64) -> [Team; 2] {
    let g = crate::teams::generator(format, pikapro_teams::Mode::Sets, pikapro_teams::Options::default()).unwrap();
    crate::teams::pair(&g, seed).unwrap().map(|s| s.team)
}

/// Plays a battle with a seeded random policy; `check(battle, tracker)` at every decision point.
fn play(format: &Format, t: [Team; 2], seed: u64, mut check: impl FnMut(&Battle, &PublicTracker)) {
    let mut b = Battle::new(format.clone(), t, BattleOptions::new(Seed::fast(seed))).unwrap();
    let mut tr = PublicTracker::for_format(format);
    let mut policy = BattleRng::new(Seed::fast(!seed));
    tr.apply_all(b.drain_events().as_slice());
    check(&b, &tr);
    while !b.is_over() {
        let choices = SideId::BOTH.map(|s| {
            let legal = b.legal_actions(s);
            (!legal.is_waiting()).then(|| legal.sample(&mut policy))
        });
        for (s, c) in SideId::BOTH.into_iter().zip(choices) {
            if let Some(c) = c {
                b.submit(s, c).unwrap();
            }
        }
        for e in b.drain_events() {
            tr.apply(&e);
        }
        check(&b, &tr);
    }
}

thread_local! { static RICHER: std::cell::Cell<bool> = const { std::cell::Cell::new(false) }; }

fn encode(b: &Battle, t: &PublicTracker, me: SideId, tables: &Tables) -> Vec<f32> {
    let own = OwnOverlay::from_request(&b.request_data(me));
    let view = PlayerView::new(me, t, &own);
    if RICHER.with(|r| r.get()) {
        let mut out = vec![f32::NAN; rich::Richer::SIZE];
        rich::Richer.encode(&view, tables, &mut out);
        return out;
    }
    let mut out = vec![f32::NAN; Rich::SIZE];
    Rich.encode(&view, tables, &mut out);
    out
}

#[test]
fn names_match_size_and_are_unique() {
    let names = Rich::columns();
    assert_eq!(names.len(), Rich::SIZE);
    let mut sorted = names.clone();
    sorted.sort();
    sorted.dedup();
    assert_eq!(sorted.len(), names.len(), "duplicate column names");
    assert_eq!(&names[..Basic::SIZE], &Basic::columns()[..], "the basic block comes first, unchanged");
}

#[test]
fn rich_is_finite_bounded_and_deterministic() {
    for format in [Format::champions_vgc(), Format::gen9_vgc()] {
        let tables = Tables::for_format(&format);
        let mut points = 0;
        for seed in SEED..SEED + 10 {
            play(&format, teams(&format, seed), seed, |b, t| {
                points += 1;
                for me in SideId::BOTH {
                    let a = encode(b, t, me, &tables);
                    assert!(a.iter().all(|x| x.is_finite()), "NaN or an unwritten value");
                    if let Some(i) = a.iter().position(|x| !(-1.001..=4.001).contains(x)) {
                        panic!("{} = {} is outside [-1, 4]", Rich::columns()[i], a[i]);
                    }
                    assert_eq!(a, encode(b, t, me, &tables), "not deterministic");
                }
            });
        }
        assert!(points > 40);
    }
}

/// The descriptor index constants name what they say (a rename or a reorder of the tables breaks this).
#[test]
fn descriptor_indices_are_pinned() {
    let format = Format::champions_vgc();
    let dex = Tables::for_format(&format).dex;
    let rd = rich::data_for(dex);
    let mv = |name: &str| &rd.moves[dex.move_by_name(name).expect(name).index()];
    assert!(mv("Fake Out")[rich::mv::FIRST_TURN] > 0.0);
    assert!(mv("Fake Out")[rich::mv::PRIORITY] > 0.0);
    assert!(mv("Protect")[rich::mv::PROTECT_LIKE] > 0.0);
    assert!(mv("Follow Me")[rich::mv::REDIRECT] > 0.0);
    assert!(mv("Tailwind")[rich::mv::TAILWIND] > 0.0);
    assert!(mv("Trick Room")[rich::mv::TRICK_ROOM] > 0.0);
    assert!(mv("Rock Slide")[rich::mv::TARGET_SPREAD_FOES] > 0.0);
    assert!(mv("Helping Hand")[rich::mv::HELPING_HAND] > 0.0);
    assert!(mv("Reflect")[rich::mv::SCREEN] > 0.0);
    assert!(mv("Rain Dance")[rich::mv::WEATHER + 1] > 0.0);
    let ab = |name: &str| &rd.abilities[dex.ability_by_name(name).expect(name).index()];
    assert!(ab("Intimidate")[rich::ab::INTIMIDATE] > 0.0);
    assert!(ab("Swift Swim")[rich::ab::RAIN_SPEED] > 0.0);
    let it = |name: &str| &rd.items[dex.item_by_name(name).expect(name).index()];
    assert!(it("Choice Scarf")[rich::it::CHOICE_SPE] > 0.0);
    assert!(it("Life Orb")[rich::it::LIFE_ORB] > 0.0);
}

/// Column positions of every `foe*` extension block (not the basic block, which has its own test).
fn foe_hidden_changes(format: &Format, seed: u64) -> (Vec<Vec<f32>>, Vec<Vec<f32>>) {
    let tables = Tables::for_format(format);
    let base = teams(format, seed);
    // Run 1: which of the foe's (P2's) members does the player ever see on the field or reveal a move of?
    let mut seen = vec![false; 6];
    let mut run1 = Vec::new();
    play(format, base.clone(), seed, |b, t| {
        let own = OwnOverlay::from_request(&b.request_data(SideId::P1));
        let view = PlayerView::new(SideId::P1, t, &own);
        let ctx = ViewCtx::new(&view, &tables);
        for k in 0..6 {
            let m = ctx.mon(1, k);
            if m.present() && (m.is_active() || m.public.is_some_and(|p| p.moves.get(0).is_some()) || m.is_mega()) {
                seen[k] = true;
            }
        }
        run1.push(encode(b, t, SideId::P1, &tables));
    });
    // Team preview shows all six species and their order; rows follow the team's order, so the same row index is the same
    // set. Change what is hidden about every member never seen: item, ability, nature, investment, tera type and moves.
    let mut changed = base.clone();
    let dex = tables.dex;
    let fallback_moves = ["Protect", "Tackle", "Splash", "Growl"];
    let mut any = false;
    for (k, set) in changed[1].sets.iter_mut().enumerate() {
        if k < 6 && !seen[k] {
            any = true;
            set.item = None;
            set.nature = if set.nature == Nature::Adamant { Nature::Modest } else { Nature::Adamant };
            let mut mv = StackVec::new();
            for n in fallback_moves {
                if let Some(id) = dex.move_by_name(n) {
                    mv.push(id);
                }
            }
            set.moves = mv;
        }
    }
    if !any {
        return (run1, Vec::new());
    }
    let mut run2 = Vec::new();
    play(format, changed, seed, |b, t| run2.push(encode(b, t, SideId::P1, &tables)));
    (run1, run2)
}

/// Changing what the player cannot know about the opponent (the item, nature, moves of members it never sees) must not
/// change a single input value at any decision point.
#[test]
fn hidden_opponent_information_cannot_change_the_input() {
    let format = Format::champions_vgc();
    let mut compared = 0;
    for seed in SEED + 100..SEED + 130 {
        let (a, b) = foe_hidden_changes(&format, seed);
        if b.is_empty() {
            continue;
        }
        assert_eq!(a.len(), b.len(), "seed {seed}: the battle diverged");
        for (i, (x, y)) in a.iter().zip(&b).enumerate() {
            assert_eq!(x, y, "seed {seed}: input changed at decision point {i}");
        }
        compared += 1;
    }
    assert!(compared >= 10, "only {compared} seeds had an unseen foe member to change");
}

/// The first decision point (team preview): nothing about the foe beyond its species may matter. Change every hidden field of
/// every foe member and the input stays the same.
#[test]
fn team_preview_input_ignores_every_hidden_foe_field() {
    let format = Format::champions_vgc();
    let tables = Tables::for_format(&format);
    for seed in SEED + 200..SEED + 220 {
        let base = teams(&format, seed);
        let mut changed = base.clone();
        for set in changed[1].sets.iter_mut() {
            set.item = None;
            set.nature = Nature::Jolly;
            let mut mv = StackVec::new();
            mv.push(tables.dex.move_by_name("Protect").unwrap());
            set.moves = mv;
        }
        let first = |t: [Team; 2]| {
            let mut out = None;
            play(&format, t, seed, |b, tr| {
                if out.is_none() {
                    out = Some(encode(b, tr, SideId::P1, &tables));
                }
            });
            out.unwrap()
        };
        assert_eq!(first(base), first(changed), "seed {seed}");
    }
}

/// A source-level guard: the foe row builder may only read public fields.
#[test]
fn foe_row_reads_no_hidden_field() {
    let src = include_str!("rich.rs");
    let begin = src.find("// FOE-ROW-BEGIN").unwrap();
    let end = src.find("// FOE-ROW-END").unwrap();
    let body = &src[begin..end];
    for bad in ["exact_stats", "own_mon", ".team", "nature", "investment", "base_ability", "sheet", "OwnOverlay", ".moves()"] {
        assert!(!body.contains(bad), "the foe row builder mentions {bad}");
    }
}

/// Permuting the player's own team changes where its rows sit, but not the set of per-Pokémon blocks nor the order-free team
/// summaries. (The per-slot layout is covered by the trainer's shuffling, and the layout test measures the choices.)
#[test]
fn team_summary_is_order_free() {
    let format = Format::champions_vgc();
    let tables = Tables::for_format(&format);
    let names = Rich::columns();
    let team_cols: Vec<usize> = names.iter().enumerate().filter(|(_, n)| n.starts_with("team.own.")).map(|(i, _)| i).collect();
    assert_eq!(team_cols.len(), 16);
    for seed in SEED + 300..SEED + 310 {
        let base = teams(&format, seed);
        let mut perm = base.clone();
        perm[0].sets.reverse();
        let first = |t: [Team; 2]| {
            let mut out = None;
            play(&format, t, seed, |b, tr| {
                if out.is_none() {
                    out = Some(encode(b, tr, SideId::P1, &tables));
                }
            });
            out.unwrap()
        };
        let (a, b) = (first(base), first(perm));
        for &c in &team_cols {
            assert!((a[c] - b[c]).abs() < 1e-5, "{} changed under reordering", names[c]);
        }
        // the multiset of own-row Pokémon blocks is the same
        let start = names.iter().position(|n| n == "own0.x.base_hp").unwrap();
        let blocks = |v: &[f32]| {
            let mut bl: Vec<Vec<u32>> = (0..6)
                .map(|r| v[start + r * rich::MON_X..start + (r + 1) * rich::MON_X].iter().map(|x| x.to_bits()).collect())
                .collect();
            bl.sort();
            bl
        };
        assert_eq!(blocks(&a), blocks(&b), "the per-Pokémon blocks differ beyond their order");
    }
}

/// Negative control for the two hidden-information tests: the same change to a player's OWN team is visible to that player.
#[test]
fn a_change_to_the_players_own_team_does_change_its_input() {
    let format = Format::champions_vgc();
    let tables = Tables::for_format(&format);
    let mut changed_count = 0;
    for seed in SEED + 400..SEED + 410 {
        let base = teams(&format, seed);
        let mut changed = base.clone();
        for set in changed[1].sets.iter_mut() {
            set.item = None;
            let mut mv = StackVec::new();
            mv.push(tables.dex.move_by_name("Protect").unwrap());
            set.moves = mv;
        }
        let first = |t: [Team; 2]| {
            let mut out = None;
            play(&format, t, seed, |b, tr| {
                if out.is_none() {
                    out = Some(encode(b, tr, SideId::P2, &tables));
                }
            });
            out.unwrap()
        };
        changed_count += usize::from(first(base) != first(changed));
    }
    assert!(changed_count >= 9, "the player's own item and moves should show in its input ({changed_count}/10)");
}


// ---- `richer` ---------------------------------------------------------------------------------------------------------

#[test]
fn richer_names_match_size_and_start_with_rich() {
    let names = rich::Richer::columns();
    assert_eq!(names.len(), rich::Richer::SIZE);
    assert_eq!(&names[..Rich::SIZE], &Rich::columns()[..], "the rich block comes first, unchanged");
    let mut sorted = names.clone();
    sorted.sort();
    sorted.dedup();
    assert_eq!(sorted.len(), names.len(), "duplicate column names");
}

#[test]
fn richer_is_finite_deterministic_and_extends_rich_unchanged() {
    RICHER.with(|r| r.set(true));
    let format = Format::champions_vgc();
    let tables = Tables::for_format(&format);
    let names = rich::Richer::columns();
    let mut points = 0;
    for seed in SEED + 400..SEED + 410 {
        play(&format, teams(&format, seed), seed, |b, t| {
            points += 1;
            for me in SideId::BOTH {
                let a = encode(b, t, me, &tables);
                assert!(a.iter().all(|x| x.is_finite()), "NaN or an unwritten value");
                for (i, x) in a.iter().enumerate().skip(Rich::SIZE) {
                    if names[i].starts_with("id.") {
                        assert!(*x >= 0.0 && x.fract() == 0.0, "{} = {} is not an id", names[i], x);
                    } else if !(-0.001..=4.001).contains(x) {
                        panic!("{} = {} is outside [0, 4]", names[i], x);
                    }
                }
                assert_eq!(a, encode(b, t, me, &tables), "not deterministic");
                RICHER.with(|r| r.set(false));
                let plain = encode(b, t, me, &tables);
                RICHER.with(|r| r.set(true));
                assert_eq!(&a[..Rich::SIZE], &plain[..], "the rich block changed");
            }
        });
    }
    assert!(points > 40);
    RICHER.with(|r| r.set(false));
}

/// The new block must not read what the player cannot know about the opponent: change the hidden fields of unseen foe members.
#[test]
fn richer_hidden_opponent_information_cannot_change_the_input() {
    RICHER.with(|r| r.set(true));
    let format = Format::champions_vgc();
    let mut compared = 0;
    for seed in SEED + 500..SEED + 530 {
        let (a, b) = foe_hidden_changes(&format, seed);
        if b.is_empty() {
            continue;
        }
        assert_eq!(a.len(), b.len(), "seed {seed}: the battle diverged");
        for (i, (x, y)) in a.iter().zip(&b).enumerate() {
            assert_eq!(x, y, "seed {seed}: input changed at decision point {i}");
        }
        compared += 1;
    }
    assert!(compared >= 10, "only {compared} seeds had an unseen foe member to change");
    RICHER.with(|r| r.set(false));
}

/// Identity tokens: the foe's item / ability / moves are 0 until revealed, and the player's own are all present.
#[test]
fn richer_ids_foe_unrevealed_are_zero_and_own_are_present() {
    RICHER.with(|r| r.set(true));
    let format = Format::champions_vgc();
    let tables = Tables::for_format(&format);
    let names = rich::Richer::columns();
    let col = |n: &str| names.iter().position(|x| x == n).unwrap();
    let mut checked = false;
    play(&format, teams(&format, SEED + 600), SEED + 600, |b, t| {
        if checked {
            return;
        }
        checked = true;                                   // the first decision point: team preview
        let a = encode(b, t, SideId::P1, &tables);
        for r in 0..6 {
            assert!(a[col(&format!("id.own{r}.species"))] > 0.0);
            assert!(a[col(&format!("id.foe{r}.species"))] > 0.0, "the foe's species is public at team preview");
            // (a foe's ability is already known when its species can only have one: that is public knowledge, so `ability` is not asserted)
            for n in ["item", "move0", "move1", "move2", "move3"] {
                assert_eq!(a[col(&format!("id.foe{r}.{n}"))], 0.0, "foe {n} must be unknown at team preview");
            }
        }
    });
    RICHER.with(|r| r.set(false));
}
