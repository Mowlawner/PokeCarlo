# Sim preview regret on the 36 step-2 matchups (step 2)

Setting from the cost/accuracy check (`2026-12-12-sim-preview.md`): depth 8, 4 sims, chosen on the even-index 18 matchups. Regret here = the best option's win rate (chosen on schedule half A, measured on half B, from the random-choice data) minus the win rate of the option picked (all its 20 games, the pick being fixed in advance, so no selection bias). Each pick is a bring AND lead option (90 options). The sim's pick is one of its 15 candidates and is looked up in the same dataset.

| matchups | sim pick | scorer pick | best option | regret sim | regret scorer | sim - scorer (se) |
|---|---|---|---|---|---|---|
| held-out odd 18 | 74.2 | 70.3 | | +11.9 | +15.8 | **+3.9 (4.6)** |
| even 18 (where the setting was chosen) | 76.4 | 67.2 | | +9.7 | +18.9 | +9.2 (5.5) |
| all 36 (setting chosen on half of them: optimistic) | 75.3 | 68.8 | 86.1 | **+10.8** | **+17.4** | **+6.5 (3.6)** |

Per team (all 36, 12 matchups each): no-prior sim 86.7 vs scorer 75.8 (+10.8, se 5.0; regret 2.5 vs 13.3); Sand 75.4 vs 70.8 (+4.6, se 4.5; regret 12.1 vs 16.7); Pest Control 63.7 vs 59.6 (+4.2, se 8.6; regret 17.9 vs 22.1). The sim picks the same bring as the scorer in 17 of 36 matchups and the same bring+lead in 7 of 36.

Reading: on the held-out half the sim's pick is 3.9 +- 4.6 points better than the scorer's (not significant), on all 36 it is +6.5 +- 3.6 (CI [-0.6, +13.6], optimistic because half the matchups chose the setting) and the regret falls from +17.4 to +10.8. The direction is positive in all three teams and in the two halves apart from the sims settings the check ruled out, but the margin is within noise and the sim's own agreement with the dataset is weak (rho about 0.16), so this is a promising, not a demonstrated, gain. Option-level rates have only 20 games each (SE about 11 points per option), which is the main limit of this check. No defaults changed. The real test is played games on out-of-fit teams (step 3).
