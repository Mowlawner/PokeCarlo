# Refit scorer on teams outside the fit: not validated (and worse on average)

Protocol `benchmarks/preregistered/fitted_scorer_v2_protocol.md` (commit `7420f9d`; weights `fitted_scorer_weights_all36.json`, commit `4b34880`; pool `fitted_scorer_pool_20261213.txt`, commit `1967dde`, all before any game). Weights: ridge fit on all 36 matchups (3 teams x 12 lab opponents). Four teams that were never in the fit, 180 new opponents (seed 20261213), 4 games each, greedy opponents, CRN; current `search-d1-allystay` (off) vs `search-d1-fit`. Script `scripts/experiments/fit_validation2.py`, data `results/data/2026-12-12/fit-validation2.json`.

Win rate % (95% Wilson CI per arm); paired diff = fit minus off over the 180 opponents, normal 95% CI.

| team | off | fit | paired diff |
|---|---|---|---|
| Mono-Grass top (Appletun, Meowscarada, Rillaboom, Chesnaught, Gourgeist-S, Venusaur) | 48.8 [45.1, 52.4] | 34.6 [31.2, 38.1] | **-14.2 [-18.6, -9.8]** |
| Mono-Grass Beat Up Top 1 | 31.7 [28.4, 35.2] | 43.6 [40.0, 47.3] | **+11.9 [+6.8, +17.1]** |
| Usage Prior Top 3 (Garchomp, Sneasler, Basculegion, ...) | 81.7 [78.7, 84.3] | 79.7 [76.6, 82.5] | -1.9 [-5.7, +1.8] |
| MD Anti25 Top 1 | 71.7 [68.3, 74.8] | 60.1 [56.5, 63.7] | **-11.5 [-16.7, -6.4]** |
| all 4 (720 team-opponent pairs) | 58.4 [56.6, 60.2] | 54.5 [52.7, 56.3] | **-3.9 [-6.4, -1.5]** |

## Verdict: not validated
The pooled interval is below 0 (-3.9 [-6.4, -1.5]) and two teams' intervals exclude 0 on the negative side, so the rule fails on both counts. The refit scorer helps one team a lot (Beat Up +11.9) and hurts two a lot (-14.2, -11.5), the last is flat.

What this says about the earlier "pass" (`2026-12-12-fitted-scorer-validation.md`): that result (+4.4 pooled) was on the same three teams the weights were fitted on, so it showed the weights generalise across opponents for those teams, as that note cautioned. On teams outside the fit the effect is negative on average and varies by +-12 points across teams. The scorer's gains look team-specific, not a better general scoring rule. Linear weights fitted to 36 matchups of 3 teams are too few degrees of freedom of team variety; the terms that got the most weight (mean matchup, frag, synergy) will behave differently on teams whose strengths come from other things.

Caveats: greedy opponents only; one pool, one seed; the four teams are search finalists tuned against the current scorer (selection effects favour the current scorer on those teams, since their search scores came from games it played), which probably explains part of the negative average. Defaults unchanged; nothing further was run.
