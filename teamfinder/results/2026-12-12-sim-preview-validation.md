# Sim preview (`search-d1-simprev`) on teams outside the fit: not validated (step 3)

Protocol `benchmarks/preregistered/simprev_protocol.md` (commit `09b93f4`, before any game). Setting frozen from the cost/accuracy check: depth 8, 4 sims, top 5 brings x top 3 leads. Teams: the 4 frozen out-of-fit teams; opponents: the 180-opponent pool of seed 20261213 (this is its second use; the sim preview was not tuned on it); 4 games per opponent, greedy opponents, CRN; the current-scorer arm is the earlier run on the same seeds. nice 19, 2 in flight. Script `scripts/experiments/simprev_validation.py`, data `results/data/2026-12-12/simprev-validation.json`.

| team | current | simprev | paired diff (95% CI) |
|---|---|---|---|
| Mono-Grass top | 48.8 [45.1, 52.4] | 40.7 [37.2, 44.3] | **-8.1 [-11.6, -4.5]** |
| Mono-Grass Beat Up Top 1 | 31.7 [28.4, 35.2] | 39.2 [35.7, 42.8] | **+7.5 [+3.2, +11.8]** |
| Usage Prior Top 3 | 81.7 [78.7, 84.3] | 80.1 [77.1, 82.9] | -1.5 [-4.5, +1.4] |
| MD Anti25 Top 1 | 71.7 [68.3, 74.8] | 75.1 [71.9, 78.2] | +3.5 [-0.6, +7.6] |
| all 4 (720 pairs) | 58.4 [56.6, 60.2] | 58.8 [57.0, 60.6] | **+0.3 [-1.6, +2.3]** |

**Verdict: not validated.** The pooled interval includes 0 (+0.3) and the top mono-Grass team's interval is below 0 (-8.1), so the rule fails on both counts. The sim preview helps the Beat Up team by about 7.5 points and hurts the top mono-Grass team by 8, with the other two within noise: on average it is a wash, as the weak rank correlation in the cost/accuracy check suggested (the 36-matchup regret gain of +6.5 +- 3.6 did not carry to played games on new teams).

**Time cost:** about **1.0 s extra per game** (sim stage 0.97 s per game CPU, 1.08 s per game wall with 2 games in flight; 0.9-1.1 s per team, 1.12 for the Usage Prior team). That is the 4-sim, depth-8 setting (1.1 s per preview in the check).

Reading: the mono-Grass top team is the one the earlier fitted-scorer test also hurt (-14.2), so some of the sensitivity may be a property of that team (a bring the scorer's own search finalist selection favours). Greedy rollouts of the sim do not model support/redirect plans or the opponent's actual preview, so the sim's value is a poor proxy; a rollout using the search policy, a better opponent-bring model or more sims might do better, but none of that was tried. No defaults changed.
