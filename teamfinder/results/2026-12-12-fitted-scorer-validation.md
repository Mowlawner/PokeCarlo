# Fitted bring/lead scorer: validation (step 4)

Weights fitted on the random-choice dataset using 6 of the 12 lab opponents (alternating index), frozen in `benchmarks/preregistered/fitted_scorer_weights.json` with the protocol `fitted_scorer_protocol.md` (commit `25453fa`) before any validation game. Policy `search-d1-fit` (`scripts/experiments/scorerfit.py`): bring = argmax of a linear score over the current scorer's six terms plus three new ones (frag, minmem, sumoff); lead = argmax of a linear score over lead_value, pair_avg, pair_frag, pair_cover; everything after preview unchanged. Script `scripts/experiments/fit_validation.py`, data `results/data/2026-12-12/fit-validation.json`. Opponents greedy, CRN, nice 19.

Fitted weights (bring): cover -0.04, avg +1.34, mega +0.02, support -0.01, synergy +0.66, extra +0.17, frag -0.25, minmem +0.18, sumoff -0.15. Lead: lead_value +0.02, pair_avg +0.40, pair_frag -0.15, pair_cover -0.24. In words: it mostly drops the "best answer per foe" cover term and the support/mega terms in favour of the mean matchup (avg), penalises members that take big hits (frag) and rewards the worst member (minmem).

## Offline, held-out half of the lab opponents (18 matchups, from the random data)
Bring-level win rate of the new pick minus the current pick: +1.0 [-3.5, +5.5]; full bring+lead option: -1.9 [-10.9, +7.0]; fitted lead on the current bring: +2.2 [-5.3, +9.8]. All include 0. The new picks differ from the current ones in 11 of 18 brings and 12 of 18 leads.

## Played games

Win rate % (95% Wilson CI per arm); paired diff = fit minus off, mean over opponent-level differences with a normal 95% CI.

**(b) The 180 pre-registered opponents (4 games each, the validation set):**

| team | off | fit | paired diff |
|---|---|---|---|
| No-prior Top 1 | 82.4 [79.4, 85.0] | 81.2 [78.2, 83.9] | -1.1 [-5.6, +3.4] |
| Sand | 75.3 [72.0, 78.3] | 80.0 [76.9, 82.8] | **+4.7 [+0.1, +9.3]** |
| Pest Control | 66.9 [63.4, 70.3] | 76.4 [73.2, 79.3] | **+9.4 [+5.1, +13.8]** |
| all 3 (540 pairs) | 74.9 [73.0, 76.6] | 79.2 [77.5, 80.9] | **+4.4 [+1.7, +7.0]** |

**(a) The 6 held-out lab opponents (300 games per cell; only 6 opponents per team, so wide):**

| team | off | fit | paired diff |
|---|---|---|---|
| No-prior | 67.7 | 73.8 | +6.1 [-3.2, +15.3] |
| Sand | 77.9 | 70.7 | -7.2 [-20.0, +5.6] |
| Pest Control | 60.4 | 62.2 | +1.8 [-1.5, +5.1] |
| all 3 (18 cells) | 68.7 [67.4, 69.9] | 68.9 [67.6, 70.1] | +0.2 [-5.5, +5.9] |

## Verdict under the pre-registered rule: passes, with caveats
- Rule: pooled CI on the 180-opponent pool excludes 0 on the positive side (+4.4 [+1.7, +7.0]) and no team's CI excludes 0 on the negative side (no-prior -1.1 [-5.6, +3.4]). **It passes.**
- It is not a clean win:
  1. The held-out lab half shows nothing (+0.2 [-5.5, +5.9]) and the offline held-out test also includes 0; all the evidence comes from the usage-sampled pool and is driven by Pest Control (+9.4) and Sand (+4.7). The no-prior team, the one the scorer was built around, doesn't improve (-1.1 on the pool).
  2. The weights were fitted on these same three teams (against other opponents), so the pool result shows the fit generalises across opponents *for these teams*; it says nothing about a new team. Pest Control's gain is probably team-specific (Empoleon is a +16.7 bring in the data and the scorer under-brought it). Test on teams outside the fit before changing any default.
  3. The 180 pool was used once before (lead_fragility) and this is a second look at it; Sand's lower bound is +0.1, which would not survive a correction across three teams, though the pooled CI is far from 0.
  4. Opponents are greedy only; the real Battle Lab plays differently, as the Sand/Volcarona calibration shows.
- Defaults unchanged (instruction: no default changes). If you want to proceed: validate on 3+ teams not in the fit (for example Top 2/Top 3 search teams and a mono-Grass team), refit on the full 12 lab opponents of all teams, and check against `search-d1` and the lab-style opponents.
