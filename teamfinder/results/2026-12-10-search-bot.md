# Search bot (2026-12-10)

`bot/search.py`: a shallow search over joint actions on top of the greedy scorer (see the README, "Search bot").
Greedy stays the default policy. `search-d1` is the variant to use for re-checking optimizer finalists.

## Calibration against the Battle Lab

Top 1 (folder Search), 100 games per opponent, bot vs the same bot, final code. The lab's overall 30.9% is no
longer a target (its own AI pilots poorly); the judged quantities are the per-opponent ranking and the user's
real games.

| bot | Spearman | gap vs lab | mean abs diff | Blastoise Salamence (real 0-3) | 3600 games |
|---|---|---|---|---|---|
| greedy | 0.59 | +33.8 | 40.2 | 40% | 317 s |
| search-d1 | -0.08 | +15.4 | 29.0 | 21% | 691 s |
| search (depth 2) | -0.12 | +13.8 | 30.8 | 25% | 3984 s |

Earlier runs (before the Intimidate/priority-cover scorer changes) are in `benchmarks/calibration/`; minimax
(Blastoise Salamence 3%) and the wide variant did not rank better either.

- Search does **not** rank opponents better than greedy. Both variants give ~100% for Top 1 against Gengar
  Perish (lab 16%) and 67-74% against Tailroom and Snow (lab 17%, 28%).
- Depth 2 costs ~6x depth 1 for no ranking gain, so it is not recommended.
- The practice check (`benchmarks/practice_results.json`, 0-3 vs Blastoise Salamence) is consistent with every
  bot; three games can't separate them.

## Pest Control (support canary)

Greedy 26.2%, search-d1 30.0%, search 31.2% (n=1200 each, CIs about +-2.7). Most of the gain is Staraptor Raichu
(15% -> 43%) and Sun TR (30% -> 51%). It stays at 1-6% against Charizard Tailwind, Tailroom and Snow.
The unit tests check that search finds the Tsareena hard switch against a Fake Out lead
(`test_search_picks_the_tsareena_switch_over_taking_the_fake_out`); full-battle logs for those lines have not
been read yet.

## What was added

- Simulator: Intimidate (with Competitive / Defiant reactions), U-turn style pivots, Fake Out flinch.
- Greedy scorer: `_priority_cover` (switching in a Queenly Majesty / Armor Tail / Dazzling holder before a
  priority move lands), side-wide for either slot.
- `eval --policy`, `benchmarks/practice_results.json` and the practice check in `eval`.

## Caveats

- `LEAF_CAP=2.0` and `gamma=0.6` were set by judgment, not tuned.
- The leaf reuses the greedy scorer's best joint value, which is noisy; that is the suspected cause of the weak
  ranking.
- One team (Top 1) was calibrated in detail; Sand and Pest Control are single runs.
