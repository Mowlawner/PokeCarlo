# Lead pair scored by its weaker member too (`search-d1-weak`): no effect (step 4)

Option `lead_weak` in `GreedyPolicy` (default 0 = off): per foe, the lead pair's term is `max - w * (max - min)` of its two members' matchups instead of `max` alone; **w = 0.5 (the pair's average) was the only setting tested**. Protocol `benchmarks/preregistered/lead_weak_protocol.md` (commit `e400ace`, before any game): the 4 out-of-fit teams, the 180-opponent pool of seed 20261213 (third use of this pool), 4 games per opponent, greedy opponents, CRN, the current-scorer arm from the earlier run. Script `scripts/experiments/simprev_validation.py weak`, data `results/data/2026-12-12/lead-weak-validation.json`.

| team | current | weak lead | paired diff (95% CI) |
|---|---|---|---|
| Mono-Grass top | 48.8 [45.1, 52.4] | 48.8 [45.1, 52.4] | +0.0 [+0.0, +0.0] |
| Mono-Grass Beat Up Top 1 | 31.7 [28.4, 35.2] | 32.2 [28.9, 35.7] | +0.6 [-0.4, +1.5] |
| Usage Prior Top 3 | 81.7 [78.7, 84.3] | 80.3 [77.2, 83.0] | -1.4 [-3.0, +0.2] |
| MD Anti25 Top 1 | 71.7 [68.3, 74.8] | 72.8 [69.4, 75.9] | +1.1 [-1.1, +3.3] |
| all 4 (720 pairs) | 58.4 [56.6, 60.2] | 58.5 [56.7, 60.3] | **+0.1 [-0.7, +0.8]** |

**Verdict: not validated, and essentially no effect.** The pooled interval is tight around 0 (+0.1 [-0.7, +0.8]) and no team is below 0 (Usage Prior Top 3 is -1.4 [-3.0, +0.2], just inside). For the top mono-Grass team the result is exactly identical to the current scorer in every game: the change never altered its lead picks. Time cost: none measurable (about 0.1 s per game, as the current scorer).

Reading: averaging the weaker member into the lead score changes few leads, and where it does the games are a wash. The "best member per foe" property is a flaw of the scorer's logic, but fixing it this way does not move win rates on these teams. The step-3 regret data suggest the misses are in which pair is *good*, not in the aggregation (for example the Sand team's Sinistcha+Staraptor pair, rated well and played -4.7 below the same four's other leads), which needs a different signal than the damage matchup. No defaults changed.
