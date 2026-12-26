# Sim preview with full-game rollouts (search-d1-allystay vs greedy): stopped at the rank-correlation gate

Option: `SimPreview(full_games=True)`. Same 15 candidates as before (scorer's top 5 brings x top 3 lead pairs), but each rollout plays to the
end of the game (cap 40 turns; none hit it): our side plays the real search-d1-allystay choice (`_d1_action`), the foe plays greedy, against
the foe's likely bring at full HP. Result is 1/0.5/0 at the end. Candidates share random draws. Off by default; nothing in the defaults or
policy registry changed (the check scripts build the policy themselves).

Gate (set before the check): pick the rollout count on the even-index half of the step-2 random dataset, then if the held-out
within-matchup rank correlation (sim value vs dataset win rate) is under 0.3, stop.

## Cost/accuracy (rho = mean within-matchup Spearman, 15 candidates, 18 matchups per half)

Even half (selection half, 16 sims measured; fewer sims use the first n shared draws):

| sims | sim pick | scorer pick | mean cand | best cand | rho | sim - scorer (se) | s/preview |
|---|---|---|---|---|---|---|---|
| 1 | 71.4 | 67.2 | 67.7 | 95.6 | 0.06 | +4.2 (2.7) | 0.8 |
| 2 | 73.6 | 67.2 | | | 0.06 | +6.4 (4.6) | 1.5 |
| 4 | 72.5 | 67.2 | | | 0.16 | +5.3 (4.4) | 3.1 |
| 8 | 76.1 | 67.2 | | | 0.18 | +8.9 (5.2) | 6.1 |
| 16 | 75.0 | 67.2 | | | 0.18 | +7.8 (5.0) | 12.3 |

Chosen: 8 sims (correlation stops improving after 8; about 6 s per preview).

Odd half (held-out, 8 sims run directly, 6.5 s per preview measured):

| sims | sim pick | scorer pick | mean cand | best cand | rho | sim - scorer (se) |
|---|---|---|---|---|---|---|
| 1 | 73.1 | 70.3 | 62.9 | 89.7 | 0.08 | +2.8 (4.5) |
| 2 | 73.3 | 70.3 | | | 0.16 | +3.1 (4.5) |
| 4 | 71.1 | 70.3 | | | 0.22 | +0.8 (4.1) |
| **8** | **69.7** | 70.3 | | | **0.26** | **-0.6 (5.3)** |

## Verdict

Held-out rho at the chosen count is 0.26 (< 0.3), so per the gate no pre-registered pool was drawn and no games were played. Held-out
picks are no better than the scorer's (-0.6 +- 5.3), and regret is +16.4 vs +15.8 for the scorer. The even-half gain (+8.9) is the same
selection optimism as in the earlier sim preview.

Reading: playing the games out with the real policy does raise correlation a little over the 8-turn greedy rollouts (even half 0.18 vs 0.06-0.17), but
16-32 binary outcomes per candidate cannot separate 15 candidates whose true win rates differ by a few points, and the foe model
(greedy, one guessed bring) is a bigger source of error than rollout depth. Cost for a 8-sim full-game preview is ~6.5 s per game, about 6x
the 4-sim 8-turn version.

Data: `data/2026-12-12/simprev-full-check-{even,odd}.json.gz`. Scripts: `scripts/experiments/simprev_full_check.py`, `simprev_full_eval.py`.
