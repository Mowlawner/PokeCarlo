# Pre-screen (our bot on the team, Foul Play on the opponent, training opponents only)

Stage 1: 6 candidates + Takeout x 3 opponents x 1 games. Stage 2: best 3 + Takeout x 3 other opponents x 1 games.
Offset (mean search - Foul Play score over the candidates): stage 1 11.9, final 20.9 points.

| rank | team | island | our bot (search games) | Foul Play, all games (n) | weight w | combined | gap vs Takeout, stage 1 | stage 2 | all its opponents | Takeout variant | kept |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | I1 g3-3 | 1 | 78.6 (12) | 33.3 (6) | 0.04 | 77.6 | -66.7 [-210.1, +76.8] | +66.7 [-76.8, +210.1] | +0.0 [-93.9, +93.9] | yes | **finalist 1** |
| 2 | I1 g2-0 | 1 | 69.2 (24) | 50.0 (6) | 0.05 | 69.3 | +33.3 [-110.1, +176.8] | +0.0 [+0.0, +0.0] | +16.7 [-26.2, +59.5] | yes | shares >= 4 species with a higher finalist |
| 3 | I1 g2-3 | 1 | 69.2 (24) | 33.3 (6) | 0.05 | 68.5 | -33.3 [-320.2, +253.5] | +33.3 [-110.1, +176.8] | +0.0 [-93.9, +93.9] | yes | shares >= 4 species with a higher finalist |
| 4 | Takeout | 1 | 63.3 (28) | 33.3 (6) | 0.05 | 62.9 | — | — | — |  | reference |
| 5 | I2 g3-imm1 | 2 | 42.9 (12) | 66.7 (3) | 0.02 | 43.9 | +0.0 [-248.4, +248.4] | — | +0.0 [-248.4, +248.4] |  | **finalist 2** |
| 6 | I2 g0-5 | 2 | 39.5 (36) | 33.3 (3) | 0.03 | 39.9 | -33.3 [-176.8, +110.1] | — | -33.3 [-176.8, +110.1] |  | **finalist 3** |
| 7 | I2 g2-0 | 2 | 38.5 (24) | 33.3 (3) | 0.03 | 38.9 | -33.3 [-176.8, +110.1] | — | -33.3 [-176.8, +110.1] |  |  |

Foul Play games: 33 valid, 0 failed (0.00%).

Orders saved for the re-check (prescreen.json): our_bot: I1 g3-3, I1 g2-0, I1 g2-3, Takeout, I2 g3-imm1, I2 g0-5...; foul_play: I2 g3-imm1, I1 g2-0, I1 g3-3, I1 g2-3, I2 g0-5, I2 g2-0...; combined: I1 g3-3, I1 g2-0, I1 g2-3, Takeout, I2 g3-imm1, I2 g0-5...

Finalists (3) written to `/Users/elias/PycharmProjects/PokeCarlo/teamfinder/data/runs/fpsearch_quick/finalists.txt`.
