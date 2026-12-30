# 2026-12-29: what the net is missing, and starting it from human games (pikapro, doubles Reg M-D)

> **Update 2026-12-30:** stage (b) was rebuilt (text-channel rollouts, exact own stats, value-only phase, a fading pull toward Net 2 with a floor, validation teams): see `2026-12-30-pikapro-stage-b-ready.md`. The stage (b) design in section 6 below (VecEnv, linear fade to 0) is superseded.

> **Correction 2026-12-30:** the switch-test and repeated-Protect numbers of section 9 "after the fix" (+0.5 and +2.7) are wrong: the replay `Seat` also gave `Battle.log(start=)` a line count where it needs an event index. A full re-run with the fixed seat gives switch gain **+3.1 [+1.6, +4.6]**, class A **+13.0 [+5.3, +21.7]** (n=20), class B -0.5 [-3.7, +2.7] (n=106), repeated Protect **+5.0 [+3.8, +6.3]** (n=319). See `2026-12-30-pikapro-input-parity.md`. Other numbers there that came from the same seat path (the 19.2% win rate was VecEnv, so it stands) are marked in that note.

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

---

# Follow-up (2026-12-29, later): stage (a) trained properly

Instruction: do not start stage (b); first make stage (a) good; no training over 30 minutes; do not touch the final-test teams. The only training run here is one 25-minute stage (a) test (section 11). Data files for this section are in `results/data/2026-12-29-human/`.

## 7. Lost files (step 1)

**Cause: my doing, not a link in the user's folders.** For the PokeCarlo-rich worktree I created three Windows junctions (`New-Item -ItemType Junction`) from the worktree to the main folder's `vendor/pokemon-showdown`, `teamfinder/.venv` and `teamfinder/data/cache`. `git worktree remove` deletes the worktree recursively and **follows junctions**, so it emptied the three *targets* in the main folder. It is the only place I made links (searched the session record: one command). The other worktrees (`PokeCarlo-tech`, `-tech2`, `-tech3`, `-travel`) have no `vendor/` and were not touched.
Checked: `vendor/pikapro` (venv, repo, `work/` with all checkpoints, datasets, logs), `teamfinder/data/runs` (all runs and logs), `src/`, tests, results: all present (`work/` lists every directory from before). Lost and what became of it:
- `vendor/pokemon-showdown`: rebuilt at the pinned `59d1ddf8a` (git history, nothing local was lost as far as I can tell; the only local edit documented is `config/config.js` simulator 8 / validator 4, recreated). Full `teamfinder` test suite on the rebuilt checkout: 384 passed, 21 skipped.
- `teamfinder/.venv`: recreated with `uv sync`. It is **Python 3.14.4, AGENTS.md says 3.13** (3.13 is not installed here; uv picked 3.14). Tests pass on it. It also created an untracked `teamfinder/uv.lock` (not committed).
- `teamfinder/data/cache`: the dex and Smogon stats refilled on use (they are in again). **Not recoverable and now gone:** the SQLite battle-result cache, `throughput.json` (for `--estimate`), and the Pikalytics cache with its fetch dates (the last matters only for `stats_source = "pikalytics"/"hybrid"` runs; Smogon is the default). Results already written up in `teamfinder/results/*.md` and `data/runs/` are intact, so nothing that a finding rests on is missing; re-running a search will re-simulate what the result cache had stored.
Nothing was found that cannot be rebuilt, so I went on. A warning is now in AGENTS.md ("Worktrees and `vendor/` links").

## 8. Why was stage (a) weak? (step 2)

The 26-minute net (`stage_a/stage_a.pt`):
- **Data and passes:** trained on all 88,903 usable games (both players of each): 1,728,062 decisions, of which 1,554,228 train (games with hash%20 > 1), 85,624 validation, 88,210 test. 26,700 steps of 1,024 = 27.3 M samples = **17.6 passes**. Validation joint-match (every 3 minutes, 20k decisions): 23.2, 24.8, 25.4, 25.3, 25.6, 25.7, 25.8, 25.9, 25.9: **still creeping up by about 0.1 point per 3 minutes when it stopped, with the learning rate already at its floor** (it was cut by the cosine schedule), so it had not converged and was not clearly overfitting.
- **Greedy vs sampling** (100 unseen pairs, 8 games each, same pairs and seeds, 1,600 games): greedy **16.6% [14.4, 18.9]**, sampling from its probabilities 14.4% [12.6, 16.3] (`stage_a_greedy_vs_sample.txt`). The earlier 17.0% was greedy on another seed. Sampling is worse (about 2 points, intervals overlap); the net is not rescued by choosing the top move.
- **10 random losses** (`stage_a_losses_10.md`; habits of all 800 games in `stage_a_habits.json`): 118 wins in 800. Findings, with the counts:
  - **It attacks its own partner.** A damaging move aimed at its own other Pokemon is 5.9% of its moves in losses (0.37 per game) and 1.4% in wins. In the 10 losses it is visible in at least 3 (Sylveon Hyper Beam into its own Rillaboom; Basculegion Aqua Jet into its own Sylveon at T2-T3; Mr. Rime Freeze-Dry into its own Mawile; Glimmora Power Gem into its own Baxcalibur). In the human labels only 1.5% of move actions have an ally target, so this is a failure of the learned policy, not what the humans did. The target numbering was checked against the engine (target 1 = foe slot a, 2 = foe slot b, -1/-2 = own slots; the labels use the same).
  - **It repeats a move into a bad matchup for many turns** (Basculegion Aqua Jet for 9 turns while Altaria's Fire Spin and Toxapex's Infestation killed it; Kingambit Iron Head twice into Feint).
  - **It loses by KOs not by stalling:** 19% of lost games it never scores a KO (0.0 in won games); games are short (5.7 turns lost, 6.5 won); Protect is 6.5% of moves in losses (3.0% in wins); repeated Protect 0.16 per lost game.
  - Switching is not the issue in these games: about 2.1-2.3 switches per game in both wins and losses (most are forced replacements).
- **Do the inputs built from logs equal the live inputs?** I tested this on the same positions: a Net2 plays engine battles (sampled, both seats) and each decision's live observation is kept; then the finished battle's spectator log (+ its open team sheets, as in a Bo3 replay) is read the way a human log is read, and the two observations of each decision are compared (`dbl_input_parity.py`; `input_parity_first_look.json`, `input_parity_after_fixes.json`). **They did not match, and the net's top choice differed on 64% of decisions** (60 battles, 1,605 decisions: top-1 agreement 35.9%, mean policy distance 0.42). Causes found, biggest first:
  1. **The foe's open team sheet was leaking into the training inputs.** The converter fed the log, including its `|showteam|` lines, to the session, and the encoder reads whatever is public record; so in training the net saw both teams' items, abilities and all four moves, which it never has in play (the engine and the Showdown bridge show nothing of the kind). Team preview was the worst hit (the 12.6% preview match of the first test was mostly this; the same measure is 8.4% with the sheet hidden). This alone explains much of the weak play. **Fixed:** the main observation is now built by a session that never sees the sheet; the sheet is a separate input (step 5).
  2. **Own stats and HP were wrong in the human inputs.** The converter gave the encoder percentage HP (max 100) and no stats for the player's own Pokemon, so the encoder used max HP 100 and zero stat points: own damage numbers and the incoming-damage fractions were off by up to 2x in the human data, not in play. **Fixed** (`human_convert.estimate_stats`): stats and absolute HP are estimated from the sheet's nature and base stats (32 points in the favoured attack, Speed 32/14/0 by nature, the rest into HP then Defence). The true stat points are not in any log, so this stays an estimate.
  3. Choice locks and Assault Vest are now rebuilt from the log (`disabled` flags) as the player's request would have had them. Other restrictions (Taunt, Encore, PP) are still not known to the converter.
  After 1 and 2 (sheet hidden in the human path, same legal mask on both sides) the top choice agrees on **71%** of decisions, mean policy distance 0.135 (100 battles, 2,655 decisions). What remains is mostly the estimate-vs-true own stats (replacing the rich/RISK/BENCH/LATER blocks with the live values lifts agreement to 75-76%), the memory inputs (74-75%) and PP fractions. I did not reach 100% and do not claim to.
  The engine also marks Fake Out as not selectable after the first turn on the field, so live masks are smaller than the human ones in 47% of decisions (mostly that); it does not change what a legal label is.
- **Bug in the *replay machinery* found on the way: see section 9.**

## 9. The Protect positions that did not reproduce (step 3)

**Cause:** a `Seat` built on a battle that is already under way (every replayed or forked position) starts its session with the log so far and only the *latest* request. A seat made at the start also saw the team-preview request, and the session keeps what it learned from it (own team size, the left-out Pokemon). So the replayed seat read a different observation from the original game's seat in 93% of positions and a different legal mask in 12% (684 positions, `random` play: obs differ 636, mask differ 84). The net's greedy choice on the replayed position then often was no longer Protect: 135 of 320 positions "did not reproduce".
**Fixed** in `dbl_playout.Seat` (it replays the preview request first, as the original was fed): mask differences 84 -> 0, observation differences 636 -> 474 (what is left is PP fractions and the Protect-chain value: the seat that saw every request keeps a different PP estimate), and **319 of 320 Protect positions reproduce now**.
**Did it affect the switch test and the training data? Yes for the test, no for the training data.** In the playouts every position's two seats were built that way, so the net acted on a slightly impoverished observation throughout (the same for the net's own choice and for every alternative, so the comparison is not biased in an obvious direction, but the numbers move). Training data (the human logs) never went through `Seat`. I re-ran stage 1 and the confirm step on the saved positions with the fix (`switch_test_v2_warm_seat.json`):

| | before (published) | after the fix |
|---|---|---|
| voluntary-switch positions: mean gain best - net | +1.5 [0.0, +3.1] | ~~+0.5 [-0.9, +2.0]~~ (wrong: the replay seat still had the event-index bug; see `2026-12-30-pikapro-input-parity.md`: **+3.1 [+1.6, +4.6]**) |
| share really better (net of the null control) | 21% | 17% |
| class A (opponent move will not hurt much) | +8.9 [+2.3, +16.9], n=21 | +7.4 [-1.3, +16.3], n=23 |
| class B (save a Pokemon for later) | -1.2 [-4.7, +2.1], n=119 | -1.7 [-4.6, +1.1], n=115 |
| A and B | +3.5, n=27 | +5.4 [+0.1, +11.7], n=28 |
| repeated Protect: best non-Protect - net | +5.9 [+4.4, +7.4], n=185 | ~~+2.7 [+1.4, +4.0]~~ (wrong, same bug; corrected re-run: **+5.0 [+3.8, +6.3], n=319**) |

So the switch result **weakens**: on average a better alternative to the net's choice is no longer distinguishable from 0, and class A no longer excludes 0 (small n). The repeated-Protect result stays positive but is about half the size. The switch-probability curve across checkpoints (25.4% at stage 1 down to 1.1% at the end) is recomputed on the replayed positions and differs a little from the published numbers (19.2% / 0.4%); the shape is the same. The earlier section 2 numbers are superseded by this table.

## 10. Reg M-D games, team sheets, the long run (steps 4-6)

**Download rules (step 4).** `replay.pokemonshowdown.com/robots.txt` returns 404 (no robots file); `pokemonshowdown.com/robots.txt` disallows only `/interstice`, `/forum/`, `/mediawiki/`; the site's rules page says nothing about bots, scraping or replays. So nothing published forbids it, and nothing grants permission either: I treat it as allowed-but-be-polite (one request per 4.0 s overall, a descriptive User-Agent, back-off on 429/5xx, a STOP file). Stop if the site operators object.
**Downloader** `human_download_regmd.py` (`list`, `get`, `status`): listing of `gen9championsvgc2026regmdbo3` (51 per request, resumable cursor), then the replays **highest rating first** (rated games only: 41% of Bo3 listings carry a rating), up to 10,000, saved atomically, resumable, `STOP` file. Each saved replay carries its best-of-3 set id (from the log's `bestof` line) and `ots`; the dataset builder hashes the **set** id for the train/validation/test split, so all games of a Bo3 set land on the same side (also for the VGC-Bench Bo3 logs). **Test on 50 games** (`work/human/regmd_bo3_test`): listing 13 pages / 663 listings in 52 s (4.0 s per request), 50 replays downloaded (rating 1,595 and up), 50/50 with an open team sheet, 50 distinct set ids parsed, resume works, all 50 convert to 1,116 decisions (ratings, forfeit flag, sheet present).
**Team sheets (step 5).** The net has a new input: the foe's 6 sheet rows (species, item, ability, 4 moves, as ids through the same embedding tables) and a known-flag (zeros + flag 0 when hidden). Stage (a) shows it in a random half of the training samples, so one net plays both ways. The dataset gets the sheet from a second session that is fed the `|showteam|` lines; the main observation comes from a session that never sees them (section 8, cause 1). In play and in the main test the sheet is hidden (the default of `Actor`, the bridge and the evaluators). Result of the 25-minute test: **sheet shown vs hidden changes the held-out match by 0.0 points** (24.66 vs 24.70). So in 25 minutes the net has not learned to use the sheet; this is not evidence that it is useless (see the long-run table).
**Long run trainer (step 6)** `human_train_a2.py`: phase 1 = all VGC-Bench games, phase 2 = Reg M-D Bo3 (75%) mixed with VGC-Bench (25%) from the best phase-1 checkpoint at lr 1.5e-4; samples drawn with probability 0.3 + 0.7 x clip((rating - 1000)/500, 0, 1) (unknown 0.5), nothing dropped; no value target from forfeited games (policy still imitated); set-hash split (test %20==0, validation ==1); validation every 4 minutes (sheet hidden), lr halved after 2 and 3 evaluations without a gain of 0.05 points, phase ends after 4; best checkpoint per phase kept; STOP file; the same command resumes; phase 2 converts whatever replays are on disk when it starts (so the download can run alongside phase 1).

## 11. Measured: the 25-minute test, speed

Phase 1 only, the corrected inputs (`stage_a2_test`, 24.8 minutes of training, 25,000 steps of 1,024, no early stop reached; the CPU was shared with the 11-worker re-run of the switch test, so speed is if anything pessimistic):
- **Speed: 16.8 steps/s = about 17,000 decisions/s: one pass over the 1.55 M training decisions takes about 90 s.** Loading the data takes about 40 s and about 31 GB of RAM (the size of the dataset on disk).
- Held-out (87,111 decisions; new split, so **not comparable decision for decision with the 25.7% of the first test**):

| | stage (a), 25 min, sheet hidden | sheet shown | most-common baseline |
|---|---|---|---|
| whole turn | 24.7% | 24.7% | 18.7% |
| slot | 26.6% | 26.6% | 18.1% |
| team preview | 8.4% | 8.4% | 4.1% |
| opponent's move | 14.9% | 15.0% | 11.2% |
| switch rate: humans / net greedy / net probability mass | 13.6% / 14.6% / 16.5% | 14.2% / 16.4% | |
| switch recall / precision | 34.7% / 32.5% | 33.9% / 32.6% | |

- **Against simple_heuristics** (100 unseen pairs, 8 games, same seeds): this net **19.2% [17.1, 21.6]** against **16.6% [14.4, 18.9]** for the first 26-minute net: paired difference **+2.6 [+0.3, +5.1] points** (`net2_paired_vs_heuristics.py`). Better, small, and still far below the overnight net's 42.1% (which was trained by self-play against this opponent).
- I did not run this net against our bot.

## 12. Pass rules for the long stage (a) run (step 7), fixed before it starts

Test set for everything below: the same 100 unseen (hourly) team pairs; sheet hidden unless a row says shown.
1. **Against simple_heuristics** (100 pairs x 8 games, `net2_paired_vs_heuristics.py FIRST.pt NEW.pt`, paired by pair): the new net must beat the 26-minute net's **17.0%** (16.6% in the paired run on the same seeds) with the **lower end of the 95% CI of the paired difference above 0**. For orientation only, it should also beat the 25-minute corrected test (19.2%) point-wise; failing that is not a fail by itself but is reported.
2. **Held-out table** (written by the trainer to `heldout_metrics.json` at the end): whole turn, team preview, opponent's move, switch rate next to the humans', with the **sheet shown and hidden**, on the VGC-Bench test games and on the Reg M-D test sets. Reported whatever the numbers are, with the baseline next to each.
3. **Against our bot**: the same 800 games on unseen teams as before (commands below), sheet hidden: report with the paired difference to the overnight net (25.8% [22.0, 29.5]) and to the earlier stage (a). No pass threshold is set for this row (stage (a) is imitation, not an opponent-beater); it is the number stage (b) has to beat.
4. **Guards:** no invalid choice, fallback or failed game in the bot evaluation; the opponent-move head above the baseline by at least 3 points on held-out games; friendly fire (damaging moves at its own partner) reported from `dbl_loss_review.py` (the first net: 5.9% of moves in losses).
5. **Stage (b) rules unchanged** (section 6), but it starts from the new stage (a) net (`--init .../stage_a2/stage_a.pt`) and is compared with it.
If rule 1 fails, stage (a) is not "properly trained" yet and stage (b) does not start; the next suspects are the remaining input mismatch (section 8: own stats) and the friendly-fire habit.

## 13. Commands and expected time (from the repo root; each in its own PowerShell window or block)

Measured: the downloader makes 1 request per 4.0 s (50 replays in 200 s; 663 listings in 13 requests). Estimates are marked.
1. **Listing** (14 days of Bo3 is about 52,000 listings = about 1,020 requests): ~68 min (estimate from the measured rate).

    powershell -NoProfile -ExecutionPolicy Bypass -Command "vendor\pikapro\venv\Scripts\python.exe -u teamfinder\scripts\pikapro\human_download_regmd.py list --dir vendor\pikapro\work\human\regmd_bo3 --days 14"

2. **Download** the 10,000 highest-rated (needs the listing; a partial listing also works): 10,000 x 4 s = **11.1 h** (measured rate; the number of rated games in 14 days, about 21,000 by my estimate, is enough).

    powershell -NoProfile -ExecutionPolicy Bypass -Command "vendor\pikapro\venv\Scripts\python.exe -u teamfinder\scripts\pikapro\human_download_regmd.py get --dir vendor\pikapro\work\human\regmd_bo3 --max 10000"

   Stop: create the empty file `vendor\pikapro\work\human\regmd_bo3\STOP`, or Ctrl+C. Resume: delete STOP and run the same command. Progress: the same script with `status` instead of `get`.
3. **Training** (the VGC-Bench dataset `ds_v2` already exists; about 31 GB of RAM, the GPU). Phase 1 can run while the download goes on. Expected: phase 1 about 1 to 2.5 h (my estimate: the curve was still rising slowly at 25 minutes and the stop needs 4 evaluations without gain, each 4 minutes), phase 2 (about 6-8k games of about 20 decisions per player, passes take seconds) 15 to 40 min: **plan 1.5 to 3.5 h**.

    powershell -NoProfile -ExecutionPolicy Bypass -Command "$env:PIKAPRO_USAGE='vendor\pikapro\work\usage\doubles_md_usage.txt'; $env:OMP_NUM_THREADS='4'; vendor\pikapro\venv\Scripts\python.exe -u teamfinder\scripts\pikapro\human_train_a2.py --phase1 vendor\pikapro\work\human\ds_v2 --md-replays vendor\pikapro\work\human\regmd_bo3\replays --md-dir vendor\pikapro\work\human\ds_md --out vendor\pikapro\work\stage_a2"

   If you start it before the download is far along, phase 2 trains on what is on disk at that moment. To train phase 2 later on more games, let it finish (or press STOP after phase 1), wait for the download, then run the same command again: a finished phase is skipped and phase 2 converts the new replays first. Stop: create `vendor\pikapro\work\stage_a2\STOP`. Resume: the same command (state in `stage_a2\state.pt`). Outputs: `stage_a2\stage_a.pt` (final), `best_p1.pt`, `best_p2.pt`, `last.pt`, `heldout_metrics.json`.
4. **Pass-rule checks** (Showdown server running for the bot games; the first command is the paired heuristics test):

    powershell -NoProfile -ExecutionPolicy Bypass -Command "$env:PIKAPRO_USAGE='vendor\pikapro\work\usage\doubles_md_usage.txt'; vendor\pikapro\venv\Scripts\python.exe teamfinder\scripts\pikapro\net2_paired_vs_heuristics.py vendor\pikapro\work\stage_a\stage_a.pt vendor\pikapro\work\stage_a2\stage_a.pt"

    powershell -NoProfile -ExecutionPolicy Bypass -Command "teamfinder\.venv\Scripts\python.exe -u teamfinder\scripts\pikapro\dbl_eval.py --checkpoint vendor\pikapro\work\stage_a2\stage_a.pt --pair-set hourly --pairs 100 --games 2 --jobs 8 --out vendor\pikapro\work\stage_a2\bot_unseen.json"

**Known limits:** the human games are Reg M-A/M-B (and Reg M-D Bo3 once downloaded) at median ratings around 1,150; stage (a) will not be a strong player; own stats are an estimate in the human inputs and exact in play; the first stage (a) net's results are no longer the baseline for input parity because its training inputs leaked the foe sheet.
