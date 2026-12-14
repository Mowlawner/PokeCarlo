# Bring-robust scoring and mechanics fixes: six-team validation (pre-registered 2026-12-14)

Written after the Island 4 bring analysis and the mechanics code changes, before the lab-like bring model is fitted and
before any validation game.

## What changes

1. **Mechanics** (bot and calc): two-turn semi-invulnerable moves (Phantom Force, Fly, Bounce, Dig, Dive), Glaive Rush's
   double-damage drawback, Rage Fist's hit counter (reset on switch-out, as in the Champions mod), and Contrary on
   self-lowering attacks. Tests: `tests/test_mechanics_twoturn.py`.
2. **Lab-like bring** (`teamfinder/bot/labbring.py`): at team preview, a bring of 4 and lead pair are drawn from
   P(S) ∝ exp(β_b · subset_value(S)) and P(lead | S) ∝ exp(β_l · lead_value(lead, S)), using our own preview scorer's values.
   β = 0 is a uniform random bring, and β → ∞ is our bot's argmax.
3. **Bring-robust score**: score = (1 − w) · score(own bring) + w · score(lab-like bring), plus a flag on members our
   bot brings in under 10% of games, with an optional penalty.

## Fitting the lab-like model (before validation games)

- **Data:** the two real reports with per-member brought/led counts per opponent, Anti25 Top 2 Repaired and
  Top 7 Glimmora (`benchmarks/lab_reports/`): 24 matchups.
- **Inputs:** our scorer's 15 bring values and 90 lead values for each of these matchups, under the new code. One
  logged preview per (team, lab opponent), on the lab copy with the strong pilot.
- **Fit:** β_b and β_l by maximum likelihood. Each member's brought and led counts are binomial out of the
  matchup's games, with the model's marginal P(brought) and P(led). Grid: β in {0, 0.5, 1, 2, 3, 5, 8, 12, 20}.
- **Leave one team out:** fit on one report team, then score the other team's log-likelihood. Compare with uniform
  (β = 0) and with our bot's own bring (argmax, with probabilities floored at 0.02).
- **Fallback:** if the fitted model doesn't beat uniform out of sample for **both** held-out teams, use the uniform
  random bring (β_b = β_l = 0). The final β is fitted on both teams.
- **Checks only, not fitted:** predicted Sylveon bring rate for Island 4 (lab: 0%) and predicted Serperior lead rate
  for 1b (lab: about 50%), next to our bot's.

## Validation

- **Teams:** the six with real lab results: Dec 11 Top 1 (66.9), Search/Top 1 (30.9), Lead/Anti25 Top 2 Repaired
  (45.3), Lead/Top 7 Glimmora (61.0), Search No Prior Long/1b (44.3) and Island 4 (44.6).
- **Pools:** the lab copy (12 × 60) and the pkmn M-C pool (180 × 4). `search-d1-allystay` pilots both sides,
  CRN 1, 2 concurrent battles, nice 19.
- **Arms, both on the new code:**
  - **own:** our bot's own bring.
  - **lab:** the lab-like bring for our side only.
- **Current scoring:** the existing values (old code, own bring) from `results/data/2026-12-13/strong-rescore.json.gz`,
  `lab-1b.json.gz` and the Island 4 study.
- **Metrics:** per pool, MAE, bias and Spearman of predicted vs real overall win rate over the six teams. Reported for:
  - current;
  - mechanics only (own, new code);
  - **new primary: w = 0.5 blend of own and lab, new code, no penalty;**
  - secondary: the primary minus 3 points per member brought under 10% in the own arm;
  - sensitivity only: w = 1.
- **Out of sample:** Anti25 and Glimmora are the fit's training teams, so the metrics are also reported on the other
  four teams.
- **Per matchup (secondary):** MAE over the lab copy's per-opponent cells with real values. That is 12 per team,
  except Dec 11, which has 5.

## Decision rule (fixed now)

Search defaults change (`SearchConfig` gets a bring-blend policy and/or dead-member penalty on by default) only if the new
primary scoring **clearly** predicts the lab better. All three of the following must hold:

1. On the lab copy, MAE is at least 3 points lower than current, and the absolute error is smaller for at least 5 of
   the 6 teams.
2. On the pkmn M-C pool, MAE is no worse than current.
3. On the four out-of-sample teams, MAE on the lab copy is lower than current.

If only the mechanics-only arm passes, the mechanics stay (they are bug fixes either way) and the search defaults don't
change. Six teams is a small sample, and the result will be described as such.
