# M-D smoke pool (held out): first results

Five of the user's Reg M-D teams (`md_opponents/regmd-teams.txt`: MD Tourney Winner, MD Regirock Floette, MD Psychic Terrain,
MD Regieleki Sylveon, MD Rain). The pastes had no levels or stat points: Level 50 and spreads were filled from the Reg M-D
hybrid usage stats (the most common spread with the set's nature that fits its role: with two or more attacks in one
category at least 16 points in that stat, and at least 16 Speed for Timid/Jolly) and a role default otherwise. All five pass
Showdown's Reg M-D validation. Nothing was tuned or selected on this pool; the search never reads it.

Robust check as before: search-d1 as our pilot, 400 games per opponent, CRN seed 1, open sheets; mean and min over the two
opponent policies. Run as 2 shards (`shard run --pool md`), merged with `shard merge` (no missing or duplicate shards).
Battle Lab numbers are the earlier 400-game robust runs with the same settings.

| team | Battle Lab mean / min | M-D pool vs greedy | M-D pool vs search-d1 | M-D pool mean / min |
| --- | --- | --- | --- | --- |
| Top 7 Glimmora | 76.7 / 70.1 | 85.5 [83.9, 87.0] | 68.7 [66.6, 70.7] | 77.1 / 68.7 |
| Top 7 (Sneasler) | 71.1 / 62.7 | 82.1 [80.3, 83.7] | 66.9 [64.8, 68.9] | 74.5 / 66.9 |
| Sand | 62.7 / 53.9 | 82.3 [80.6, 84.0] | 62.9 [60.8, 65.0] | 72.6 / 62.9 |
| Pest Control | 54.1 / 45.6 | 67.3 [65.2, 69.3] | 50.3 [48.1, 52.5] | 58.8 / 50.3 |

Per opponent (our win rate %, g = greedy opponent, d1 = search-d1 opponent):

| team | Tourney Winner g / d1 | Regirock Floette g / d1 | Psychic Terrain g / d1 | Regieleki Sylveon g / d1 | Rain g / d1 |
| --- | --- | --- | --- | --- | --- |
| Top 7 Glimmora | 77 / 49 | 69 / 43 | 97 / 95 | 89 / 65 | 96 / 92 |
| Top 7 (Sneasler) | 73 / 47 | 61 / 41 | 99 / 96 | 84 / 56 | 94 / 94 |
| Sand | 92 / 65 | 76 / 40 | 91 / 80 | 65 / 52 | 88 / 78 |
| Pest Control | 46 / 24 | 65 / 11 | 83 / 80 | 81 / 83 | 62 / 54 |

Reading:
- The order of the four teams is the same on the Battle Lab and on the pool (Glimmora > Top 7 > Sand > Pest Control), and
  Glimmora is ahead of Top 7 against both opponent policies, as it was on the Battle Lab.
- The pool is easier than the Battle Lab in absolute terms for everything but Pest Control against search-d1: Psychic Terrain
  and Rain are close to free wins for the Top 7 family (92-99%).
- The two hard matchups for every team are the Tourney Winner and Regirock Floette teams against a search-d1 opponent: Top 7
  Glimmora wins 49% and 43%, Top 7 (Sneasler) 47% and 41%, and Sand 40% against Regirock Floette. Pest Control collapses
  against Regirock Floette (11%) and Tourney Winner (24%) when the opponent is search-d1.
- Caveats: five opponents only (the intervals above are over games, not over opponents, so they understate the real
  uncertainty about "how good against the user's metagame"); the teams share members (Sneasler on four, Rillaboom on three,
  Raichu on three), so they are not independent; the spreads are my fills, not the user's.

## Anti25 Top 2 Repaired on the M-D pool (added later)

Same check (search-d1 pilot, 400 games per opponent, CRN 1, sharded 2 ways, held out).

| team | vs greedy | vs search-d1 | robust mean / min |
| --- | --- | --- | --- |
| Top 7 Glimmora | 85.5 | 68.7 | 77.1 / 68.7 |
| Top 7 (Sneasler) | 82.1 | 66.9 | 74.5 / 66.9 |
| Sand | 82.3 | 62.9 | 72.6 / 62.9 |
| Anti25 Top 2 Repaired | 82.9 [81.2, 84.5] | 59.8 [57.7, 62.0] | 71.4 / 59.8 |
| Pest Control | 67.3 | 50.3 | 58.8 / 50.3 |

Anti25 Top 2 Repaired per opponent (greedy / search-d1): Tourney Winner 69.5 / 43.5, Regirock Floette 74.5 / 34.5,
Psychic Terrain 100 / 98.2, Regieleki Sylveon 82.2 / 38.5, Rain 88.5 / 84.5.

It ranks below Top 7 Glimmora here, reversing its Battle Lab order (78.6 vs 76.7). It is the weakest of the
three leading teams against Regirock Floette and Regieleki Sylveon under search-d1. Intervals are over games only;
with five opponents sharing members, opponent-level uncertainty is larger. Hypotheses for the losses are in
`2026-12-10-md-losses-hypotheses.md`.
