# Stage (b) pull test: was the first run held too close to Net 2? (2026-12-30)

Branch `feature/pikapro-human-start`. The first stage (b) run (`vendor/pikapro/work/stage_b`, kept untouched) stopped at its 2-hour check: the stop rule read validation teams, paired +0.1 [-1.2, +1.6]; the hourly teams gave +0.5 [-1.5, +2.5]. At the end klHuman was 0.019, agreement with Net 2's top choice 0.80, beta 2.0. This note reads that log, and sets up a two-arm test of the "held too close" explanation.

## 1. The failed run's log (172 rows of `train_stats.jsonl`, 2 hourly checks)

Training statistics (rows nearest to each time; `pull grad` = beta x the measured gradient norm of the unit-weight KL term; `pg grad` = the policy-gradient norm, both over the trunk, measured every 20 updates):

| train min | update | beta | klHuman | agree | entropy | explained var. | pg grad | beta x KL grad | beta x klHuman |
|---|---|---|---|---|---|---|---|---|---|
| 7 | 130 | 19.2 | 0.0023 | 0.929 | 2.765 | 0.42 | 0.380 | 0.235 | 0.044 |
| 21 | 370 | 16.3 | 0.0032 | 0.917 | 2.764 | 0.47 | 0.360 | 0.233 | 0.052 |
| 38 | 610 | 13.4 | 0.0039 | 0.905 | 2.781 | 0.46 | 0.366 | 0.207 | 0.053 |
| 55 | 850 | 10.5 | 0.0048 | 0.899 | 2.777 | 0.45 | 0.363 | 0.180 | 0.051 |
| 72 | 1090 | 7.6 | 0.0063 | 0.882 | 2.773 | 0.46 | 0.369 | 0.149 | 0.048 |
| 90 | 1330 | 4.8 | 0.0089 | 0.860 | 2.761 | 0.48 | 0.358 | 0.120 | 0.043 |
| 99 | 1450 | 3.3 | 0.0118 | 0.837 | 2.786 | 0.44 | 0.359 | 0.092 | 0.039 |
| 108 | 1570 | 2.0 | 0.0167 | 0.814 | 2.773 | 0.46 | 0.352 | 0.072 | 0.033 |
| 119 | 1720 | 2.0 | 0.0186 | 0.803 | 2.762 | 0.48 | 0.373 | 0.073 | 0.037 |

Hourly checks (the EMA net, greedy play; validation = 100 validation pairs x 4,800 games; hourly = 100 unseen pairs x 1,600 games; our bot = 100 hourly pairs, about 400 games, +-5 points). Net 2 through the same code: hourly 20.3%, validation 25.4%, against our bot 11.8% (earlier 800-game measurement):

| check | vs heuristics, hourly (paired vs Net 2) | validation (paired) | vs our bot | switches/game | repeated Protect | partner single |
|---|---|---|---|---|---|---|
| Net 2 | 20.3% | 25.4% | 11.8% [9.0, 14.8] | 0.72 | 35.6% | 0.39% |
| 1 (60 min) | 21.6% (+1.3 [-0.2, +2.7]) | 25.8% (+0.4 [-0.8, +1.7]) | 11.8% [8.0, 15.8] | 0.73 | 35.0% | 0.42% |
| 2 (120 min) | 20.8% (+0.5 [-1.5, +2.5]) | 25.5% (+0.1 [-1.2, +1.6]) | 13.5% [10.0, 17.3] | 0.70 | 36.1% | 0.39% |
| humans (Reg M-D) | | | | 1.32 | 13.7% | 0.14% |

**What the log says.**
- **For "held too close":** beta x klHuman stays at 0.03-0.05 the whole time: the KL to Net 2 simply tracked 1/beta (0.002 at beta 19, 0.019 at beta 2), the signature of a penalty that was setting the distance. The unit KL gradient times beta was 60% of the policy gradient early and 20% at the end.
- **Against it, or at least not the whole story:** the pull gradient was never larger than the policy gradient, and by hour 2 the top choice had changed in 20% of positions (agree 0.80) with no gain in win rate (paired +0.5, +0.1). So the net did move; moving about this far was not enough to show up, and the 2-hour check could not see a gain smaller than about 2 points (hourly CI +-2).
- **Something else that also points away from the pull:** the value head never got good (explained variance 0.42-0.48 from minute 7 to minute 120, no trend), the policy-gradient norm was flat at 0.35-0.38, the clip fraction rose from 0.03 to 0.06 as the pull faded, and kl_old was 0.002-0.004 per update. The learning signal is noisy; with a weak pull the policy can move quickly (the 14-minute smoke run with beta 0.02 reached KL 0.21), but whether it moves toward better play is a separate question that the arms test.
- **Entropy:** 2.76-2.79 nats at every time; Net 2 itself (phase V, the policy frozen) read 2.77 on the same kind of batches. So the entropy did not move at all: the net samples from a distribution as flat as Net 2's (about 16 effective joint actions of 2,569). **The checks play the top choice (greedy), training samples.** For the stage (a) net, greedy was 16.6% and sampling 14.4% against simple_heuristics (`2026-12-29-pikapro-human-start.md`), so training improves a sampled policy while the checks measure its argmax: a possible reason for a small training gain to be invisible in the checks. The arms test cannot separate that; a later test could evaluate the same checkpoints with sampling.
- **Habits did not move:** switches 0.70-0.73 per game, repeated Protect 35-36%: the same as Net 2 played greedily (0.72, 35.6%), against 1.32 and 13.7% for humans. So Net 2's greedy play already differs from the humans it imitates (the argmax effect again), and stage (b) did not change it in 2 hours.

**Verdict.** The log supports "the pull was binding" (KL x beta constant) but does not prove it was the reason there was no gain: a flat entropy, a value head at 0.46, and greedy checks of a sampled learner are alternative or additional explanations. The test is cheap enough to run and it can tell the two apart: if arm B (no pull) is not better than Net 2 either, the pull was not the problem. One risk to read for: with no pull the net moves fast (in a 5-minute test run arm B's klHuman reached 0.14, agreement 0.54, in 8 minutes 0.21 / 0.49), so it can also move away from what works.

## 2. The test (`stage_b_ab.py`)

Two arms from Net 2, run one after the other, same seed (5,300,000), same team variants, opponent shares and phase V (60 updates with the policy frozen, then PPO); **arm A: beta 0.2 from the first update of the main phase, held; arm B: beta 0**. Nothing else differs (`--no-stop-check`, `--plateau-after-fade2-checks 0`, `--lr-hours 8`: the learning-rate decay has an 8-hour horizon in both arms so that the winner's continuation is on one schedule). Each arm trains 2 training hours with a check every hour: validation teams 4,800 games and hourly teams 4,800 games against simple_heuristics (paired with Net 2's baseline on the same games), 400 games against our bot, habits. The first run used 1,600 hourly games (CI about +-2 points); the arms use 4,800 (about +-1.2), the same in both arms. Rollouts come from 6 asynchronous worker processes, so "same seeds" means the same seeds and settings, not bit-identical games.

**Decision, no human needed.** An arm passes if the lower end of the 95% CI of its paired difference from Net 2 on the hourly teams at its 2-hour check is above 0. One passes: it continues to 8 training hours with the usual plateau rule (3 checks without a new best by 0.5 points on validation teams, the 2-hour stop rule is off because this was the decision). Both pass: the one with the higher validation win rate at 2 hours continues. Neither passes: stop; both results are in `report.md`. An arm that crashes is logged (`arm_X.log`, `ab_state.json`) and the other still runs. All hourly checkpoints are kept (`arm_X/eval_NN.pt`) next to `arm_X/best_val.pt`; the continued arm's best is copied to `winner_best_val.pt` for the final evaluation. The final stage (b) pass rule is unchanged (+5.0 points over the overnight net's 25.8% against our bot, lower paired CI end above 0).

**Caveat on selection.** The arm is chosen on the hourly teams (against simple_heuristics) and the final evaluation also uses the hourly teams (against our bot): a mild best-of-two optimism, to be stated with the result.

**Report** (`report.md`, written after the decision and at the end): per arm and check the paired difference from Net 2 (hourly, validation), the win rate against our bot, klHuman, agreement, switches per game, repeated Protect, partner single and spread, the human rates above the table; arm A minus arm B paired by team pair (hourly, validation, bot per pair).

## 3. Quick tests (shortened timings, `--no-bot`, 5-minute arms, checks every 2.5 minutes; nothing over 15 minutes)

- Decision step, `test_stage_b_ab_decide.py`: none pass, only A, only B, both (B higher validation, A higher, tie to A), A crashed and B passes, A crashed and B fails, both crashed, lower end exactly 0 (not a pass): all 10 correct.
- Full run with both passes forced (`ab_t1`): stopped (STOP file) inside arm A and resumed (RESUMED at update 27, finished), stopped inside arm B and resumed, decision picked B (higher validation 26.5% vs 25.6%), the continuation was stopped and resumed (RESUMED at update 135, check 4 at the cap), the report and `winner_best_val.pt` were written, and running the command on a finished root did nothing and left no stale STOP file.
- A crashing arm (`ab_t2`, arm A given a bad argument): logged with exit code 2, arm B ran, nobody passed (B -0.9 [-3.2, +1.5] over 4 games per pair: noise), the run stopped with the report.
- Found and fixed while testing: the trainer now takes `--stop-file` (one STOP file for the whole sequence), `--no-stop-check`, `--lr-hours`; the eval jsons now keep per-pair rates (needed for the A-against-B differences) and the training means of klHuman and agreement.

## 4. Times (from the first run: 4,800 games = about 40 s, a bot check about 10-11 minutes)
Per arm about 2.5 hours (2 h of training, 2 checks of about 12 minutes, 3 minutes of loading and baseline); both arms about 5 hours. If one passes, the continuation adds up to 6 training hours and 6 checks (about 1.2 hours): at most about 12 hours in all. If neither passes: stops after about 5 hours. Disk: about 0.9 GB per arm plus 0.8 GB for the continuation (about 2.7 GB; C: has 623 GB free).

## 5. Commands (from the repo root, `C:\Users\elias\PycharmProjects\PokeCarlo`)
See the reply in the chat and `stage_b_ab.py`'s docstring: start/resume `stage_b_ab.py --root vendor\pikapro\work\stage_b_ab`, stop = create `vendor\pikapro\work\stage_b_ab\STOP`, final evaluation `stage_b_final_eval.py vendor\pikapro\work\stage_b_ab\winner_best_val.pt --out vendor\pikapro\work\stage_b_ab\final_eval`.
