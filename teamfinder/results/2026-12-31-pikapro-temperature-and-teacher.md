# Sampling temperature, and the lookahead as a training teacher (2026-12-31)

Branch `feature/pikapro-human-start`. Follows `2026-12-31-pikapro-winner-limits.md`. No default was changed, no run was longer than 15 minutes except the 45-minute label generation you asked for, the final-test teams were not loaded (training labels come from variants of the training teams, held-out labels and all evaluations from the unseen hourly pairs or the validation pairs), all checkpoints are kept. Data: `teamfinder/results/data/2026-12-31-teacher/` and `.../2026-12-31-winner-probe/`. The 79,306 labels and 171 epoch checkpoints stay in `vendor/pikapro/work/teacher/` (gitignored). The pilot's pass rule was committed before any label existed (`2026-12-31-pikapro-teacher-prereg.md`, commit `6a3edf6`).

## 1. Temperature test: PASSED (first try, 0.5)

**Change.** `--temp T` (default 1 = unchanged). The learner seats in self-play sample from `p**(1/T)` over the legal moves (`net2_runtime.tempered`), and the PPO loss builds the same tempered distribution (`train_doubles_b.py`), so the stored log-probability, the ratio and the entropy bonus all refer to the policy the moves came from. Opponent nets (frozen Net 2, older checkpoints) sample at 1, and the hourly checks play greedily, which temperature does not change. Unit test: `test_tempered_b.py`. Note that the training entropy numbers are now those of the tempered policy, so they are not comparable with earlier runs.

**Rule (written before the run):** voluntary-switch mass at update 200 at least 1.5x the 14-minute control's 10.1% (so at least 15.1%) and at least 12%, and validation win rate vs heuristics no more than 2 points below the control's 27.6%.

| 14-minute test from Net 2, beta 0 | switch mass at update 100 / 150 / 200 | greedy switch share at 200 | KL from Net 2 at 200 | validation vs heuristics | switches per game (hourly teams) |
|---|---|---|---|---|---|
| control (temp 1) | 19.9% / 13.4% / 10.1% | 3.6% | 0.31 | 27.6% (paired vs Net 2 +1.2 [-1.1, +3.4]) | 0.50 |
| **temp 0.5** | **25.1% / 24.0% / 23.4%** | 20.7% | 0.155 | **27.1% (+0.7 [-1.6, +2.9])** | **0.70** |

Net 2 itself has 26.6%. The switch condition passes by a wide margin (23.4% vs the 15.1% needed) and the win rate is 0.5 points below the control. Per your instruction I stopped there; 0.25 was not run.

**What this does and does not show.** It shows that, with this recipe, switching no longer collapses in the first 200 updates. It does not show a better win rate: 27.1% vs 27.6% is the same within noise, and the 14-minute runs are single runs of 200 updates. One caution: the tempered net also moved about half as far from Net 2 (KL 0.155 vs 0.31), so part of what survives may be slower learning and not only a better-shaped signal. The 8-hour run below is the test that matters.

## 2. The +7.1 for the best switch: scored on different rollouts, confirmed

Stage 1 of `dbl_probe_b.evaluate` picks the best switch with 16 rollouts seeded `seed + 100*ci`; the confirmation (64 rollouts of the best switch, of the net's choice, and of the net's choice again as a null control) is seeded `seed + 100*ci + 50`. The seed drives both the game seeds and the pilot sampling, so the two rollout sets are disjoint. The null control agrees: net's choice scored against itself, -0.2 [-0.8, +0.4]; the biased stage-1 number for the same positions was +9.5, the confirmed one is +7.1 [+3.4, +10.7]. No redo was needed.

## 3. Teacher design

`teamfinder/scripts/pikapro/dbl_teacher_b.py` (`gen`, `train`, `agree`, `cheap`, `val`).

- **Positions.** The student seat (the winner, greedy, with memory, text channel) plays games on training-team variants; the other seat is the winner sampling (45%), Net 2 sampling (30%) or simple_heuristics (25%). The student plays the search's choice (argmax with probability 0.8, otherwise a draw from softmax(score / 0.15)), so the positions are those a search-guided player visits.
- **Labels.** At every move decision: the net's top 6 joint choices plus its 2 likeliest voluntary switches; each is forked in the real battle and played one turn against 8 opponent replies; the score is the mean of the winner's value at the student's next move decision (+-1 if the game ended). **The reply model is the winner sampling, not the heuristics' policy.**
- **What the net sees.** Each label stores only the net's real-game inputs: observation, ids, memory, previous action, last-move result, legal mask. The search's scores are computed on forks that carry the true hidden state: a leak in the scores, not in the inputs.
- **Target and loss.** The winner's own probabilities, with the mass it puts on the candidates re-distributed over them as softmax(score / 0.1), and everything outside the candidates left as the winner has it. Cross-entropy against that target (the whole score profile across moves, not only the top pick) + 0.25 x value loss on the game outcome. Starting point: the winner.

**Labels per hour** (all measured with the same code; the first three while a single-core measurement job ran in the background):

| setup | labels per hour | search seconds per label per worker |
|---|---|---|
| CPU nets, 22 workers, 4 candidates + 2 switches, 4 replies | 45,800 | 1.56 |
| GPU nets, 12 workers, same search | 164,000 | 0.22 |
| GPU nets, 22 workers, same search | 180,000 | 0.32 |
| **GPU nets, 22 workers, 6 + 2 switches, 8 replies (the pilot)** | **105,000** (79,306 labels in 45 min) | 0.69 |

A profile of one game showed 87% of the time in the net's CPU forward pass (`linear`, 13.7 of 15.8 s) and about 1 s in the engine and log parsing, which is why the GPU gives 3.6x to 4x. The GPU is now the limit: 22 workers are only 10% faster than 12.

**What a cheaper search loses** (571 positions; a rich reference search of 6 candidates + 2 switches x 8 replies, each setting re-run with fresh rollouts; regret is the reference score of the cheaper pick subtracted from the reference score of the reference pick, in return units, +-1 is a win or loss):

| search | top pick agrees with the reference | regret | seconds per decision |
|---|---|---|---|
| reference repeated (noise floor) | 58.7% | 0.038 | 0.61 |
| 6 candidates, 2 replies | 53.8% | 0.059 | 0.21 |
| 4 candidates, 4 replies | 50.8% | 0.064 | 0.28 |
| 4 candidates, 2 replies | 47.5% | 0.077 | 0.18 |
| 3 candidates, 2 replies | 41.5% | 0.098 | 0.16 |
| 2 candidates, 1 reply | 34.5% | 0.130 | 0.11 |

The rich search only agrees with itself 58.7% of the time, so even the expensive labels are noisy. Each halving of cost costs roughly 0.015 to 0.03 of regret; the cheapest setting is 3.4x the noise floor. I used the rich search for the pilot because labels were plentiful.

## 4. The pilot: NOT PASSED

Rule (committed before the run): the student, played without search on the unseen hourly teams, (a) beats the winner vs simple_heuristics by at least +2.0 with the lower CI end above 0, (b) is not more than 3.0 points below the winner against our bot, (c) agrees with the search's top pick on held-out positions at least 10 points more often than the winner. PASS = (a) and (b) and (c).

**Labels:** 79,306 (9,540 games on training-team variants, 45 min); held-out 8,647 (1,024 games on the hourly teams, 5 min). **Training:** 15 minutes on the GPU, 171 epochs (about 5 s each, all saved); the epoch was chosen by the lowest KL to the target on a 5% split of the training labels: epoch 21 (validation KL 0.914 from 1.149 at epoch 1); after that the training KL fell to 0.26 while the validation KL rose to 0.99, i.e. memorisation.

| | winner | student (epoch 21, no search) | difference |
|---|---|---|---|
| (a) vs simple_heuristics, 100 hourly pairs, 8,000 games | 42.6% | 40.8% [38.1, 43.6] | **-1.7 [-3.7, +0.2]: FAIL** |
| (b) vs our bot, 100 hourly pairs, 800 games | 26.4% [22.6, 30.1] | 25.8% [22.0, 29.6] | paired vs the winner -0.6 [-4.5, +3.3]: pass (and +0.0 [-4.9, +5.0] vs the overnight net) |
| (c) agreement with the search's top pick, 8,647 held-out positions | 17.5% | 17.9% | **+0.3: FAIL** (needed +10) |
| switches per game | 0.048 | 0.45 | humans 1.32 |
| repeated Protect | 11.0% | 13.7% | humans 13.7% |
| partner single-target | 0% | 0% | |
| regret of the net's pick against the search's best (held-out) | 0.191 | 0.184 | |

**Reading.** The student did not learn to reproduce the search. Its top-pick agreement on positions it never saw is the winner's, and at the epoch that minimises validation KL the net is almost as far from the labels as the winner. The habit did change (0.45 switches per game instead of 0.05, repeated Protect 13.7%, the human rate) but it did not turn into wins. Two things the data support: the labels are noisy (the rich search agrees with itself 58.7%), yet a student that predicted the expected choice would agree with a noisy label about as often as another noisy label does, so a 17.9% agreement is far below the noise ceiling; and the student over-fits by epoch 40. So most of what the search decides is not predictable from the inputs the net has at this data size.

**How much of the search's edge is hidden information** (cheap estimate; 400 games vs simple_heuristics on the 100 validation pairs, 4 candidates, 4 replies, GPU, paired with the plain net, `dbl_search_b.py`):

| opponent-reply model in the search | search | plain net | paired | switches per game | s per searched decision |
|---|---|---|---|---|---|
| winner net sampling (sees the opponent's private view; earlier CPU run) | 64.8% | 44.3% | +20.5 [+15.8, +25.5] | 1.01 | 1.06 (CPU) |
| **blind: opponent's first choice drawn from the searcher's own opponent-prediction head** | 63.2% [59.0, 67.5] | 44.3% [40.0, 48.5] | **+19.0 [+14.0, +23.8]** | 1.00 | 0.30 (GPU) |
| heuristics' own policy (earlier; leaks the most) | 84.5% | 44.3% | +40.3 [+35.0, +45.8] | 1.49 | 0.46 |

Taking the opponent's private view out of the reply model costs about 1.5 points (the intervals overlap), so **the reply model is not where the edge comes from**; moving from the real opponent policy to a model of it costs 20. What this cannot measure is the other half of the leak: the forked battle carries the opponent's real moves, items and bring, and the engine has no way to draw a different consistent opponent (no belief sampler, no state loader), so the search's remaining edge over the plain net is an upper bound that still includes that knowledge. The failed pilot is in line with this (the net cannot find the search's choices without that information) but does not prove it.

## 5. The next run: 8-hour self-play with temperature 0.5 (set up, NOT started)

The temperature test passed and the pilot did not, so the run is the arm-B recipe with `--temp 0.5`. Combining with the teacher was not attempted: the pilot failed, and a student checkpoint does not load as the trainer's frozen reference (it refuses a checkpoint that already has the MLP value head).

- **Recipe:** from Net 2, beta 0 (no pull), temperature 0.5, 8 training hours, checks every 60 minutes on the validation teams, the hourly teams and (if a Showdown server is up) our bot; the trainer starts its own server when nothing listens on :8000 and stops only that one.
- **Automatic early stops:** (1) at the 2-hour check, stop unless the paired gain over Net 2 on the validation teams has a lower CI end above 0 **and** the net makes at least 0.3 voluntary switches per game on the hourly teams (the habit this run is meant to keep); (2) plateau rule, active from hour 4: stop after 3 checks without a new best by 0.5 points on the validation teams; (3) the STOP file. The 2-hour stop rule with the switch condition was smoke-tested with compressed timings (it stops loudly when the switch count is too low, `failed_2h_check.pt` is saved).
- **Pass rule against our bot (unchanged):** `stage_b_final_eval.py` on `best_val.pt` must beat the overnight net's 25.8% by at least +5.0 points with the lower end of the paired 95% CI above 0. The winner of the pull test got +0.6 [-3.8, +4.9].
- **Expected time:** 8 training hours plus about 10 to 15 minutes per check (measured on the earlier runs): about 9.5 to 10 hours of wall time; it stops earlier at the 2-hour check (about 2.5 hours in) if the net does not beat Net 2 or does not switch. Final evaluation: about 15 minutes with a server on :8000.

Commands (each from the repo root) are in the hand-off message and are not repeated here.

## 6. What I would try next, and why

1. Start the run above. It tests the one change that the evidence supports (a training continuation that matches the greedy pilot that is evaluated) on the timescale that matters. If it fails at the 2-hour check, the next candidate is not more of the same but a lower temperature (0.25) plus a longer value-only phase, because the value head was already wrong about post-switch states at 17 minutes.
2. The search's edge is real against the heuristics but the net cannot learn it from 79,000 labels, and it cannot be shown to be legitimate without a hidden-information sampler. The build that would settle both is a belief sampler (draw the opponent's unrevealed sets from the usage data consistent with what has been revealed) plus a way to fork a battle with a different hidden opponent. That is a large build, so I did not start it. Until it exists, more labels are not the next step: the pilot's validation KL bottomed out after 21 epochs of 79,000 labels, and more labels of the same kind are unlikely to change agreement from 18% to the 50% or more that would matter.
3. Do not spend time on team preview: forcing our bot's bring costs the net 10 points.
