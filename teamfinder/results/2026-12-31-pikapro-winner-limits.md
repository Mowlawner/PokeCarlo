# What limits the stage (b) winner? (2026-12-31)

Branch `feature/pikapro-human-start`. The winner is arm B of the pull test (no pull, beta 0), `vendor/pikapro/work/stage_b_ab/winner_best_val.pt` (check 5, update 4354). Raw data: `teamfinder/results/data/2026-12-31-winner-probe/`. Nothing was changed in defaults; no training run was longer than 14 minutes; the final-test teams were not loaded; all checkpoints are kept.

## 1. Final evaluation: NOT PASSED

Rule (unchanged): at least +5.0 points over the overnight net's 25.8% against our bot, lower end of the paired CI above 0.

| opponent | winner | overnight net | paired difference |
|---|---|---|---|
| our bot (100 hourly pairs, 800 games) | 26.4% [22.6, 30.1] | 25.8% [22.0, 29.5] | **+0.6 [-3.8, +4.9]** |
| simple_heuristics (100 hourly pairs, 8,000 games; winner on the text path, overnight net on the native env) | 42.5% [40.2, 44.8] | 42.3% [39.7, 44.8] | **+0.3 [-1.9, +2.5]** |

Against Net 2 (same code, 8,000 games) the winner is 42.6% vs 22.0%, paired +20.5 [+17.8, +23.2]: stage (b) clearly improved on its start, and then matched the overnight net, no more. Habits of the winner: 0.048 voluntary switches per game (Net 2 0.73, humans 1.32), repeated Protect 11% (Net 2 37%, humans 13.7%), partner single-target 0%.

## 2. Is not switching a mistake?

Method (`dbl_probe_b.py`, validation teams only): take a position from a game between two copies of the winner (330 positions, mean turn 2.8), score every legal switch with 16 rollouts, take the best one, then score it again with 64 **fresh** rollouts next to the net's own choice (also 64 fresh rollouts, so the comparison is unbiased by the choice). A null control (the net's choice scored twice on different rollouts) is about 0.

| pilot in the rollouts | best switch minus net's choice (points) | null control |
|---|---|---|
| winner, greedy, both seats (W) | **+7.1 [+3.4, +10.7]** | -0.2 [-0.8, +0.4] |
| winner as mover vs simple_heuristics (Wh) | **+13.7 [+10.1, +17.1]** | |
| Net 2 sampling, both seats (H) | **-3.2 [-4.6, -1.9]** | |

So a switch is better than what the net plays in a measurable share of positions **when the rest of the game is played by a competent greedy pilot**; with the weaker, sampled Net 2 pilot it is worse. The sign depends on who plays on. Repeated Protect: best non-Protect alternative +2.3 [+0.3, +4.4] (W), +4.8 [+3.7, +5.9] (H), +2.4 [+0.4, +4.5] (Wh): small but positive for every pilot.

The value head is wrong about switches: it implies a gain of -7.3 [-9.4, -5.2] where the rollouts say +7.1, and after the best alternative it is too low by 26 return units (v1 minus outcome -26.3 [-32.4, -20.2]; +2.5 after the net's own choice). The same was already true at 17 minutes of training (gain +12.4, value-implied -6.9) and at 1 hour (+11.6 / -12.5). The value head was never taught that post-switch states are good.

**Answer:** yes, in this sense: against a competent opponent or continuation, never switching leaves about 7 points on the table at the positions where a switch is the best move; against heuristics about 14. It is a limit, not a proven cause of the plateau (the share of positions where it applies is about a fifth to a third).

## 3. Why did switching die?

Voluntary-switch probability mass at legal positions on 40,000 decisions of Net 2 self-play (validation teams), per checkpoint:

| checkpoint | mass |
|---|---|
| Net 2 | 26.3% |
| failed pull run (beta 20 -> 2) | about 26%, flat |
| arm A (beta 0.2) | 23% at update 300, 21% at 1500 |
| arm B (beta 0) | 7.4% at 300, 5.2% at 3000, 2.6% at the end (greedy 1.2%) |
| 14-min control (beta 0, lam 0.95) | 19.9% at 100, 13.4% at 150, **10.1% at 200** |
| 14-min lam 1.0 | 19.8%, 14.4%, **11.5%** |
| 14-min 60% heuristics opponents | see below: **8.1% at 200** |

Evidence per hypothesis:

1. **0.1 KO-margin reward: against.** The KO-margin term is 4.2% of the reward variance; result and margin correlate 0.92; games with a voluntary switch had a better margin (+0.04 vs -0.15) and the same result. It does not push against switching.
2. **Discount/advantage: tested, not the cause.** gamma 0.99 and lambda 0.95 per decision keep 0.97 / 0.84 of the signal over three decisions, so the payoff is not hidden. The more specific version (GAE bootstraps from the biased critic of the post-switch state, which penalises switching) was tested directly by lam = 1.0 (Monte-Carlo advantages): pre-registered rule was mass at update 200 at least 1.5x the control and at least 12%; result 11.5% vs 10.1% (1.14x). **Failed.** Validation win rate vs heuristics 27.7% vs 27.6% (paired vs Net 2 +1.3 [-1.1, +3.8] vs +1.2 [-1.1, +3.4]).
3. **Switch probability too low to learn it: against.** About 225 switch decisions per update remained at the end, and the collapse took 17 minutes, so it is not an absence of samples; the habit is actively pushed down.
4. **Value wrong after switches: true (section 2) but not the mechanism.** Removing the bootstrapped term (lam 1.0) did not help; the baseline still enters, but an unbiased return does not need it to be right.
5. **Training opponents that do not punish staying in: tested, not supported.** Raising simple_heuristics to 60% of games (live 0.2, frozen 0.05, past 0.15, heuristics 0.6): rule same as above (at least 1.5x the control, at least 12%, win rate not more than 2 points below the control's 27.6%); result 8.1% at update 200, win rate 26.3% (-0.1 [-2.3, +2.2] vs Net 2). **Failed** (mass slightly lower, win rate inside the margin).

What fits all the data, as a hypothesis not a proven cause: **the training continuation is the sampled policy (entropy 2.8 at the start), and with a noisy pilot a switch is worth less (probe H: -3.2) while it is worth more with a sharp pilot (W: +7.1, Wh: +13.7).** The policy gradient is then right for the policy it samples from and wrong for the greedy policy that is played in the checks. This also matches the earlier finding that checks play the top choice while training samples. Entropy fell from 2.77 to 1.15 by the end of arm B, i.e. the training pilot did get sharper, but by then switching was gone and the policy had no mass left there.

Ranking (strongest evidence first):
1. **Sampled-policy training vs greedy-policy play (noisy continuation undervalues a switch):** consistent with the probe sign flip; not yet tested directly.
2. **Fast unconstrained collapse once the pull is removed** (arm B 7.4% at update 300): true, and any fix must work in the first 200 updates. It describes when, not why.
3. **Biased value after switches:** measured, early, and large, but not the mechanism (lam 1.0 failed).
4. **Opponent mix:** failed as a single change.
5. **Discount/advantage settings, switch probability too low, KO-margin reward:** against.

Caveat: the three 14-minute tests are single runs of 200 updates; arm B's decay happened over hours. The rules were fixed before each run.

**The one change to test first:** roll out training games with a lower sampling temperature (for example 0.5) so that the continuation after a switch resembles the greedy pilot that is evaluated. This needs a small code change in `stage_b_rollout.py` (temperature in the actor); I did not build it, because the ask was to find the limit, and I would pre-register the rule below.

**Follow-up (`2026-12-31-pikapro-temperature-and-teacher.md`): the temperature change was built and tested; it passed (switch mass 23.4% at update 200 vs 10.1% for the control).** Pre-registered rule for that 14-minute test: switch mass at update 200 at least 1.5x the control's 10.1% (so at least 15.1%), at least 12%, and validation win rate vs heuristics not more than 2 points below the control's 27.6%.

## 4. Team preview or play?

The net picks its four and its leads in one forward pass: the argmax over the 360 masked ordered picks (index 2209 + lexicographic rank among permutations of 4 from 6; first two lead). Inputs: its own six (exact sets), the foe's six species, zeroed memory. Agreement with our bot's pick (186 harvested orders): same four 4.8% (chance about 6.7%), same leads 4.8%, mean overlap 2.54 of 4 (chance about 2.67). Net top probability 0.48, entropy 1.94 nats.

Validation teams against our bot, 100 pairs, about 800 games each, paired:

| | win rate |
|---|---|
| net as it is | 28.2% [24.0, 32.5] |
| net with our bot's bring and leads forced (744 of 800 games forced, 0 illegal; the rest fell back to the net's pick because the bot's preview could not be harvested) | 18.3% [14.8, 22.0] |
| paired difference | **-10.0 [-14.5, -5.3]** |

Team preview is not the limiter: our bot's bring is worse for this net than its own bring, by 10 points. (Its pick looks unrelated to the bot's, which is not evidence the pick is good; it only says that forcing the bot's pick does not help.)

## 5. Looking ahead when playing

`dbl_search_b.py`: at each decision, take the net's top 4 joint actions plus the 2 best switches, roll one turn forward on a copy of the battle (`Battle.fork`), and score the result by the value head, over 3 or 4 plausible opponent replies. Played against simple_heuristics on 100 validation pairs (400 games), paired with the plain net.

**These are upper bounds, not a legitimate result.** The forks carry the true hidden state (the opponent's real sets, items and moves), so the search sees information a player does not have. The engine has `fork`, but no belief/hidden-information sampler and no way to load a state from a Showdown log, and our bot is only reachable through Showdown, so it cannot be tested legitimately against our bot at all. What is missing is the sampler over opponent sets consistent with what has been seen, and a state loader: a large build, so I did not start it.

| opponent-reply model | search | plain net | paired | switches/game search (plain) | decisions changed | s per searched decision |
|---|---|---|---|---|---|---|
| heuristics' own policy, 3 replies | 84.5% [80.8, 88.0] | 44.3% [40.0, 48.5] | +40.3 [+35.0, +45.8] | 1.49 (0.06) | 72% | 0.46 |
| winner sampling, 4 replies | 64.8% [60.5, 69.3] | 44.3% | +20.5 [+15.8, +25.5] | 1.01 (0.06) | 74% | 1.06 |

The value head, which gets the sign of a switch wrong in the rollout probe, is still useful as a one-turn scorer, but a gain this large with leaked information says mainly how much information the true state holds; the legitimate gain is unknown and smaller.

## 6. Verdict

**Fix the training, with the one change in section 3** (rollout temperature), tested first in 14 minutes with the rule above. Why not the other candidates:
- *Train the net on the search's choices:* blocked, because the search needs a hidden-information sampler that does not exist; targets from the leaked search would teach the net to use information it will not have.
- *Fix team preview:* not supported by the evidence (section 4).
- *A long run now:* not set up. The long-run plan I had drafted (lam 1.0 in the arm-B recipe) failed its own pre-registered rule, so I dropped it rather than start a run the evidence does not support. If the temperature test passes, set up the 8-hour arm-B recipe with that change and `--min-switches-at-stop-check 0.3` (option added to `train_doubles_b.py`), final rule unchanged (+5.0 over 25.8%, lower paired CI end above 0), for the user to start; expected wall time about 9.6 hours for 8 training hours plus checks.

What I do not know: whether the 14-minute switch mass predicts the 8-hour behaviour; whether the plateau at 25-28% against our bot is caused by switching at all (the probe says a gain exists in a fifth to a third of positions, not that it is the binding limit); and the legitimate size of the search gain.

## Files

New: `dbl_probe_b.py`, `dbl_probe_report.py`, `dbl_switch_death_b.py` (`--dirs`), `dbl_search_b.py`, `dbl_bring_compare.py`, `bring_harvest.py`, `stage_b_vs_overnight_heur.py`. Changed: `dbl_bridge_net.py` and `bridge_run.py` and `dbl_eval.py` (forced preview order), `stage_b_rollout.py` and `train_doubles_b.py` (`--gamma`, `--lam`, `--min-switches-at-stop-check`). Defaults unchanged. A Showdown server I started for the bot evaluations was stopped afterwards.
