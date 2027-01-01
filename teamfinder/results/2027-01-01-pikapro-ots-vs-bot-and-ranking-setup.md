# Open-sheet lookahead: lost beliefs fixed, Showdown version, ranking check and overnight run set up (2027-01-01)

Branch `feature/pikapro-human-start`. Pass rules were written before any game: `2027-01-01-pikapro-ots-prereg.md` (vs our bot) and
`2027-01-01-pikapro-lab-ranking-prereg.md` (ranking). **No pass/fail result yet: the bot comparison and the ranking are the overnight run.**
Everything below is a pipeline check on small samples, not evidence.

## 1. Why the belief was lost, and what changed
175 of 800 games (22%) lost the belief in the first version. Debug dumps of the failing updates (true log vs the particle's log) showed:
- the particles were compared with logs built from our *true* opponent choice texts; the new version derives the opponent's choices only from the **public log** (no leak), with a random legal move for slots that did nothing visible;
- particles lost diversity in the back line: unseen Pokémon are now re-drawn after every update (kept only if the log is identical), and revealed Pokémon get Metropolis-style stat-spread moves, accepted only if the whole public log is still reproduced (hit points within 10 points);
- the belief is now updated at **every** move decision (one-turn updates match far more easily than several turns);
- Showdown-only bugs: the side index must match the real game (event order differs when we are p2), trainer names in `-sidestart` lines differ between Showdown and the engine (normalized now), Helping Hand / self / no-position targets produced invalid derived choices, and an invalid choice that Showdown asks again was recorded twice.

Engine vs `simple_heuristics`, final code, 50 pairs x 4 games: lookahead 65.5% [59.0, 72.0], plain 44.5% [38.0, 51.5], paired **+21.0 [+12.5, +29.0]**; belief alive at **94.6%** of move decisions (was 89%); games that lost the belief 21/200 (was 175/800); 2.2 s per searched decision.
Invariance test on the final code: **40/40 identical, 37 searched** (3 lost the belief at once), leak control (true spreads as the prior) identical in 4/40. The test covers the engine path with us as side 0; the Showdown path (us as p1 or p2) uses the same code with the side index as a parameter and is checked by the alive share only.

## 2. Showdown version (against our bot)
`dbl_bridge_ots.py` (pilot in the net bridge) and `dbl_eval.py --search ots|plain`. 48-game smoke test (12 pairs): belief alive at 92.6% of move decisions (400/432), 9 of 48 games lost it, 0 choice errors; 27/48 wins (56%, meaningless at this size). Rule for the run: +5.0 points over the plain winner, lower paired CI end above 0, belief alive >= 70%, invariance passing (40/40, above). The plain winner's win rate vs our bot, and whether it is above 50%, is reported by the run.

## 3. Ranking check: what can and cannot run
Sheets found in the repo: **2 of 10** (Dec 11 Zoroark; Island 2 Cryogonal). Missing (the user must paste; no set was guessed): Fire/Water/Grass team 1 Hydrapple+Sneasler, Team 2 Mega Feraligatr, Dragon Cheer, Clean Break, Team 1 Corviknight, Skarmory+Garchomp, Team 3 Mega Charizard X, Skarmory+Clefable.
All 12 lab opponents and both available teams build in the engine, with no unrunnable move. With fewer than 8 teams the order criterion A is **not judged** (B is reported). Caveat: 6 of the 12 lab opponents are the lab-md-gap copy's per-member *guessed* sets (37 of 72 sets guessed); the user may replace them.
Smoke test (24 + 24 + 240 games, two teams): lookahead-on-both-sides belief alive 71% on lab opponents (lower than vs the pool: guessed/real spreads outside the prior). Levels are ignored by the rule.

## 4. Overnight run
`scripts/pikapro/overnight_b.py` (start / estimate / status / report, STOP file, resumable). Measured speeds (games/h): lookahead on both sides 1,700; lookahead one side vs bot about 1,900; plain vs bot about 4,000; our bot on both sides about 30,000 (240 games in 20 s). Quick test of the whole sequence including stop and resume passed (stopped while `rank_ots` ran, restarted, all 5 stages finished, report printed). Games per matchup are cut first to fit `--hours-max 9`; with 2 teams the estimate is about 4.3 h, with 10 teams about 9 h (ranking games cut to fit).
