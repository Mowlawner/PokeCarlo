# Overnight run: lookahead vs our bot PASSED, lab ranking NOT PASSED (2027-01-02)

Rules: `2027-01-01-pikapro-ots-prereg.md` (bot) and `2027-01-01-pikapro-lab-ranking-prereg.md` with the amendment committed (`9b512bf`) before any ranking result was opened. Run: `overnight_b.py`, 6.2 h, all five stages DONE. Final-test teams not used (hourly pair set).

## Amendment check
The user's per-matchup lab records for all 10 teams: each team's 12 wins sum exactly to its lab rate (496, 494, 492, 462, 418, 384, 366, 322, 314, 306 of 1,200) and the 3 teams already in the repo (Dec 11, Clean Break, Island 2) are identical cell by cell. No mismatch. B now uses all 120 cells; the original 3-team B is shown too.

## Against our bot (100 team pairs, 1,600 games per arm) - PASSED
| | win rate vs our bot | 95% CI (pairs resampled) |
| --- | --- | --- |
| plain winner | 24.7% | [21.6, 27.9] |
| open-sheet lookahead | 45.6% | [42.3, 48.8] |
| **paired gain** | **+20.9** | **[+17.8, +23.9]** |

Rule: +5.0 with lower CI end > 0, belief alive >= 70%, invariance passing: gain +20.9 (lower end +17.8); belief alive at **91.9%** of move decisions (11,949 / 13,004); invariance 40/40 (side 0) and 40/40 (side 1). **PASSED.**
- **Above 50% vs our bot? No.** Lookahead 45.6% (upper CI end 48.8%); plain 24.7%.
- Errors: 0 invalid choices, 0 unfinished games, 0 net crashes; our bot logged 2 errors (lookahead arm) and 7 (plain arm). One plain job (pair 56, one orientation and direction) returned no games (1,596 of 1,600 games; that pair is compared on its other 3 jobs). The plain log ends with an asyncio "I/O operation on closed pipe" traceback at exit, after DONE.
- Lost track of the hidden state: in the bot games 8.1% of move decisions. In the ranking games (lookahead on both sides, lab opponents) **23%** of move decisions (32,150 of 140,332; at least one side lost it in 5,909 of 8,880 games); by team 72-86% alive, by opponent 72-85% alive (guessed-set opponents 72-81%, same-roster 74-85%). The search falls back to the plain net when the belief is dead.

## Team ranking (lookahead / plain / our bot, each on both sides) - NOT PASSED
Lab order: Dec 11 Zoroark, Hydrapple+Sneasler, Team 2 Mega Feraligatr, Dragon Cheer, Clean Break, Team 1 Corviknight, Skarmory+Garchomp, Team 3 Mega Charizard X, Island 2 Cryogonal, Skarmory+Clefable. Games per matchup: 74 (lookahead), 100 (plain), 150 (bot).

| pilot | order (best to worst) |
| --- | --- |
| lookahead | Corviknight, Hydrapple+Sneasler, Clean Break, Feraligatr, Skarmory+Garchomp, Charizard X, Dragon Cheer, Dec 11, Skarmory+Clefable, Island 2 |
| plain | Corviknight, Hydrapple+Sneasler, Feraligatr, Dragon Cheer, Dec 11, Skarmory+Garchomp, Clean Break, Charizard X, Island 2, Skarmory+Clefable |
| our bot | Island 2, Hydrapple+Sneasler, Corviknight, Dec 11, Clean Break, Dragon Cheer, Feraligatr, Charizard X, Skarmory+Garchomp, Skarmory+Clefable |

Correlations (point; CI over games only / cluster CI that also resamples the 10 teams and 12 opponents; the cluster CI is the honest one):
| | team order A | matchup B (120 cells) | B, original 3 teams | B guessed opp. | B same-roster opp. |
| --- | --- | --- | --- | --- | --- |
| lookahead | **0.41** [0.28, 0.62] / [-0.33, 0.81] | 0.22 [0.18, 0.24] / [-0.14, 0.51] | 0.32 / [-0.46, 0.69] | 0.00 / [-0.47, 0.45] | 0.46 / [-0.07, 0.72] |
| plain | 0.72 [0.66, 0.78] / [-0.18, 0.90] | 0.20 / [-0.15, 0.51] | 0.21 | 0.04 | 0.39 |
| our bot | 0.36 [0.31, 0.44] / [-0.34, 0.83] | 0.21 / [-0.11, 0.50] | 0.07 | 0.16 | 0.25 |

Lookahead minus bot, B: +0.01 (cluster CI [-0.46, 0.44]); original 3 teams +0.26 (cluster [-0.66, 0.90]).
**Rule: A >= 0.6 AND B(lookahead) > B(bot): A = 0.41 fails; B passes by 0.01 (nothing). NOT PASSED.** With only 10 teams and 12 opponents every cluster CI includes 0, so even a pass could not have been decisive; the failure is in the point estimate. The plain net (not the tested candidate) has A = 0.72; the lookahead is not a better ranker than the plain net here.

## Biggest misses (lookahead vs lab, overall difference removed: lookahead mean 42.5%, lab 33.8%, offset +8.7)
| matchup | lookahead | lab | residual |
| --- | --- | --- | --- |
| Team 2 Feraligatr vs Regidrago Sun (same-roster) | 1.4 | 64 | -71 |
| Skarmory+Garchomp vs Gardevoir PT (guessed) | 8.1 | 68 | -69 |
| Corviknight vs Gardevoir PT | 10.8 | 66 | -64 |
| Hydrapple+Sneasler vs Gardevoir PT | 17.6 | 72 | -63 |
| Charizard X vs Gardevoir PT | 4.1 | 56 | -61 |
| Feraligatr vs Cobalion Snow (guessed) | 95.9 | 29 | +58 |
| Corviknight vs Froslass Aurora Veil (guessed) | 83.8 | 18 | +57 |
| Feraligatr vs Camerupt TR (same-roster) | 97.3 | 33 | +56 |
| Corviknight vs Cobalion Snow | 98.6 | 35 | +55 |
| Hydrapple+Sneasler vs Froslass AV | 90.5 | 29 | +53 |

Patterns:
- **One opponent:** Gardevoir Psychic Terrain (a guessed set: Mega Gardevoir + Mega Gengar + Talonflame + Terrakion Choice Band + Regidrago + Indeedee-F) is 4 of the 10 and averages -40 points over all teams: our pilot beats the lab's players there 3-18% of the time. Cobalion Snow Setup (+28 on average, guessed) and Froslass Aurora Veil (+11, guessed) are the other direction. Regieleki Rain is -17.
- **Guessed sets:** mean |residual| is 27.8 points on the guessed opponents vs 18.5 on same-roster ones, and 8 of the 10 misses are guessed. The guessed sets are stronger or weaker than what the real lab teams do, and the same pilot plays both sides, so the opponent's real (weaker) lab piloting cannot be reproduced.
- **Teams:** Team 1 Corviknight +16, Dec 11 -13, Dragon Cheer -9, Hydrapple +6. After removing team and opponent main effects the residual variance falls only from 0.085 to 0.050 - half the error is matchup-specific.
- **Dragon Cheer:** the lab never used it; in 72 games (60 plain, 12 lookahead) with Dragapult brought in 40 of them, our pilots used it 0 times, so the two agree there. Dragon Cheer's residual (-9) is not explained by the move.
- No single Pokémon, move or ability stands out beyond Gardevoir Psychic Terrain; the individual sets were not examined game by game.

## Exploratory (chosen after seeing the results, not a test)
Team-order correlation using only the 6 same-roster opponents: lookahead 0.65, plain 0.82, bot 0.35 (cluster CIs about [-0.4, 0.95]); using only the 6 guessed ones: 0.24, 0.39, 0.10.

## Next step (recommended): one matched-opponents-only rerun, before any use of the lookahead for team ranking
Only the bot test passed. Fix for the other: the 6 guessed opponents drive most of the error, so rank on the opponents whose sets are real.
- **Run:** lookahead and plain net on both sides, the 10 teams against the 6 same-roster opponents (60 cells), **fresh seeds**, 150 games per cell for the lookahead (9,000 games, about 5.3 h at 1,700 games/h) and 150 for the plain net (about 0.6 h). Our bot's existing 150 games per cell are reused.
- **Pass rule (write it before the games):** team-order correlation (same-roster opponents only) >= 0.6 for the lookahead AND >= the bot's; B over these 60 cells greater than the bot's. Reported with cluster CIs, which will be wide (about +-0.6): the test can only show that the point estimate is not worse than 0.6, never that the order is right.
- If the user can supply the real sets of the 6 guessed opponents, use all 12 cells instead (same cost x2).
- Until that passes, do not use the lookahead to re-rank finalists; its proven use is as a stronger pilot against our bot (+20.9) and in self-play.
