# Scorer regret vs the random-choice dataset (step 3)

Data: `results/2026-12-12-random-choice-dataset.md` (36 matchups, 1,800 random bring+lead games each, opponents `greedy`). Scripts `scripts/experiments/randchoice_analyse.py`, `randchoice_pairs.py`; full output in `results/data/2026-12-12/analysis.txt` and `pairs.txt`.

**Method.** Schedule blocks alternate between two halves (each option once per block). The best bring is chosen on half A; it and the scorer's bring are *measured on half B*, so the regret is not inflated by the maximum of noisy rates. It is still a lower bound (the true best bring may not be the one chosen on A). "Naive" = max over all games minus the pick. The scorer's pick is the deterministic preview the current default makes (stored in `randchoice-features.json.gz`); its bring is evaluated at bring level (120 games with random leads), so it measures the bring choice, not the pair. Per-matchup CIs are about +-15 points (60 games per side); only the pooled numbers are tight.

## Regret (points of win rate, split-half; 95% CI from binomial noise)

| team | mean over random options | scorer's bring | best bring (all games) | bring regret | naive | regret of a random bring | lead regret inside the picked bring | mean rank of pick |
|---|---|---|---|---|---|---|---|---|
| no-prior (12) | 54.6 | 70.2 | 80.2 | **+6.1 +- 4.3** | +10.0 | +21.5 | +11.7 +- 7.4 | 4.0/15 |
| Sand (12) | 68.5 | 72.7 | 88.8 | **+15.3 +- 3.8** | +16.0 | +19.3 | +8.3 +- 9.4 | 6.8/15 |
| Pest Control (12) | 38.6 | 47.7 | 65.4 | **+16.9 +- 4.5** | +17.7 | +25.7 | +10.0 +- 9.8 | 5.6/15 |
| all 36 | 53.9 | 63.5 | 78.1 | **+12.8 +- 2.4** | +14.6 | +22.2 | **+10.0 +- 5.2** | 5.4/15 |

Reading: the scorer's bring beats a random bring by 9.6 points on average (63.5 vs 53.9) and closes about 42% of the gap between a random and the best bring (regret 12.8 vs 22.2 for random). It is nowhere near the best: +12.8 points of regret overall, larger for the two fixtures than for the searched no-prior team (the scorer's weights were set while looking at that team and its neighbours; the fixtures are out of that distribution). The lead regret inside the chosen bring is +10 +- 5 (noisy: 10 games per option per half).

Worst cells (pick's bring rate vs best bring): Pest Control Tailroom 5.8 vs 60.0, Gengar Perish 44.2 vs 85.0, Archaludon Rain 54.2 vs 91.7; Sand Charizard Tailwind 36.7 vs 70.0, Tailroom 64.2 vs 96.7, Volcarona Glimmora 53.3 vs 78.3, Sun TR 71.7 vs 95.0; no-prior Blastoise Salamence 40.8 vs 88.3 (pick ranks 12th of 15), Sand 30.8 vs 48.3, Gengar Perish 70.8 vs 86.7.

## Members: over- and under-rated
Effect = win rate when the member is brought minus when not, averaged over the 12 matchups (a marginal effect over random compositions; a member can still be right to bring in the best composition). 95% CIs about +-1.3. "scorer" = matchups where the scorer brings it.

- **Over-rated (brought a lot, effect <= 0):** Sand team: Staraptor 12/12 (-4.3; lead effect -2.9, led 12/12), Sinistcha 12/12 (-2.9; led 9/12 with lead-vs-back -5.4). No-prior: Empoleon 10/12 (-4.5; the Competitive/Intimidate bonus), Tyranitar 12/12 (-1.6; correctly never led, lead effect -7.0). Pest Control: Tsareena 11/12 (-2.5; led 5/12 with lead effect -7.4), Clefable 12/12 (-2.0), Pinsir 6/12 (-15.0).
- **Under-rated:** Pest Control Empoleon +16.7, brought 5/12; Sand Milotic +3.8 brought 3/12 and +9.1 when it leads; Sand Excadrill +4.9 brought 9/12, never led, lead-vs-back +3.1. No-prior Charizard (+10.6) and Mimikyu (+12.4) are right (12/12). Mamoswine (no-prior) is -8.1 on average, so the scorer is right to skip it in general; it helps in specific matchups (Sand, see the conditional-Mamoswine note). Zoroark-H -8.6, brought 2/12: right.

## Lead pairs (effect relative to the same four's other lead pairs, so bring quality cancels; CI about +-2 points)
- No-prior: leads Charizard+Mimikyu 8/12 (+12.9, good) but never Mimikyu+Tyranitar (+7.5, best unused); Charizard+Tyranitar is the worst pair (-7.6, never used, good).
- Sand: Sinistcha+Staraptor used 9/12 at **-4.7**; unused Excadrill+Milotic **+10.2** and Milotic+Tyranitar +6.2. This is the clearest lead mis-rating.
- Pest Control: Dragonite+Tsareena (+15.3) and Dragonite+Empoleon (+9.8) are good and used; Clefable+Empoleon (+11.3) is never used; Clefable+Tsareena -8.5 and Pinsir+Tsareena -10.2 are bad and unused (correct).

## Caveats
36 matchups, three teams, one opponent policy (`greedy`); our pilot plays after the forced preview, so these are regrets of the preview choice under that pilot. Effects are marginal over uniformly random compositions, not conditional on a good partner set. Per-matchup numbers are noisy, only pooled ones are reliable. No defaults changed.
