# Lead/bring scorer and noise (2026-12-10)

Branch `feature/lead-scorer-noise`. Battle Lab pool (12 teams), open sheets, 400 games per opponent per cell, common
random numbers (`--crn 1`), 95% intervals are on the overall rate (4,800 games, about ±1.4 points).

## 1. Lead/bring scorer (`bot/lead.py`, on by default; `greedy-oldlead` is the previous scorer)

Terms: Intimidate (chance their lead has it x Competitive/Defiant gain, minus a loss for plain physical attackers),
Fake Out exposure of the lead's best attacker (removed by a Queenly Majesty / Armor Tail / Dazzling user in the lead,
reduced to 35% by one in the back), bring bonuses for a punisher and a blocker, redirection (Follow Me / Rage Powder)
for us and against single-target leads. Weights are judgment, not tuned.

Pest Control line counts (300 games per row):

| | Empoleon leads, Intimidate lead / otherwise | Tsareena in lead vs Fake Out lead | Tsareena switch-in turn 1 |
| --- | --- | --- | --- |
| before | 29% / 42-50% | 34-37% | 2-5% |
| after, open | 39% / 37% | 49% | 13% (greedy), 23% (search-d1) |
| after, closed | 40-47% / 33% | 45% | 12% (greedy), 28% (search-d1) |

Empoleon now leads *into* Intimidate at least as often as otherwise (open: parity; closed: 7-14 points more), and the
Tsareena switch-in vs Fake Out leads actually occurs. Misses: Tsareena also leads more often than before (the
blocker-in-lead term outweighs the back-row cover; the user's line keeps it in the back when priority is on the table),
and in open sheets the Intimidate preference is parity, not a clear reversal.

Effect on win rate, 2x2 of old/new scorer for us and for the opponent (greedy vs greedy, overall %):

| team | old/old | old/new | new/old | new/new |
| --- | --- | --- | --- | --- |
| Top 1 | 58.6 | 53.8 | 54.5 | 49.7 |
| Sand | 52.0 | 54.8 | 58.1 | 57.7 |
| Pest Control | 42.5 | 44.3 | 47.5 | 49.8 |

(rows: ours, columns: the opponent's scorer; first word is ours.) Our new scorer vs old, paired by opponent against
the old-scorer opponent: Top 1 -4.1 [-9.5, +1.3], Sand +6.1 [-3.3, +15.5], Pest Control +5.0 [-1.0, +11.0]. No
interval excludes 0 over 12 opponents; the per-opponent moves are large (Sun TR -20 for Top 1, Snow +26 and Sand +31
for Sand). Honest reading: the scorer helps the two fixtures and costs Top 1 about 4 points, not a clear win; Top 1
(whose leads were picked by search under the old scorer, so it is mildly tuned to it) drops mostly into Sun TR and
Tailroom. Greedy stays the default and the new scorer is kept because it fixes the behaviours the user asked for.

## 2. Noise

- Battle PRNG: players can't seed a Showdown battle, so the bot sends `/editbattle reseed` before its first decision.
  Needs `forcewin` for the default group in the (gitignored) `config.js`. Policies now draw from per-battle generators.
  Same (seed, matchup, game index) replays the same game at any concurrency (`tests/test_crn.py`).
- Games per opponent for ±5 points (95%): 385 at p=0.5 (fewer for lopsided matchups); measured half-widths at 400
  games are ±3.3 to ±4.9.
- Cost: about 10 games/s per process for greedy (400 games x 12 opponents = 6 minutes); greedy vs search-d1 about 15
  minutes and search-d1 vs search-d1 about 20 per team and cell; the 4-cell matrix took 48-60 minutes per team with
  three teams in parallel.
- Greedy's Spearman against the lab, Top 1, two seeds at 400 games: +0.21 and +0.14, overall 49.7% in both
  (earlier at 100 games: +0.59 and +0.16). Per-opponent differences between the two runs have sd 4.1 points against 3.2
  expected from binomial noise alone. Game noise is now small; what remains is that 12 opponents make Spearman itself
  fragile (bootstrap 95% interval about [-0.4, +0.7]).
- True CRN means two policies share dice until their decisions differ; the paired helpers
  (`benchmark.paired_by_opponent`) pair across opponents and use binomial standard errors, so they don't claim the
  extra correlation.

## 3. Robust score (open sheets, new scorer, 400 games, CRN 1)

Overall win rate; ours (row) x their policy. Mean/min is across the two opponent policies.

| team | greedy vs greedy | greedy vs search-d1 | search-d1 vs greedy | search-d1 vs search-d1 | robust (greedy): mean / min | robust (search-d1): mean / min |
| --- | --- | --- | --- | --- | --- | --- |
| Top 1 | 49.7 | 38.7 | 58.7 | 46.4 | 44.2 / 38.7 | 52.6 / 46.4 |
| Sand | 57.7 | 40.2 | 71.6 | 53.9 | 49.0 / 40.2 | 62.7 / 53.9 |
| Pest Control | 49.8 | 33.9 | 62.6 | 45.6 | 41.8 / 33.9 | 54.1 / 45.6 |

Previous matrix (old scorer, 100 games): Top 1 60.6/39.5, 62.5/44.4; Sand 53.8/30.5, 67.7/44.6; Pest Control
44.8/24.8, 53.9/37.3. Both sides changed scorer, so see the 2x2 above for what the scorer itself did. Against the
stronger opponent (search-d1) all three teams are 40-55%, and the ranking Sand > Top 1 > Pest Control now holds in
every cell except that Pest Control ties Top 1 with greedy. The closed-sheets matrix was not rerun.
