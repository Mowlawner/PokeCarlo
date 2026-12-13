# Pre-registration: Mega timing by search (`mega_compare`), written 2026-12-12 before any validation game

- **Option under test:** policy `search-d1-megacmp` = `search-d1-allystay` + `mega_compare=True`, `mega_margin=0.03` (set before any game, not tuned).
  No flat Mega bonus; the search values the best line with the designated Mega and the best line without it (both forced into the searched set) and
  waits only if the plain line beats the Mega line by more than 0.03 (HP-fraction reward units). Doubles only; singles unchanged. Commit 52527d2 + logging hooks in the commit holding this file.
- **Off arm:** `search-d1-allystay` (flat +0.45 bonus, evolves on its first chance), as in the other recent validations.
- **Teams (frozen, exact names in `my_teams.txt`; Mega-reliant):**
  1. `Search No Species Prior/Top 1 (g7-17) (91.0%)` (Mega Charizard Y)
  2. `Search Usage Prior/Top 3 (g8-47) (85.3%)` (Inner Focus Dragonite)
  3. `Search MD Anti25/Top 9 (g6-73)` (Sceptile, Dragonite, Pyroar: three Megas)
  4. `Search Mono Grass/3 Top 4 (g5-9) (36.0%)` (Sceptile, Venusaur)
  5. `Search Normal-NoTop10-2Megas/Normal 3 - triple Mega: Staraptor, Pyroar, Audino (held-out 57.5%)` (three Megas)
  The brief also named a "Takeout" team. There is no team of that name in `my_teams.txt` or anywhere in the repo, so it is not included.
- **Opponents:** 180 teams sampled with `OpponentPool.sample(seed=20261214)` (unused seed; earlier pools used 20261212 and 20261213), frozen in
  `mega_compare_pool_20261214.txt` in the same commit as this protocol, before any game.
- **Games:** greedy opponents, CRN, 4 games per opponent per team per arm, open sheets: 5 teams x 2 arms x 180 x 4 = 7,200 games. `nice 19`, 2 workers.
- **Primary outcome and rule (same as lead_fragility / the scorer tests):** pooled paired per-opponent difference (on minus off) over 5 teams x 180 opponents,
  95% normal CI over opponents. Validated only if the pooled CI excludes 0 on the positive side and no team's CI excludes 0 on the negative side.
  Per-team differences and Wilson CIs per arm are reported. Defaults unchanged either way; no retuning of the margin after the result.
- **Secondary (descriptive):** per arm and team, battles where the designated Mega had a chance, how many evolved on the first chance, later, or never,
  and turns waited; seconds of move-choice time per game (class-wide `SearchPolicy.TOTAL`, both players' search time; the greedy opponent adds none).
