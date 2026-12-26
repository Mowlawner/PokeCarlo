# Pikapro real run: final test of `final.pt` (update 25,005)

Protocol and addendum: `2026-12-25-pikapro-real-run-protocol.md`. Only the final checkpoint was tested, same team on both sides, sides swapped, bridge verified in `2026-12-25-pikapro-trial.md`.
Scripts (committed before the run): `export_final_teams.py`, `validate_final_teams.py`, `final_stats.py`. Raw numbers: `data/2026-12-26/pikapro-final-stats.txt`.

## Verdict: both success checks fail
CIs resample teams (each team's games pooled, 10,000 bootstrap resamples, seed 9001); the group statistic is the mean of the team win rates.

| group | teams | games | net win rate (mean of teams) | 95% CI, teams resampled | above 50%? |
|---|---|---|---|---|---|
| **Trained (our five)** | 5 | 1,000 | 60.5% | [42.4, 78.5] | **no** (point estimate above 50, but five teams are too few) |
| **Never trained (HO + real + I1T2)** | 135 | 936 | 13.7% | [9.6, 18.1] | **no** (clearly below) |
| generated held-out | 100 | 400 | 12.2% | [8.0, 17.0] | no |
| real pkmn teams | 34 | 136 | 18.4% | [8.8, 28.7] | no |
| I1T2 | 1 | 200 | 0.0% | Wilson over games [0.0, 1.9] | no |

Per trained team (200 games each): Takeout 132 (66.0%), I1T5 105 (52.5%), I2T3 185 (92.5%), I1T1 58 (29.0%), The Last in Line 125 (62.5%).
Counts: held-out 4 games per team (2 per direction), real 4 per team, I1T2 200. **pikapro rejected no team** (234 exported teams validated, none rejected); our Showdown side accepted all of them.
Bridge health over all 2,136 test games: 0 invalid, 0 unavailable, 0 fallbacks, 0 unfinished, 0 net-process failures. Our bot made 6 "can't switch, the active Pokemon is trapped" errors in 5 pool games (POOL_059, POOL_072) and recovered.
Trick and Shed Tail: our bot used neither in any game. The net used Trick 0 times on The Last in Line (49 times at the 45-minute checkpoint) and 18 times on held-out teams (16 failed, 89%); Shed Tail never.

## 2. Training-pool diagnostic (not part of success)
100 of the 300 regular training-pool teams (seed 9002; none of our five is among the 300), same setup, 4 games per team: **32.2% [25.5, 39.2]**.
Pool minus generated held-out: **+20.0 points, 95% CI [+12.0, +28.0]** (both groups resampled by team). So the net does better on teams it trained on than on unseen ones, which is memorization.
But 32.2% is also well below 50% on teams it had 130,000 games each of training on (each pool team held 1 of 400 pool slots), so the net is weak overall; only our own five teams (20 slots each, about 2.6 million games each) reach about 60%.

## 3. I1T2 (0 of 200): not a bridge bug; poor play
I read 10 lost games turn by turn (`read_games.py`; first three and others quoted below) and audited all 200 request logs.
- **Team given vs team played:** in all 200 games the net's own team-preview request matched the file exactly (order Garchomp, Archaludon, Delphox, Metagross, Primarina, Mimikyu; moves, items, abilities).
  Mega Delphox is chosen every game. The net's preview choice is the same in the training engine (`team 352` in `VecEnv`), and the net also scores **5.0% (30-570) against `simple_heuristics` on I1T2 inside pikapro's own engine**, with no bridge (60.7% on Takeout, 88.0% on I2T3 the same way). So the bridge is not the cause.
- **One repeated bring:** it always brings Delphox, Primarina, Archaludon (100%) and leaves Garchomp, Metagross and Mimikyu at home, always leading Mega Delphox. Our bot always brings Mimikyu and Metagross and leads Mimikyu.
- **Repeated mistakes** (200 games, 1,324 net moves): the first move is Substitute in 200/200 games (Mimikyu's Shadow Claw breaks it the same turn; Substitute is Mega Delphox's most used move, 254 uses, 33 failing because one is up, then Calm Mind 166 times, Dazzling Gleam only 3);
  Archaludon uses Dragon Tail into Mimikyu 175 times and it is **immune 135 times** (Fairy), 77% wasted. In game `battle-...-1194969`: Substitute, Substitute (fails), Nasty Plot, fainted turn 3; Primarina Calm Mind at 50/187, fainted; Archaludon Dragon Tail into Mimikyu twice (immune), Stealth Rock at 2 HP, fainted. 241 of its moves had no effect (immune, fail, miss).
- **Conclusion: generally poor play on an unfamiliar, setup-heavy team, with one repeated mistake (Dragon Tail into Fairy). Not a bug**, so no check of other teams for a bridge bug was needed and nothing was rerun.

## 4. Takeout (66.0% [59.2, 72.2], 23.0% at the 45-minute checkpoint)
The net is deterministic (greedy), so it brings the same three every game: Primarina, Mimikyu and Mega Charizard Y, leading Charizard (win rate 66% = its whole record; no variation to compare).
Our bot always leads Mimikyu and brings Charizard (100%), Metagross (92%, 32.6% win when brought) or Sneasler (8%, 50%); it never brings Primarina or Quaquaval, and neither does the net bring Quaquaval.
Moves per game: net Charizard Weather Ball 3.69 (bot 1.29, which mixes Solar Beam 1.09, Flamethrower 0.96, Dragon Pulse 0.43), net Mimikyu Wood Hammer 0.46 (bot 0.04), net Primarina Draining Kiss 0.52 and Hyper Voice 0.41 (the bot never brings Primarina).
Three of the net's wins (room ids in `final/mirror/roomlogs`):
1. `1194125`, net p2: Mega Charizard Y in sun KOs the bot's lead Mimikyu with two Weather Balls, and Weather Ball also KOs Metagross; after a Charizard mirror the net's Mimikyu comes in and Wood Hammers the bot's last Charizard, which spent its turn on Solar Beam when the sun had ended.
2. `1194036`, net p1: Weather Ball KOs lead Mimikyu on turn 2; after its Charizard faints, Mimikyu comes in, KOs Metagross with Shadow Claw and Shadow Sneak (super effective) and finishes Mega Charizard Y with Wood Hammer.
3. `1194026`, net p1: the same opening; later Mimikyu Wood Hammer leaves Mega Charizard at 8%, and the **Primarina (which our bot never brings) wins it with Moonblast** after Sitrus Berry.
These are the net's fixed three vs the bot's varied bring; they say the net's Weather Ball spam and Wood Hammer work against this bot, not that the net plays Takeout generally better (it still loses 34% of the time, mostly when the bot brings Metagross).

## 5. Next step: Takeout-only specialist pilot (recommended), or stop
- **No bridge bug was found**, so "fix and retrain" has nothing to fix. The generalist training setup is the problem: even 130,000 games per pool team gave 32%, so more hours of the same setup is not the lever.
- **Recommended: train a Takeout-only pilot** (net always plays Takeout; opponents' teams drawn from our five and the 300 pool teams; the same self-play mix, evaluation and early-stop rule; final test = Takeout mirror, 200 games, plus Takeout vs 100 pool teams). It spends the whole budget on the one team where the generalist already reaches 66% and moved from 23% to 66% over the run.
  **Expected time:** about 3 hours at the measured 1,800 games/s (about 19 million games, roughly 7x the games Takeout had), plus 3 minutes of evaluation per hour; about 1.7 hours if the batched-inference fix is applied first (estimate). Success would be Takeout above 50% with a CI that excludes it and a margin over the 66% baseline.
- **Or stop** if the aim is a general pilot: unseen teams at 13.7% [9.6, 18.1] and I1T2 at 0% show this net does not transfer, and nothing in the curve suggests more of the same training would change that. A specialist answers a narrower question (can a net pilot one team better than our bot) and does not change that conclusion.
Not started.
