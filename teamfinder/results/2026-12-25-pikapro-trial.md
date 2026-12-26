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

---

# Follow-up (2026-12-25/26): bridge, baseline against our bot, real-run plan, smoke test

Branch `feature/pikapro-trial`; pikapro stays RL-training only, no defaults changed, `feature/singles-md-noprior` only read with `git show`.

## 1. Bridge: the net plays our bot on a local Showdown server

`scripts/pikapro/bridge_net.py` (pikapro venv: `pikapro.showdown` `SessionHandler`, with a checking subclass) and `bridge_run.py` (our venv: poke-env 0.17 `PolicyPlayer`
with `search-d1-allystay`, bring 3, open team sheets off) talk through one pinned Showdown (`59d1ddf`). Both directions are used (net challenges = net is p1; bot challenges =
bot is p1), so sides swap. Checks:

- **Same observations as in training (offline).** `obs_parity.py` plays random games in a `VecEnv(record=True)` with the training options, replays the recorded choices through
  `pikapro.Battle`, feeds each side's Showdown channel text (`|request|` plus log lines) to a `ChannelSession` (the object `SessionHandler` uses) and compares at every decision.
  6 teams x 40 games: **8,794 decisions, 0 observation mismatches (max abs diff 0.0), 0 mask mismatches, 0 unknown lines.**
- **Same legal moves as the server (live).** At every decision the handler translates each action of the net's mask into a choice and compares the set with the legal choices in the
  server's own `|request|`: 0 mismatches over all baseline games below. Obs shape/finite checks: 0 problems.
- **Invalid choices, fallbacks, timeouts, forfeits, unfinished games:** 0 / 0 / 0 / 0 / 0 in all 1,200 baseline games (plus the smoke tests); 0 errors on our bot's side.
- Bugs found and fixed on the way (all in the harness, not the net): the checker itself consumed the decision (`ChannelSession.choice()` consumes it), the bot challenged
  before the net had logged in (ready file), a dead net process hung the run (watcher), and the offline replay fed requests late.
- Speed: about 12 s per 100 games per direction with 4 concurrent battles, so 1,200 games take about 2.5 minutes.

## 2. Baseline: the 45-minute checkpoint against our bot, same team both sides

100 games per direction per team = 200 per team (sides swapped), seed 20261225. Net win rate, Wilson 95%:

| team | games | net wins | net win rate [95% CI] |
|---|---|---|---|
| Takeout (trained on) | 200 | 46 | 23.0% [17.7, 29.3] |
| I1T5 (trained on) | 200 | 147 | 73.5% [67.0, 79.1] |
| I2T3 (trained on) | 200 | 167 | 83.5% [77.7, 88.0] |
| I1T1 (trained on) | 200 | 153 | 76.5% [70.2, 81.8] |
| **training teams pooled** | 800 | 513 | **64.1% [60.7, 67.4]** |
| I1T2 (never seen) | 200 | 10 | 5.0% [2.7, 9.0] |
| The Last in Line (never seen) | 200 | 46 | 23.0% [17.7, 29.3] |
| **unseen teams pooled** | 400 | 56 | **14.0% [10.9, 17.7]** |
| all pooled | 1200 | 569 | 47.4% [44.6, 50.2] |

This is a measurement, not pass/fail. Reading it: on three of the four teams it trained on, the net beats our bot clearly (the bot is a depth-1 search with our own bring model, in the
mirror); on Takeout it loses by a lot, and it is far below 50% on both unseen teams, so the 45-minute net memorized four teams rather than learned to pilot teams in general (the
trial note already warned about this). The pooled "all" row mixes the two regimes and should not be quoted as one number.
pikapro accepted all six teams (I2T1, which it rejected earlier because Greninja cannot learn Flip Turn there, was not used).
Trick and Shed Tail: only The Last in Line carries them. The net used Trick 49 times in 200 games and it failed 25 times (51%); Shed Tail 0 times. Our bot used neither, in any team (0 uses).

## 3. The real run: protocol

Committed before training: `results/2026-12-25-pikapro-real-run-protocol.md` (teams, opponents, hourly evaluation, early stop, final test, success criterion).
All 300 pool teams validate in pikapro `championsbss` (**0 rejected**); the 184 held-out teams are never touched by the training script.

## 4. Smoke test (15 minutes, `scripts/pikapro/train_real.py`)

Full setup (400-team pool incl. our five teams x20, 90% self-play against the current net and three past checkpoints, 10% `simple_heuristics`, evaluation vs heuristics, anchor, previous
evaluation, and our bot through the bridge) run for 9 minutes with one evaluation, **stopped at the wall-clock cap, then resumed from `state.pt`** (`RESUMED ... update 352, train 7.5 min, evals 1`,
the past-checkpoint pool restored, optimizer state restored) and run to 15 minutes with a second evaluation. A Ctrl+C or a `STOP` file also saves before exiting; a hard kill loses at most 10 updates.
Smoke numbers (not results: 15 minutes, tiny bot samples of 120 games): vs heuristics 23% then 27%, vs our bot 11% then 20%, 0 bridge problems.
A separate sanity check of the evaluation code (different seeds, 300 games) gave the same ballpark, so the identical 162-438 counts of two evaluation rows were a coincidence.

**Re-estimate.** Training ran about 46 updates per minute, about 1,900 games per update, i.e. **about 1,500 games/s, not the trial's 5,300**: the per-step inference now runs the learner plus
up to four opponent nets on the GPU in small batches (time per 10 updates: inference 9-10 s, learning 3.5 s, battles 1 s). So the real run is **inference-bound**; batching the opponent nets
or a larger batch is the obvious speedup but I did not change it before the protocol was fixed.
- 8 hours of training is about 22,000 updates and about 40 million games (the trial's 45 minutes were 14 million, in a simpler setup). Each hourly evaluation costs about 3 minutes (the bot part 300 games, about 2 minutes).
- Disk: about 115 MB per hour of checkpoints in `pool/` (2.1 MB per 50 updates), 2.1 MB per evaluation, 6.4 MB `state.pt`; **about 1 GB for 8 hours**, plus under 100 MB of evaluation logs.
- Wall-clock cap in the protocol: **8 hours** (`--hours 8`), earliest early stop at evaluation 5.

## 5. Hand-over

The long run was **not started.** Run this in your own PowerShell terminal, from the repo root (it starts and stops its own Showdown server on port 8000 for the bot evaluations if none is listening):

```powershell
New-Item -ItemType Directory -Force vendor\pikapro\work\real | Out-Null
vendor\pikapro\venv\Scripts\python.exe -I -u teamfinder\scripts\pikapro\train_real.py --out vendor\pikapro\work\real --hours 8 2>&1 | Tee-Object -Append vendor\pikapro\work\real\train.log
```

- **Stop:** Ctrl+C in that terminal (it saves first), or from another terminal `New-Item vendor\pikapro\work\real\STOP`; it finishes the current update and saves.
- **Resume:** run the same command again; it resumes from `vendor\pikapro\work\real\state.pt` (add `--fresh` only if you want to start over). The `--hours` cap is cumulative across resumes: raise it to continue after the cap.
- **Watch:** `Get-Content vendor\pikapro\work\real\train.log -Tail 20 -Wait`; evaluations are in `vendor\pikapro\work\real\evals\` (`eval_NN.json`, `bot_NN.json`); `STOPPED.txt` says why it stopped.
- **Sleep settings:** this machine is on the Balanced plan with sleep and display-off already **0 (never) on AC power**, so nothing needs changing as long as it stays plugged in (on battery it would sleep after 10 minutes).
  Windows Update can still restart the machine; that is what the resume is for. I changed no system setting.
- **Final test** after it stops (needs the server; start one with `node pokemon-showdown start --no-security 8000` in `vendor/pokemon-showdown` if the run did not leave one up):
  `export_heldout.py` (reads the held-out list for the first time), then `bridge_run.py --checkpoint ...\final.pt --team Takeout,I1T5,I2T3,I1T1,I1T2,TheLastInLine --games 100 --seed <new>` and the same with `--team HO_000,...,HO_099 --games 2`;
  `analyze_bridge.py` prints the Wilson tables and Trick/Shed Tail counts (`HO_*` teams count as unseen; pass the training-team list as its second argument).

## Files
`scripts/pikapro/`: `bridge_net.py`, `bridge_run.py`, `obs_parity.py`, `analyze_bridge.py`, `agent_net.py`, `export_teams.py`, `export_heldout.py` (final test only), `train_real.py`.
