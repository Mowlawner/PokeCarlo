# Doubles pilot: short-test verdict, richer inputs, and the next test (2026-12-27)

Branch `feature/pikapro-richer-inputs` (off `feature/pikapro-trial`). Final-test teams were never loaded; Arm C was **not** started. Data: `results/data/2026-12-27b/`.

## 1. Short-test verdict (pre-registered rule in the diagnosis note): **FAIL**

Arm A = control (as the 12-hour run), Arm B = `--augment` (1-2 members swapped for proven sets of other train teams, members and moves shuffled). 2 training hours each, 100 unseen pairs, 20 games per orientation.

| | A | B |
|---|---|---|
| unseen vs simple_heuristics, mean of last 3 checks (min 80/100/120) | 37.0 | 33.5 |
| train pairs vs simple_heuristics, same checks | 52.8 | 35.3 |
| train - unseen gap | 15.8 | 1.8 |

**B - A on unseen = -3.5 points [-6.1, -0.9]** (paired over pairs). B's slope over its last 4 checks is -0.36 points per check. Rule: PASS needs >= +4.0 with the CI above 0, so this is FAIL. B is significantly *worse*, not just not better.

Secondary (not part of the rule), 800 games each on the 100 unseen pairs against our bot: A **22.5% [18.6, 26.6]**, B **12.5% [10.1, 15.1]**, B - A **-10.0 [-13.8, -6.2]**.

Layout test (10 games per variant, final EMA nets, vs simple_heuristics):

| | train exact | members reordered | moves reordered | 1 swap | 2 swaps | unseen exact | unseen reordered |
|---|---|---|---|---|---|---|---|
| A | 52.0 | 35.4 | 27.6 | 24.3 | 24.6 | 35.5 | 30.7 |
| B | 34.6 | 35.5 | 33.7 | 33.0 | 34.8 | 32.1 | 33.5 |

Reading: the diagnosis was right about *what* the net memorised (A collapses by 17-28 points under reordering or swaps, B does not move) and augmentation removes it. But removing it did not make the net better on unseen teams; it removed the train-team advantage and the net ends up equal everywhere (~33-35%), below A's unseen 37.0. Two honest readings, which this test cannot separate: (a) the augmented training distribution is harder per hour (199k variants, many with odd swapped sets), so 2 hours is too short to show a gain; (b) A's unseen 37% is partly layout luck that B's invariance gives up. Either way the next lever is what the net can *see*, which is Arm C below.

## 2. Richer inputs (`observation="rich"`, 6,819 values = basic 1,688 + 5,131)

Rust sources: `teamfinder/scripts/pikapro/rust_rich/` (vendor/ is untracked; README there lists the apply and build steps). Everything is described by what it does, no IDs, so a species/item/ability/move the net has not seen is made of the same kinds of numbers (there are no ID embeddings, hence nothing to hide in training).

Per Pokémon row (own 6, foe 6): base stats and BST, weight, Mega forme (base stats of the Mega, availability), **Speed range** after stages, Tailwind, paralysis, weather/terrain abilities, Unburden, Choice Scarf, Iron Ball (own: exact; foe: over every spread, 0 points x0.9 to 32 points x1.1); ability as 37 effect flags + 18 type immunities (a foe's unrevealed ability is the mean over its species' possible abilities, flagged "unknown"); item as 26 named effects + berry/gem/choice/Mega-stone + 18 type-boost slots; Protect chain, turns on field, Choice-locked; for four moves each: priority, accuracy, targeting (foe, ally, spread, self, side, field), contact/protect/sound/crit/multi-hit, drain/recoil/heal, status and flinch chances, stat drops and raises, switch/force-switch/OHKO/self-destruct/charge/recharge, protect-like/redirect/first-turn-only, Tailwind/screens/guard/hazards, weather/terrain/Trick Room/Helping Hand, plus revealed and uses. Damage matrices: every own move into every foe row, and every **revealed** foe move into every own row, as type effectiveness and the max-roll damage as a fraction of the target's current HP (STAB, weather, spread, burn, stages, known items and abilities; foe stats estimated from base stats: attacker 32 points, defender 16 points, no nature). Speed order of the active slots (sure first / possibly first, Trick Room aware); per-side order-free team summaries; turns left on weather, terrain, Trick Room, Tailwind and the three screens.

**No cheating by construction and by test.** An encoder sees only a `PlayerView` (public record + own request/team). The foe-row builder reads only species, HP shown, status, boosts, Mega, revealed moves, and items/abilities the log has revealed; never a foe's nature, spread, unrevealed moves/item/ability, or its bring. Tests (`rich_tests.rs`, all passing): (1) over 30 random games, change the item, nature and moves of every opponent member the player never sees on the field or reveals, replay with the same seeds: the input is bit-identical at every decision point; (2) at team preview, change every hidden field of all six foes: identical; (3) a source guard fails if the foe-row function mentions `exact_stats`, `own_mon`, `.team`, `nature`, `investment`, `base_ability`, `sheet`, `OwnOverlay` or `.moves()`; (4) a negative control: the same change to a player's *own* team does change its input (>= 9 of 10 seeds), so tests (1)-(2) can fail. Caveat: (1) covers members never seen; the revealed ones are covered by (3).

**Order.** Arm C keeps Arm B's per-game shuffling (so slot position carries no team identity), the team summaries and the per-Pokémon blocks are order-free (tested: reversing the team leaves the summaries unchanged and the multiset of per-Pokémon blocks identical), and the pass rule requires the layout test to show reordering costs <= 5 points.

**Other tests.** `cargo test -p pikapro-rl`: 114 passed (106 existing basic-encoder tests unchanged + 8 new: names == size and unique, finite and in [-1, 4] and deterministic over random battles in two formats, descriptor index pins on named moves/abilities/items).

**Parity (Showdown text path vs training env)**: `obs_parity_rich.py`, 1,000 random games, 27,113 decisions: rich 6 observation / 3 mask mismatches, **identical to basic on the same games (6 / 3)**. Every differing rich column lies in those same 6 decisions (the basic ones are `field.turn`, HP and PP of a few rows; the new ones derive from them). No decision differs in a new column alone.

**Smoke test (10 training minutes, rich + `--augment`, forced to stage 2 at minute 5, GPU):** ran clean, 166 updates, no errors, losses finite, a check at the end. Speed: stage 1 median **1,048 games/s**, stage 2 **528 games/s**, against Arm A 2,365 / 1,236 and Arm B 2,116 / 1,088 (same machine): **about 2.2x slower** (the encoder plus 4x wider input and rollout buffers). A 2-hour Arm C therefore sees roughly 45% as many games as B. Memory (2.5-minute rich run, stage 1): peak working set **4.1 GB** (private commit 8.7 GB); stage 2 touches a second observation buffer (+~0.9 GB, not measured). GPU memory not measured. Health lines logged: entropy 3.19 -> 2.51, value loss 0.54 -> 0.55, KL 0.004 -> 0.0006, clip fraction 0.06 -> 0.0001 (minute 0.6 to 9.6), `train_stats.jsonl`.

## 3. The 1,218 and 8,498 bot errors (checks 4 and 7)

Counts are `|error|` lines that our bot's Showdown connection received, per game. The text was never saved and I could not reproduce it (36 more games of that pair did not recur). What the logs show: the three huge counts (1,217 in check 4; 3,881 and 4,613 in check 7) are the only three games in those 800 where a Commander activated (`|-activate|Tatsugiri|ability: Commander`), and in all three it was **the bot's** Tatsugiri on the bot's Dondozo. poke-env re-asks the bot after an `[Invalid choice]` error and only sends `/choose default` with probability 1/1000 per retry (`DEFAULT_CHOICE_CHANCE`), so a deterministic bot that keeps choosing the same invalid action loops about 1,000 times, which matches the size of the counts. This is an **inference** (probably a move chosen for the commanding Tatsugiri, which cannot act), not a captured message. The other errors (1, 1, 2, 2 in four games with no Commander) are not explained. Effect: all six games finished normally (none unfinished or invalid); the loop ends with one default choice for that decision instead of the bot's, so at most 1 decision in 3 games per check changed. That is at most 3 of 400 games (0.75%) per check, so under 1 point on any net-vs-bot rate even if every such game flipped, and equally for both arms. Nothing suggests it touched the net-side results; it is a bot-side quirk that should be fixed in the bot's Commander handling before the next bot runs. Not a change to defaults here.

## 4. Next test: Arm C (not started)

`teamfinder/scripts/pikapro/run_rich_arm_c.ps1`: rich inputs + `--augment`, 2 training hours, same seed and settings as A and B, output `vendor\pikapro\work\short_C_rich`. Run it from the worktree that holds the rich build (needs the rebuilt `_pikapro.pyd`). Entropy, value loss, KL and clip fraction are logged every 10 updates (`train_stats.jsonl`) and averaged into each check. Compared with Arm B on the **same 100 unseen pairs**: `dbl_rich_report.py`.

**Pass rule (fixed before running):** all of (1) C - B >= +3.0 points on unseen vs simple_heuristics (mean of the last 3 checks) with the paired 95% CI lower end above 0; (2) the layout test of C shows exact minus members-reordered <= 5 points and the same for moves; (3) health: entropy of the last 10 logged updates >= 0.5, losses finite, value loss lower than at the start of stage 2; (4) preconditions hold (cargo tests, hidden-information tests, parity: all passed above). PROMISING: CI lower end above 0 but < +3, or slope >= +1 per check, with (2)-(3) holding. Otherwise FAIL. A C - B inside [-2, +2] means "no measurable gain at 2 hours" (not "never helps"). Because C is ~2.2x slower per hour it sees about half the games B did, so a PASS is conservative and a FAIL has this caveat. Also worth knowing before reading it: A (no fix) still beats B by 3.5 points on unseen, so C beating B does not yet mean beating A; the report prints C against B only, and the A/B numbers above give the reference.
