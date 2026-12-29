# pikapro doubles, rich inputs, 8-hour overnight run (2026-12-28)

Run: `run_rich_overnight.ps1` (rich observation, `--augment`, fresh weights, cosine LR over 8 h, bot check every 30 training minutes). It was **not resumed**, no further run was started, the final-test teams were not touched.
Data: `teamfinder/results/data/2026-12-28-overnight/`. Scripts: `dbl_rich_overnight_curve.py`, `dbl_rich_vs_bot.py`, `dbl_rich_habits.py`, `dbl_rich_switch_prob.py`, `dbl_rich_losses.py`.

## Verdict (pre-registered success rule)

Success was: paired CI of (overnight - A) against our bot on the 800 unseen-pair games has a lower end above 0. **It fails: +3.2 [-1.2, +7.8].** Recommendation: shelve self-play on this recipe (section 5).

## 1. Curve

Stopped by the 8 h training cap (5.14 M games, 5,310 updates, 16 checks). Neither the plateau rule (armed from check 10) nor the entropy floor (0.4; entropy fell 1.5 -> about 1.1-1.3) nor a non-finite loss fired. The wall clock shows a ~10 h gap between checks 10 and 11 (06:56 -> 16:56): the training-minute counter is continuous across it (30 min per check on both sides), so the machine was presumably suspended; I did not check why.

Unseen = 100 pairs vs simple_heuristics (40 games/pair); train = 100 training pairs; vs bot = 100 pairs, 400 games per check (noisy: +-5 points).

| check | train min | unseen heur | 3-check | train heur | 3-check | vs our bot (400 g) | 3-check |
|---|---|---|---|---|---|---|---|
| 1 | 30 | 26.9 | | 26.7 | | 13.2 | |
| 2 | 60 | 32.0 | | 33.8 | | 20.0 | |
| 3 | 90 | 31.0 | 30.0 | 32.9 | 31.1 | 19.8 | 17.7 |
| 4 | 120 | 35.5 | 32.8 | 36.9 | 34.5 | 18.8 | 19.5 |
| 5 | 150 | 35.6 | 34.0 | 38.1 | 36.0 | 20.2 | 19.6 |
| 6 | 180 | 35.0 | 35.4 | 36.5 | 37.2 | 20.2 | 19.8 |
| 7 | 210 | 37.4 | 36.0 | 37.1 | 37.2 | 23.5 | 21.3 |
| 8 | 240 | 37.0 | 36.5 | 37.3 | 37.0 | 20.0 | 21.2 |
| 9 | 270 | 37.1 | 37.2 | 39.4 | 37.9 | 24.8 | 22.8 |
| 10 | 300 | 38.4 | 37.5 | 39.0 | 38.6 | 21.5 | 22.1 |
| 11 | 330 | 39.5 | 38.4 | 39.4 | 39.3 | 22.5 | 22.9 |
| 12 | 360 | 39.9 | 39.3 | 41.6 | 40.0 | 26.5 | 23.5 |
| 13 | 390 | 40.7 | 40.1 | 41.3 | 40.8 | 20.8 | 23.2 |
| 14 | 420 | 41.7 | 40.8 | 42.5 | 41.8 | 25.2 | 24.2 |
| 15 | 450 | 41.6 | 41.3 | 44.0 | 42.6 | 26.8 | 24.2 |
| 16 | 480 | 42.1 | 41.8 | 46.6 | 44.3 | 26.2 | 26.1 |

Still improving beyond the noise at the end? CIs resample the 100 pairs (paired across checks).

| metric | slope, last 6 checks (points/check) | slope, last 4 | last 3 minus previous 3 |
|---|---|---|---|
| unseen vs heuristics | +0.55 [+0.12, +0.98] | +0.41 [-0.20, +1.04] | +1.76 [+0.32, +3.18] |
| train vs heuristics | +1.26 [+0.73, +1.79] | +1.74 [+0.99, +2.50] | +3.57 [+1.89, +5.27] |
| vs our bot (400-game checks) | +0.69 [-0.40, +1.74] | +1.80 [+0.15, +3.42] | +2.83 [-0.83, +6.42] |

Yes on the heuristic metric, slowly (the cosine LR was near its floor, and the last-4 slope on unseen teams is not distinguishable from 0); train-team play is climbing faster than unseen-team play, so the train-unseen gap opened (4.5 points at the end, was -0.6 for C). Against our bot the trend is within the noise (last 3 checks 26.1%; the last-4 slope excludes 0 but the last-6 and last-8 slopes do not), and the 800-game final (25.8%) agrees with the last 3 checks.

## 2. Against our bot, same 800 games as A, B, C (100 unseen pairs, 2 games/orientation/pair; CIs resample pairs)

| | A (2 h) | B (2 h, augment) | C (2 h, rich) | **overnight (8 h, rich)** |
|---|---|---|---|---|
| unseen teams | 22.5 [18.6, 26.6] | 12.5 [10.1, 15.1] | 19.0 [15.6, 22.5] | **25.8 [22.0, 29.5]** (206/800) |
| training teams | 36.0 [31.5, 40.5] | 16.9 [13.0, 20.9] | 24.6 [20.5, 28.7] | **27.6 [23.8, 31.5]** (221/800) |

Paired differences (by pair):

| | unseen | training |
|---|---|---|
| overnight - A | **+3.2 [-1.2, +7.8]** (fails the rule) | -8.4 [-13.6, -3.1] |
| overnight - C | +6.8 [+2.4, +11.2] | +3.0 [-1.2, +7.1] |
| overnight - B | +13.2 [+9.8, +16.8] | +10.8 [+6.1, +15.2] |

No failed jobs. Two replicate 800-game runs (with the switch logging on, below) gave 26.1% (overnight) and 18.4% (C), consistent with these. A learns the training teams far better than the overnight net (36.0 vs 27.6); on unseen teams the overnight net is nominally ahead but not significantly.

## 3. Habits, overnight vs C (800 games each against our bot, 100 unseen pairs; bootstrap over games)

| per game | C | overnight | overnight - C |
|---|---|---|---|
| voluntary switches | 0.001 | 0.003 | +0.001 [-0.003, +0.006] (our bot: 0.69) |
| moves into an immune target | 0.477 (5.04 per 100 moves) | 0.388 (3.96 per 100) | -0.090 [-0.200, +0.016] |
| failed Protects | 0.330 | 0.185 | -0.145 [-0.209, -0.083] |
| brings exactly slots 0-3 (share; 6.7% if choice were uniform) | 0.231 | 0.138 | -0.094 [-0.131, -0.057] |
| leads with slots 0 and 1 | 0.090 | 0.145 | +0.055 [+0.024, +0.086] |
| moves into a Protected target | 1.400 | 1.690 | +0.290 [+0.095, +0.485] |
| Protect uses | 1.653 | 1.462 | -0.190 [-0.371, -0.008] |

Brought-slot frequency (slots 0..5; flat = position-free): overnight 0.77 0.72 0.66 0.73 0.49 0.52 (max - min 0.27; C 0.39, B 0.47, A 0.47). Failed Protects and slot bias improved; immune-target moves improved but not significantly; switching did not change, and attacks into Protected targets got worse.

**Switches** (`dbl_rich_switch_prob.py`, logged in a separate 800-game replicate through the Showdown path, 5,476 / 5,611 decisions after excluding forced replacements):

| | C | overnight |
|---|---|---|
| decisions with a voluntary switch legal | 49.6% [48.3, 50.9] | 49.9% [48.6, 51.2] |
| net's mean probability on switching, when legal | 0.63% [0.56, 0.71] | 0.44% [0.31, 0.59] |
| median probability | 0.15% | 0.002% |
| decisions with p(switch) above 10% | 1.4% | 1.0% |
| greedy picks a switch | 0 of 2,782 | 3 of 2,733 |

(About 28% of the jointly legal choices contain a switch, so a policy indifferent to switching would give them 28%.) A switch is legal in about half of the decisions and the net gives it under 1% on average; training did not teach it to switch, and 8 h made it slightly less likely to, not more. Caveat: the log records the mask the Showdown bridge builds; the 49.9% includes states where switching is legal but pointless.

## 4. Ten losses on unseen teams (random sample, seed 9001, of 594 losses; `data/2026-12-28-overnight/losses_10.txt` has the turn-by-turn digests)

This is my reading of the logs, not a measured cause; `mistake` is a judgement of what looked wrong. Turn = when the Pokemon-alive count first went against the net for good.

| game | got away | mistake behind it |
|---|---|---|
| 1231107 | T2 | Fake Out flinch on T1, then it attacked Sinistcha instead of Sneasler (52%, Close Combat); lost Kommo-o T2, and then used Protect twice (T3, T4) while Sneasler sat at 11%/5% |
| 1231474 | T2, again T4 | T2 both attacks went into Delphox's Protect; T3-T4 both mons hit a 1% Scrafty that Detected, leaving Garchomp untouched |
| 1231411 | T1 | Garchomp used Protect while Delphox (unprotected) was KO'd by Mega Mawile's Sucker Punch on T1; later Politoed used Perish Song at 2v4. It fought back to 1v1 and lost the last race |
| 1231146 | T1 | Drampa Protected while Sylveon (the other lead) took a Iron Head KO; no attack from the lead pair on T1 against Mega Floette |
| 1231834 | T1 | lead KO'd on T1 by Fake Out + Ancient Power; later Aerodactyl used Tailwind at 1% instead of attacking |
| 1231408 | T2 | Sylveon used Detect in 5 of 5 turns (two of them failed because of the consecutive use) and never attacked; every replacement was double-targeted |
| 1231842 | T1 | Mawile Protected T1, T2, T3 (the third failed) while Torkoal died T1 and Azumarill was KO'd after a Belly Drum at 68% |
| 1231759 | T3 | ahead 4v3 after T1, then Farigiraf's Trick Room (T1) made Heatran (2%) and Porygon-Z move after the foes; it kept attacking instead of switching or protecting |
| 1231130 | T1 | Charizard Protected while Garchomp died to Mega Floette's Moonblast; at 1v2 Toxapex used Wide Guard three turns in a row against single-target moves |
| 1231427 | T2 | ahead 4v3, then lost both leads on T2 (Gliscor High Horsepower, Mega Charizard Heat Wave into Gholdengo); a lone Meowstic was put to sleep |

Patterns in these 10: in 6 games the game was decided by the end of turn 2 (the lead was KO'd, usually after a Fake Out or a Mega attacker from our bot); in 4 of them one lead used Protect while the other lead, unprotected, was KO'd; in 3 the net used Protect/Detect/Wide Guard 3+ times in a row instead of attacking (Protect spam is the largest recurring habit; failed Protects are down but "Protects that blocked nothing" are not: 0.36 per game); in 2 it attacked into Protect on a nearly dead target; none of the 10 contained a voluntary switch.

## 5. Verdict and next step

**Shelve self-play on this recipe.** The rule asked for the lower end of (overnight - A) above 0; it is -1.2. Facts that decide it: 8 h of rich-input self-play reaches 25.8% [22.0, 29.5] against our bot on unseen teams, a nominal +3.2 over the 2-hour control A with a CI that includes 0, still 24 points below 50% (the upper end of the CI is 29.5%, 20 points below), and 8.4 points *below* A on training teams. The extra 6 hours roughly doubled the games and gave +6.8 over C, but the curve against the bot moves about 0.5-1 point per check inside the noise, so reaching 50% by this route is not plausible within any reasonable run. The habits that cost games (Protect spam, leaving a partner exposed, no switching) did not go away with 8 h of training, a hypothesis I did not test is that self-play opponents share these habits and so never punish them. I am not proposing a next run (you asked for one only if the rule passed). If you want a follow-up anyway, the one I would argue for is not more self-play: train against our bot / the heuristic opponent (or add them to the opponent pool), because that is the only opponent that punishes those habits.

Side effects of this task: `dbl_bridge_net.py` gained an opt-in `DBL_SWITCH_LOG` env switch (default behaviour unchanged); the vs-bot and habits scripts now include the overnight arm; I started one local Showdown server and stopped it by PID; no driver or system settings were changed.
