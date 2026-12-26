# `item_matter_bias` validation: 1.0 vs 0, 24 small searches, finalists re-scored on a fresh pool (not validated)

Protocol and pass rule: `benchmarks/preregistered/item_bias_protocol.md` (commit 51a0fa9, before any search). Pool: 180 teams, seed 20261215, frozen in `item_bias_pool_20261215.txt`.
Setting: mono-Grass (seeds 7101-7106) and no-prior (7201-7206) doubles; each seed run with `--item-matter-bias 0` and `1.0` (population 16, 5 generations, 12 opponents per round, 2 games, 5 finalists), nice 19, 2 workers.
Every finalist (120 teams) was re-played on the fresh pool, 2 games per opponent, `greedy-mt` both sides, CRN: 43,200 games. No finalist was selected on this pool, so there is no winner's curse in the comparison.
Data: `results/data/2026-12-13/bias-validation-{rescore,search-heldout}.json.gz`, `bias-validation-analysis.txt`.

## Result (bias 1.0 minus off, paired by seed, t intervals)
| Outcome | Setting | Off | Bias | Diff [95% CI] | Per seed |
|---|---|---|---|---|---|
| **Primary: mean fresh-pool rate of the 5 finalists** | mono-Grass | 25.2% | 26.8% | +1.61 [-3.81, +7.04] | +8.3, -5.6, +5.9, 0.0, -2.2, +3.2 |
| | no-prior | 58.3% | 57.2% | -1.10 [-8.76, +6.56] | -3.8, +3.7, -11.7, -6.3, +6.7, +4.8 |
| | **pooled (12)** | | | **+0.25 [-3.68, +4.19]** | |
| Secondary: finalist ranked first by the search's held-out | mono-Grass | 27.2% | 28.5% | +1.30 [-7.20, +9.79] | |
| | no-prior | 61.2% | 59.8% | -1.39 [-10.07, +7.30] | |
| | pooled | | | -0.05 [-5.08, +4.99] | |
| (descriptive) the searches' own held-out, seed 9001, mean of 5 | pooled | | | -0.01 [-4.87, +4.84] | |

**Pass rule: not met.** The pooled CI does not exclude 0 on the positive side (it spans -3.7 to +4.2), though no setting's CI lies below 0 either. The option is **not validated**: there is no evidence it helps, and none that it hurts. The effect is indistinguishable from 0 and, with 6 seeds, an effect under about +/-4 points cannot be seen (the interval is the resolution). Seed-to-seed spread is large (single seeds swing by 10 points either way), so the same-seed pairing helps little: the two arms' random streams diverge at the first item mutation.
The earlier interim look at the searches' own held-out rates (4 pairs) leaned negative on no-prior; with all 6 seeds that lean is gone (the last two seeds went +14 and +3).

## Item diversity of the finalists (12 searches x 5 finalists = 60 teams per arm; non-Mega-stone items)
| | distinct items / search | distinct overall | entropy (nats) | top-3 share | slots with matter-rate < 10% |
|---|---|---|---|---|---|
| bias 0 | 8.7 | 39 | 3.07 | 34.1% | 8.2% |
| bias 1.0 | 8.5 | 37 | 3.03 | 34.2% | 6.4% |

- Distinct items per search, bias minus off: -0.17 [-1.81, +1.48]; entropy -1.1% vs off; top-3 share +0.1 points. **No collapse flagged** (limits: entropy > 15% lower, distinct-items CI below 0, top-3 +15 points).
- The bias shifts the mix modestly: Focus Sash 26 -> 34 slots, Leftovers 26 -> 32, Sitrus 24 -> 30, White Herb up; Life Orb 37 -> 22, Choice Scarf 28 -> 23. Slots holding a rarely-mattering item fall from 8.2% to 6.4%: the lever is small because item mutations are a small share of mutations and only the usage-prior branch is biased.
- Reading: it does what it is built to do (fewer low-rate items, no collapse) but the effect on strength is not measurable at this scale. Caveats: 12 same-seed pairs; small searches (about 5 generations); the matter-rate table comes from 10 teams; damage/bulk items are lower bounds there, so Life Orb is probably under-weighted (it is the item the bias moved away from most, 37 -> 22).
- Defaults unchanged. A decision to keep the option is yours; it neither earned its place nor did harm here.
