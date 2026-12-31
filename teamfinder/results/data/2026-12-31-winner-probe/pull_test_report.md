# Pull test report (arms A: beta 0.2 held, B: beta 0), written by stage_b_ab.py

Human rates (Reg M-D games): voluntary switches/game 1.32, repeated Protect 13.7%, partner single-target 0.14% of moves. Net 2 against our bot (earlier measurement): 11.8% [9.0, 14.8]; overnight net 25.8% [22.0, 29.5].

## Arm A (beta 0.2): done

| check | train min | update | vs heuristics, hourly (paired vs Net 2) | validation (paired vs Net 2) | vs our bot | klHuman | agree | switches/game | repeated Protect | partner single / spread |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 60 | 910 | 26.1% (+3.5 [+1.4, +5.7]) | 30.4% (+5.0 [+3.0, +7.2]) | 14.0% [10.2, 18.0] | 0.1436 | 0.535 | 0.54 | 33.1% | 0.12% / 0.89% |
| 2 | 120 | 1766 | 28.6% (+6.1 [+3.6, +8.6]) | 32.7% (+7.3 [+5.0, +9.8]) | 13.8% [10.0, 17.8] | 0.1606 | 0.519 | 0.44 | 29.3% | 0.06% / 0.90% |

## Arm B (beta 0.0): done

| check | train min | update | vs heuristics, hourly (paired vs Net 2) | validation (paired vs Net 2) | vs our bot | klHuman | agree | switches/game | repeated Protect | partner single / spread |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 60 | 962 | 31.8% (+9.3 [+6.9, +11.6]) | 36.3% (+11.0 [+7.8, +14.3]) | 15.8% [11.5, 20.2] | 1.1282 | 0.283 | 0.05 | 25.7% | 0.00% / 0.73% |
| 2 | 120 | 1806 | 39.0% (+16.4 [+13.1, +19.7]) | 42.2% (+16.8 [+13.3, +20.2]) | 20.0% [15.8, 24.5] | 1.5026 | 0.259 | 0.05 | 16.1% | 0.00% / 0.59% |
| 3 | 180 | 2650 | 39.9% (+17.4 [+14.1, +20.7]) | 43.4% (+18.1 [+14.9, +21.1]) | 23.5% [18.5, 28.5] | 1.6261 | 0.255 | 0.05 | 15.0% | 0.00% / 0.75% |
| 4 | 240 | 3502 | 41.5% (+19.0 [+15.8, +22.1]) | 43.5% (+18.1 [+15.0, +21.2]) | 27.3% [22.5, 32.2] | 1.7194 | 0.247 | 0.05 | 12.7% | 0.00% / 0.75% |
| 5 | 300 | 4354 | 42.0% (+19.5 [+16.4, +22.6]) | 46.0% (+20.6 [+17.1, +24.1]) | 26.0% [21.2, 30.8] | 1.8170 | 0.243 | 0.05 | 11.5% | 0.00% / 0.99% |
| 6 | 360 | 5200 | 44.6% (+22.0 [+19.1, +25.0]) | 44.5% (+19.1 [+15.8, +22.6]) | 27.8% [22.5, 33.2] | 1.8619 | 0.245 | 0.03 | 12.6% | 0.00% / 0.64% |
| 7 | 420 | 6044 | 43.3% (+20.7 [+17.8, +23.6]) | 45.4% (+20.1 [+16.7, +23.6]) | 25.2% [20.5, 30.2] | 1.8189 | 0.245 | 0.03 | 14.7% | 0.00% / 0.64% |
| 8 | 480 | 6887 | 44.6% (+22.0 [+19.0, +25.0]) | 45.0% (+19.7 [+16.3, +23.1]) | 26.5% [22.0, 31.2] | 1.8365 | 0.244 | 0.02 | 14.2% | 0.00% / 0.64% |

## Arm A against arm B (paired by team pair; A minus B)

| check | hourly, vs heuristics | validation | vs our bot (pairs both have) |
|---|---|---|---|
| 1 | -5.7 [-8.1, -3.3] | -6.0 [-8.8, -3.1] | -1.8 [-7.2, +3.8] (100 pairs, 4 games each: noisy) |
| 2 | -10.3 [-13.7, -6.9] | -9.5 [-12.8, -6.1] | -6.2 [-12.0, -0.5] (100 pairs, 4 games each: noisy) |

## Decision

Passed: ['A', 'B']; continued: B

The final stage (b) pass rule is unchanged: `stage_b_final_eval.py winner_best_val.pt` must beat the overnight net's 25.8% by at least 5.0 points with the lower end of the paired CI above 0.
