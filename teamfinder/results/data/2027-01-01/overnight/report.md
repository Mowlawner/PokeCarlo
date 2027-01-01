# Overnight run report (overnight)

Protocol: `benchmarks/preregistered/foul_play_singles_protocol.md`, addendum 2.

## a. Foul Play (300 ms) vs our bot, seeds 1-4

| games | failed | pairs | Foul Play win % [95%] | real-team pairs | Wilson over games | illegal: FP / ours (games) | games/h | passes |
|---|---|---|---|---|---|---|---|---|
| 1472 | 1 (0.1%) | 184 | 55.9 [53.1, 58.7] | 59.5 [54.6, 64.3] (63) | 55.9 [53.4, 58.4] | 0 / 0 | 1234 | **yes** |

Pass rule: win rate >= 55% and lower 95% CI end > 50%, at most 2% failed games, >= 1,000 games/h.

## b. Foul Play on both sides: the five teams

| team | Foul Play both sides [Wilson] | our bot both sides | FP − ours, paired [95%] | real 34: FP / ours | real 34: FP − ours |
|---|---|---|---|---|---|
| Takeout | 50.1 [47.1, 53.0] (n=1104) | 69.7 [66.9, 72.3] (n=1104) | -19.6 [-24.4, -14.7] | 46.6 / 73.0 | -26.5 [-36.5, -16.4] |
| The Last in Line | 36.2 [33.4, 39.1] (n=1104) | 51.1 [48.1, 54.0] (n=1104) | -14.9 [-20.2, -9.5] | 45.1 / 44.1 | +1.0 [-12.4, +14.3] |
| I2T1 | 45.2 [42.3, 48.1] (n=1104) | 70.0 [67.2, 72.6] (n=1104) | -24.8 [-29.8, -19.8] | 40.7 / 76.0 | -35.3 [-46.1, -24.5] |
| I1T5 | 39.2 [36.3, 42.1] (n=1103) | 69.2 [66.4, 71.9] (n=1104) | -30.0 [-34.8, -25.2] | 35.3 / 74.0 | -38.7 [-49.3, -28.1] |
| I1T2 | 48.8 [45.9, 51.8] (n=1104) | 67.8 [64.9, 70.4] (n=1104) | -18.9 [-23.7, -14.1] | 48.5 / 77.9 | -29.4 [-38.8, -20.0] |

Rank, Foul Play: Takeout > I1T2 > I2T1 > I1T5 > The Last in Line
Rank, ours: I2T1 > Takeout > I1T5 > I1T2 > The Last in Line

Paired differences between teams (row − column team), t over opponents, Bonferroni over 10 pairs (two-sided 99.5%):

| pilot | pair | all opponents | excl. 0 | real 34 | excl. 0 |
|---|---|---|---|---|---|
| fp | Takeout − The Last in Line | +13.9 [+5.9, +21.9] | yes | +1.5 [-19.1, +22.0] |  |
| fp | Takeout − I2T1 | +4.9 [-2.5, +12.3] |  | +5.9 [-10.4, +22.1] |  |
| fp | Takeout − I1T5 | +10.9 [+4.2, +17.6] | yes | +11.3 [-1.4, +23.9] |  |
| fp | Takeout − I1T2 | +1.3 [-6.2, +8.7] |  | -2.0 [-17.5, +13.6] |  |
| fp | The Last in Line − I2T1 | -9.0 [-16.6, -1.3] | yes | +4.4 [-15.0, +23.8] |  |
| fp | The Last in Line − I1T5 | -3.0 [-10.7, +4.7] |  | +9.8 [-10.3, +29.9] |  |
| fp | The Last in Line − I1T2 | -12.6 [-19.5, -5.7] | yes | -3.4 [-18.2, +11.4] |  |
| fp | I2T1 − I1T5 | +6.0 [-0.7, +12.7] |  | +5.4 [-9.8, +20.6] |  |
| fp | I2T1 − I1T2 | -3.6 [-10.5, +3.3] |  | -7.8 [-22.1, +6.4] |  |
| fp | I1T5 − I1T2 | -9.6 [-16.2, -3.0] | yes | -13.2 [-28.3, +1.8] |  |
| ours | Takeout − The Last in Line | +18.6 [+10.3, +26.8] | yes | +28.9 [+8.4, +49.5] | yes |
| ours | Takeout − I2T1 | -0.4 [-7.2, +6.5] |  | -2.9 [-15.9, +10.0] |  |
| ours | Takeout − I1T5 | +0.5 [-7.3, +8.2] |  | -1.0 [-18.8, +16.8] |  |
| ours | Takeout − I1T2 | +1.9 [-5.2, +9.0] |  | -4.9 [-20.7, +10.9] |  |
| ours | The Last in Line − I2T1 | -18.9 [-26.8, -11.1] | yes | -31.9 [-52.5, -11.2] | yes |
| ours | The Last in Line − I1T5 | -18.1 [-25.3, -10.9] | yes | -29.9 [-46.0, -13.8] | yes |
| ours | The Last in Line − I1T2 | -16.7 [-24.0, -9.4] | yes | -33.8 [-50.7, -17.0] | yes |
| ours | I2T1 − I1T5 | +0.8 [-6.4, +8.1] |  | +2.0 [-13.8, +17.8] |  |
| ours | I2T1 − I1T2 | +2.3 [-4.7, +9.2] |  | -2.0 [-19.3, +15.3] |  |
| ours | I1T5 − I1T2 | +1.4 [-4.7, +7.6] |  | -3.9 [-18.3, +10.4] |  |

## c. Mixed pilots

Generic edge from part a (Foul Play win % − 50): +5.9 (se 1.4). For a generic team, both effects below would equal this edge; the excess is effect − edge.

| teams | opponents | cells FF / OO / FO / OF | opponent-pilot effect [95%] | excess [95%] | team-pilot effect [95%] | excess [95%] |
|---|---|---|---|---|---|---|
| 4 search teams | 184 | 45.8 / 69.2 / 59.0 / 52.3 | +15.0 [+11.6, +18.4] | +9.1 [+4.8, +13.4] | -8.3 [-11.1, -5.5] | -14.2 [-18.1, -10.3] |
| Takeout | 184 | 50.1 / 69.7 / 60.9 / 57.6 | +11.4 [+5.8, +17.1] | +5.5 [-0.7, +11.8] | -8.2 [-13.5, -2.8] | -14.0 [-20.0, -8.1] |
| The Last in Line | 184 | 36.2 / 51.1 / 42.9 / 36.4 | +10.7 [+5.2, +16.1] | +4.8 [-1.3, +10.9] | -4.2 [-10.3, +1.9] | -10.1 [-16.7, -3.4] |
| I2T1 | 184 | 45.2 / 70.0 / 53.8 / 51.1 | +13.8 [+7.9, +19.7] | +7.9 [+1.4, +14.3] | -11.1 [-16.2, -5.9] | -16.9 [-22.8, -11.1] |
| I1T5 | 184 | 39.2 / 69.2 / 60.3 / 49.5 | +20.4 [+14.6, +26.3] | +14.5 [+8.1, +20.9] | -9.6 [-14.8, -4.3] | -15.5 [-21.3, -9.6] |
| I1T2 | 184 | 48.8 / 67.8 / 60.9 / 51.1 | +14.4 [+8.5, +20.2] | +8.5 [+2.0, +14.9] | -4.6 [-10.3, +1.1] | -10.5 [-16.8, -4.1] |

FF: Foul Play pilots both; OO: our bot both; FO: Foul Play on the team vs our bot; OF: our bot on the team vs Foul Play.
- Tuned to beat our bot (search teams' opponent-pilot excess > 0, CI excludes 0): **yes**
- Foul Play doesn't know how to play them (team-pilot excess < 0, CI excludes 0): **yes**

## Games and time

| part | games | hours | games/h |
|---|---|---|---|
| a | 1472 | 1.19 | 1234 |
| b_fp | 5520 | 5.36 | 1029 |
| b_ours | 5520 | 0.04 | 157714 |
| c | 1840 | 1.43 | 1286 |
