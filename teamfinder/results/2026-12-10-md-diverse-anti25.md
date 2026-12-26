# MD searches with diversity (a) and top-25 exclusion (b)

Both: `configs/md_screen.toml`, population 48, 8 generations, diversity penalty 0.04, distinct finalists, 30% Snow/Trick Room
archetype opponents in the fresh stream; (b) also excludes the top 25 species by Smogon M-C usage (launched before the
Pikalytics ranking existed). Run times 80 and 71 min (estimate 30: the search ran alongside other jobs).

**Held-out (greedy vs greedy, 150 opponents x 2 games, seed never seen by the search; Sand 62.3, Pest Control 58.3):**
(a) best 73.3 [68.1, 78.0], 6 of 10 finalists above Sand; (b) best 69.3 [63.9, 74.3], 1 of 10 above Sand.
Finalists were selected on the search pool, so these are mildly optimistic.

**Robust re-check** (search-d1 as our pilot, Battle Lab, 400 games per opponent, CRN 1; mean and min of the greedy and
search-d1 opponent cells). Reference from the earlier screen: Top 3 72.0/63.7, Sand 62.7/53.9, Pest Control 54.1/45.6.

| team | vs greedy | vs search-d1 | robust mean | robust min | Snow g/d1 | Tailroom g/d1 | worst cells |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Anti25 Top 2 | 80.4 | 61.6 | 71.0 | 61.6 | 70/46 | 84/60 | Blastoise Salamence 23, Sand 38 (d1) |
| Anti25 Top 5 | 71.4 | 69.9 | 70.6 | 69.9 | 66/39 | 45/36 | Blastoise Salamence 34, Sand 34 (g) |
| Anti25 Top 1 | 78.4 | 61.3 | 69.9 | 61.3 | 60/40 | 77/60 | Snow 40, Golisopod Raichu 41 (d1) |
| Diverse Top 6 | 70.4 | 66.7 | 68.6 | 66.7 | 72/57 | 74/78 | Archaludon Rain 6 / 12 |
| Diverse Top 5 | 77.7 | 59.2 | 68.5 | 59.2 | 90/78 | 78/50 | Sand 35 (d1) |
| Diverse Top 3 | 73.2 | 60.9 | 67.1 | 60.9 | 82/62 | 84/74 | Blastoise Salamence 8 / 14 |
| Diverse Top 8 | 75.1 | 58.7 | 66.9 | 58.7 | 67/52 | 66/23 | Sand 14 (d1) |
| Diverse Top 4 | 69.6 | 59.4 | 64.5 | 59.4 | 37/44 | 65/63 | Snow 37 (g) |
| Diverse Top 7 | 68.7 | 59.9 | 64.3 | 59.9 | 90/85 | 23/16 | Tailroom 16 |
| Anti25 Top 8 | 78.6 | 49.8 | 64.2 | 49.8 | 78/46 | 35/32 | Blastoise Salamence 17 |
| remaining 10 (Diverse 9, 1, 2, 10; Anti25 9, 4, 10, 6, 7, 3) | | | 39.9-63.3 | 33.1-59.2 | | | see data/runs/md-robust/*.json |

Findings:
- Neither search beat the earlier screen (best robust mean 72.0). The held-out ranking (Diverse Top 1 = 73.3) does not
  carry over: that team scores 60.4/53.8 against Battle Lab, and loses to Snow (45/17). Diverse Top 10 is 39.9.
- The robust best are Anti25 Top 2 and Anti25 Top 5. Top 5 has the flattest profile (71.4 vs greedy, 69.9 vs search-d1,
  min 69.9) but collapses against Tailroom (45/36).
- Diversity worked as a structure: every top-10 list has 10 distinct cores (leader clustering, >= 4 shared species).
- Anti-meta teams (b) are not worse on the robust score than unconstrained diverse teams (a): 3 of the top 5 are from (b).
- Ranking inside this group is noise-level (400 games per opponent, about +-1.5 points on a mean); no paired test was run.
- Many teams pair a high greedy-opponent score with a much lower search-d1 one (e.g. Anti25 Top 8: 78.6 / 49.8), the
  same bot-exploit gap seen before.

Process note: the first 20-team re-check hit the two-hour background limit and had to be rerun in pieces; cached games made
the first piece free. Search-d1 vs search-d1 plays about 4 games/s.
