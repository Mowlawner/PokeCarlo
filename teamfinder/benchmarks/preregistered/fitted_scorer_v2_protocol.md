# Pre-registration 2: refit bring/lead scorer on teams outside the fit (written 2026-12-12, before any validation game)

- **Weights (frozen, commit 4b34880):** `fitted_scorer_weights_all36.json`, fitted on all 36 matchups (no-prior Top 1, Sand, Pest Control x the 12 lab opponents), ridge, lambda by leave-one-matchup-out over all 36 (bring fit9, lambda 100; lead lambda 10). Policy `search-d1-fit` with `FIT_JSON` pointing to that file.
- **Teams, none of them in the fit (frozen list; exact names in `my_teams.txt`):**
  1. `Search Mono Grass/3 Top 1 (g6-11) (39.7%)` (the top mono-Grass team: Appletun, Meowscarada, Rillaboom, Chesnaught, Gourgeist-Small, Venusaur)
  2. `Search Mono Grass/Beat Up Top 1 (34.0% held-out)` (Beat Up finalist: Whimsicott, Virizion, Scovillain, Venusaur, Gourgeist-Super, Decidueye-Hisui)
  3. `Search Usage Prior/Top 3 (g8-47) (85.3%)` (strongest M-D team on file by its search rate: Garchomp, Sneasler, Basculegion, Dragonite, Mimikyu, Kingambit; Mimikyu is also on a fit team)
  4. `Search MD Anti25/Top 1 (g8-46)` (M-D finalist from a different search: Armarouge, Metagross, Annihilape, Aegislash, Drampa, Samurott-Hisui)
- **Opponents:** a NEW pool of 180 teams, `fitted_scorer_pool_20261213.txt`, sampled with `OpponentPool.sample(seed=20261213)` (unused seed; the lead_fragility and first-fit validations used seed 20261212), committed before any game.
- **Arms and games:** current `search-d1-allystay` (off) vs `search-d1-fit`, greedy opponents, CRN, 4 games per opponent per team per arm (4 teams x 2 arms x 180 x 4 = 5,760 games).
- **Primary outcome and rule (same as before):** pooled paired per-opponent difference (fit minus off) over the 4 teams x 180 opponents with a 95% normal CI. Validated only if the pooled CI excludes 0 on the positive side and no team's CI excludes 0 on the negative side. Per-team numbers and Wilson CIs per arm are reported. No re-fitting after seeing results; defaults unchanged either way.
