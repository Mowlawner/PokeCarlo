# Pre-registration: `item_matter_bias` validation + Kangaskhan Silk Scarf rerun, written 2026-12-13 before any search or game

## A. `--item-matter-bias 1.0` vs `0` (off), small searches, paired by seed
- **Arms:** bias 0 (current default) vs bias 1.0 (the exponent proposed in `results/2026-12-12-item-matter-bias-proposal.md`; fixed now, not tuned).
- **Settings:** (1) mono-Grass doubles (`configs/mono_grass.toml`), (2) no-prior doubles (`configs/no_species_prior.toml`: species_prior even, include_unused, rb_sets).
- **Seeds:** mono-Grass 7101-7106, no-prior 7201-7206; both arms of a pair use the same seed (6 pairs per setting, 12 in all). Seeds never used before.
- **Search flags (identical to the earlier small A/B, `data/runs/ab_common.txt`):** population 16, offspring 24, immigrants 3, generations 5, opponents per round 12,
  games 2, final-top 5, held-out 60 opponents x 2 games (seed 9001, the search's own report), ablate 0, exploit-check 0, workers 2, `nice 19`.
  Estimate shown first: 10,560 games per search, ~4.8 min at 37 battles/s, so ~2 h for the 24 searches.
- **Re-score (the outcome):** every finalist (5 per search, 120 teams) is re-played on a NEW pool of 180 opponents sampled with `OpponentPool.sample(seed=20261215)`
  (unused; earlier pools 20261212-14, searches use 9001), frozen in `item_bias_pool_20261215.txt` in this commit. 2 games per opponent, policy `greedy-mt` both sides
  (the search's own policy), CRN. 120 x 360 = 43,200 games. No finalist was selected on this pool, so there is no winner's curse in the comparison.
- **Primary outcome per (setting, seed, arm):** the mean re-scored win rate of the 5 finalists. Difference = bias 1.0 minus 0, paired by seed.
  **Secondary (descriptive):** the re-scored rate of the finalist ranked first by the search's own held-out rate (it was chosen on seed 9001, not on the new pool).
- **Pass rule (same as the other validations):** the pooled paired difference (12 pairs, t interval, df 11) has a 95% CI above 0, and no setting's CI (6 pairs, t df 5)
  lies below 0. Otherwise not validated; the option stays off by default either way.
- **Item diversity (reported per arm, the collapse check):** over the finalists' non-Mega-stone items: distinct items per search (paired by seed), Shannon entropy of the
  pooled item distribution (nats and relative to the off arm), the share of slots held by the top 3 items, and the share of slots whose item has a diagnostic matter-rate
  under 10% (`benchmarks/item_matter_rates.json`). **Collapse is flagged** if the bias arm has (a) pooled entropy more than 15% below the off arm, or (b) fewer distinct
  items per search with a paired CI below 0, or (c) a top-3 share more than 15 points above the off arm.
- Nothing else is changed; defaults stay off whichever way this goes.

## B. Kangaskhan Silk Scarf vs Focus Sash, rerun
- Case 12 of `item_ablation_cases.json` (singles, `Search Singles/Island 2 Top 1 (g6-36) (19-opp held-out 79%)`, Kangaskhan Silk Scarf -> Focus Sash; first run -3.7 [-8.9, +1.6]).
- Same 12 real singles-pool opponents as before, policy `search-d1-allystay` vs greedy, but **200 games per opponent per arm = 2,400 per arm** with a fresh CRN seed (2), so the dice are new.
- Outcome: paired per-opponent difference (Sash minus Scarf; positive = Scarf worse), t interval over the 12 opponents, as in the first run; plus the two-proportion
  difference on the 2,400 games each. The original 1,200 games per arm are reported pooled as a descriptive.
- Reading: "item matters (Scarf better)" if the new paired CI lies below 0 for (Sash minus Scarf), "replaceable" otherwise. If it matters, Silk Scarf is a counterexample to the
  matter-rate table (rate 8.9%) and is reported as such. No change to the table is made either way.
