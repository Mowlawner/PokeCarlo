# Re-score on the pkmn/teams pools (protocol `benchmarks/preregistered/pkmn_rescore_protocol.md`, commit 70f9c31, before any game)

Pools: `benchmarks/pkmn_teams/pools.json` (pkmn/teams commit 505a835; import report `2026-12-14-pkmn-teams-import.md`). Pilot `search-d1-allystay` vs greedy, CRN, nice 19, 2 workers, about 24,000 games.
Data: `results/data/2026-12-13/pkmn-rescore{.json.gz,-analysis.txt}`. These teams are opponents only; nothing here is a prior; defaults unchanged. The doubles M-D pool: import and pool statistics only (no games), as asked.

## Two requested teams fail M-C rules (flagged, not edited, not dropped)
`Search No Species Prior/Top 5 (g7-2)`: "Terrakion is banned" (Reg M-C). `Search Mono Grass/3 Top 4 (g5-9)`: "Decidueye's item Choice Specs is banned". Both are M-D legal. They are scored in `doubles-md` format
against the same M-C-pool opponents (every M-C-legal team is M-D legal, tested) and marked below; they are not M-C-rule results.

## Doubles: win rate on the pkmn M-C pool (180 teams, 4 games each) vs the generated pool vs our copy of the Battle Lab
Wilson 95% CI over games (the 180 opponents are a sample, so an opponent-clustered interval is a little wider: e.g. no-prior Top 1 [73.1, 81.1], Sand [66.7, 74.4], Pest Control [51.5, 61.3]).
Generated pool = the frozen usage-sampled 180 teams of seed 20261216 (4 games each, `doubles-md`); lab copy = our 12 Battle Lab teams x 60 games (`doubles-mc`).

| Team | pkmn M-C pool | by opponent source regulation (M-A / M-B / M-C) | generated pool | our lab copy | real Battle Lab |
|---|---|---|---|---|---|
| No-prior Top 1 (g7-17) | 77.1 [73.9, 80.0] | 73.2 / 81.1 / 78.1 | 79.6 [76.5, 82.4] | 76.1 | 66.9 (30 games per opp.) |
| No-prior Top 2 (g8-79) | 76.0 [72.7, 78.9] | 70.8 / 80.2 / 78.6 | 78.5 [75.3, 81.3] | 72.5 | |
| No-prior Top 3 (g8-4) | 76.9 [73.7, 79.9] | 73.2 / 81.6 / 77.2 | 81.4 [78.4, 84.1] | 77.6 | |
| No-prior Top 4 (g6-8) | 60.0 [56.4, 63.5] | 54.6 / 67.5 / 59.8 | 65.3 [61.7, 68.7] | 53.5 | |
| Sand | 70.6 [67.1, 73.8] | 66.9 / 74.1 / 71.9 | 77.4 [74.2, 80.3] | 71.5 | |
| Pest Control | 56.4 [52.7, 60.0] | 53.9 / 57.1 / 58.9 | 65.1 [61.6, 68.5] | 65.4 | |
| `Search/Top 1` (lab-reference) | 63.9 [60.3, 67.3] | 66.2 / 64.2 / 60.7 | 65.6 [62.0, 68.9] | 61.4 | 30.9 |
| Anti25 Top 2 Repaired (lab-ref.) | 73.1 [69.7, 76.2] | 71.8 / 79.7 / 68.3 | 76.1 [72.9, 79.1] | 80.3 | 45.3 |
| Top 7 Glimmora (lab-ref.) | 81.2 [78.2, 83.9] | 82.0 / 80.7 / 80.8 | 82.9 [80.0, 85.5] | 83.1 | 61.0 |
| No-prior Top 5 (g7-2) **M-C illegal, played in doubles-md** | 66.5 [63.0, 69.9] | 71.5 / 70.3 / 56.7 | 76.1 [72.9, 79.1] | 61.0 | |
| Mono-Grass 3 Top 4 **M-C illegal, played in doubles-md** | 41.7 [38.1, 45.3] | 41.5 / 47.6 / 36.2 | 40.6 [37.0, 44.2] | 27.1 | |

- **Human-built pkmn teams are harder than usage-sampled ones**: 10 of 11 teams score lower on the pkmn M-C pool than on the generated pool (by 1.7 to 9.6 points, typically 3-7; Pest Control and Sand lose 7-9 points). Mono-Grass is the exception (+1.1).
- **By opponent source regulation:** the Reg M-B teams are the easiest for most of our teams (about 80% for the no-prior Top 1-3 vs 73 against M-A teams), M-C the newest; the spread within a team is up to 15 points (Top 5: 71.5 vs 56.7 against M-C teams; mono-Grass 47.6 vs 36.2). The M-C pool's held-out sample has 71 / 53 / 56 teams from M-A / M-B / M-C, so each cell is a few hundred games: read differences under ~5 points as noise.
- Earlier Sand/Pest Control "lab" numbers (59.8 / 47.6) were with the older greedy-pilot; here the allystay pilot is used throughout, so they are not comparable.

## Which pool tracks the real lab better (rule fixed beforehand; four teams have a full real lab run)
| source | mean absolute error vs real | bias | Spearman | values (no-prior Top 1, Search/Top 1, Anti25, Glimmora) |
|---|---|---|---|---|
| pkmn M-C pool | 22.8 | +22.8 | +0.80 | 77.1, 63.9, 73.1, 81.2 |
| generated pool | 25.0 | +25.0 | +0.80 | 79.6, 65.6, 76.1, 82.9 |
| our lab copy | 24.2 | +24.2 | +0.40 | 76.1, 61.4, 80.3, 83.1 |
| real lab | | | | 66.9, 30.9, 45.3, 61.0 |

Read: all three overestimate the real lab results by 23-25 points (a gap common to every source, so it is not about the pool; I did not investigate its cause, e.g. pilot differences); the pkmn M-C pool has the **smallest error (22.8 vs 25.0 and 24.2) and ties the generated pool on rank order (Spearman 0.80)**,
while our lab copy ranks worst (0.40, it puts Anti25 above no-prior Top 1). The differences between pools in error (about 2 points) are far smaller than the 23-point bias, and n = 4, so this does not show that one pool tracks the lab better: **no significant difference**, with the pkmn pool nominally nearest. Over all nine M-C-legal teams, the pkmn pool agrees with our lab copy a little better than the generated pool does (Spearman +0.83 vs +0.78; mean absolute difference 3.7 vs 4.4 points), again not a significant gap. Its main difference is the level: it is 3-7 points harder than the generated pool, i.e. closer to the lab's level.

## Singles: the Takeout team (`Search Singles/Island 2 Top 4 (g6-42)`) on the singles M-D pool (34 teams = all unique legal BSS M-A..M-C teams; M-D rules; 100 games each)
- **75.4%** [74.0, 76.9] over 3,400 games (Wilson over games); per-opponent mean 75.4, **opponent-clustered 95% CI [69.9, 81.0]** (n = 34; the clustered one is the honest one). Opponents under 50%: 3 of 34 (range 38-96%).
- By source regulation: M-A 72.5% (1,100 games), M-B 72.1% (1,100), M-C 81.2% (1,200).
- Next to the existing numbers: 82.6% [78.5, 86.1] on the 19 generated/real held-out teams with five bot variants, and 75.8% in the item-matter run vs 12 real op.gg teams (480 games). The pkmn pool agrees with the real-op.gg number; there is no real Battle Lab for singles, so no lab to track.
- Singles pool is small: only 34 unique teams exist in the three BSS folders (no BSS M-D folder yet), so the held-out pool is all of them.
