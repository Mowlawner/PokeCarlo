# Pre-registration 3: sim preview (search-d1-simprev) on teams outside the fit (written 2026-12-12, before any game)

- **Arms:** current `search-d1-allystay` (off; its results on this pool are already in `results/data/2026-12-12/fit-validation2.json`, same seeds, CRN) vs `search-d1-simprev` (4 sims, depth 8, top 5 brings x top 3 leads; frozen from the cost/accuracy check, commit bb320bd).
- **Teams and opponents:** the 4 frozen teams of `fitted_scorer_v2_protocol.md` and the 180-opponent pool `fitted_scorer_pool_20261213.txt` (committed 1967dde). 4 games per opponent, greedy opponents. The pool has now been used once for the fitted-scorer test; this is a second look at it (the sim preview was not tuned on it).
- **Outcome and rule (same as the fitted-scorer tests):** pooled paired per-opponent difference (simprev minus off) over 4 teams x 180 opponents, 95% normal CI. Validated only if the pooled CI excludes 0 on the positive side and no team's CI excludes 0 on the negative side. Per-team and Wilson CIs per arm reported.
- **Cost:** seconds per game (wall clock of each arm) and seconds per preview in the sim stage.
- Nothing is changed after seeing the results; defaults unchanged either way.
