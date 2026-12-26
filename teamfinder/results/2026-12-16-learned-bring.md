# A learned singles bring does not beat the scorer; a fixed bring per team does better than both, but is report-only (2026-12-16)

- Protocol: `benchmarks/preregistered/learned_bring_protocol.md`, committed and pushed (739cb42) before any game. Nothing in it was changed afterwards.
- Script: `scripts/experiments/learned_bring.py`. Code: `bot/learned.py` (`LearnedBring`, model). Tests: `tests/test_learned_bring.py`.
- Data: `results/data/2026-12-16/learned-bring-*` (grid, tables, validation, analysis).
- Bot: default `search-d1-allystay`, `choice_lock` on, flat scorer, revenge 0; opponents `search-d1-allystay`. Idle priority, 2 concurrent battles.

## Summary
- **Learned − current: pooled +1.0 [−0.5, +2.5]: FAIL** (lower bound must be > 0). No team drops significantly. **Nothing changes.**
- **The fallback never mattered.** The model's best bring beat the mean prediction by ≥ 0.08 for 339 of 340 team-opponent cases, so the policy
  forced a bring on almost every game (the harness reports `forced 1700/1700` for each team). The rule is as pre-registered; its
  threshold does not separate confident from unsure cases.
- **Report-only: a single best fixed bring per team beats the scorer by +3.2 [+1.6, +4.7] pooled** (leave-one-opponent-out selection on
  training games with other seeds). Six teams are significantly up (I1T2, I1T4, I1T5, I2T1, I2T3, Takeout) and none is down. It is not a pass-rule arm and
  changes nothing, but it is the finding of this study.

## Setup as run
- **Training grid:** 10 teams × 20 brings × 34 opponents × 8 games, CRN 3 (54,400 games, about 6.5 min per team). The scorer picks the lead
  for a forced bring. The forced bring was checked to land exactly.
- **Model:** per team, a linear model of the win rate on three preview features per member of ours (foes faster; foes with a STAB type
  super effective on it; foes it hits super effectively), ridge λ = 5, fit on the other 33 opponents (leave-one-team-out).
- **Validation:** 50 games per opponent, CRN 1, paired by seed against the recorded 2026-12-16 current arm. Harness check: the learned policy with
  an empty table reproduced the recorded I1T1 current arm exactly, 34 of 34 opponents.

## Results (Wilson 95% CIs; differences clustered by opponent, t, df 33)
| team | current | learned | best fixed | learned − current | fixed − current | model used | per-opponent best in the grid (in-sample) |
|---|---|---|---|---|---|---|---|
| I1T1 | 69.7 [67.5, 71.8] | 68.5 [66.3, 70.7] | 71.2 [69.0, 73.3] | −1.2 [−5.7, +3.3] | +1.5 [−0.8, +3.8] | 34/34 | 89% |
| I1T2 | 72.6 [70.5, 74.7] | 74.4 [72.3, 76.4] | 76.6 [74.6, 78.6] | +1.8 [−2.0, +5.6] | **+4.0 [+1.0, +7.0]** | 34/34 | 93% |
| I1T3 | 63.4 [61.0, 65.6] | 60.8 [58.4, 63.1] | 62.4 [60.1, 64.7] | −2.6 [−8.1, +2.9] | −0.9 [−6.2, +4.3] | 34/34 | 82% |
| I1T4 | 65.9 [63.7, 68.2] | 67.3 [65.0, 69.5] | 69.3 [67.1, 71.4] | +1.4 [−2.4, +5.1] | **+3.4 [+0.5, +6.2]** | 34/34 | 84% |
| I1T5 | 74.8 [72.6, 76.8] | 80.8 [78.9, 82.6] | 82.7 [80.8, 84.4] | **+6.1 [+1.7, +10.4]** | **+7.9 [+3.6, +12.2]** | 34/34 | 93% |
| I2T1 | 75.9 [73.9, 77.9] | 77.2 [75.2, 79.2] | 82.5 [80.7, 84.3] | +1.3 [−3.9, +6.5] | **+6.6 [+1.8, +11.4]** | 34/34 | 92% |
| I2T2 | 66.6 [64.3, 68.8] | 66.1 [63.8, 68.3] | 67.1 [64.8, 69.3] | −0.5 [−3.4, +2.4] | +0.5 [−1.3, +2.2] | 34/34 | 82% |
| I2T3 | 70.0 [67.8, 72.1] | 74.2 [72.0, 76.2] | 75.2 [73.1, 77.2] | +4.2 [−0.6, +8.9] | **+5.2 [+0.2, +10.2]** | 34/34 | 88% |
| Takeout (I2T4) | 74.6 [72.5, 76.7] | 72.9 [70.8, 75.0] | 80.0 [78.0, 81.8] | −1.7 [−7.6, +4.2] | **+5.4 [+0.2, +10.5]** | 33/34 | 96% |
| I2T5 | 70.9 [68.7, 73.0] | 72.0 [69.8, 74.1] | 69.1 [66.8, 71.2] | +1.1 [−3.4, +5.6] | −1.8 [−7.1, +3.5] | 34/34 | 90% |
| **pooled** | | | | **+1.0 [−0.5, +2.5]: FAIL** | **+3.2 [+1.6, +4.7]** (report only) | | |

- The learned CIs are wide (±4 to ±5 per team) because each opponent has one bring choice, so the arms differ on only 34 clustered units.
  One team is significantly up under learned (I1T5), none is down.
- The best-fixed column has six teams significantly above current and none below.
- The last column is the best of 20 noisy 8-game cells per opponent, so it is a winner's-curse ceiling, not an estimate. The held-out
  fixed arm closes about a sixth of the gap from current (70.5% mean) to that ceiling (89% mean).

## Reading
- **Why the learned policy lags the fixed bring.** The fixed bring is the best of 20 on 33 opponents' worth of games (264 games per bring
  per fold). The learned policy picks a different bring per opponent from 3 noisy features per member, and the noise in that choice costs
  what the opponent-specific part gains. The fallback was supposed to guard this, and it did not trigger.
- **What the fixed result says about the scorer.** For six of ten finalists a constant bring chosen from simulated outcomes beats the
  scorer's per-opponent bring on opponents the choice never saw. This is the same direction as the 2026-12-15 forced-holder results (I1T5, I2T1, I2T3)
  but in the whole bring. It says the scorer's per-opponent adaptivity is not paying for itself on these pool teams.
- **Optimism.** The fixed arm's bring is chosen on 33 opponents and tested on the 34th with different seeds (CRN 3 vs 1), so it is a proper
  holdout over opponents but the 34 opponents are one pool, and the teams are the ones earlier studies tuned toward. It is a single
  design: no second pool was tested.

## Not done / next
- A pre-registered test of "best fixed bring per team" as the pool-team default would be the natural next study. It needs a second pool
  (the held-out opponents are what the 34 teams are), or a split of the 34 into train and test halves, since the real question is whether
  a fixed bring generalizes beyond the training opponents. Not run here.
- A fallback that works would need a threshold on something that varies between opponents (the model's margin over the *scorer's* bring
  or the sd across folds), not the margin over the mean of 20 brings.
