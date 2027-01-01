# Singles re-check report (recheck)

Protocol: `benchmarks/preregistered/singles_recheck_protocol.md`. Foul Play (300 ms) pilots every opponent; main score = mean of the Foul Play-piloted and our-bot-piloted win rates of the team.

Games: 7608, failed 1 (0.01%). Opponents in the manifest: 317 (167 real). Games per pilot per opponent: 3. Finalists: 3 (correction N = 3).

## Team scores (95% t over opponents)

| team | opponents | main, all | main, real | Foul Play on team | our bot on team |
|---|---|---|---|---|---|
| Island 2 Top 4 (g6-42) (19-opp held-out 82%) | 317 | 52.2 [49.5, 54.9] | 50.0 [46.2, 53.7] | 52.6 [49.1, 56.0] | 51.9 [48.4, 55.4] |
| The Last in Line | 317 | 34.2 [31.6, 36.8] | 31.2 [27.8, 34.7] | 33.2 [29.8, 36.6] | 35.1 [31.7, 38.6] |
| Island 1 Top 2 (g6-70) (19-opp held-out 68%) | 317 | 48.3 [45.6, 51.0] | 46.8 [43.1, 50.5] | 48.7 [45.3, 52.1] | 47.8 [44.4, 51.3] |
| Island 2 Top 1 (g6-36) (19-opp held-out 79%) | 317 | 44.7 [42.0, 47.4] | 43.0 [39.6, 46.5] | 42.9 [39.4, 46.4] | 46.5 [43.0, 50.0] |

## Finalist − Takeout (paired by opponent; main score CI two-sided 98.33%, Foul Play-only and our-bot-only columns uncorrected 95%)

| finalist | opponents | main, all [corrected] | main, generated | main, real [corrected] | FF only, all | OF only, all | PASS |
|---|---|---|---|---|---|---|---|
| The Last in Line | 317 | -18.1 [-22.5, -13.6] | -17.3 [-24.0, -10.7] | -18.7 [-24.7, -12.7] (167) | -19.3 [-24.2, -14.5] | -16.8 [-21.6, -11.9] | **no** |
| Island 1 Top 2 (g6-70) (19-opp held-out 68%) | 317 | -4.0 [-8.3, +0.3] | -4.9 [-11.4, +1.6] | -3.1 [-8.9, +2.6] (167) | -3.9 [-8.7, +0.9] | -4.0 [-8.7, +0.6] | **no** |
| Island 2 Top 1 (g6-36) (19-opp held-out 79%) | 317 | -7.5 [-12.0, -3.1] | -8.2 [-15.0, -1.4] | -6.9 [-12.8, -1.1] (167) | -9.7 [-14.4, -4.9] | -5.4 [-9.9, -0.9] | **no** |

PASS = main-score difference vs Takeout on all opponents has its corrected lower end above 0, the real-team point estimate is not below 0, and at most 2% of games failed.

