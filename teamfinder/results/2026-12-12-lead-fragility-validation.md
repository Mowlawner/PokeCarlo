# lead_fragility (frag100) held-out validation: not validated

Pre-registered in `benchmarks/preregistered/lead_fragility_protocol.md` (commit `a0a34ac`, before any game). Opponents: the frozen 180 teams in `lead_fragility_pool_20261212.txt` (seed 20261212, never used for tuning). Arms: `search-d1-allystay` (off) vs the same pilot with `lead_fragility = 10.0` (`frag100`). Opponent policy greedy, 4 games per opponent per arm, common random numbers, nice 19, 2 workers. Script `scripts/experiments/frag_validation.py`, data `results/data/2026-12-12/frag-validation.json`. One run, no re-tuning.

Win rate in % (95% Wilson CI); paired difference = frag100 minus off, mean over per-opponent differences with a normal 95% CI.

| team | off | frag100 | paired diff |
|---|---|---|---|
| No-prior Top 1 | 82.4 [79.4, 85.0] | 81.7 [78.7, 84.3] | -0.7 [-3.5, +2.2] |
| Sand | 75.3 [72.0, 78.3] | 77.8 [74.6, 80.7] | +2.5 [+0.0, +5.0] |
| Pest Control | 66.9 [63.4, 70.3] | 61.7 [58.1, 65.1] | **-5.3 [-9.5, -1.0]** |
| all 3 (540 team-opponent pairs) | 74.9 [73.0, 76.6] | 73.7 [71.8, 75.5] | -1.2 [-3.1, +0.8] |

## Verdict under the pre-registered rule: not validated
- The pooled interval includes 0 and its point estimate is negative (-1.2).
- Pest Control's interval excludes 0 on the negative side (-5.3), which alone fails the rule.
- Sand's +2.5 has a lower bound at 0.0 and would not survive a multiple-comparison correction across three teams.
- This matches the earlier checks (M-D pool -0.8, Pest Control -3.9). The +5.5 on the 12 lab opponents was an in-sample tuning gain: it does not carry to usage-sampled opponents.

Caveats: greedy opponents on usage-sampled teams only (the Battle Lab AI plays differently); 3 teams, so the pooled interval treats opponents as independent but teams as fixed. No defaults changed; `lead_fragility` stays off.
