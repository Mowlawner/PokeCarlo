# Pre-registration: a learned singles bring policy

Written 2026-12-16, before any game of this study. Follow-up to `results/2026-12-16-singles-support.md`: hand-tuned bring-scorer
terms (revenge, singles support) are parked. This tests whether a bring learned from simulated outcomes beats the scorer.

## Bot, teams, pool
- Bot everywhere: the current default (`search-d1-allystay`: depth 1, `ally_cost`, `ally_stay`, `choice_lock` on, flat scorer, revenge 0).
  Opponents play `search-d1-allystay`. Idle priority, 2 concurrent battles.
- Teams: the 10 singles finalists (Takeout's own pick is the I2T4 team, as in the earlier studies).
- Pool: the 34-team singles M-D pool. Seeds: **training CRN 3**, validation CRN 1 (the 2026-12-16 derivation used CRN 2). So no
  training game shares seeds with a validation game.

## Part 1: training grid
For each team, each of its 20 brings of 3 of 6 (`force_bring`; the lead is the scorer's own best lead for that bring), against every
one of the 34 opponents, **8 games** each, CRN 3: 10 × 20 × 34 × 8 = 54,400 games. Script: `scripts/experiments/learned_bring.py`.
`cell[c][o]` = wins / 8.

## Part 2: the model (fixed now)
Per team and per held-out opponent `o` (**leave-one-team-out**: the model for `o` is fit on the other 33 opponents' cells only).
- **Opponent preview features, per member `m` of ours** (from the opponent's six species, which the preview shows):
  1. `n_fast(m)`: foes whose speed tier is above `m`'s. Foe tier = (base Spe + 52); ours = (base Spe + 20 + SP) × nature
     (× 1.5 with Choice Scarf), from the set. No Mega, item or ability for the foes.
  2. `n_hits_m(m)`: foes with a STAB type that is super effective on `m`'s types (type_mod > 0; immunities count as no).
  3. `n_hit_by_m(m)`: foes on which one of `m`'s own types is super effective.
  Species presence enters through these three (per-species indicators cannot be fit from 33 opponents). Each feature is standardized
  with the training opponents' mean and sd.
- **Model:** `win(c, o') = b + Σ_{m ∈ c} (a_m + β_m · x_m(o'))`, one linear model per team over the 20 × 33 training cells,
  ridge λ = 5 on `a` and `β` (not `b`), least squares.
- **Choice:** the predicted win rate of each of the 20 brings against `o`. Learned bring = the argmax.
- **Fallback:** if the argmax's prediction does not exceed the mean prediction over the 20 brings by at least **τ = 0.08**, the learned
  policy plays the current scorer's own bring against `o`. τ and λ were not tuned on any outcome.

## Part 3: validation
- Held-out opponents: each opponent is evaluated with the model that never saw it. 50 games per opponent, **CRN 1**, strong opponents.
- Arms, paired by seed:
  - **current**: the recorded 2026-12-16 `off` arm (`search-d1-allystay-norevenge`, `results/data/2026-12-16/support-validate.json.gz`).
    It reproduced the 2026-12-15 numbers exactly. As a check of the harness, the learned policy with an empty table (always fallback)
    is played for I1T1 and must give the same 34 per-opponent results.
  - **learned**: per opponent, the argmax bring (forced), or the scorer's bring when the fallback applies.
  - **best fixed** (report only): per held-out opponent the bring with the highest mean training win rate over the other 33
    opponents, played 50 games against every opponent it is chosen for. No tuning.
- Size: learned 10 × 1,700 = 17,000 games; fixed at most about 2 distinct brings per team, 34,000 games.
- **Pass rule.** The learned policy becomes the singles default only if:
  - **Pooled:** learned − current, per opponent summed over the 10 teams, paired 95% CI clustered by opponent (t, df 33): lower bound > 0;
  - **No significant drop:** for every team the same CI has upper bound ≥ 0.
- Otherwise nothing changes. A learned table would need a team-specific trained model, so "default" means: the code path (`LearnedBring`, in
  `bot/learned.py`) becomes an opt-in policy for the pool's teams only if the rule passes. No default of the generic bot changes.
- **Reported:** per team, best fixed bring vs learned vs current (win rates with Wilson CIs, differences with the clustered CI), the share
  of opponents on which the model's argmax was used, the learned brings' distribution, and the in-sample best bring per opponent
  from the grid as a ceiling (it is selected on noisy 8-game cells: a winner's-curse upper bound, not an estimate).
- **Known optimism and noise.** Each training cell is 8 games, so the argmax of 20 cells is mostly noise; the model smooths it, and this
  is why the fallback exists. The same 34 opponents train (the other 33) and test, which is the leave-one-team-out design: it does
  not test teams outside this pool. Takeout and I1T5 shaped earlier scorer studies.
