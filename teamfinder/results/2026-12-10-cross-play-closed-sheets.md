# Cross-play and closed team sheets (2026-12-10)

Top 1 (folder Search), Sand and Pest Control against the 12 Battle Lab teams, 100 games per opponent per cell
(1200 games per team and cell), greedy and `search-d1` on both sides, with open and with closed team sheets.
Files: `benchmarks/calibration/matrix_open.json`, `matrix_closed.json`, `pest_lines.json`;
`benchmarks/compare_sheets.py` and `benchmarks/pest_lines.py` produce the tables below.

## 1. Policy matrix (cross-play) and robust score

`eval --pool battle-lab ... --matrix greedy search-d1 [--sheets closed]`. Overall win rate (mean over the 12
opponents); the robust score is the mean and the minimum across the opponent policies.

Open sheets:

| team | ours | vs greedy | vs search-d1 | mean | min |
|---|---|---|---|---|---|
| Top 1 | greedy | 60.6% | 39.5% | 50.0% | 39.5% |
| Top 1 | search-d1 | 62.5% | 44.4% | 53.5% | 44.4% |
| Sand | greedy | 53.8% | 30.5% | 42.2% | 30.5% |
| Sand | search-d1 | 67.7% | 44.6% | 56.1% | 44.6% |
| Pest Control | greedy | 44.8% | 24.8% | 34.8% | 24.8% |
| Pest Control | search-d1 | 53.9% | 37.3% | 45.6% | 37.3% |

Closed sheets:

| team | ours | vs greedy | vs search-d1 | mean | min |
|---|---|---|---|---|---|
| Top 1 | greedy | 59.0% | 52.2% | 55.6% | 52.2% |
| Top 1 | search-d1 | 60.5% | 54.3% | 57.4% | 54.3% |
| Sand | greedy | 50.3% | 46.9% | 48.6% | 46.9% |
| Sand | search-d1 | 58.8% | 53.6% | 56.2% | 53.6% |
| Pest Control | greedy | 35.6% | 31.2% | 33.4% | 31.2% |
| Pest Control | search-d1 | 36.2% | 31.8% | 34.0% | 31.8% |

- `search-d1` is the tougher opponent in open mode: every team loses 17-23 points against it. In closed mode the gap
  shrinks to 3-7 points.
- Piloting with `search-d1` beats greedy clearly for Sand in both modes (+6.7 to +14.1) and for Pest Control in open
  mode (+9.1 and +12.5); for Top 1 (+1.5 to +4.9) and for Pest Control in closed mode (+0.6) the gain is within
  noise (1200 games: +-2.8 points).
- Every minimum is the cell against `search-d1`, so a team tuned against greedy would overstate its strength.

## 2. Closed sheets

`--sheets closed` makes both players reject Showdown's open-team-sheet request, so a bot sees only the species at
team preview and what it has since seen (the foes' leads, then moves, items and abilities as they are revealed).
Open mode is unchanged and stays the default.

The bot keeps a belief over each foe (`SetGuesser`, `bot/state.py`): per game and per foe it samples a set from the
usage prior (spread, ability, item, four moves by usage, and whether it holds its Mega stone, weighted by the forme
usage), keeps that set all game (determinization), and corrects it when something is revealed: a revealed move is
in the set, a revealed item or ability replaces the sample, a revealed non-stone item or an already-used Mega removes
the Mega option. `greedy-mode` / `search-d1-mode` keep the old most-likely guess for comparison. Foes known only from
preview count as the bench and as possible Illusion users.

### Open to closed

(`compare_sheets.py`; "rank corr" is the Spearman correlation between a cell's open and closed per-opponent win
rates; 12 points, so +-0.4 is within noise.)

| team | ours / theirs | open | closed | change | rank corr | Blastoise Salamence |
|---|---|---|---|---|---|---|
| Top 1 | greedy / greedy | 60.6% | 59.0% | -1.6 | +0.76 | 39% -> 64% |
| Top 1 | greedy / search-d1 | 39.5% | 52.2% | +12.7 | +0.80 | 1% -> 53% |
| Top 1 | search-d1 / greedy | 62.5% | 60.5% | -2.0 | +0.78 | 47% -> 51% |
| Top 1 | search-d1 / search-d1 | 44.4% | 54.3% | +9.9 | +0.70 | 19% -> 35% |
| Sand | greedy / greedy | 53.8% | 50.3% | -3.5 | +0.43 | 42% -> 76% |
| Sand | greedy / search-d1 | 30.5% | 46.9% | +16.4 | +0.40 | 1% -> 61% |
| Sand | search-d1 / greedy | 67.7% | 58.8% | -8.9 | +0.28 | 61% -> 77% |
| Sand | search-d1 / search-d1 | 44.6% | 53.6% | +9.0 | +0.43 | 17% -> 65% |
| Pest Control | greedy / greedy | 44.8% | 35.6% | -9.2 | +0.87 | 72% -> 48% |
| Pest Control | greedy / search-d1 | 24.8% | 31.2% | +6.3 | +0.57 | 52% -> 41% |
| Pest Control | search-d1 / greedy | 53.9% | 36.2% | -17.8 | +0.90 | 83% -> 45% |
| Pest Control | search-d1 / search-d1 | 37.3% | 31.8% | -5.6 | +0.74 | 69% -> 41% |

- Levels: closing the sheets helps whoever plays against `search-d1` (+6 to +16 for our greedy side) and costs the
  teams that rely on the opponent's known sets. Pest Control loses 6-18 points in three of its four cells; it is
  the team most dependent on information (Fake Out and Intimidate on the foe's side decide its lines).
- Rankings: per-opponent profiles are mostly preserved for Top 1 and Pest Control (rank corr +0.57 to +0.90) and
  much less for Sand (+0.28 to +0.43). Between teams, open `search-d1`/greedy has Sand ahead of Top 1; closed has
  Top 1 ahead (and open `search-d1`/`search-d1` has them tied, 44.6 vs 44.4). In the other pairs the order
  Top 1 > Sand > Pest Control holds, with Top 1 vs Sand within noise in most (1200 games: +-2.8 points); Pest
  Control is last everywhere.
- Blastoise Salamence (the user's real 0-3 for Top 1): it moves a lot (up to +52 points) and for Top 1 it
  **goes up** with closed sheets in every pair, 1-47% open to 35-64% closed. So closing the sheets does not bring
  the bot closer to the real result; the bot already plays it too optimistically. Pest Control's Blastoise
  Salamence rate falls (52-83% open -> 41-48% closed).
- Many individual opponents move by more than 2 standard errors (3-9 per cell, against 0.5 expected by chance),
  so the belief changes real matchups; the full list is printed by `compare_sheets.py`.

## 3. Pest Control lines

`pest_lines.py`: 25 games per opponent (300 games per row), the same policy on both sides, from the battle logs.

| policy | sheets | win rate | Empoleon leads into an Intimidate lead | ... otherwise | Tsareena starts in the lead vs a Fake Out lead | Tsareena switched in on turn 1 vs Fake Out lead | Competitive boost |
|---|---|---|---|---|---|---|---|
| greedy | open | 41% | 29% (47/162) | 42% | 37% (83/223) | 2% (4/223) | 21% |
| greedy | closed | 32% | 32% (61/191) | 50% | 35% (79/223) | 3% (7/223) | 24% |
| search-d1 | open | 34% | 29% (47/162) | 42% | 37% (83/223) | 3% (6/223) | 19% |
| search-d1 | closed | 33% | 26% (48/188) | 48% | 34% (74/220) | 5% (10/220) | 20% |

- The user's lines mostly do not happen. The bot leads Empoleon **less** into an Intimidate lead than otherwise
  (the opposite of the habit), keeps Tsareena in the back against a Fake Out lead only about 63-66% of the time,
  and switches it in on turn 1 in 2-5% of those games. Both policies share the same lead and bring scorer,
  which does not know about Intimidate/Competitive or priority cover (still open: lead scoring).
- Closing the sheets barely changes these counts (Empoleon into Intimidate 29-32% greedy, 26-29% search-d1), so
  the gap comes from lead selection, not from missing information.
- `search-d1` raises the turn-1 Tsareena switch only slightly (2% to 3% open, 3% to 5% closed), well within what
  300 games can resolve.

## Caveats

- Run-to-run noise: the identical greedy-vs-greedy cell scored Spearman +0.16 in this matrix and +0.59 in the
  earlier calibration run (n=100 per opponent, 12 opponents). Rankings from one run of this size should not be
  trusted for small differences, which weakens the earlier "greedy ranks better than search" reading as well.
- Closed mode: the bot learns only from revealed moves, items and abilities. It does not infer spreads from speed
  order or damage taken, and search's model of the opponent's reply still assumes the opponent knows our full sets.
- Spreads for the lab opponents are mostly guessed from the same Smogon stats the belief uses (60 of 72), so
  closed-sheet beliefs here are better calibrated than they would be against real players.
