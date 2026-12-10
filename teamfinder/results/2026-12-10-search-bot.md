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

## Attempt: position-evaluation leaf (`search-pos`)

One attempt, as agreed: depth 1 plus a static evaluation instead of the scorer-based leaf. Features, ours minus
theirs: HP fraction and Pokémon left, turns left on Tailwind / Trick Room (Trick Room counts for the slower
side) and on screens, stat stages, status. `benchmarks/leaf_tuning.py` (results in
`benchmarks/calibration/leaf_tuning.json`) tunes the weights on half of the lab opponents and tests on the rest.
The split deals the 12 opponents out alternately by the lab's own win rate, so both halves span easy and hard:

- tune: Volcarona Glimmora, Sun TR, Snow, Archaludon Rain, Tailroom, Golisopod Raichu
- held-out: Raichu Salamence, Staraptor Raichu, Charizard Tailwind, Sand, Gengar Perish, Blastoise Salamence

**Tuning** (Top 1, 100 games per opponent, a one-at-a-time sweep of 14 settings): every setting scored a
Spearman of 0.35–0.43 on the tune half, i.e. one rank swap, so the weights are not identifiable at this sample
size. The pick was made by a rule fixed beforehand (best tune Spearman, then lowest MAE): `boost=0.4`. A
combined best-of-each config was no better (MAE 34.5).

**Held-out** (6 opponents, 200 games each, 95% bootstrap CIs resampling both the opponents and each win rate):

| bot | Spearman | 95% CI | MAE | overall |
|---|---|---|---|---|
| greedy | +0.66 | [-0.56, +0.97] | 46.7 | 69.2% |
| search-d1 | -0.37 | [-0.97, +0.70] | 31.5 | 39.8% |
| search-pos (`boost=0.4`) | -0.14 | [-0.97, +0.74] | 37.4 | 54.8% |

Paired difference, search-pos minus greedy: CI [-1.85, 0.00], P(better) 0.00. Against search-d1 it is
[-0.47, +1.00], P(better) 0.46, which is indistinguishable.

**Conclusion:** the position leaf does not beat greedy's ranking on the held-out half, so the search stays what
it was: greedy is the default, and `search-d1` re-checks finalists as a support-line checker, not as a better
ranker. `search-pos` stays in the code as an experimental variant and is not recommended. The intervals are very
wide (6 points), so "greedy ranks better" is only suggested, not established; what is clear is that search
shows no ranking gain. Greedy puts Top 1 at 100% / 99% / 80% against Raichu Salamence / Staraptor Raichu /
Gengar Perish (lab 54 / 30 / 16) but keeps the order; both search variants get Gengar Perish wrong (96-99%) and
d1 collapses Staraptor Raichu to 2%.
