# Why the temperature run stopped, why the teacher failed, and an open-sheet lookahead (2027-01-01)

Branch `feature/pikapro-human-start`, main folder. No run over 15 minutes, no final-test teams, all checkpoints kept. Data: `results/data/2027-01-01-ots/`.

## 1. Why the temperature-0.5 run stopped at 2 hours

**Only the switch condition failed. The win-rate condition passed.** At 2.0 h the paired gain over Net 2 on validation teams was +12.9 [+9.7, +16.0] (hourly teams +13.9 [+10.4, +17.5]).
The hourly voluntary switches were 0.258 per game, below the 0.3 floor I had added to the stop check. The "[-100.0, +16.0]" in `STOPPED.txt` is not a CI: the code overwrote the lower end with a
sentinel (-1.0) to force the stop. Fixed (the real CI is printed, a separate flag carries the switch failure); `failed_2h_check.json` keeps the true numbers.

| check (train time) | run | hourly vs heuristics (paired vs Net 2) | validation (paired vs Net 2) | vs our bot | distance to Net 2 (klHuman) | human-match | switches/game | repeated Protect |
|---|---|---|---|---|---|---|---|---|
| 60 min | temp 0.5 | 32.5% (+12.2 [+8.8, +15.5]) | 33.0% (+7.6 [+4.9, +10.3]) | 16.0% [11.8, 20.5] | 1.30 | 0.31 | 0.35 | 20.9% |
| 60 min | arm B (no pull, temp 1) | 31.8% (+9.3 [+6.9, +11.6]) | 36.3% (+11.0 [+7.8, +14.3]) | 15.8% [11.5, 20.2] | 1.13 | 0.28 | 0.05 | 25.7% |
| 60 min | arm A (pull 0.2) | 26.1% (+3.5) | 30.4% (+5.0) | 14.0% [10.2, 18.0] | 0.14 | 0.54 | 0.54 | 33.1% |
| 120 min | temp 0.5 | 34.3% (+13.9 [+10.4, +17.5]) | 38.3% (+12.9 [+9.7, +16.0]) | 21.0% [16.5, 25.8] | 1.62 | 0.27 | 0.26 | 16.5% |
| 120 min | arm B | 39.0% (+16.4 [+13.1, +19.7]) | 42.2% (+16.8 [+13.3, +20.2]) | 20.0% [15.8, 24.5] | 1.50 | 0.26 | 0.05 | 16.1% |
| 120 min | arm A | 28.6% (+6.1) | 32.7% (+7.3) | 13.8% [10.0, 17.8] | 0.16 | 0.52 | 0.44 | 29.3% |

Paired temp minus arm B (same team pairs): hour 1 validation −3.4 [−6.1, −0.5], hourly +0.7 [−2.7, +3.9]; **hour 2 validation −3.9 [−6.6, −1.1], hourly −4.7 [−8.1, −1.4]**. Against our bot the two are equal (21.0 vs 20.0; 400 games each, noisy).
Net 2 was 25.4% validation; the 14-minute test had shown switch mass 23% at update 200 (0.70 switches per game).

**Slower, or worse?** Neither a clean "slower" nor a clean "worse". In hour 1 it kept pace with arm B on the hourly teams and was 3 points behind on validation; in hour 2 arm B kept gaining (+5 on hourly) while the
tempered run gained +2, so it is slower on the win rate. It did not stay closer to Net 2 (klHuman 1.62 vs 1.50, more distant, and the human-match 0.27 is the same), and **its switching still decayed**: 0.70 (14 min) → 0.35 (60) → 0.26 (120) per game, about halving per hour,
so temperature delayed the loss of switching, it did not stop it. The habit it keeps costs about 4 points against heuristics and buys nothing against our bot. The part-1 reason to expect a different result from more self-play: none.
The search in part 3 switches 1.04 times per game and wins +19 points, which is direct evidence that switching pays when consequences can be simulated; PPO against these opponents never gets that credit.

## 2. Why the teacher failed: label count, from the saved labels only

Labels from the pilot (79,306; 75,430 used after holding out 5% of shards as the epoch chooser; held-out set: 8,647 labels on the unseen hourly teams). Constant lr 5e-5, early stopping (patience 6), each run 0.4–1.9 min.
Agreement = the student's greedy choice equals the search's top-scored candidate. "Clear" = the best candidate leads the second by at least the gap in return units. (`dbl_teacher_scale_b.py`, `scale.json`)

| train labels | best epoch | held-out KL to target | held-out value loss | agreement, all | clear, gap ≥0.1 (n=2,491) | gap ≥0.2 (n=1,112) | gap ≥0.4 (n=264) |
|---|---|---|---|---|---|---|---|
| winner (no training) | | 1.838 | 0.236 | 17.5% | 13.4% | 13.5% | 15.5% |
| 10,258 | 24 | 1.156 | 0.167 | 17.7% | 15.6% | 15.7% | 14.4% |
| 20,204 | 19 | 1.082 | 0.166 | 17.7% | 15.9% | 15.6% | 14.0% |
| 40,061 | 17 | 1.012 | 0.166 | 17.8% | 16.3% | 15.6% | 12.9% |
| 75,430 | 17 | 0.958 | 0.166 | 18.5% | 17.1% | 17.4% | 16.7% |

Reading: the value head is learned completely from 10,000 labels (0.236 → 0.166, flat). The policy target's KL falls about 0.07, 0.07, 0.05 per doubling; agreement rises 0.8 points over an 8x increase. With 8 candidates, chance agreement is about 12–17%, so **the winner agrees
with the search's clearly best move at chance level** (13.5%), and the student reaches 17.4%. More labels would help slowly: extrapolating about 0.05 of KL per doubling, 10x more labels (about 790,000, 7.5 h of GPU generation at about 105,000 labels per hour) would be worth roughly +2 points of agreement,
not the +10 the rule asked for. It is not worth the hours. The search's choices are not a function the student can read off its inputs at this scale: they come from simulating the turn exactly (damage, speed order, KOs), which the net has to learn from one pick per position.
That is also why the fair search in part 3 (no leak) is as strong as the leaky one: hidden information was not what the students failed to learn.

## 3. Open-team-sheet lookahead

**What an official sheet shows** (official VGC rules and the generators that implement them): species (and forme), ability, held item, the four moves (and a Tera type in Scarlet/Violet; not in Champions sets). It does **not** show stat points/EVs, IVs, or the
brought four; the official rules do not list nature. This engine's Champions sheet (`Battle.open_team_sheets`) does include the nature (it follows Showdown's Champions output), so I treated **nature as hidden too** (the stricter reading). The opponent's choice this turn is never shown.

**Hidden information the existing search (`dbl_search_b.py`) could see, and what stays hidden under open sheets**

| in the fork (true state) | under open sheets |
|---|---|
| opponent's moves, items, abilities of all six | shown (stays visible) |
| which four are brought, and their order | hidden (only the leads and revealed back Pokemon are known) |
| stat points, IVs, nature (speed order, damage) | hidden |
| exact hit points (the log shows percentages for the foe) | hidden |
| the opponent's true choice this turn | hidden (the old search only replayed opponent policies, not the real choice) |
| the real random seed and the past damage rolls | hidden |
| the opponent's private view used by the reply net (Ws) | the reply model is a model, measured at about 1.5 points (earlier note) |

**What had to be built, what the engine has.** The engine can only make a battle from two team texts and a seed and then accept choices; it has no call to set or resample hidden state in a running battle (no `redeterminize`).
It has `fork(seed)` (new rolls), `log(side)` (a player's view), `open_team_sheets()`, and replays cost about 0.1–0.2 ms each. A full belief needs (a) a hidden-state sampler, (b) conditioning on the public log, (c) the opponent's past choices.
A real implementation in the Rust engine (set hit points and stats on a live battle) is about 2–3 days. The small version built here (about 250 lines, `dbl_ots_search_b.py`, 1 day) is a **particle filter by replay**:
a particle is the opponent's team with stat points/nature drawn from the pool's spreads for each species, plus a bring order, plus a seed chain; every turn it is advanced with fresh seeds and the real choices, and kept only if the events our side saw are identical
(hit points shown may differ by up to 10 percentage points, since identical percentages are accepted about 1 in 5,000 replays); unseen Pokemon are re-drawn each turn and the particle rebuilt with the same seed chain (kept only if the log is identical), which keeps the back line diverse.
64 particles; 8 worlds are sampled per decision; candidates are the net's top 4 plus its 2 likeliest switches; each is scored by the winner's value head at its next decision; the reply model is the winner sampling (Ws).

**Known residual leaks / weaknesses:** (1) the opponent's past submitted choices are replayed as text, so a choice that did not execute (flinch, full paralysis, sleep) is known; (2) the 10-point tolerance makes the belief blunter than a
human's damage inference (which makes the search less informed, not more); (3) the belief dies (no particle explains a turn) in 175 of 800 games; those decisions fall back to the plain net (11% of move decisions).

**Validity test (rule 1).** 40 constructed pairs of worlds with the identical public log but different hidden information (all opponent spreads/natures re-drawn from the prior, and two unrevealed Pokemon swapped so the back line differs), same seeds:
**identical joint action and identical scores in 40 of 40 (39 searched, 1 had no search)**. Negative control (the same search given each world's true stat points as its prior): identical in only 2 of 40, so the test can fail.

**Games (rule 3): OTS lookahead vs the plain winner, vs simple_heuristics, 100 unseen "hourly" pairs, both team orders, 4 games each (800 games per arm, same battle seeds).**

| | win rate | paired (by pair) |
|---|---|---|
| OTS lookahead | 63.0% [59.5, 66.5] | |
| plain winner | 43.6% [40.0, 47.3] | |
| difference | | **+19.4 [+15.5, +23.4]** |

Voluntary switches per game: 1.04 (plain 0.05; humans 1.32). The search changed the net's choice in 76% of the searched decisions. 4,599 of 5,181 move decisions were searched (89%; rule 2 needs 70%). 0 errors.
Speed: 1.5 s per searched decision with 22 workers sharing one GPU; 385 s for 800 search games = **about 7,500 games per hour** (10.6 worker-seconds per game); the plain net does about 115,000 games per hour.
**Pass rule: rule 1 passed, rule 2 passed (89%), rule 3 passed (+19.4), rule 4 passed (1.5 s < 3 s): PASSED.** The leaky search (true hidden state, earlier) was +19 to +20.5 on the validation pairs: the fair one is not smaller, so the hidden state was not what made the search strong.

**Caveats that matter more than the headline:**
- It was tested only against the engine's `simple_heuristics`. Our bot runs on a Showdown server: the search needs an engine battle, which a server game does not give, and the opponent's choices would have to be rebuilt from the log (not built). **There is no number against our bot.** The plain winner is 26% vs our bot and 43% vs the heuristics, so the gain may shrink a lot.
- **How much could come from sheet knowledge:** the plain net never sees the opponent's sheet (it was not trained with one) while the search's worlds have the opponent's real moves, items and abilities, so part of +19.4 may be information the bot and the plain net do not use.
  Our bot and simple_heuristics do not read sheets either, so this is an advantage over them, legitimate at an official event, but it is not lookahead skill. This pilot cannot separate the two; I have no sheet-blind search to compare with (it would need a prior over sets).
- The reply model is the winner sampling (not the heuristics), so the search does not know the opponent's policy.

**Cost to compare 4 teams** (binomial, 5-point resolution for all 6 pairwise comparisons at 80% power, Bonferroni): about 2,400 games per team, **about 9,700 games**, i.e. about 1.3 h of the lookahead on this machine (about 5–10 min with the plain net). Only valid against opponents the engine can play (simple_heuristics or nets).

## 4. Recommendation (one next step)

**Test the open-sheet lookahead against our bot**, because every gain so far is against a weaker opponent and the one open question that decides whether the search is a usable pilot is whether it survives a real bot.
Build: a Showdown-bridge pilot that runs the particle filter in-process. It needs the opponent's choice texts rebuilt from the Showdown log (move name to slot and target, switch species to bring position, mega flag) and our own choices in engine syntax. About 1 day, plus 15 minutes of debugging per 100 games.
Not more teacher labels (part 2) and not another self-play change (part 1).

Pass rule (written now, before any run): on the 100 unseen hourly pairs, both orientations, 4 games each against our bot, the OTS lookahead must beat the plain winner's rate (25.8% measured for the overnight net; re-measure the winner in the same run) by at least **+5.0 points with the lower end of the paired CI above 0**, with belief alive at ≥ 70% of decisions and the invariance test passing on the bridge version.
If it passes, the next run is label generation with this fair search for a student (the teacher pilot failed because labels were not learnable at 79,000, so it would need the 10x labels and is not recommended unless the lookahead itself is the product).
No long run is set up: this step needs a build first.

## Files
`dbl_ots_search_b.py` (search, belief, invariance test, games), `dbl_teacher_scale_b.py`, rollouts accept several sampled worlds (`bases`), the stop-check display fix in `train_doubles_b.py`, probes `replay_probe.py`, `tol_probe.py` (acceptance of replays: exact 0–1 in 200 at random seeds, 10-point tolerance 1–3% per turn).
Pass rule file: `2027-01-01-pikapro-ots-prereg.md` (committed before any game).
