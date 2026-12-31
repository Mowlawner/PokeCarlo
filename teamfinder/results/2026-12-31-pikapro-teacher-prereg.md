# Pre-registration, written before the teacher pilot is run (2026-12-31)

Branch `feature/pikapro-human-start`. Written and committed before any teacher labels exist. Teacher design: `scripts/pikapro/dbl_teacher_b.py` (docstring).

**Temperature test (item 1), already fixed in the previous note:** switch mass at update 200 at least 1.5x the 14-minute control's 10.1% (so at least 15.1%) and at least 12%, and validation win rate vs simple_heuristics no more than 2 points below the control's 27.6%. Temperature 0.5 first; if it fails, 0.25 once, reported as a second try; then stop.

**Teacher pilot (item 4).** The student is the winner (`stage_b_ab/winner_best_val.pt`) trained on search labels (up to 45 minutes of label generation on training-team variants, up to 15 minutes of training; epoch chosen by the lowest KL to the target on a 5% split of the labels, never on the held-out teams). It is evaluated WITHOUT search, greedy, on the 100 unseen hourly team pairs, with the winner as the paired baseline (same seeds, pair-resampled CIs):

- (a) vs simple_heuristics (100 hourly pairs, 8,000 games): student minus winner at least +2.0 points, lower CI end above 0.
- (b) vs our bot (100 hourly pairs, 800 games): student minus winner at least -3.0 points (non-inferiority on the point estimate; the CI is reported, it will be wide).
- (c) agreement with the search on held-out positions (labels made on the hourly teams, never trained on): the student's top-pick agreement with the search's top pick at least 10 points above the winner's.

PASS = (a) and (b) and (c). Reported but not gating: switches per game, repeated Protect, partner single-target, the net's agreement on switches.

**Overnight rule if the pilot passes:** repeat label -> train -> relabel with the improved net, early stop when two successive rounds fail to improve the validation win rate vs heuristics by 0.5 points, final test: against our bot on the 100 hourly pairs, at least +5.0 points over the overnight net's 25.8% with the lower paired CI end above 0 (unchanged).
