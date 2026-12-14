# Pre-registration: re-scoring on the pkmn/teams pools, written 2026-12-14 before any game on them

Pool definitions are frozen in `benchmarks/pkmn_teams/pools.json` (commit f359de3, seeds 20261217 doubles M-D, 20261218 doubles M-C, 20261219 singles M-D). Source: pkmn/teams commit 505a835. These teams are opponents only (not priors).

## Teams
- **Doubles M-C pool (180 teams), `doubles-mc` format, pilot `search-d1-allystay` vs greedy opponents, CRN 1, 4 games per opponent:**
  the requested teams: no-prior Top 1 (g7-17) and Top 3 (g8-4) (the Dec 11 teams), the mega-compare no-prior finalists Top 1-5, Sand, Pest Control, mono-Grass `3 Top 4 (g5-9)`.
  **Validation under M-C rules before play (done, Showdown validator): no-prior Top 5 fails ("Terrakion is banned") and mono-Grass 3 Top 4 fails ("Decidueye's item Choice Specs is banned").** These two are flagged, not
  edited and not dropped: they are played in `doubles-md` format (the pool's teams are legal there, tested: every M-C-legal team is M-D legal) and reported in a separate block, not in the M-C-rule rows.
  The other six legal teams (no-prior Top 1-4, Sand, Pest Control) are played under M-C rules.
- **Lab-reference teams (added, to answer "which pool tracks the lab better"; real full Battle Lab runs exist for them, all M-C legal):** `Search/Top 1` (real lab 30.9%, 100 games per opponent),
  `Lead/Anti25 Top 2 Repaired` (45.3%), `Lead/Top 7 Glimmora` (61.0%); plus no-prior Top 1 (real lab 241-119 = 66.9% [61.9, 71.6], 30 games per opponent). Four real points in all; the sample is too small for significance.
- **Singles:** `Search Singles/Island 2 Top 4 (g6-42) (19-opp held-out 82%)` ("Takeout"), `singles-md` format (rules of M-D), pilot `search-d1-allystay` (the greedy path in singles) vs greedy, on all 34 teams
  of the singles M-D pool (the BSS folders have 34 unique legal teams, fewer than 180), 100 games per opponent = 3,400 games.

## Comparison columns (same teams, same pilot, same opponents' policy)
1. **pkmn M-C pool**: the 180 held-out teams, 4 games each: win rate with Wilson 95% CI over games, plus the split by the opponent's source regulation (earliest folder: M-A / M-B / M-C).
2. **Existing generated pool**: the frozen usage-sampled 180 teams of `mega_compare2_pool_20261216.txt` (played in `doubles-md`, the format they were generated for); for no-prior Top 1-5 and mono-Grass these are the off-arm
   numbers of `mega_validation2.json` (allystay, 2 seeds x 2 games, already played); the other teams are played now with 2 seeds x 2 games.
3. **Our copy of the Battle Lab**: 12 lab teams (`benchmarks/battle_lab_results.json` pool), 60 games per opponent, `doubles-mc` (`doubles-md` for the two M-C-illegal teams).
4. **Real Battle Lab** where we have a full run (four teams above).
5. For singles: the existing numbers (82.6% on the 19 held-out teams, 5 bot variants; 75.8% in the item-matter run vs 12 real op.gg teams) next to the new 34-team result.

## What "tracks the lab better" means (decided now)
Over the four real-lab teams: mean absolute error (in win-rate points) between each source's rate (pkmn M-C pool, generated pool, our copy of the lab) and the real lab rate; Spearman rank correlation as secondary.
Lower error wins. With n = 4, no significance claim; stated as such. Also reported: the rank correlation of each pool with our-lab-copy over all re-scored teams.

## Not in this study
No search with these teams; no prior; doubles M-D pool: import and pool statistics only (no games). Defaults unchanged.
