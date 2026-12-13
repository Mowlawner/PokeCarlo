# Step 4: `item_matter_bias` (off by default) and the proposed validation (not run)

The ablations (`2026-12-12-item-ablation.md`) back up the flags under the pre-registered rule (pooled +0.58 [-0.44, +1.60], 0 of 16 cases worse), so the option is built. Nothing was searched with it.

## What the option does
- `SearchConfig.item_matter_bias` / `--item-matter-bias B` (default 0 = identical behaviour and random stream), sampler field `TeamSampler.item_matter_bias`.
- Weights come from `benchmarks/item_matter_rates.json`, the diagnostic pooled per item (`scripts/experiments/item_matter_rates.py`): e.g. Expert Belt 2.9%, Miracle Seed 5.1%, Fairy Feather 7.4%, Silk Scarf 8.9%,
  Choice Scarf 10.3%, Rocky Helmet 19%, Life Orb 19%, Sitrus Berry 52%, Focus Sash 64%, Air Balloon 68% (games brought in the diagnostic: 173-2,119).
- Per item the weight is `(rate shrunk toward the mean with 100 pseudo-games / mean rate) ** B`. Items without data weigh 1.
- In an **item** mutation (usage-prior draws only): the slot to change is picked with weight 1/weight(current item) (a slot holding a rarely-mattering item is picked more often), and the replacement is drawn with
  usage probability x weight(item) (rarely-mattering replacements are drawn less often). It is a change to the proposal distribution only: it never enters a team's score, the held-out evaluation or the ranking.
  Mega stones are still never mutated; prior-free draws (uniform over legal items) are not biased; the existing `--item-threshold/--item-focus` flags are separate and unchanged.
- Tests: `tests/test_item_matter_bias.py` (off by default, ordering of weights, shrinkage, the table loads, mutations pick the rare items no more often). Full suite 328 passed.

## Proposed validation (to be pre-registered and shown with `--estimate` before running)
The earlier one-seed rare-item A/B (`--item-threshold`) found no difference, which one seed cannot resolve, so this needs several seeds:
- **Arms:** `--item-matter-bias 0` vs `1.0`, same seed and budget, small searches (population 16, 5 generations, 12 opponents per round, held-out 60 opponents x 2 games, about 5 minutes each as before).
- **Settings:** mono-Grass doubles and the no-prior doubles search; 6 seeds each; 2 arms: 24 searches, about 2 hours at nice 19 with 2 workers.
- **Outcome:** the best finalist's held-out win rate per (setting, seed), arm minus arm, paired by seed. A fresh pool for a second check: re-score every finalist on a new pre-registered 180-opponent pool (unused seed) to remove the winner's curse.
- **Pass rule:** the same as the other validations: pooled paired difference (bias minus off) has a 95% CI above 0 and no setting's CI is below 0. Secondary: the share of item mutations that picked a rare item, and how many distinct items the finalists carry, to see whether the bias only narrows the search.
- **Risks to read for:** (a) it may cut item diversity (everything drifts to Sitrus / Sash / Life Orb), (b) the table comes from 10 teams and may not transfer to other archetypes, (c) damage and bulk items are lower bounds in the diagnostic, so a boost item that matters through 2HKO changes is under-weighted (the Kangaskhan Silk Scarf ablation, -3.7 [-8.9, +1.6], is the case to watch).
