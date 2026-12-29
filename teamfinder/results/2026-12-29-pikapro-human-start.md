# 2026-12-29: what the net is missing, and starting it from human games (pikapro, doubles Reg M-D)

Branch `feature/pikapro-human-start` (off the merged `feature/pikapro-trial`). Nothing here changes a default, touches the final-test teams, or starts a training run longer than 30 minutes. The only training that ran is the stage (a) small test (section 5, 26 minutes of training).

## 0. Cleanup (step 1), and one side effect you need to know about

- Arm C and overnight checkpoints, stats and logs (seven work directories, 4.21 GB, 76,300 files, plus `teamfinder/data/runs/{cmd,pikapro_doubles}`) were copied from the PokeCarlo-rich worktree into the main folder and verified by size and SHA-256 (files over 1 MB): 0 problems.
- `feature/pikapro-richer-inputs` was merged into `feature/pikapro-trial` with a merge commit (`9da1386`); `cargo test -p pikapro-rl` (114) and a compile check of the pikapro scripts passed; pushed.
- `git worktree remove ../PokeCarlo-rich` did **not** refuse, but it emptied `vendor/pokemon-showdown` in the main folder (the worktree held a link to it). I rebuilt it: blobless clone, `git checkout 59d1ddf8a` (the pinned revision), `config/config.js` from the example with `simulator: 8`, `validator: 4`, `npm install`, `node build`. `teamfinder/.venv` in the main folder was empty too and was recreated with `uv sync` (Python 3.14.4; that created an untracked `teamfinder/uv.lock`, not committed). `teamfinder/data/cache` was empty and refills on use. Nothing tracked was lost.

## 1. What a good player knows at each decision, and whether the net sees it (step 2)

"Basic" = the 1,688-value observation. "Rich" = what the 8 h overnight net read (6,819). "Richer" = rich + the new 900 values (`rust_rich/rich.rs`, `Richer`), 7,719 in all, plus the net-side additions in section 4. Checked in the encoder code, not from memory of it.

| what a good player knows | overnight net (rich) | now (richer + Net2) |
| --- | --- | --- |
| Identity of each species / item / ability / move | No (explicitly "no ids": only stats and descriptors of what a thing does) | Yes: id tokens for all 12 rows (species, item, ability, 4 moves), embedded; hidden at random in training so it cannot lean on memorised teams |
| Likely unrevealed moves / items / spreads of the foe from usage | No (a dex-mean ability only; unrevealed moves count as zero damage) | Partly: usage-weighted likely moves (usage >= 15%, not yet revealed) and likely item per foe row, from Smogon Reg M-C stats (`PIKAPRO_USAGE`); spreads not modelled (Speed range estimates exist already) |
| Earlier turns: moves shown, Protects, switches, damage taken, Speed order seen | Only counts of revealed moves (capped at 4), the Protect chain, turns on the field, current HP/status/boosts. No damage history, no switches, no order seen, no own previous action | Memory input: compact summaries of its last two decisions and its last action (the net is no longer memoryless). Not yet: damage taken, Speed order observed (the Speed-range estimate is still an estimate) |
| The opponent's back two (which 4 of 6 come) | No. The foe's six are all in the rows, but which four are brought is not known to the net, and both teams enter positionally | Both six-Pokemon lists are seen at preview as before. "Which four" stays unknown in play (it is for a human too, until revealed); the appeared-so-far flags are in basic |
| Both full teams at preview | Yes (both six rows), positional | Same, plus ids |
| Damage of the foe's actives' known and likely moves into my BENCHED Pokemon | Revealed foe moves into all six own rows: yes. Likely (unrevealed) moves: no | Yes for both (BENCH block: known and likely) |
| Which of my actives are at KO risk this turn, counting Speed and priority | Not as one number; the pieces are there (damage matrix, sure/maybe-first order of the four active Pokemon) | RISK block: per own active, per foe active: first or not, damage of known and likely moves, summed |
| What each benched mon threatens back and whether it moves first | Own move damage into all foe rows: yes. "First" for a benched mon: no | Yes (BENCH block: best own move into each foe active, sure/maybe first) |
| How much each of my Pokemon matters later versus every remaining foe, including preview-seen unsent ones | Not as a number | LATER block: own x foe best damage fraction both ways, and means over the foe's remaining Pokemon |
| The open team sheet, read directly | No: only what the public record shows | No. Human games are all Open Team Sheet (every log has both `|showteam|` lines), but the net only gets what the public record and its own request show, the same as in play. A sheet-reading mode would be a separate, deliberate change |

Caveats on this table: "likely" things use Smogon Reg M-C usage (M-D stats do not exist yet), so they are estimates; the net's damage numbers are its own calc and are as good as the encoder's calc.

## 2. Switch test (step 3)

Setup (`dbl_switch_test.py`, `dbl_switch_report.py`; data `data/2026-12-29-human/switch_test.json`): the overnight net (`final_ema.pt`) plays both sides in sampled self-play on **hourly (unseen) team pairs only**. 560 positions where a voluntary switch was legal (turn distribution: 166 on turn 1, 148 on turn 2, 106 on turn 3, 56 on turn 4, then a tail to turn 12; early turns dominate because that is where games spend their decisions). For each position every distinct "one slot switches to bench row R, the other slot keeps its move" was tried (24 playouts each, net on both sides, sampled), and the net's own choice too. The best alternative by stage 1 was then **replayed with fresh seeds: 100 playouts each for the best alternative, the net's own choice, and the net's own choice a second time** (a null control: the same choice, different playouts). The gain reported is best minus net on the fresh seeds, so it does not carry the winner's curse of picking the best of several noisy numbers.

| | switch positions (560) | repeated-Protect positions (185 used) |
| --- | --- | --- |
| net's own choice, win rate for the mover | 56.1% | 44.1% |
| best alternative, fresh seeds | 57.7% | 50.0% |
| mean gain (position-resampled 95% CI) | **+1.5 points [0.0, +3.1]** | **+5.9 points [+4.4, +7.4]** |
| null control, mean net - net2 | +0.2 [-0.2, +0.6] | -0.6 [-1.4, +0.1] |
| positions where the gain beats the noise (95th percentile of the null, 10 points / 12 points) | 24.3% (null: 3.0%) | 22.2% (null: 1.6%) |
| so about this share is really better, net of the null | ~21% | ~21% |

Reading: a switch was really better than what the net did in roughly a fifth of positions, but on average only by about 1.5 points (the CI touches 0): when the net's choice is good the best switch is equal, and when it is not the switch is worth 10 or more points. For repeating Protect the alternative (the best non-Protect choice for that slot) was better by +5.9 points on average, a clear effect: the net repeats Protect too often. 135 of the 320 recorded Protect positions did not reproduce under replay (the replayed greedy choice was no longer Protect; cause not investigated, so those were dropped; the 185 left are positions where the replay still has the Protect). Playout caveats: net on both sides means the opponent also plays like the net (which almost never switches), so a switch that exploits a non-switching opponent is rated generously; 100 playouts per cell is noisy (+-10 points per position), which is why only the null-calibrated shares and the means are reported.

**Reason classes** (defined on the mover's rich observation, X = active Pokemon taken out, Y = brought in; they use the net's own damage estimates, so unrevealed foe moves count as 0):
- risk(M) = min(1, sum over the foe's actives of the best revealed-move damage fraction into M's current HP)
- **A** (bet the opponent hits something that does not hurt Y much): risk(X) >= 0.5, risk(Y) <= half of risk(X) and <= 0.4, and Y's best move into some foe active is >= 0.4 of its HP
- **B** (save X for later): (hp(X) <= 0.6 or risk(X) >= 0.5) and later(X) >= max(0.3, team median), where later(M) is the mean over the foe's alive Pokemon (also unseen ones) of M's best damage fraction
- A+B both, neither otherwise.

| class | positions | mean gain, best - net [95% CI] | share beating noise (null) |
| --- | --- | --- | --- |
| A | 21 | **+8.9 [+2.3, +16.9]** | 38% (4.8%) |
| B | 119 | -1.2 [-4.7, +2.1] | 22% (3.4%) |
| A+B | 27 | +3.5 [-0.5, +7.4] | 33% (3.7%) |
| neither | 393 | +1.8 [0.0, +3.6] | 24% (2.8%) |

The kind the net misses most is **A** (switch to a Pokemon that takes the expected hit well and answers strongly): the largest mean gain and the highest share beating noise, but it is only 21 of 560 positions (4%), so it is a rare situation under these definitions. Class B shows no gain (its CI spans 0 on both sides): the net's choice was as good as the best switch, so "save a Pokemon for later" is not what the net gets wrong in these positions, at least as measured by short playouts with the net on both sides (a saved Pokemon pays off late, and playouts of this kind do run to the end, but they are noisy). The "neither" class holds 70% of positions and a quarter of them are still really better, so my two definitions do not explain most of the switches that help. Definitions were fixed before the data were looked at, but they are crude and one-sided (damage fractions of revealed moves only).

**Net's switch rate, stage 1 versus the end** (probability mass on any voluntary switch, mean over the same 560 positions): `stage1_ema` (the net at the end of the junk stage) 19.2%; eval_01 12.6%; eval_04 2.8%; eval_08 1.9%; eval_12 0.9%; eval_16 and the final net 0.4%. The net unlearned switching almost completely over training, in line with what the habits section of the overnight note found (self-play against a mostly non-switching opponent made switches look bad); and the test above says a fifth of positions would have been better with a switch.

## 3. Human games (step 4)

**VGC-Bench** (`cameronangliss/vgc-battle-logs` on Hugging Face; license MIT by the dataset card): it holds **Champions Reg M-A and M-B only** (logs up to 2026-06-20), no M-C or M-D; the Scarlet/Violet logs are in a separate dataset (`vgc-battle-logs-sv`, not downloaded and not used). Counts (`data/2026-12-29-human/hf_stats.json`): Reg M-A 6,905 + 77,833 best-of-3 games; Reg M-B 324 + 3,843 best-of-3; total 88,905 logs. Every log is Open Team Sheet (both `|showteam|` lines present). Median 7 turns, mean about 7.3; 37% contain a forfeit (2,079 / 28,908 / 104 / 1,428 per file), 3.5% end before turn 3. Ratings are low: the median of the lower-rated player is 1152 (M-A Bo3), the bulk of rated games are 1000s-1300s (M-A Bo3: 1000s 21,121, 1100s 23,529, 1200s 14,517, 1300s 8,101, 1400s 1,630, 1500s 105, 1600s 4; 8,826 unrated). So this is **many games by average ladder players, not strong play**, with lots of early quits.

**Public Showdown replays** (`human_replay_count.py`, 51 replays per request, one request every 2.5 s, descriptive User-Agent, results in `vendor/pikapro/work/human/replays`): (listing and replay-JSON fetches only; one request every 2.5 s for the listing, 4 s for the 60 replay samples, descriptive User-Agent; about 1,500 requests in all; the counter was stopped by me, it did not finish)

| source | what was counted | usable for the converter (needs both `|showteam|` lines, i.e. an Open Team Sheet) |
| --- | --- | --- |
| **Reg M-D, Bo1 ladder** (`gen9championsvgc2026regmd`) | 73,644 public replays going back from 2026-12-28 22:32 to 2026-12-15 14:31 (13 days, about 5,500 a day). **The walk stopped there; the start of Reg M-D was not reached, so the total is larger.** 96% rated; listed rating (the listing's `rating` field) median 1392, quartiles 1204 / 1638, 10-90% range 1089 to 1799; 27,764 at 1500 or more, 12,834 at 1700 or more | **3 of 40** sampled replays had an Open Team Sheet (7.5%, 95% interval 2.6% to 19.9%), so about 5,500 usable games in the counted window, with a wide interval on that. Closed-sheet replays cannot be converted: the log does not show the player's own unrevealed team |
| **Reg M-D, Bo3** (`...regmdbo3`) | one 612-replay listing page set covering 4 hours on 2026-12-28 (about 3,700 a day if that rate holds, not measured over days); 39% rated, median 1136, 10-90%: 1023 to 1692 | **20 of 20** sampled replays had Open Team Sheets (95% interval 84% to 100%): this is where the usable M-D games are |
| Reg M-C Bo1 / Bo3 | the listing's first 612 replays each: Bo1 2026-12-20 to 12-22 (about 340 a day, 61% rated, median 1086); Bo3 2026-12-05 to 12-21 (about 40 a day, 4% rated, median 1084) | not sampled; a few thousand games at most are public |
| Reg M-B / M-A, Bo1 and Bo3 | the listing's first 612 each, 7 to 26 replays a day, almost none rated | not needed: VGC-Bench already holds 88,905 of these games |

So, for Reg M-D with Open Team Sheets: roughly 3,700 a day through Bo3 plus a few hundred a day from Bo1, of the order of 50,000 games over the 13+ days (estimates from short samples, not counts), at ratings around 1100 (Bo3) with a long tail up to 1700+ on the Bo1 ladder. I have **not** downloaded or trained on any Reg M-D replay: the converter and the dataset builder work on a replay JSON as they do on VGC-Bench logs (tested on VGC-Bench only), and the next step is a stage (a) fine-tune on M-D Bo3 games. Replay downloading at the polite rate is about 1,400 games an hour, so 50,000 games would take a day and a half; I did not start that.

**Differences between SV and Champions that could teach bad habits** (an SV-trained net would pick them up; the SV logs were not used for that reason, and the Champions logs above are the base):
- No Terastallization in Champions; Mega Evolution takes its place (one per battle, pikapro and the bot designate it at preview). SV players Tera defensively and as a one-time switch-in trick; none of that applies.
- Champions uses stat points (0-32 per stat, 66 total) instead of EVs and different learnsets, abilities and rosters (the Pokemon list is not the SV list); SV sets, spreads and speed benchmarks do not transfer.
- Restricted-legendary regulations in SV (Paradox/box legends, Booster Energy/Protosynthesis timing) have no equivalent, and Intimidate, Fake Out and Tailwind cores weigh differently when Mega forms add Speed and bulk.
- The ruleset changed between regulations (M-A and M-B are "frozen older mods" in pikapro; M-C has a banned list, M-D none; Tatsugiri Commander is legal in M-D). A net trained on M-A/M-B human games sees a slightly different metagame from M-D (the likely-move priors come from Reg M-C).
- All VGC-Bench games are Open Team Sheet; a ladder without it (our simulator's self-play) gives players less information. The inputs here stay the same in both cases (public record and own request).
- Low ratings and early forfeits: human "choices" include blunders and leaving the game; the target is "what a ladder player did", which is a prior, not a ceiling.
- Showdown logs leave out two things a player knew: its own exact stats and which of its moves were disabled/trapped; the converter fabricates the request from the team sheet and HP% (no exact stats), 98.5% of human labels are legal in the reconstructed mask, and unseen slot actions (when a Pokemon's move is not visible in the log, 21% of slots) are trained as the *set* of choices consistent with what is known.

Inputs contain only what that player knew at the time: the converter feeds the engine session the player's own `|request|` (fabricated from its own team sheet) and only the public record. Opponent actions are used only as an auxiliary label, never as an input.

## 4. What was built (step 5)

- **Engine** (`rust_rich/rich.rs`, `Richer`; 118 tests pass; installed in the pikapro venv, previous pyd kept as `_pikapro.pyd.orig`): see the table in section 1. `register.patch` regenerated for `richer`.
- **Net** (`dbl_net2.py`): embeddings for species / item / ability / four moves of the 12 rows, identity hiding in training (row 25%, token 10%), memory of the last two decisions plus the last action, body 768x768, two 47-way heads that predict the opponent's per-slot action this turn, whose **softmax is an input** of the policy and value heads (its own prediction; the opponent's actual choice is only the training label). Memory and hiding live in `net2_runtime.py`. The Showdown bridge (`dbl_bridge_net.py`) loads Net2 checkpoints (resets memory at team preview).
- **Reward credit** (`train_doubles.py`: gamma 0.99, GAE lambda 0.95 per decision step; about 1.0 decision per turn, up to about 1.3 with replacements, assumed not measured): credit that reaches a switch decision k steps before the end of the saved Pokemon's story is gamma^k for the return and (gamma lambda)^k = 0.9405^k for the GAE advantage:

  | turns later | steps | gamma^k | (gamma lambda)^k |
  | --- | --- | --- | --- |
  | 5 | 5 to 6.5 | 0.95 to 0.94 | 0.74 to 0.67 |
  | 8 | 8 to 10.4 | 0.92 to 0.90 | 0.61 to 0.53 |

  So credit does not fade too fast (the value function itself bootstraps beyond the GAE window); **no change to gamma or lambda**. Note the reward is terminal +-1 plus 0.1 per KO margin, so a Pokemon saved early only shows up through value-function bootstrapping and the final result. **No reward for switching itself.**
- **Stage (a)** (`human_convert.py`, `human_build_dataset.py`, `human_train_a.py`): predict the human's choice at every decision (team preview, each turn, forced replacements) with a cross-entropy over the joint choice set consistent with the log (preview: orders whose first two are the human's leads and that contain every other Pokemon seen later), the opponent-action heads on the other player's choice, and a value head on the result. Game-level split by hash: 5% held-out test, 5% validation (selects the checkpoint), rest training.
- **Stage (b)** (`train_doubles_b.py`, not run): PPO self-play from the stage (a) net. No junk stage. Penalty beta(t) * KL(policy || frozen human net), beta 0.3 fading to 0 at half the budget. Opponent mix per refresh: live net 35%, frozen human-trained net 15%, older checkpoints 25%, built-in simple_heuristics 25% (proven train teams, no junk). **Our team-finder bot cannot run inside the engine's batched environment** (it needs a Showdown server), so it is not a training opponent; it is the evaluation opponent, as before. Identity hiding applies to the learner's rollouts. Aux head trained on what the opponent really did in net-vs-net games. Same `ko` reward. Smoke-tested for 1.5 minutes on 64 environments (about 70 games/s while other jobs ran): runs end to end, no NaN.

## 5. Small test of stage (a) (step 6)

Training: `human_train_a.py` on `ds_full` (all 88,905 VGC-Bench logs, both players of each game: 1,728,062 decisions; 1,554,228 train / 85,624 validation / 88,210 test, split by game hash so both sides of a game stay together). Net2, hidden 768, dropout 0.3, identity hiding on, batch 1024, AdamW lr 4e-4 cosine to 10%, weight decay 0.01; **26.0 minutes of training time** (about 35 minutes wall including loading the 31 GB of shards and validation passes every 3 minutes). The checkpoint with the best validation match (at 23.9 minutes; validation joint match climbed from 23.2% at 3 min to 25.9% and had flattened) was then scored once on the test games. A first attempt on a 450k-decision subset overfitted after 3 minutes (validation match fell from 22.5% to 21.4% while the training loss kept falling), which is why the full set and dropout were used. An earlier version of the dataset builder labelled every game a loss (bug: compared "p1" with the player name); it was fixed and the data rebuilt before the numbers below (the value head's loss had read 0.001, which gave it away).

Held-out test (88,210 decisions from games the net never saw; `data/2026-12-29-human/stage_a_heldout_metrics.json`). "Match" = the net's most likely legal choice is one of the choices consistent with what the log shows the human did (when a slot's action is not visible in the log, any choice with the known slot right counts, for the net and for the baseline alike). The baseline is the single most common choice in the training games, restricted to legal choices at that position. Binomial 95% half-widths are about 0.3 points (they ignore correlation between decisions of one game, so true intervals are somewhat wider).

| | net | most-common-choice baseline |
| --- | --- | --- |
| whole-turn (joint) choice, 71,324 move decisions | **25.7%** | 18.6% |
| per slot, 101,162 known slots | 27.5% | 17.7% |
| team preview (leads and the picks consistent with later appearances), 6,791 previews | 12.6% | 4.0% |
| on the 8,815 decisions where the human switched | 6.3% | 0.0% (a most-common choice is never a switch) |
| opponent's per-slot move this turn, 101,125 slots | **18.3%** (top-3: 42.0%) | 11.1% |

Switching (66,073 non-forced turn decisions): humans switched on **13.4%** of them. The net's most likely choice is a switch on 11.5%, and its probability mass on switching is 15.1%, so its switch *rate* is about the human's. When it does pick a switch it is the human's switch 35% of the time (precision), and it finds 30% of the human's switches (recall); on the decisions where the human switched, it matches the whole choice 6.3% of the time.

How good a player is it? Poor: played greedily with memory against the built-in simple_heuristics on the 100 unseen pairs (2,000 games) it wins **17.0% [14.9, 19.3]**, where the overnight net reached 42.1% [39.2, 45.1] at its end (26.9% at its first check). That is what predicting choices of 1000-1300-rated players gives: a prior over what they do, not skill. The 6-point gap between match and baseline is real, but human choices are only partly predictable from the position (even the best guess is right about one time in four), so match rates around 25% are not a sign of failure.

**Bridge check:** the Net2 checkpoint plays through the Showdown bridge against our bot (four finished games of the first pair, the rest cut off by my timeout; they had 0 invalid or unavailable choices, 0 fallbacks, no shape or NaN problems). A full bot evaluation was not run.

## 6. Plan for the long run (step 7)

Written before any long run; the rules below are fixed now.

**What gets compared** (all on the same 100 unseen (hourly-split) team pairs, 2 games per orientation per direction, i.e. the same 800 games against our bot (`search-d1-allystay`) as the A/B/C/overnight comparison, CIs resample pairs and the differences are paired by pair):
1. stage (b) final EMA net (the main test) against the overnight net: **25.8% [22.0, 29.5]** (206/800);
2. stage (b) final against stage (a) alone (the same human-trained net, no self-play): whether self-play adds anything;
3. stage (a) alone against the overnight net: whether the human start alone helps.
The final-split teams are not touched by any of this.

**Pass rule (main test).** Stage (b) passes only if (stage (b) - overnight), paired over the 800 games, has a lower CI end above 0 **and** a point estimate of at least +5 points. (The overnight-vs-A test, +3.2 [-1.2, +7.8], is the kind of result that does not pass.) Report it with the training-pair and vs-simple_heuristics numbers next to it, with the winner's-curse caveat if a checkpoint is picked by an earlier look (the checkpoint tested is the final EMA, not a best-of-N).
- Reading of the three comparisons: (b) passes and (b) > (a): both the human start and the self-play matter. (b) passes and (b) ~ (a): the human start is the lever and the self-play stage is not needed yet. (a) > overnight but (b) does not pass: the human start helps, self-play on this recipe does not add. Neither: the missing inputs are not the problem either, and self-play is shelved with better evidence than before.

**Guards (all must hold for a pass to count; checked from the hourly check log and `train_stats.jsonl`):**
- No failed jobs, invalid or unavailable choices, fallbacks or unfinished games in the bot evaluation.
- Unseen-pair win rate against simple_heuristics at the end is not more than 5 points below stage (a)'s own (no collapse of basic competence).
- The opponent-move head is still above the most-common-move baseline by at least 3 points on the held-out human games at the end (the aux target is still working). (`teamfinder\scripts\pikapro\human_eval_a.py vendor\pikapro\work\stage_b\final_ema.pt vendor\pikapro\work\human\ds_full` prints it.)
- The final policy's KL to the human net is reported (it should have faded; a reading of 0 with a policy that is far from human play is not by itself a fail).
- Switch rate: reported (probability mass on voluntary switches, on the same 560 positions as section 2, and the human rate on held-out games). It is not a pass criterion because we do not reward switching; the reason it is reported is that the overnight net's collapse to 0.4% should not recur *unnoticed*.

**Stop rules (manual, `<out>\STOP` file):** stop and report if a non-finite loss appears (automatic), if the unseen-pair vs-heuristics rate at check 3 or later is 10 or more points below check 1, if entropy of the last 10 logged updates falls below 0.4 (read `train_stats.jsonl`; the stage (b) script has no automatic entropy stop), or if the hourly bot check reports problems. The training cap is the stop otherwise (8 hours).

**Start** (from the repo root; the Showdown server is needed for the hourly bot checks; start it in its own window, or add `--no-bot` to skip those):

    node pokemon-showdown start --no-security 8000        (in vendor\pokemon-showdown)

    powershell -NoProfile -ExecutionPolicy Bypass -Command "$env:PIKAPRO_USAGE='vendor\pikapro\work\usage\doubles_md_usage.txt'; vendor\pikapro\venv\Scripts\python.exe -I -u teamfinder\scripts\pikapro\train_doubles_b.py --init vendor\pikapro\work\stage_a\stage_a.pt --out vendor\pikapro\work\stage_b --hours 8"

**Stop:** create the file `vendor\pikapro\work\stage_b\STOP` (the run saves and exits at the next update), or Ctrl+C. **Resume:** run the same start command again (it continues from `stage_b\state.pt`; `--fresh` would restart it). Outputs: `stage_b\final_ema.pt` (the net to test), `stage_b\train_stats.jsonl`, `stage_b\evals\eval_NN.json` per hourly check.

**Final test commands** (after the run; Showdown server up, teamfinder venv for the evaluation driver, the engine venv is started by it):

    teamfinder\.venv\Scripts\python.exe -u teamfinder\scripts\pikapro\dbl_eval.py --checkpoint vendor\pikapro\work\stage_b\final_ema.pt --pair-set hourly --pairs 100 --games 2 --jobs 8 --out vendor\pikapro\work\stage_b\bot_unseen.json
    teamfinder\.venv\Scripts\python.exe -u teamfinder\scripts\pikapro\dbl_eval.py --checkpoint vendor\pikapro\work\stage_a\stage_a.pt --pair-set hourly --pairs 100 --games 2 --jobs 8 --out vendor\pikapro\work\stage_a\bot_unseen.json

**Expected time:** the budget is 8 h of training time (about 4-5 million games at the overnight rate, fewer here because Net2 is larger and each step also trains the aux head; throughput was about 70 games/s in the 1.5-minute smoke test with other jobs running, so assume 3-4 million). Wall time is longer: the hourly checks (100 unseen pairs vs simple_heuristics and the 400 bot games) add roughly 10-25 minutes each (my estimate; not measured on this net), so plan for about 9 to 11 hours with the bot checks, about 8.5 hours with `--no-bot`. Memory: the rollout buffers are about 1.2 GB; the process needs the GPU and the ten engine threads.

**Known limits of the build, stated up front:**
- Our bot is not a training opponent (it cannot run inside the engine's batched environment); simple_heuristics, past versions, the live net and the human-trained net are.
- The human data are Champions Reg M-A/M-B games at about 1150 median rating (88,905 logs); Reg M-D public replays are not used yet: the Bo1 ladder is rated higher (median about 1390) but only about 7% carry the Open Team Sheet the converter needs to rebuild a player's own team, while Reg M-D Bo3 games (about 3,700 a day, all Open Team Sheet, median rating about 1140) are the usable source (section 3). The stage (a) net is therefore a prior from average ladder players on an older regulation, not a strong player.
- The usage-based "likely moves" use Reg M-C statistics.
- Stage (a) and the switch test use the net's own estimates and the playouts have the net on both sides.
