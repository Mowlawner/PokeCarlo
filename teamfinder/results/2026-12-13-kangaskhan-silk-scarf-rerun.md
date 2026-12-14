# Kangaskhan Silk Scarf vs Focus Sash, rerun with 2,400 games per arm

Protocol: `benchmarks/preregistered/item_bias_protocol.md` part B (commit 51a0fa9). Team `Search Singles/Island 2 Top 1 (g6-36) (19-opp held-out 79%)`, the same 12 real singles-pool opponents, `search-d1-allystay` vs greedy, **200 games per opponent per arm** with a fresh CRN seed (2), so the dice are new. Data: `results/data/2026-12-13/kanga-rerun.json.gz`.

| | Silk Scarf (base) | Focus Sash |
|---|---|---|
| New run, 2,400 games | 66.2% [64.3, 68.1] | 62.6% [60.6, 64.5] |
| **Sash minus Scarf, paired per opponent (n = 12, t)** | | **-3.63 [-7.58, +0.33]** |
| Two-proportion difference | | -3.63 +/- 2.71 |
| Pooled with the first run (3,600 games per arm, descriptive) | 65.7% | 62.1% (diff -3.64) |

- **Pre-registered verdict: "replaceable (no difference)"**: the paired interval over opponents includes 0 (upper end +0.33). The point estimate is the same as the first run (-3.7), so the first run's lean was not noise: Focus Sash is about 3.6 points worse on this team, in both runs.
- Descriptively, the two-proportion difference on the new games alone (-3.63 +/- 2.71) and the pooled 3,600 per arm (diff -3.64, about +/-2.2) exclude 0. That reading ignores that the 12 opponents are fixed (the paired interval, which treats opponents as the unit, is the stricter and pre-registered one). So the honest summary is: probably worth about 3-4 points on this team, not shown under the pre-registered rule.
- Consequence for the bias: Silk Scarf (matter rate 8.9%) is a likely counterexample to "rarely matters means replaceable". Its rate is a lower bound (a +20% damage boost matters through 2HKO thresholds, which the diagnostic does not count). The table and the option are unchanged; the case supports the earlier caveat that boost items are under-weighted, and was one reason to expect the bias could not be validated.
