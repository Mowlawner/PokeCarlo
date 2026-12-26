# Follow-ups after the overnight queue (2026-12-11)

Pilot `search-d1-allystay`; opponents greedy and `search-d1`; Battle Lab robust score = mean and min over the two opponent policies (12 lineups). Merged tables:
`results/data/2026-12-11/cleanrob-merged.json`, `disguise-merged.json`.

## 2. Set-sanity: new rules and the re-cleaned finalists

New rules (`setsanity.py`, `deadweight.py`; tests in `tests/test_setsanity.py`):
- dead items: species-locked items on the wrong species (Leek, Light Ball, Thick Club, ...), type boosters and gems with no damaging move of the type (Normal Gem with no Normal move,
  Metal Coat with no Steel move, Fairy Feather with no Fairy move);
- junk moves (Hyper Beam, Giga Impact, Uproar, ...), banned in generation and repaired;
- off-role moves: a damaging move on an attack stat the set has not invested in (main stat 20+ points, this one at most 2, nature not raising it; priority, pivot, force-switch and
  self-boosting moves are exempt), and a non-STAB recoil move as the fourth attack beside three STAB attacks (Wood Hammer on Mimikyu);
- Choice Band/Specs that boost the stat the main attacks do not use (Choice Specs on a Pluck/Grassy Glide/Knock Off Decidueye).
`repair_set` makes a second pass because the stat repair can turn a move off-role.

13 current finalists changed (`results/data/2026-12-11/clean-report.json`): e.g. Abomasnow Leek -> Never-Melt Ice, Roserade Hyper Beam/Uproar -> Giga Drain/Protect, Appletun Hard Stone -> Sitrus Berry,
Decidueye Choice Specs/Air Slash -> Life Orb/Spirit Shackle, Mimikyu Wood Hammer -> Swords Dance, Sneasler Normal Gem -> Air Balloon, Hippowdon Metal Coat -> Sitrus Berry. The Beat Up
and off-meta finalists had no problems. Cleaned copies are in `my_teams.txt` under `Search Clean` and `Search Clean Singles`. Only the changed ones were re-scored.

| cleaned doubles team | robust before (old bot, 400 games) | robust after (fixed bot, 200 games) |
| --- | --- | --- |
| Mono-Grass 3 Top 1 | 23.6 / 20.6 | 23.5 / 20.1 |
| Mono-Grass 3 Top 4 | 22.0 / 16.3 | 21.2 / 15.1 |
| Mono-Grass 2 Top 4 | 17.9 / 13.2 | 19.1 / 14.0 |
| Mono-Grass 3 Top 2 | 17.4 / 11.2 | 16.2 / 9.8 |
| Mono-Grass 1 Top 1 | 15.5 / 11.0 | 14.6 / 10.0 |
| No prior Top 5 | 67.4 / 57.7 | 56.7 / 50.2 (includes the Disguise fix; the original was not re-run under the fixed bot) |

For the Grass teams the cleaning changes the robust score by at most 1.2 points either way (below the noise of one cell mean, about 1.5): the dead items and junk moves were
not what held them back. The singles clean teams (7 changed) were not re-scored: no more long runs were started. Their sets differ from the originals in the lines listed in the clean report.

## 3. Lead scorer with power

Instead of more matchups, the two scorers' picks (current default `search-d1-mt` vs the fitted bring weights on top of it, `search-d1-mtbw`) and the best option from the first
measurement were re-played on 400 fresh games (160-560, CRN) per Battle Lab opponent, for both teams (12 opponents each; 76 cells, 29k games).

| team | regret, default | regret, fitted weights | default minus fitted (pick win rate) | 95% half-width | identical picks |
| --- | --- | --- | --- | --- | --- |
| Top 7 Glimmora | 18.2 | 13.7 | -4.6 | +-1.3 | 6/12 |
| Anti25 Top 2 fixed | 11.1 | 13.0 | +1.9 | +-1.3 | 5/12 |

A change of 3 points is now detectable (half-width 1.3 per team; computed from the picks' game counts, treating picks as fixed: the pick itself is read from one game per opponent,
which adds noise that the interval does not include). Result: the fitted weights are better on Glimmora (+4.6) and worse on Anti25 (-1.9). **Decision: keep them an option
(`bring_weights = "fit"`, `search-d1-mtbw`), not the default.** The pooled +1.3 in their favour comes from one team; two teams cannot tell a general gain from a Glimmora-specific one
(the weights were fitted with leave-one-team-out gain of only +2.7). Four or more teams measured the same way would decide it.

## 5. Beat Up and off-meta mono-Grass: Battle Lab robust check

| team | held-out (greedy) | robust mean / min | M-D smoke pool (reported only) |
| --- | --- | --- | --- |
| Off-meta Top 4 (g8-58) | 38.0% | 26.6 / 17.6 | 43.0 / 34.6 |
| Off-meta Top 1 (g8-18) | 41.0% | 24.5 / 19.8 | 52.5 / 47.9 |
| Off-meta Top 2 (g8-32) | 36.0% | 22.5 / 16.8 | 45.0 / 36.4 |
| Off-meta Top 5 (g5-80) | 36.7% | 20.9 / 19.5 | 49.0 / 41.4 |
| Beat Up Top 1 (g3-39) | 34.0% | 20.1 / 15.8 | 21.0 / 16.6 |
| Off-meta Top 3 (g8-92) | 32.0% | 17.0 / 13.5 | 43.1 / 35.9 |
| Beat Up Top 3 (g8-31) | 35.3% | 18.7 / 10.2 | 24.8 / 21.2 |
| Beat Up Top 5 (g8-43) | 32.0% | 14.5 / 12.3 | 19.9 / 18.5 |

The best off-meta teams match the first mono-Grass run's best (23.6 / 20.6): coverage of zero-usage species did not lift the type. The Beat Up teams are below it (14.5-20.1) and far weaker
on the M-D smoke pool (20-25 vs 43-55): the combo works when it fires but the teams around it are weak, and Whimsicott's Focus Sash lead does not pay the turn back.

## Singles code changes, for reference
Hazards and hazard-aware switching, foe-lead-weighted leads, `--opponent-pool singles`; see `2026-12-11-singles.md`.
