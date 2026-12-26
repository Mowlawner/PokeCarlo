# Pikapro Takeout-only pilot: protocol (committed before any pilot training)

Branch `feature/pikapro-trial`. Pikapro stays a training tool only: the team finder, its defaults, `feature/singles-md-noprior`
and the PokeCarlo sim are untouched. No speed fix is applied (the trainer runs at the measured ~1,800 games/s or somewhat less,
because it now trains two nets). This protocol is committed before any pilot training; the baseline numbers and the smoke-test
numbers are added to it afterwards in the sections marked *(filled in later)* and nothing else changes.

## Question

The 8-hour generalist (`final.pt`, update 25,005) failed both success checks: trained teams 60.5% [42.4, 78.5], never-trained teams
13.7% [9.6, 18.1] (`2026-12-26-pikapro-final-test.md`). Its Takeout was 66.0% [59.2, 72.2] in the mirror. **Can a net that only ever
plays Takeout, trained against varied opponents, pilot Takeout better than our bot pilots Takeout, on teams it has never seen?**

## Training

- **Learner A (player 0) always plays Takeout.** The learner seat's team pool holds exactly one team (`Takeout.txt`). The script's
  `--check-only` mode plays 2,968 episodes with `record=True` and confirms 1 distinct team in the learner seat, equal to Takeout.
- **Opponent seat** (a second team pool, `VecEnv(teams=(learner_pool, opponent_pool))`): the 300 `train` teams of
  `singles_md_usage.json`, our other four trained teams (I1T5, I2T3, I1T1, The Last in Line) x20 each, and Takeout x30 as mirrors
  = 410 teams. The check run sees 305 distinct opponent teams; Takeout mirrors are 6.8% of episodes. I1T2 and every held-out team
  are never used.
- **The opponent side is trained too (net B), so A does not only beat weak pilots.** B plays the opponent seat in half the
  external envs and learns from those games with its own PPO updates (same hyper-parameters as A). In the other half A faces up to
  3 past B checkpoints (every 50 updates, plus the warm-start generalist). Per episode 90% external (A vs B or a past B), 10%
  `simple_heuristics`. Reward `ko`, 512 envs x 64 steps, hidden 256, lr 3e-4, as before.
- **Start from `final.pt`, not fresh.** The check (`preview_check.py`, output in `results/data/2026-12-26/pikapro-preview-check.txt`):
  `final.pt`'s Takeout preview choice against the 304 pool opponents is **not collapsed**: 10 distinct greedy choices, the most common
  covers 28.6% of opponents, mean preview entropy 0.28 nats, so it conditions its bring on the opponent. (The one bring seen in
  the final test was because that test only played Takeout against Takeout.) I set no numeric threshold before looking; a modal share
  of 90% or more would have counted as collapsed, and this is far from it. Both A and B start from `final.pt`.
- Length: **3 hours of training time** (`--hours 3`; evaluations are not counted, resumes accumulate).

## Hourly check (training-pool teams only)

At 60, 120 and 180 training minutes (the last is the final checkpoint) the net's Takeout plays our bot (`search-d1-allystay`, bring 3)
piloting **50 fixed training-pool teams** `HC_000..049` (`random.Random(9003).sample` of the 300 `train` teams, written by
`export_pilot_teams.py`), 4 games per direction per team = 400 games, the net as challenger (p1) for half. The statistic is the mean over
the 50 teams of the per-team win rate; a team-resampled CI is reported with it (10,000 resamples). Invalid choices, unavailable choices,
fallbacks, unfinished games and failed jobs are logged and must be zero. **No held-out team is used here.** The 50 teams are in the
opponent pool B trains on, so this is a training-pool measure and may be optimistic; only the final test is held-out.

### Baseline (our bot's Takeout, same teams, same bot)

Before training, our bot piloting Takeout plays the same 50 `HC` teams, 20 games per direction per team = 2,000 games, same policy
`search-d1-allystay`, same seat swap. That mean-of-teams rate is the line the hourly curve has to beat. (The net's hourly rate is
measured with 4 games per direction, so it is noisier than the baseline: compare with the team-resampled CIs.)

**Measured before any pilot training** (bot commit `1fb835f`, seed 777, 8 jobs in parallel, 0 invalid/unfinished/failed jobs):
our bot's Takeout wins **70.1% [64.2, 75.8]** (mean of 50 teams, team-resampled CI; per-team rates from 25% to 100%, median 72.5%).
For scale, the 8-hour generalist's Takeout scored 56% (88 of 156 finished games, a check I cut short; not part of the protocol), and the warm
start scored 61% on the smoke test's 100 games. **The net has to get above about 70% on the hourly check to have caught up with the bot.**
(`results/data/2026-12-26/pikapro-pilot-baseline.txt`)

## Final test (final checkpoint only, run once after training stops)

- Pilot: the final checkpoint's Takeout. Control: **our bot's Takeout** against **the same opponents**, the same bot version (the commit
  recorded with the results), same policy and same game count and seat swap.
- Opponents: all **184 held-out teams** (150 generated `held_out` entries `HOLD_000..149`, in file order, plus the 34 real pkmn
  singles-md teams `REAL_000..033`), **6 games per direction per team = 12 games per team** for each of the net and the bot
  (2,208 games each).
- Statistic: per opponent team, d_i = (net win rate vs team i) - (bot win rate vs team i), both over 12 games. The estimate is the
  mean of d_i over teams; the CI is the 2.5/97.5 percentiles of 10,000 bootstrap resamples **of the teams** (seed 9001).
  The generated and the real subsets are reported separately with the same method, and are not part of the success rule.
- **Success: the 95% CI of the mean paired difference (net minus bot) lies above 0.** A game that does not finish counts as a loss
  for whoever's side it is and is reported. Our own teams, I1T2 and the pool are not part of this test.
- The held-out teams include the 100 that the generalist `final.pt` was tested on; the pilot's training never touched any of them.

## If it fails

Self-play stops. There are no extensions, unless the hourly curve is clearly still rising at the end, which is pre-registered as:
the final hourly rate is at least 6 points above the first, **and** each hourly step is positive. Even then an extension is
the user's decision, and only a repeat of the held-out test decides success.

## After a successful run

Report the pilot's use of each bring and lead by opponent type (generated, real, our own pool, mirror), with win rates, and the three
clearest habits that can be copied on the ladder, with example games.

## Smoke test (done before the hand-over)

10 training minutes in two segments: stopped with the `STOP` file at update 241 (5.1 min), resumed with the same command
(state, B, optimizers and the past-checkpoint pool restored: 5 entries), finished at update 448. Evaluation every 3 minutes with 1 game per
direction per team (100 games) instead of 4, so there were 4 evaluations. Results:

- Learner plays only Takeout: `--check-only` over 2,968 episodes: **1 distinct team in the learner seat, equal to Takeout**; 305
  distinct opponent-seat teams, 6.8% Takeout mirrors. The learner pool also holds exactly one team (asserted at start-up).
- Speed: **~1,850 games/s** while training (about 22,200 games per 10 updates in ~12 s), ~1,660 games/s including start-up, versus 1,830
  for the generalist: training two nets cost little. Time split: inference ~61%, learning ~33%, battles ~6%.
- Hourly check, smoke-sized (n=100): 61%, 59%, 61%, 65% after 3, 6, 9 and 10 minutes (CIs about +-9 points, so these show
  only that the machinery works, not learning), 0 invalid, unavailable, fallback or unfinished games and 0 failed jobs.
  A hourly check of 400 games takes about 3 to 5 minutes (100 games took 137 s, mostly process start-up).
- Training win rate against the opponent side rose from 66% to 75% in 10 minutes (against the live B 64% to 69%, against past B 68% to 82%),
  which says A beats an opponent that is also learning; it is not held-out evidence.

## Hand-over (the long run is started by the user, in their own terminal, from the repo root)

Start or resume (3 training hours, hourly checks at 60, 120 and 180 minutes; the trainer starts its own Showdown server if none listens
on :8000 and stops it on exit):

    powershell -NoProfile -ExecutionPolicy Bypass -File .\teamfinder\scripts\pikapro\run_takeout.ps1

Stop (saves state first; the window then prints `stopped:`): create the file `vendor\pikapro\work\takeout\STOP`, or press Ctrl+C in the
run window. Resume: run the start command again. When it stops at the cap it writes `final.pt` (the Takeout net, the one the final test uses),
`final_b.pt` (the opponent net) and `STOPPED.txt`; hourly results are in `vendor\pikapro\work\takeout\evals\eval_NN.json` and the log is
`vendor\pikapro\work\takeout\train.log`.

## Final-test commands (run by me after the user reports the run has stopped; the bridge script and statistics are already written)

    takeout_eval.py --mode net --checkpoint vendor/pikapro/work/takeout/final.pt --opp-set hold+real --games 6 --out <dir>/net.json
    takeout_eval.py --mode bot --opp-set hold+real --games 6 --out <dir>/bot.json     (same bot commit, same seed)
    pilot_stats.py paired <dir>/net.json <dir>/bot.json
