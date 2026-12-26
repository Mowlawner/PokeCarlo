# Pikapro Takeout-only pilot: result (protocol `2026-12-26-pikapro-takeout-pilot-protocol.md`, applied as written)

**Verdict: failed.** On the 184 held-out teams the net's Takeout is 28.8 points worse than our bot's Takeout, CI [-33.8, -23.6].
Self-play stops. No bring-and-lead report or ladder habits, because the protocol asks for them only after a success.

## Health of the final checkpoint
Stopped at the 3.00 training-hour cap: 7,967 updates (~17.7M games). `final.pt` and `final_b.pt` load and every weight is finite;
`train.log` has no NaN, traceback or non-finite-loss line. All three hourly checks and the final test had 0 invalid, unavailable,
fallback and unfinished games and 0 failed jobs.

## Hourly checks (net's Takeout vs our bot on the 50 `HC` pool teams, 400 games each; baseline: our bot's Takeout 70.1% [64.2, 75.8])
| hour | update | net win rate (mean of 50 teams) | 95% CI, teams resampled |
|---|---|---|---|
| 1 | 2,661 | 64.8% | [57.8, 71.8] |
| 2 | 5,316 | 76.2% | [68.2, 83.2] |
| 3 (final) | 7,967 | 58.5% | [48.7, 68.0] |

Hour 2 was above the baseline, but hour 3 dropped 17.7 points; the last point is below the first. The "clearly still rising" rule
(final at least 6 points above the first, and every step positive) is **not met**, so no extension question arises and the
final test was run. (Training-pool teams, which the opponent net also trained on, so these are optimistic.)

## Final test (final.pt only; 184 held-out teams x 12 games; our bot's Takeout on the same teams, bot commit `fb6dbc8`, seed 9001)
| group | teams | net | our bot | net - bot (paired by team) |
|---|---|---|---|---|
| all | 184 | 42.8% [38.4, 47.4] | 71.6% [68.7, 74.5] | **-28.8 [-33.8, -23.6]** |
| generated | 150 | 43.1% [38.0, 48.1] | 70.3% [67.0, 73.6] | -27.3 [-33.0, -21.6] |
| real | 34 | 41.9% [31.9, 51.5] | 77.2% [71.3, 83.1] | -35.3 [-46.6, -24.5] |

2,208 games each, 0 problems for the net (the bot had 3 minor in-game errors, recovered). Success needed a CI above 0; every CI is far below.
Compared with the generalist `final.pt` on unseen teams (13.7%), the specialist is much better (42.8%), but our bot is better still and
the hour-3 drop suggests the net is noisy rather than converging.

Data: `results/data/2026-12-26/pikapro-takeout-pilot-final-stats.txt`; raw outputs in `teamfinder/data/runs/pikapro_pilot/` (gitignored).
