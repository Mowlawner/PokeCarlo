# pikapro trial: not worth adopting as our battle backend (at most 1.7x); the RX 9070 XT trains a pilot fast, so a bounded real run is worth trying (2026-12-25)

Trial only. Branch `feature/pikapro-trial` off `feature/pkmn-teams-opponents` (511b8bf). No defaults changed, and nothing on
`feature/singles-md-noprior` was touched. Machine: Windows 11, Ryzen 9 5900X (12 cores / 24 threads), 128 GB RAM, RX 9070 XT.
pikapro 0.3.0 (Windows wheel) and PyTorch live in a separate Python 3.12 venv at `vendor/pikapro/venv` (gitignored). Our `teamfinder/.venv`
(Python 3.14, poke-env 0.17.0) was not modified.

## Recommendations
1. **Adopt the engine as our battle backend? No, not for our current jobs.** With simulator and messaging at zero cost, the most our
   current singles setup could speed up is **about 1.7x** (step 1), under your 2x bar, so I did not run steps 2-4 (compatibility,
   agreement, speed). Two things make it less attractive still: the compat layer wants poke-env `>=0.16,<0.17` and we run 0.17.0, and
   pikapro's Reg M-D data already differs from our pinned Showdown (below), so every number would need an agreement check first.
   **Yes for one job:** RL self-play training, where it is the reason training runs at thousands of games per second.
2. **Is self-play training worth a real run on this card? Yes, as a bounded experiment, not as a bet on beating our bot.** A 45-minute
   run of pikapro's PPO example reached 95.6% against `random` and 63.3% against `simple_heuristics` on four of our teams, at 5,300
   games/s on the GPU (178 on the CPU). Nothing here says how it compares to `search-d1`; the real run's first gate has to measure that.

## Step 1: profile (our setup: Takeout vs the pkmn singles M-D teams, `search-d1-allystay` on both sides, local Showdown, poke-env 0.17)
`scripts/experiments/pikapro_profile.py`; 160 games (16 opponents x 10) after a warm-up, per game. The Python process is one thread: the bot and
poke-env share it. Bot time is the wall time inside `choose_move` / `teampreview` of both players.

| setup | wall / game | Python CPU | of which bot decisions | poke-env / messaging | Showdown CPU | bound if sim + messaging were free |
|---|---|---|---|---|---|---|
| 1 process, 2 concurrent battles (our usual) | 64 ms (15.7 games/s) | 48 ms | 37 ms (23 calls) | 11 ms | 37 ms | **1.72x** |
| 1 process, 8 concurrent battles | 63 ms | 47 ms | 37 ms | 9 ms | 41 ms | 1.68x |
| 8 processes at once, 2 battles each (11 games/s each, 88 total) | 90 ms | 69 ms | 54 ms | 15 ms | shared | 1.66-1.70x |

- Of the Python CPU per game, the bot is 74-80% and poke-env/messaging 20-26%. The simulator is a separate process (about 40 ms of CPU
  per game on our server, 1 core busy when the machine runs 16 games/s), so it is not the bottleneck at 2 workers.
- A single concurrency-1 run gave 2.1x, but it was the first run after the server started and included warm-up; the repeats are 1.7x.
- The bound is wall / bot time. If you count CPU across a saturated 12-core machine instead (bot / (bot + messaging + Showdown)), it is about 2.4x,
  but we do not saturate the machine at 2 workers, and the real gain would be lower than the bound because the compat layer has its own cost.
  pikapro's own docs give 359 poke-env battles/s in-process on an M4 Pro with simple players; I did not run that benchmark here.

## Step 2-4: skipped by the rule (bound under 2x)
What I can say without running them:
- **Version:** our `poke-env` is 0.17.0 and `pikapro.compat.poke_env` requires `>=0.16,<0.17`. What breaks was not tested.
- **Team data differs (seen while loading our teams for step 5):** pikapro's M-D validator **rejected I2T1** ("Greninja can't learn Flip Turn"), a team
  that passes our pinned Showdown (`59d1ddf`). pikapro's engine pins a newer Showdown (its repo's latest commit ports Champions changes up to `7aa073f`).
  The other four finalists I tried (Takeout, I1T5, I2T3, I1T1) validated. So the two backends do not play the same game on at least one finalist.
- **The Last in Line:** it is in `my_teams.txt` on `origin/feature/singles-md-noprior` (pushed), so the agreement test would have used it with Takeout. Not run.

## Step 5: GPU training
**a. Setup.** AMD's current Windows instructions (docs for ROCm 7.2.1): Python 3.12, graphics driver 26.2.2 or newer, `rocm_sdk_*` 7.2.1 wheels, then
`torch 2.9.1+rocm7.2.1` from repo.radeon.com. The driver here is Adrenalin 26.20.31.05 (32.0.32031.5009, dated 2026-12-12), newer than the requirement, so **no driver
or system setting was changed**; everything went into the venv. AMD's docs also list a newer index-based install (`torch 2.12 + rocm 7.14.1`); I used the 7.2.1 route that matches your notes.

**b. Sanity** (`scripts/pikapro/gpu_check.py`): `torch.cuda.is_available()` True, device `AMD Radeon RX 9070 XT` (gfx1201, 15.9 GiB, HIP 7.2.53211). 20 Adam steps of a small MLP
with the same seed: GPU loss 1.0221 → 0.8921, CPU 1.0234 → 0.8925, gradient norm 0.018 on both, all finite.

**c. Training** (`scripts/pikapro/train_bss.py`, from pikapro's `cleanrl_ppo_selfplay.py`): championsbss (Reg M-D singles), 4 fixed teams (Takeout, I1T5, I2T3, I1T1) drawn by both players,
MLP 1688 → 256 → 256 → 135 actions (2 heads), 1,024 envs x 64 steps per update, 10 env threads, 45 minutes. First half against `simple_heuristics`, then self-play against a frozen copy refreshed every 10 updates.
Reward `ko`, `max_turns` 100. 2,844 updates; checkpoints every 10 updates (latest) and every 50 (`ckpt_*.pt`, 6.4 MB each, in `vendor/pikapro/work/run_gpu`, not committed).

**d. Results**
| | GPU run (45 min) | same loop on CPU (4 min, 10 updates) |
|---|---|---|
| games | 14,370,755 | 44,811 |
| games / s | **5,322** (186M decision steps, 69,000 steps/s) | 178 |
| time split | CPU battles 408 s (15%); policy inference 1,117 s (41%); learning updates 1,014 s (38%); other 160 s (6%) | battles 1.5 s; inference 42 s; learning 208 s |
| GPU memory | peak allocated 971 MiB, reserved 1,190 MiB (of 15.9 GiB) | - |
| crashes / errors | none; no non-finite loss; no engine errors in the evaluations | none |

Win rates on the four training teams with fresh battle seeds (1,000 games each, every episode played twice with the seats swapped, greedy argmax policy; Wilson 95%):
| opponent | before training (random init) | after |
|---|---|---|
| `random` | 58.1% [55.0, 61.1] | **95.6% [94.1, 96.7]** |
| `simple_heuristics` | 16.2% [14.0, 18.6] | **63.3% [60.3, 66.2]** |

For scale, `simple_heuristics` beats `random` 91.0% [89.1, 92.6] on these teams. During the first (heuristics) half the training win rate rose from 15% to 75% in the first 6.5 minutes, then 79% at 12 minutes and 82% at 18 minutes (the phase ran to 22.5 minutes).
In self-play the win rate sits at 50-52% by construction and tells us nothing about strength.
The CPU column used 2 torch threads next to 10 env threads, so a CPU run with all cores would be faster than 178 games/s, but not 30x.

**What the split says.** The battles are cheap (15% of the time). 79% goes to small-batch network work, so a larger model or a bigger batch is where the real cost would grow,
not the simulator. The GPU peaks at about 1.2 GiB for this model.

## e. Estimate for a real run (not started)
- Throughput measured: 5,300 games/s = about 19 million games/hour with this model. A bigger network (say 4x the parameters) would slow the learning share, so I would plan on 2-3x fewer games per hour.
- **Planning figure: 8-12 hours** for a first real run (about 100-200 million games), with a checkpoint evaluated every hour and a stop if the `simple_heuristics` win rate is flat for two evaluations.
  This is a guess from one 45-minute curve that was still slowly rising in the heuristics phase; it is not a prediction of strength.
- **Success test (as you set it): beat our current bot with the same teams on both sides.** Not measured here. How to play a trained net against our bot is not tried either: the likeliest route is `python -m pikapro.showdown ladder` against
  our local Showdown server with our own players, which would also surface the Flip Turn data difference above. The test should be paired and held out like our other studies (fixed teams, many opponents, Wilson CIs).
- **Risks worth knowing before the run:** (1) the net sees pikapro's observation, our bot sees poke-env's, and the engines differ in at least one team-legality case; (2) four fixed teams invite memorizing those matchups, so the final test must use the pkmn pool;
  (3) nothing here shows the learned policy is near `search-d1`'s level: `simple_heuristics` is a weak reference.

## Files
- `scripts/experiments/pikapro_profile.py` (step 1); `scripts/pikapro/train_bss.py`, `gpu_check.py`, `teams_singles.txt` (step 5; the teams are exports of four teams in `my_teams.txt`, which stays the only team file).
- Data: `results/data/2026-12-25/` (both training reports with the full log, the GPU console log, one of the eight profile outputs).
