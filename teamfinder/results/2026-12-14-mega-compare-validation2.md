# Mega timing (`search-d1-megacmp`) second validation: not validated (pooled +0.76 [-0.18, +1.70])

Protocol `benchmarks/preregistered/mega_compare2_protocol.md` (commit 07c0e64, before any game). Option and margin unchanged (0.03). Teams: no-prior finalists Top 1-5 and mono-Grass `3 Top 4 (g5-9)`.
Pool: 180 new opponents (seed 20261216, frozen). Two CRN seeds x 2 games per opponent, 8,640 games, nice 19, 2 workers. Data: `results/data/2026-12-13/mega-compare2-{validation.json.gz,analysis.txt}`.

| Team | Off | On | Paired diff (unit = seed x opponent, n = 360) |
|---|---|---|---|
| No-prior Top 1 (Charizard) | 79.6% [76.5, 82.4] | 80.3% [77.2, 83.0] | +0.69 [-1.60, +2.99] |
| No-prior Top 2 (Charizard) | 78.5% | 78.5% | +0.00 [-2.28, +2.28] |
| No-prior Top 3 (Charizard) | 81.4% | 82.2% | +0.83 [-1.28, +2.94] |
| No-prior Top 4 (Froslass) | 65.3% | 67.4% | +2.08 [-0.83, +5.00] |
| No-prior Top 5 (Pyroar) | 76.1% | 76.8% | +0.69 [-1.43, +2.82] |
| Mono-Grass 3 Top 4 (Sceptile, Venusaur) | 40.6% | 40.8% | +0.28 [-1.69, +2.24] |
| **Pooled (n = 2,160)** | 70.2% [68.9, 71.6] | 71.0% [69.6, 72.3] | **+0.76 [-0.18, +1.70]** |

By seed, pooled: seed 1 +0.51, seed 2 +1.02. **Pass rule not met** (pooled CI includes 0). Every team's point estimate is >= 0 and no team's CI is below 0, so the "no team worse" half holds; the "pooled above 0" half does not. Defaults unchanged.
The sign differs from the first validation (-0.3 [-1.3, +0.6] on five other teams, another pool): across both, the effect is within about +/-1 point. Not pre-registered as a combination, so I do not pool them.

## How often it delays, and where
Turns the designated Mega could evolve (our pilot's battles with a chance: 4,189 per arm):

| | first chance | delayed, then evolved | never | turns waited |
|---|---|---|---|---|
| off (`search-d1-allystay`, flat +0.45) | 3,570 (85.2%) | 549 | 70 | 771 |
| on (`search-d1-megacmp`) | 3,681 (87.9%) | 423 | 85 | 630 |

- Surprisingly the **on arm delays less often** here (630 vs 771 waited turns), the opposite of the first validation. The off arm's delays come from the existing rules (the hold penalty for other Mega holders, and the bot only Megas when the designated Mega is on the field and legal), not from the compare.
- By team, the compare changed things most for **no-prior Top 5 (Pyroar): waited turns 170 -> 208 and 126 -> 156 delayed-then-evolved**, and for the **mono-Grass team: 12 -> 65 waited turns** (Sceptile/Venusaur, 8 -> 41 delayed-then-evolved, never 4 -> 13). It evolved sooner on the Charizard teams (Top 1-3: 136/174/151 waited turns -> 90/76/85), i.e. the sun-turn-1 case.
- Foes on the field when the Mega waited (share of chance-turns with that foe active, at least 60 turns): on arm: Blaziken 48% (43/89), Meowstic-F 31%, Camerupt 25%, Archaludon 22%, Salamence 22%, Rillaboom 20% (149/728). Off arm: Raichu 40% (224/562), Glimmora 32%, Garchomp 30%. The sets differ because the arms delay different Pokemon (Raichu-centred delays belong to the off arm on the Pyroar/Charizard teams; the compare removes them).
- Cost: move-choice time 0.06 s per game in both arms; wall time per cell 37-62 s in both.

Takeaway: swapping the flat bonus for a per-turn comparison changes when it evolves on about 13% of chances but not the win rate by a measurable amount on these teams.
