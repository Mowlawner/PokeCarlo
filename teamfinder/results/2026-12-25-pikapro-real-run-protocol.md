# Pikapro real run: protocol (written before any training of the real run)

Branch `feature/pikapro-trial`. Pikapro is used for RL training only; the team finder, its defaults and
`feature/singles-md-noprior` are untouched. This protocol was committed before the real run started. Items marked
*(set after smoke test)* are filled in by the smoke-test section of `2026-12-25-pikapro-trial.md` and nothing else
changes afterwards.

## Question

Can a PPO self-play net (MLP 1688→256→256, `championsbss` = Reg M-D singles, learned preview) trained on the RX 9070 XT
beat our current singles bot (`search-d1-allystay`), with the same team on both sides?

Reference measurement (the 45-minute trial checkpoint, 4 teams, 200 games per team, sides swapped, bridge verified; see the
trial note): training teams pooled 64.1% [60.7, 67.4] (Takeout 23.0, I1T5 73.5, I2T3 83.5, I1T1 76.5), unseen teams pooled
14.0% [10.9, 17.7] (I1T2 5.0, The Last in Line 23.0). That checkpoint is the **anchor** in the past-checkpoint evaluations.

## Teams

- Training pool: the 300 `train` teams of `teamfinder/benchmarks/singles_md_usage.json` on `feature/singles-md-noprior`
  (read with `git show`, never edited), validated by pikapro `championsbss`: **0 of 300 rejected**.
- Plus our own five teams, each repeated 20 times in the pool (100 of 400 slots): Takeout, I1T5, I2T3, I1T1 (the trial's
  training teams) and **The Last in Line** (new). Both seats draw from the same pool, so mirrors and cross matches both occur.
- Never trained on: **I1T2** (kept as an unseen team) and the **184 held-out teams** (150 generated `held_out` entries plus the
  34 real pkmn teams). The training script does not read the held-out list; only the final test does.

## Opponents during training

- Per episode, 90% self-play (external opponent: the same MLP), 10% `simple_heuristics`.
- Self-play opponents are frozen nets: half the envs face a copy of the learner refreshed every 10 updates (current), the rest
  face checkpoints drawn uniformly from the pool of past checkpoints (every 50 updates, plus the anchor). The assignment is redrawn
  at every refresh.
- Reward `ko` (as in the trial), PPO as in the trial, 512 envs × 64 steps, hidden 256, lr 3e-4.

## Evaluation: every hour (and at the end)

Each evaluation saves a checkpoint (`eval_NN.pt`, kept) and measures it greedily on the 6 mirror teams (Takeout, I1T5, I2T3,
I1T1, I1T2, The Last in Line; same team on both sides):

1. vs `simple_heuristics`: 1,200 games (mirrored), Wilson 95%.
2. vs past checkpoints: the anchor, the previous evaluation's checkpoint and the one 3 evaluations back; 1,200 games each.
3. vs our bot through the Showdown bridge: 25 games per direction per team = **300 games**, Wilson 95%, per-team and pooled.
   Invalid choices, fallbacks, forfeits and unfinished games are logged and must be zero (the bridge is checked each time).

## Early stop

Stop when, for **3 evaluations in a row**, both of these hold:

- *bot flat*: the pooled win rate vs our bot is less than 3 points above the best earlier evaluation;
- *past flat*: the 95% Wilson CI of the win rate vs the checkpoint 3 evaluations back includes 50% or lies below it.

Not before evaluation 5. `simple_heuristics` is logged but never triggers or prevents a stop. Hard cap: the wall-clock cap
*(set after smoke test)*.

## Final test (new seeds, run once after training stops)

1. The same mirror matches as the baseline: the 6 teams, 100 games per direction each (200 per team), bridge `--seed` differs from
   the baseline's 20261225.
2. Held-out: 100 of the 150 generated held-out teams (fixed sample, seed 9001), same team on both sides, 2 games per direction
   (4 per team, 400 games). The net has never seen these teams, our bot never tunes on them.
3. **Success** = the 95% Wilson CI of the pooled mirror win rate (all 6 teams, 1,200 games) lies **above 50%**. Training teams
   (Takeout, I1T5, I2T3, I1T1, The Last in Line) and unseen (I1T2) are also reported separately, and held-out teams as their own row.
   This is a measurement; a miss is reported as a miss.
4. Trick and Shed Tail: uses per game and fail rate (a `-fail`/`-notarget` right after the move), net vs our bot, on The Last in
   Line and on any held-out team that carries the move. The pilot noted our bot's Trick is almost never used and Shed Tail fails
   about 2/3 of the time.

## Reporting rules

Win rates with 95% Wilson CIs; training and unseen teams separately; the final checkpoint is the last saved one (not the best
eval, to avoid selection optimism); results note in `teamfinder/results/`.

## Addendum (2026-12-26, added after the 8-hour run ended, before any evaluation result or final-test game was looked at)

This tightens the success criterion of "Final test" above; it replaces item 3 there. Added at the user's instruction once the run had stopped at its wall-clock cap
(`STOPPED.txt`: wall-clock cap 8.00 h, update 25,005). Nothing in it depends on the hourly evaluation results, which had not been opened when this was written.

- **Success needs both groups.** The 95% CI must lie above 50% on **both**:
  1. the five trained teams (Takeout, I1T5, I2T3, I1T1, The Last in Line), and
  2. teams never trained on: the 100 generated held-out teams (the fixed sample above), the 34 real pkmn teams, and I1T2.
- **CIs resample teams, not games.** Each team is one unit (its games pooled over both directions); a group's rate is the mean of its teams' rates, and its 95% CI is the percentile
  interval of 10,000 bootstrap resamples of the teams (seed 9001). Wilson CIs per team stay as descriptive rows. A mirror-match team with 200 games and a held-out team with 4 games count equally.
- **Only the final checkpoint is tested**: `final.pt` of the run (update 25,005), not the best evaluation checkpoint. Hourly evaluations (`eval_NN.pt`) are history, not candidates.
- A miss on either group is reported as a miss; the two groups are not pooled into one number.
