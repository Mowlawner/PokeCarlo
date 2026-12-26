# Reg M-D singles, no-prior search vs "The Last in Line" (2026-12-25)

Protocol: `benchmarks/preregistered/singles_md_noprior_protocol.md`. It was committed before any search game, with
Addendum 1 (50 generations) and Addendum 2 (the Takeout bar, the generated/real split and bot vs random bring), the latter
committed while the search ran and before any result was looked at. Branch `feature/singles-md-noprior`.

## Answer

- **All 12 finalists outperform The Last in Line.** On the pre-registered rule (paired difference, Bonferroni over 12),
  every adjusted CI is above 0, at +12 to +22 points.
- **None beats Takeout.** On the second bar, 11 finalists are **level with Takeout** and 1 is **worse** (I1T1). By the
  protocol, none of them is a real upgrade over Takeout. The level teams are alternatives.
- The best two are island 2's Mega Salamence teams, at +2.2 and +1.8 points vs Takeout, with adjusted CIs of about ±6.
  In practice they are the same team: both bring Mimikyu, Gyarados and Salamence in 96–98% of games, and their other three
  slots are dead.
- Two caveats from the battle logs (see "Log reading"):
  - Our damage calc doesn't model Mega Kangaskhan's Parental Bond. 18–20% of Kangaskhan's KOs land on the second hit,
    which neither bot sees coming.
  - The opposing bot often uses Ground moves into a Gyarados already on the field, which gives the Gyarados teams
    (I2T1, I2T2, I1T3) free turns.

## Search

- 4 islands × 50 generations × 4,480 games = 896,000 games on the training pool only.
  - Every legal species was equally likely and no usage was used.
  - No island was seeded with The Last in Line or Takeout.
- Wall time was 155, 190, 179 and 178 min, about 11.8 h in total.
  - Each island lost 20–70 min to timeout stalls. A hung 1-game job holds its whole generation for the 300 s job timeout,
    then is retried.
  - The cause of the hangs isn't identified, because games weren't logged during the search.
- Failed jobs (failed twice, scored as no games): 1 (island 1), 0, 0, 6 (island 4), out of 224,000 each.
- Each island converged to a single core:

| island | core (brought in ~all games) | Mega used (log sample) |
|---|---|---|
| 1 | Mega Kangaskhan + Gyarados (+ Dragapult) | Kangaskhan |
| 2 | Mega Salamence + Mimikyu + Gyarados | Salamence |
| 3 | Kangaskhan + Garchomp + Mimikyu (both stones) | Garchomp 74%, Kangaskhan 24% |
| 4 | Mega Kangaskhan + Mimikyu + Greninja (both stones) | Kangaskhan 51%, Greninja 43% |

## Results (held-out: 184 opponents × 20 games, bot's bring, shared seeds)

Finalist names are I{island}T{search rank}-{candidate id}. Paired differences are per-opponent means; "adj." CIs are
Bonferroni over 12 (t, 183 df).

| team | held-out win % [95% Wilson] | vs The Last in Line [adj. CI] | vs Takeout [adj. CI] | worst 5 matchups |
|---|---|---|---|---|
| The Last in Line | 48.7 [47.1, 50.3] | – | −20.0 [−26.7, −13.2] | md-held-113 0%, -079 5%, pkmn-7629ef3f 5%, -013 10%, -043 10% |
| Takeout | 68.6 [67.1, 70.1] | +20.0 [+13.2, +26.7] | – | md-held-003 10%, -029 15%, -142 15%, pkmn-0411684e 15%, -012 20% |
| **I2T1** (Salamence/Mimikyu/Gyarados) | **70.8** [69.3, 72.3] | **+22.1** [+15.7, +28.6] pass | +2.2 [−3.7, +8.1] level | md-held-030 5%, -091 5%, -035 20%, -017 25%, -064 25% |
| **I2T2** (same core) | **70.4** [68.9, 71.9] | **+21.8** [+15.6, +28.0] pass | +1.8 [−4.1, +7.7] level | md-held-091 10%, -142 20%, -035 25%, -082 25%, pkmn-21d5d04c 25% |
| **I1T3** (Kangaskhan/Gyarados) | **68.5** [67.0, 70.0] | **+19.8** [+13.5, +26.2] pass | −0.1 [−6.4, +6.1] level | md-held-077 10%, -027 15%, -045 15%, -047 20%, -052 25% |
| I2T3 | 68.3 [66.8, 69.8] | +19.6 [+13.0, +26.2] pass | −0.4 [−6.5, +5.8] level | md-held-077 10%, -082 10%, -016 20%, -081 20%, -080 25% |
| I3T1 | 66.6 [65.1, 68.1] | +18.0 [+12.5, +23.4] pass | −2.0 [−7.9, +3.9] level | md-held-087 15%, -009 20%, -094 20%, pkmn-49003031 20%, -045 25% |
| I3T3 | 66.3 [64.8, 67.8] | +17.6 [+11.9, +23.4] pass | −2.3 [−8.0, +3.3] level | md-held-009 15%, -094 15%, -137 15%, pkmn-e0751c98 20%, -036 25% |
| I4T3 | 66.2 [64.7, 67.7] | +17.5 [+11.6, +23.4] pass | −2.4 [−8.4, +3.5] level | md-held-094 5%, -085 10%, -062 15%, pkmn-456a0d54 20%, -004 25% |
| I4T2 | 65.8 [64.2, 67.3] | +17.1 [+11.1, +23.1] pass | −2.9 [−9.0, +3.3] level | md-held-094 5%, -004 10%, -085 10%, -117 10%, -031 15% |
| I3T2 | 64.9 [63.4, 66.5] | +16.3 [+10.5, +22.1] pass | −3.7 [−9.4, +2.0] level | pkmn-e0751c98 10%, -009 15%, -137 15%, -036 20%, -094 20% |
| I1T2 | 63.9 [62.4, 65.5] | +15.3 [+9.0, +21.6] pass | −4.7 [−10.6, +1.2] level | md-held-027 5%, -043 5%, -013 10%, -085 10%, -086 10% |
| I4T1 | 63.1 [61.5, 64.6] | +14.4 [+8.3, +20.5] pass | −5.6 [−11.8, +0.6] level | md-held-073 10%, -142 10%, -031 20%, -037 20%, -077 20% |
| I1T1 | 60.8 [59.3, 62.4] | +12.2 [+6.4, +18.0] pass | −7.8 [−14.3, −1.3] **worse** | md-held-052 5%, -009 10%, -045 10%, -082 10%, -137 10% |

- **Winner's curse again.** The search's own #1 was the worst of its island's three on held-out on islands 1 and 4, and the
  best on islands 2 and 3.
- **Ranking is optimistic.** The top 3 below are ranked on the same held-out games they're reported on (best of 12). The
  pass/fail decisions are covered by the Bonferroni adjustment; the ranking is not.
- **Sanity check passes.** The Last in Line gets 48.7% in our sim, against the user's 21–22 (48.8%) on the M-C ladder, so
  the sim does not put it far above 50%.
- **Head to head vs The Last in Line** (200 games, information only), finalist's win %: I2T2 93.5, I2T1 89.0, I2T3 89.0,
  I1T3 86.0, I3T1 78.0, I1T1 75.5, I4T3 72.0, I4T2 70.0, I4T1 67.5, I1T2 63.5, I3T3 63.5, I3T2 63.0. All are above 50%.

### Generated (150) vs real pkmn (34) opponents (Addendum 2.2)

Paired CIs here are unadjusted. With only 34 real teams, a paired difference has a CI of about ±9–11 points, against ±5
on the generated teams.

| team | generated % | real % | real − generated [Welch 95%] | vs Takeout: generated / real | flag |
|---|---|---|---|---|---|
| The Last in Line | 49.9 | 43.1 | −6.8 [−15.5, +1.9] | −17.1 / −32.5 | – |
| Takeout | 67.1 | 75.6 | +8.5 [+1.3, +15.7] | – | – |
| I2T1 | 71.7 | 67.1 | −4.6 [−12.5, +3.3] | +4.6 [+0.2, +9.0] / −8.5 [−17.6, +0.6] | none |
| I2T2 | 70.4 | 70.7 | +0.4 [−6.6, +7.3] | +3.3 [−1.2, +7.8] / −4.9 [−13.8, +4.1] | none |
| I1T3 | 68.2 | 69.7 | +1.5 [−6.2, +9.1] | +1.2 [−3.6, +5.9] / −5.9 [−15.8, +4.0] | none |
| I2T3 | 68.0 | 69.7 | +1.7 [−5.8, +9.3] | +0.9 / −5.9 [−15.3, +3.6] | none |
| I4T1 | 62.3 | 66.6 | +4.4 [−3.6, +12.3] | −4.8 / −9.0 [−18.0, +0.0] | none |
| I1T1 | 61.1 | 59.7 | −1.4 [−9.8, +7.0] | −6.0 / −15.9 [−25.4, −6.3] | **(a)** |
| I1T2 | 63.6 | 65.3 | +1.7 [−5.8, +9.2] | −3.4 / −10.3 [−18.5, −2.1] | **(a)** |
| I3T1 | 67.2 | 64.0 | −3.3 [−11.0, +4.5] | +0.2 / −11.6 [−20.2, −3.0] | **(a)** |
| I3T2 | 65.3 | 63.2 | −2.1 [−10.3, +6.1] | −1.7 / −12.4 [−21.0, −3.7] | **(a)** |
| I3T3 | 66.6 | 65.0 | −1.6 [−9.5, +6.3] | −0.5 / −10.6 [−19.3, −1.8] | **(a)** |
| I4T2 | 65.9 | 65.0 | −0.9 [−8.4, +6.5] | −1.1 / −10.6 [−18.9, −2.3] | **(a)** |
| I4T3 | 66.3 | 65.6 | −0.7 [−8.3, +6.8] | −0.7 / −10.0 [−18.3, −1.7] | **(a)** |

- **Flag (a)** means the paired difference vs Takeout on the 34 real teams has a 95% CI below 0. Seven finalists get it:
  all of island 3, I4T2, I4T3, I1T1 and I1T2.
- **No flag (b).** No finalist's real-team rate is clearly below its generated-team rate.
- **Takeout's real-team strength.** Takeout is the one team that does much better on the real teams (+8.5 points). Every
  finalist is behind it there, by 5–16 points. The best three finalists aren't flagged only because their real-team CIs
  reach 0.
- **Takeout was tuned on real teams.** Takeout comes from an earlier search judged on 19 real teams, so this real-team edge
  is partly selection.

### Bot's bring vs random bring of 3 (Addendum 2.3)

| team | bot % | random % | random − bot [95%] | brought < 5% by the bot |
|---|---|---|---|---|
| The Last in Line | 48.7 | 37.3 | −11.4 [−14.5, −8.3] | – (Orthworm 7%) |
| Takeout | 68.6 | 62.0 | −6.7 [−9.7, −3.7] | Primarina, Quaquaval |
| I2T1 | 70.8 | 56.3 | −14.5 [−17.7, −11.3] | Kingambit, Grapploct |
| I2T2 | 70.4 | 56.7 | −13.7 [−16.6, −10.9] | Cobalion, Grapploct, Kingambit |
| I1T3 | 68.5 | 54.2 | −14.3 [−16.9, −11.8] | – |
| I2T3 | 68.3 | 55.1 | −13.2 [−16.2, −10.1] | Cobalion |
| I3T1 | 66.6 | 55.6 | −11.1 [−13.9, −8.3] | Kingambit, Gholdengo, Houndstone |
| I3T2 | 64.9 | 53.2 | −11.7 [−14.7, −8.8] | Kingambit, Gholdengo, Annihilape |
| I3T3 | 66.3 | 54.5 | −11.8 [−14.6, −9.0] | Kingambit, Gholdengo, Annihilape |
| I4T1 | 63.1 | 50.8 | −12.3 [−15.5, −9.1] | Aggron, Porygon-Z |
| I4T2 | 65.8 | 51.0 | −14.8 [−17.8, −11.7] | Porygon-Z, Manectric |
| I4T3 | 66.2 | 51.4 | −14.8 [−17.7, −11.8] | Porygon-Z, Manectric |
| I1T1 | 60.8 | 44.9 | −16.0 [−18.8, −13.2] | Orthworm |

- **Every finalist depends on its bring more than Takeout does.** They lose 11–16 points under a random bring, against
  6.7 for Takeout.
- **Dead slots.** Ten of the 12 finalists have 1–3 members brought under 5%; only I1T2 and I1T3 have none.
- **I2T1 and I2T2 play three Pokémon.** For playing them, the extra three slots are free to change: pick members you'd
  actually bring as counters.

## Log reading

368 logged games each (184 opponents × 2) for I2T1, I2T2, I1T3, I3T1, I4T1 and Takeout. Script:
`scripts/experiments/noprior_logs.py`; output: `results/data/2026-12-25/noprior-logs-report.txt`.

- **Parental Bond is not modeled in our calc.**
  - `calc.py` treats Mega Kangaskhan as one hit. For example, it gives Body Slam on The Last in Line's Weavile as 67–79%
    with "KO chance 0%".
  - Showdown's Champions mod adds the second hit at 25% power.
  - `calc-check` didn't catch this, because it compares against Showdown's single-hit damage function.
  - Effect: 18–20% of our Kangaskhan's KOs come from the second hit (I1T3: 66 of 357; I3T1: 23 of 117; I4T1: 38 of 210).
    Neither bot predicts these KOs, so the opposing bot stays in and trades believing it survives. Real players know about
    the second hit.
  - Example (I1T3, turn 9): `|move|p1a: Kangaskhan|Body Slam|p2a: Baxcalibur` → `-damage 10/100`, then `-damage 0 fnt`,
    `-hitcount 2`.
  - Part of the Kangaskhan teams' rating (islands 1, 3, 4) is therefore an artifact of the missing mechanic. I can't say
    how much without fixing the calc and re-judging. The Salamence teams (I2T1, I2T2) don't use Kangaskhan, and Takeout
    doesn't either.
- **Mimikyu's Disguise** absorbs a hit in about 95% of games where Mimikyu is brought (345–354 busts per 368 games). It is
  modeled and is a real strength.
- **Dragon Dance.** Gyarados and Mega Salamence set up in 86–110 of the 368 games. Games with a Dragon Dance were won at
  59–61%, below the teams' 70–72% overall, so the Salamence team does not win mainly through unpunished se- **Opposing moves into an immunity**, per game: 0.22–0.23 for I2T1/I2T2 and 0.39 for I1T3, against 0.11 for Takeout.
  - Most are Ground moves into Gyarados: 58 of 82 for I2T1 and 105 of 142 for I1T3.
  - Almost all of those hit a Gyarados that was already on the field, not one that had just switched in (58 of 59 and
    94 of 106).
  - About a third repeat the move used the turn before, consistent with a Choice lock. The other two thirds are first
    uses: the opposing bot attacks a visible Flying type with a Ground move.
  - That is a **bot mistake that gives Gyarados teams free turns.** It is about 0.1–0.2 free turns per game for I2T1 and
    I1T3, and Takeout has no Gyarados. Its cause isn't identified; one candidate is the bot predicting a switch to a
    grounded Pokémon.
bot.
- **Illusion:** only 4 of 184 opponent teams carry Zoroark, so it can't explain any result.
- **Choice lock** wasn't counted separately. The Choice-lock model is on for both bots (singles default).

## Limits

- **The Last in Line is piloted below its strength.** From the pilot check: Trick is almost never used, Shed Tail fails
  about 2/3 of the time, and about 25% of Protects fail. The comparison favours straightforward attackers that the bot
  pilots well.
- **Parental Bond** is missing from the calc, and the opposing bot uses Ground moves into Gyarados (above).
  Both favour the finalists over Takeout, so "level with Takeout" may flatter them.
- **Generated opponents share the training recipe**, so the 150 generated held-out teams are "in distribution". On the 34
  real teams no finalist matches Takeout.

## Top 3 (all pass vs The Last in Line; all only level with Takeout)

The pass rule ranks I2T1, I2T2 and I1T3 as the top 3. I2T1 and I2T2 are practically the same team: same three brought,
small set differences. If you want two different cores, take I2T1 and I1T3.

### 1. I2T1 (g50-13): 70.8% held-out, +22.1 vs The Last in Line, +2.2 vs Takeout (level)
- **Usual bring:** Mimikyu, Gyarados, Salamence (89% of games). Lead Mimikyu (83%).
- **Game plan:**
  - Mimikyu leads, using Disguise to get a free Will-O-Wisp or attack.
  - Gyarados and Mega Salamence come in with Intimidate, and whichever finds a safe turn uses Dragon Dance and sweeps.
  - Kingambit and Grapploct are never brought. Replace them freely.

```
Gyarados @ Focus Sash
Ability: Intimidate
Level: 50
EVs: 32 HP / 32 Atk / 2 SpD
Adamant Nature
- Power Whip
- Dragon Dance
- Waterfall
- Ice Fang

Kingambit @ Rocky Helmet
Ability: Supreme Overlord
Level: 50
EVs: 32 HP / 32 Atk / 2 SpD
Adamant Nature
- Iron Head
- Swords Dance
- Kowtow Cleave
- Sucker Punch

Mimikyu @ Expert Belt
Ability: Disguise
Level: 50
EVs: 2 HP / 32 Atk / 32 Spe
Adamant Nature
- Will-O-Wisp
- Play Rough
- Drain Punch
- Shadow Claw

Salamence @ Salamencite
Ability: Intimidate
Level: 50
EVs: 2 HP / 32 Atk / 32 Spe
Jolly Nature
- Roost
- Double-Edge
- Dragon Dance
- Earthquake

Grapploct @ Assault Vest
Ability: Technician
Level: 50
EVs: 2 HP / 32 Atk / 32 Spe
Adamant Nature
- Brutal Swing
- Storm Throw
- Mach Punch
- Ice Punch

Heatran @ Sitrus Berry
Ability: Flash Fire
Level: 50
EVs: 2 HP / 32 SpA / 32 Spe
Modest Nature
- Flamethrower
- Flame Charge
- Heavy Slam
- Heat Wave
```

### 2. I2T2 (g50-8): 70.4% held-out, +21.8 vs The Last in Line, +1.8 vs Takeout (level)
- **Usual bring:** Mimikyu, Salamence, Gyarados (98%). Lead Mimikyu (82%).
- **Game plan:**
  - Same as I2T1, but this Mimikyu has 32 HP instead of 32 Speed: bulkier, slower.
  - Cobalion, Grapploct and Kingambit are never brought.

```
Salamence @ Salamencite
Ability: Intimidate
Level: 50
EVs: 2 HP / 32 Atk / 32 Spe
Jolly Nature
- Roost
- Double-Edge
- Dragon Dance
- Earthquake

Mimikyu @ Expert Belt
Ability: Disguise
Level: 50
EVs: 32 HP / 32 Atk / 2 SpD
Adamant Nature
- Will-O-Wisp
- Play Rough
- Drain Punch
- Shadow Claw

Cobalion @ Leftovers
Ability: Justified
Level: 50
EVs: 2 HP / 32 Atk / 32 Spe
Jolly Nature
- Stone Edge
- Body Press
- Iron Head
- Iron Defense

Grapploct @ Assault Vest
Ability: Technician
Level: 50
EVs: 2 HP / 32 Atk / 32 Spe
Adamant Nature
- Brutal Swing
- Storm Throw
- Mach Punch
- Ice Punch

Kingambit @ Rocky Helmet
Ability: Supreme Overlord
Level: 50
EVs: 32 HP / 32 Atk / 2 SpD
Adamant Nature
- Iron Head
- Thief
- Swords Dance
- Sucker Punch

Gyarados @ Focus Sash
Ability: Intimidate
Level: 50
EVs: 32 HP / 32 Atk / 2 SpD
Adamant Nature
- Power Whip
- Dragon Dance
- Waterfall
- Ice Fang
```

### 3. I1T3 (g49-17): 68.5% held-out, +19.8 vs The Last in Line, −0.1 vs Takeout (level)
- **Usual bring:** Gyarados + Mega Kangaskhan, plus Dragapult, Golisopod or Toxicroak depending on the opponent (the most
  common is Gyarados/Dragapult/Kangaskhan, 28%). Lead Gyarados (65%).
- **Game plan:**
  - Gyarados leads with Intimidate and Expert Belt coverage.
  - Mega Kangaskhan uses Fake Out, then Body Slam or Earthquake with Parental Bond; Sucker Punch handles faster threats.
  - The third member is picked to cover what Kangaskhan can't hit.
- **Caveat:** this is the team most exposed to the Parental Bond calc gap.

```
Dragapult @ Assault Vest
Ability: Cursed Body
Level: 50
EVs: 2 HP / 32 SpA / 32 Spe
Timid Nature
- U-turn
- Draco Meteor
- Fire Blast
- Hex

Gyarados @ Expert Belt
Ability: Intimidate
Level: 50
EVs: 32 HP / 32 Atk / 2 SpD
Adamant Nature
- Outrage
- Dragon Rush
- Power Whip
- Aqua Tail

Toxicroak @ Sitrus Berry
Ability: Dry Skin
Level: 50
EVs: 2 HP / 32 Atk / 32 Spe
Adamant Nature
- Close Combat
- Poison Jab
- Swords Dance
- Sucker Punch

Kangaskhan @ Kangaskhanite
Ability: Scrappy
Level: 50
EVs: 2 HP / 32 Atk / 32 Spe
Adamant Nature
- Body Slam
- Sucker Punch
- Fake Out
- Earthquake

Tyrantrum @ Focus Sash
Ability: Rock Head
Level: 50
EVs: 2 HP / 32 Atk / 32 Spe
Jolly Nature
- Outrage
- Assurance
- Head Smash
- Earthquake

Golisopod @ Rocky Helmet
Ability: Emergency Exit
Level: 50
EVs: 32 HP / 32 Atk / 2 SpD
Adamant Nature
- First Impression
- U-turn
- Leech Life
- Liquidation
```

## Files

- `results/data/2026-12-25/`:
  - `noprior-judge-report.md` (all three addendum tables and bring/lead rates)
  - `noprior-judge.tar.gz` (per-opponent results)
  - `noprior-finalists.tar.gz` (pastes, island logs, histories, search held-out)
  - `noprior-logs-report.txt`
  - `noprior-judge-run.log`
- Scripts: `scripts/experiments/noprior_judge.py`, `scripts/experiments/noprior_logs.py`.
- The top 3 are appended to `my_teams.txt` under `Search Singles MD Noprior/`.
- Next steps (not done here):
  - model Parental Bond in `calc.py` (and check it with a two-hit `calc-check`), then re-judge the Kangaskhan finalists;
  - shorten the per-job timeout for 1-game jobs and log the teams in a hung job, to remove the search stalls.
