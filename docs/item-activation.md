# Did the held item matter? Rules for the item-activation diagnostic (written 2026-12-12, before the run)

Code: `teamfinder/teamfinder/itemmatter.py` (tests `teamfinder/tests/test_itemmatter.py`), plumbing in `battle.py` (`GameResult.matter_a`).
This replaces the looser `itemuse.py` rates of 2026-12-11 for the question "did the item change anything?" (that module only asked whether the
item showed up in the protocol, which over-credits passive items: Miracle Seed "fired" whenever a Grass move was used, Leftovers whenever it healed 6%).
It is a diagnostic. It is not part of any team score and changes no default.

## How it works
`MatterTracker` replays one battle's protocol (both sides) with the two teams' real sets (so closed sheets do not matter), keeping HP, boosts, status,
weather, terrain, screens, Trick Room and Tailwind, and calls the damage calc (`calc.total_damage`, roll-for-roll equal to Showdown) when a hit needs a
counterfactual. Each rule below produces *events* with a probability p that the item changed something. The game-level probability is
`1 - prod(1 - p)` over that item's events. The report averages it over the games in which the holder was brought, so "mattered in 8%" means the expected
share of games with an item effect, and a rule that is certain gives 0 or 1.

## The rules (one per item class; "holder" is a member of our team; the foe's items are not scored)
| class | items | the item mattered when | p |
|---|---|---|---|
| activated | Focus Sash / Band, Air Balloon, Weakness Policy, Eject Button, Red Card, Quick Claw, Rocky Helmet, Clear Amulet, Booster Energy, Flame / Toxic Orb, Sticky Barb, every berry, herb and gem | the server printed it doing its job: consumed (`-enditem`, not knocked off or stolen), Rocky Helmet damage to an attacker, a block message (`item: Clear Amulet`, ...) or a status from the Orb | 1 |
| heal | Leftovers, Black Sludge, Shell Bell | it healed at least 25% of the holder's max HP in total over the game (each tick is small; the total is the effect) | 1 / 0 |
| damage | Life Orb, Choice Band / Specs, Expert Belt, Muscle Band, Wise Glasses, the type boosters | a hit by the holder KO'd its target and, without the item, some of the damage rolls that KO with it would not: p = 1 - P(KO without) / P(KO with), same roll index (the item only scales the roll, so this is exact). Non-KO hits never count; Life Orb recoil is a cost, not a use | 0..1 |
| bulk | Assault Vest, Eviolite | a damaging hit on the holder did not KO it while, without the item, some rolls would have: p = (P(KO without) - P(KO with)) / (1 - P(KO with)) | 0..1 |
| speed | Choice Scarf | the holder moved before a foe it would not have outsped without the Scarf (same priority, not under Trick Room, speed stages / paralysis / Tailwind counted) and its move KO'd that foe before the foe acted | 1 |
| cloak | Covert Cloak | a foe's damaging move with a secondary effect on the target hit the holder (flinch only if the holder had not moved yet; not Sheer Force, not Shield Dust): the Cloak blocked it with the move's secondary chance (Fake Out 100%, Iron Head flinch 20%, ...) | chance |
| goggles | Safety Goggles | a sandstorm tick passed while the holder was on the field and not immune to sand (types / abilities), or the printed powder / weather immunity (`item: Safety Goggles`) | 1 |
| mega | Mega stones | not scored (reported as "designated Mega"; the search never mutates them) | - |
| unobservable | Light Clay, Wide / Scope / Zoom Lens, Big Root, King's Rock and anything else with no event we can see | not scored; never flagged as rarely mattering | - |
Illusion sets (the protocol shows the disguise's name) are not followed and are reported as unobservable.

## Known limits (stated so a number is not over-read)
- The unit of the damage and bulk rules is one hit's KO outcome. Items that matter by changing a 2HKO into a 3HKO, or by Life Orb's extra damage on a non-KO hit
  that sets up a later KO, score 0 there. So "mattered" is a lower bound for damage items, and a "rarely matters" flag means rarely decisive, not rarely used.
- The Scarf rule requires the KO to land before the foe moves; a Scarf that wins a speed tie for Protect, a status move or a pivot is not counted.
  Speed-boosting abilities (Swift Swim, Chlorophyll, ...) are not in the speed comparison.
- Crits use the protocol's `-crit`. Moves and abilities the calc does not model (listed in `DamageResult.unmodeled`) are used as the calc gives them.
- Multi-hit moves are scored per printed hit; a KO needs the last hit.

## Run design for step 2 (fixed before the run)
- **Teams:** the top 5 teams of the latest doubles search in `my_teams.txt` (Search Mono Grass/Off-meta Top 1-5, 2026-12-11) and of the latest singles
  search (Search Singles/Island 2 Top 1-5, the island with the higher held-out rates, 2026-12-11).
- **Opponents:** doubles: the 12 Battle Lab teams (`benchmarks`, as in every lab run). Singles has no Battle Lab, so the 12 opponents are the first 12 real
  (op.gg) teams of `benchmarks/singles_pool.json` in file order.
- **Games:** 40 per opponent per team (480 per team), pilot `search-d1-allystay` (falls back to greedy in singles) vs the greedy bot, open sheets.
- **Report:** per member, % of games the item mattered among the games it was brought (with the number of games), by rule; flag items under about 10%.
- **Step 3 (ablations):** only flagged items. Each is swapped for the best plausible alternative (the most common item of that species in the usage
  prior, else a neutral item such as Sitrus Berry / Leftovers where the slot allows) and compared paired against the same opponents. The test
  and pass rule are pre-registered in a protocol file before any ablation game is played.

## Results and the opt-in use (added after the runs)
- Step 2 table and flags: `teamfinder/results/2026-12-12-item-matter.md`. Step 3 ablation of the 16 flagged items: `teamfinder/results/2026-12-12-item-ablation.md`
  (pooled +0.58 [-0.44, +1.60], no case worse: flagged items are replaceable).
- Step 4: the opt-in `--item-matter-bias` makes item mutations lean away from rarely-mattering items (proposal distribution only, never a score); proposal in `teamfinder/results/2026-12-12-item-matter-bias-proposal.md`.

## Status (2026-12-14): `item_matter_bias` is parked
The validation (`teamfinder/results/2026-12-13-item-matter-bias-validation.md`) did not pass (pooled +0.25 [-3.68, +4.19]; no collapse). The option and the rates table stay in the code, off by default, and are not used by any config.
