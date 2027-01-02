# Foul Play as PokeCarlo's Reg M-D singles pilot (2026-12-31)

Branch `feature/foul-play-singles`, off master 62d1b9b. Protocol:
`benchmarks/preregistered/foul_play_singles_protocol.md`, committed in 26a1757 before any comparison game. Addendum 1
(step 5 design) was committed in 5b9b9ce before any step-5 game. Every game was played on the local Showdown server (pinned
59d1ddf, port 8000), never on the public one. Data is in `results/data/2026-12-31/`.

**Verdict: Adopt (pre-registered rule).** At 300 ms per decision, Foul Play beats our bot 56.2% [51.4, 61.1]. The adjusted
CI is [50.4, 62.1], and it runs at 1,103 games/h, which clears the 1,000 games/h "usable" bar. This is the smaller
first run (stage A, 368 games per thinking time). It passes by a thin margin, and neither 100 ms nor 1000 ms passed.

**Step 5:** with Foul Play piloting both sides, all five teams score much lower. The pooled change is −20.7 points
[−25.2, −16.1]. Takeout moves from 4th to 1st. A seat-bias control rules out a harness artefact: p1 won 50.3% under Foul Play and 50.5% under our bot.

**In practice:** Foul Play is about 100× slower than our bot (1,100 vs about 130,000 games/h on the same 2 slots), so it
can't run searches. Its first job should be re-checking finalists. I haven't changed any default or wired it into
`teamfinder search`. See the verdict section.

**Follow-up (same evening):** a Mega audit found and fixed a Mega-twin pick bug, built Stance Change, King's Shield,
Aura Guard and Shed Tail fixes, and froze an overnight re-test of the new package. See the follow-up section.

**Follow-up 2 (2027-01-01), the overnight results:**
- Part a passed again with the new package: 55.9% [53.1, 58.7] vs our bot.
- Part c says the search teams were both tuned to beat our bot and misplayed by Foul Play.
- Brings explain part of Takeout's drop against our bot, but not against Foul Play.
- The section also covers the real-team pool, the new `fp_recheck.py` tool (pre-registered) and a search plan. See
  "Follow-up 2".

**Follow-up 3 (2027-01-01 evening):** the re-check found no finalist passing; Takeout stays first.
- The Last in Line is clearly behind Takeout on real teams: −18.7 [−24.7, −12.7].
- I1T2 vs Takeout is unresolved: −4.0 [−8.3, +0.3].
- The Foul Play safeguard is built, but a short training-pool check found its score no better than our bot's at
  ordering the four teams (four teams is a sanity check only), so the new search was not set up.
- The re-check needs a true gap of about +5.9 points vs Takeout for an 80% chance to pass.

**Follow-up 4:** the new search is set up and quick-tested, but not started. It runs 4 islands × 50 generations
(island 1 from Takeout) with no in-search Foul Play checks, then a two-stage Foul Play pre-screen on training opponents
and the unchanged re-check. Expected about 10.5 h plus 7.3 h for the re-check. Fix 8 guards the Revival Blessing crash.

**Follow-up 5 (2027-01-02):** the search and pre-screen finished (8.8 h, 0 failed games). Finalists: I1 g48-8 (a Takeout variant, +1.0 [−4.7, +6.7] vs Takeout on training opponents), I4 g50-18 (+6.7 [+0.7, +12.6]) and I3 g50-28 (−4.7 [−10.5, +1.2]). The top 8 come from 2 cores in each order. The re-check has not been run.

## Setup and pins

| component | version |
| --- | --- |
| Foul Play | github.com/pmariglia/foul-play **8f541f80f91f960603673796559f796b10ccf0fb** (2026-10-03), `vendor/fp/foul-play` |
| poke-engine (used) | github.com/pmariglia/poke-engine **61a305ae0e143d1a10c070386166737f305f7ae1** (main, 2026-12-26) + `scripts/foulplay/engine_md_fixes.patch`, venv `vendor/fp/.venv-latest` |
| poke-engine (Foul Play's pin) | v0.0.48 = bcf13823abc162a608e187b26bbf683f759f385e (2026-07-19), venv `vendor/fp/.venv` (gap audit only) |
| build | `--features poke-engine/bss --no-default-features` (the bss feature implies champions), not the terastallization build in requirements.txt |
| Python deps (own venv, Python 3.13.4) | requests 2.33.0, websockets 14.1, python-dateutil 2.8.0, maturin; Rust 1.101.0 via rustup |
| Showdown | 59d1ddf, local, `--no-security` |
| our bot | `search-d1-allystay` (the singles default), opponent prior Smogon M-C 2026-11 @1630 |

Rebuilding (`vendor/` is gitignored):

```bash
cd vendor/fp
git clone https://github.com/pmariglia/foul-play && git -C foul-play checkout 8f541f80f91f960603673796559f796b10ccf0fb
git clone https://github.com/pmariglia/poke-engine
mkdir poke-engine-61a305a-patched && git -C poke-engine archive 61a305a | tar -x -C poke-engine-61a305a-patched
python3 ../../teamfinder/scripts/foulplay/patch_engine.py poke-engine-61a305a-patched
python3.13 -m venv .venv-latest && .venv-latest/bin/pip install requests==2.33.0 websockets==14.1 python-dateutil==2.8.0 maturin
.venv-latest/bin/pip install ./poke-engine-61a305a-patched/poke-engine-py \
  --config-settings="build-args=--features poke-engine/bss --no-default-features"
cd ../../teamfinder && .venv/bin/python scripts/foulplay/fp_usage.py     # writes Foul Play's M-D set file
```

Harness (`scripts/foulplay/`):
- `fp_worker.py` runs one Foul Play bot per process under its own venv, driven over stdin/stdout as JSON.
  - It logs in with `/trn` and never contacts the public login server.
  - It counts `|error|` replies and keeps the battle log.
- `fp_match.py` runs the step 1 and step 4 games (`smoke`, `megacheck`, `duel`).
- `fp_rescore.py` runs step 5 (`fp`, `ours`, `report`, `--control`).
- `fp_analyse.py` and `fp_logs.py` produce the analysis.
- Each run plays 2 games at a time under nice 19, with no other games on the machine.

## 1. Getting it running

- **Stat points.**
  - Foul Play converts Champions stat points to EVs as 8·SP − 4.
  - I compared its stat formula with HP = B + 75 + SP and others = ⌊(B + 20 + SP) × nature⌋.
  - Over every base stat, SP 0–32 and nature: 149,094 values, **0 mismatches**.
  - The engine gets the stats from Foul Play, so it uses the same numbers.
- **Bring 3.**
  - Foul Play picks its 3 and its lead with MCTS at team preview.
  - All 727 megacheck games (361 on v0.0.48 + 366 on 61a305a) were 3 vs 3 after preview.
- **Mega Evolution.**
  - Foul Play sends `mega` only when the request says `canMegaEvo`.
  - The engine also blocks a second Mega per side (`Side::can_use_mega`).
  - On the pinned v0.0.48, Golisopod (0 of 33 chances), Garchomp-Z, Baxcalibur and Excadrill never Mega Evolved, because
    that build lacks the Champions Megas added in September.
  - 61a305a has them, though four had wrong Mega abilities, which I patched (step 2).
  - That's why the comparison uses the latest commit.
- **Two Mega Stones on one team** (`fp_match.py megacheck`, every held-out team holding two or more stones):

| engine | games | Foul Play Megas per game (0 / 1 / 2) | games where it brought both holders | Megas in those games (0 / 1 / 2) | teams where different games evolved different holders |
| --- | --- | --- | --- | --- | --- |
| v0.0.48 | 361 | 154 / 207 / 0 | 70 | 7 / 63 / 0 | n/a |
| 61a305a | 366 | 99 / 267 / 0 | 72 | 1 / 71 / 0 | 7 of 55 |

  Either stone holder can evolve, never both. Our bot is the same: {0: 53, 1: 308, 2: 0} in the v0.0.48 run. Neither run
  had an `|error|` reply or a crash.

- Crashes found and fixed while getting it running (runtime fixes in `fp_worker.py`; the vendor clone stays at the pinned
  commit):
  1. BSS team preview crashed with a TypeError when a Mega forme had no usage entry (count None). The count now defaults to 1.
  2. The moveset sampler spun forever: it rejection-samples until a move with chance ~1e-9 is accepted. I found it with a
     faulthandler stack dump. Chances are now floored at 0.001.
  3. Foul Play's own dex: Heatran-Mega's ability is now Water Compaction; Rock Slide is now 95% with a 20% flinch.
  4. Foul Play only looked up `<name>mega/megax/megay`, so it never guessed an unrevealed Garchomp, Lucario or Absol as
     its Mega-Z forme. It now also tries `megaz`.
  5. Smogon has no gen9championsbssregmd stats (404), which crashed preview. Foul Play now reads our own M-D file (step 3).

## 2. Reg M-D gaps

- Pools: the 300 training + 184 held-out teams and the five step-5 teams. That's 112 species, 47 Mega formes, 297 moves,
  104 abilities and 99 items (`md_inventory.json`).
- Each was checked against Showdown 59d1ddf's Champions dex and the engine source (`engine_gaps.json`: 83 records,
  `scripts/foulplay/engine_gaps.py`).
- All 112 species exist in the engine, and Foul Play's dex matches Showdown on them.
- "Teams" counts all 489 teams, with held-out and five-team counts in brackets.

**Fixed (small; checked against Showdown):**

| gap | teams | fix |
| --- | --- | --- |
| Golisopod-Mega ability (engine Emergency Exit) | 93 (47 held-out) | Tough Claws (engine patch) |
| Garchomp-Mega-Z ability (Sand Force); Foul Play never guessed Mega-Z formes | 62 (15) | Levitate; `megaz` lookup |
| Lucario-Mega-Z: Foul Play never guessed it | 41 (13) | `megaz` lookup (its ability is still a gap, below) |
| Make It Rain 95 BP / 100% | 36 (20) | 120 BP / 95% |
| Rock Slide 90% / 30% flinch (engine and Foul Play) | 32 (11, five: 2) | 95% / 20% |
| Toxic Boost 1.5x on any move | 31 (10) | 2x, physical only (Champions) |
| Freeze-Dry 10% freeze | 17 (6) | no freeze |
| Starmie-Mega base Atk 140 | 16 (5) | 100 |
| Heatran-Mega ability (Flash Fire), engine and Foul Play | 4 (2) | Water Compaction |
| Armor Cannon: no self-drop | 3 (1) | Def / SpD −1 |
| Absol-Mega-Z ability (Magic Bounce) | 2 (1) | Sharpness |
| Champions Megas missing at v0.0.48 (Golisopod, Garchomp-Z, Lucario-Z, Baxcalibur, Excadrill, Heatran, Absol-Z) | 93+62+41+11+… | fixed in latest (61a305a) |
| Mega Stones Knock Off / Trick could remove (Raichu-Y/X, Staraptor, Pyroar, Barbaracle, Dragalge) | 27+9+2+1+1+1 | fixed in latest |
| Light Metal, Misty / Psychic Terrain | 5, 1, 1 | fixed in latest |

**Big gaps, listed and not built** (engine logic, not data):

| gap | teams (held-out, five) | what's missing |
| --- | --- | --- |
| Emergency Exit (non-Mega Golisopod) | 111 (50, 0) | the mid-turn switch-out at half HP |
| Cursed Body | 56 (19, 0) | 30% Disable on contact |
| Aura Guard (Lucario-Mega-Z) | 41 (13, 0) | the ability doesn't exist; it plays as Adaptability |
| Stance Change | 40 (16, 0) | Aegislash never changes to Blade forme |
| Temper Flare / Stomping Tantrum | 21 + 1 | the doubling after a failed move |
| Moody | 11 (7, 0) | random boosts |
| Parental Bond (Kangaskhan-Mega) | 6 (1, 0) | the second hit |
| Red Card, Eject Button, Quick Claw | 6, 3, 1 | forced or random switches and move order |
| Rage Fist | 6 (2, 0) | +50 BP per hit taken |
| Illusion, Imposter, Transform, Cute Charm | 5, 2, 2, 5 | identity / gender mechanics |
| Revival Blessing, Gravity, Beat Up, Lash Out, Alluring Voice, Burning Jealousy | 1–5 each | not modeled or fixed-power |
| evasion (Minimize, Double Team, Sand Veil) | 2, 1, 1 (five: Sand Veil 1) | the engine has no evasion stat |
| **Shed Tail with no teammate left** (found in step 5) | The Last in Line | Showdown fails the move; the engine still makes a Substitute and takes half HP, so the search overrates it when Orthworm is last |

**Small gaps left unfixed** (not fixed because each touches battle logic, not just data, so it would need its own
engine test):
- Sparkling Aria's burn cure: 203 teams (five: 2).
- Ghost-type Curse: 52.
- Psychic Fangs and Brick Break screen-breaking: 50 (five: 3) and 7.
- Steel Beam's self-damage on a miss: 50.
- Light Clay: 45. Other missing items: Damp Rock, Scope Lens, Heat Rock, Terrain Extender, Bright Powder (five: 2), Mental
  Herb, Leppa Berry, Big Root. Each parses as no item.
- Mirror Armor: 35.
- Glaive Rush's vulnerable state: 34.
- King's Shield: 32. It isn't in the protect list, so it doesn't protect.
- Throat Chop: 17.
- Electromorphosis, Soak, Synchronize, Super Luck, Unnerve, Klutz, Ingrain, Eerie Spell's PP cut, Last Resort's
  restriction (five: 1).
- Wrong move flags: Dire Claw slicing (five: 1), Blizzard / Air Cutter wind, Double Shock punch.
- The Champions freeze cap (thaw by the 3rd turn).

The latest poke-engine commit (61a305a) fixes the missing Champions Megas, Mega Stone permanence for 7 stones, terrain
moves and Light Metal. It fixes none of the big gaps above.

## 3. Fair information

- **What it sees:** Foul Play gets only its own websocket stream from the server: its own requests and the public battle log.
  BSS has no open team sheet. There is no spectator or second connection, and nothing in the harness passes it the
  opponent's team. Its logs show opposing sets as guesses (`source=smogonsets`) that change as moves are revealed.
- **Where its guesses come from:** normally a Smogon chaos file for the format, plus Showdown's sample sets and
  data.foulplay.cc sets.
  - All three return 404 for gen9championsbssregmd, so out of the box it has **no Reg M-D data**: the stats crash it, and
    the other two caches are empty `{}`.
- **What I fed it:** `fp_usage.py` writes its stats file from the same Smogon M-C 2026-11 @1630 sets our bot uses.
  - Species usage is rescaled to our Reg M-D weights (`benchmarks/singles_md_usage.json`). Species outside that list are
    scaled by 0.05.
  - The 12 species new in M-D (Raichu, Zangoose, Regieleki, Latias, Heatran, Latios, Mawile, Absol, Victreebel,
    Meganium, Dondozo, Banette) have no sets in either bot's data.
  - So both pilots start from the same prior.

## 4. Foul Play vs our bot (stage A)

- Design: the 184 held-out teams in a fixed shuffled cycle make 184 pairs (X, Y).
  - Each pair is played twice with the same battle seed: Foul Play on X vs ours on Y, then Foul Play on Y vs ours on X.
  - Each side picks its own 3 and lead, so only the piloting differs.
- Seed 0 only: 368 games per thinking time.
- The CI is a t interval over pairs. "Adjusted" is two-sided 1 − 0.05/3 (Bonferroni over the three thinking times).
- Real-team pairs are the 63 pairs that contain one of the 34 real teams.

| Foul Play thinking time | games | failed | Foul Play win % [95%] | adjusted CI | real-team pairs (63) | Wilson over games | illegal choices: Foul Play / ours (games) | Foul Play s/decision | games/h | passes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 100 ms | 368 | 1 crash | 52.5 [47.4, 57.5] | [46.2, 58.7] | 55.6 [47.1, 64.1] | 52.3 [47.2, 57.4] | 2 / 2 | 0.24 | 1,989 | no |
| **300 ms** | 368 | 0 | **56.2 [51.4, 61.1]** | **[50.4, 62.1]** | 54.8 [46.4, 63.1] | 56.2 [51.1, 61.2] | 0 / 0 | 0.45 | **1,103** | **yes** |
| 1000 ms | 368 | 0 | 55.2 [50.1, 60.2] | [49.0, 61.3] | 57.9 [49.1, 66.8] | 55.2 [50.1, 60.2] | 0 / 1 | 1.11 | 455 | no (strength and speed) |

- **Strength vs speed:** 52.5% at 1,989 games/h, 56.2% at 1,103 and 55.2% at 455. Beyond 300 ms, extra thinking time
  bought nothing measurable.
  - "s/decision" is above the nominal time because team preview and the set sampling add overhead.
  - Our bot takes about 0.5 ms per decision.
- **Failures:**
  - One crash in 1,104 games, at 100 ms: a KeyError `'switchdelphox'` in Foul Play's speed-range inference. That game and
    its partner seating were dropped.
  - There were no timeouts (900 s limit) and no worker deaths.
- **Illegal choices** (Showdown `|error|` replies):
  - Foul Play, 2 games at 100 ms: "Can't switch: You have to pass to a fainted Pokémon".
  - Ours, 2 games at 100 ms and 1 at 1000 ms: a switch while trapped.
  - Showdown asks again after an illegal choice, so none of these ended a game.
- **Real teams:** Foul Play's edge there (55–58%) is similar to overall, but no interval clears 50%: 63 pairs is too few.
- **Trick (100 ms duel logs):** Foul Play used Trick 10 times and all failed. For example, p68-s0-fpX: Gholdengo used
  Trick into our Mega Golisopod, whose stone can't be swapped. That spent 6 turns as a stall move while our bot repeated a
  failing Sucker Punch, a quirk on both sides.

## 5. Does it change the team rankings? (addendum 1)

- Each team played all 184 held-out teams once (seed 0), so 920 games per pilot.
- Arm FP: Foul Play at 300 ms pilots both sides. Arm ours: our bot pilots both sides.
- Both arms use the same battle seed per game. No game failed in either arm.

| team | Foul Play both sides: win % [95% Wilson] | our bot both sides | FP − ours, paired [95%] | real 34: FP / ours | our 20-game judge (overall / real 34) |
| --- | --- | --- | --- | --- | --- |
| Takeout | **47.8** [40.7, 55.0] | 63.0 [55.9, 69.7] | −15.2 [−24.8, −5.6] | 38 / 76 | 68.6 / 75.6 |
| The Last in Line | 38.0 [31.3, 45.2] | 42.4 [35.5, 49.6] | −4.3 [−14.6, +5.9] | 32 / 35 | 48.7 / 43.1 |
| I2T1 | 42.4 [35.5, 49.6] | 72.3 [65.4, 78.2] | −29.9 [−39.3, −20.5] | 41 / 76 | 69.4 / 72.2 |
| I1T5 | 42.4 [35.5, 49.6] | 69.6 [62.6, 75.8] | −27.2 [−36.6, −17.8] | 26 / 76 | 69.2 / 74.3 |
| I1T2 | 39.7 [32.9, 46.9] | 66.3 [59.2, 72.7] | −26.6 [−36.4, −16.9] | 35 / 82 | 67.7 / 73.5 |
| pooled | 42.1 | 62.7 | **−20.7 [−25.2, −16.1]** | | |

- Rank under Foul Play: **Takeout > I2T1 = I1T5 > I1T2 > The Last in Line**.
- Rank under our bot: I2T1 > I1T5 > I1T2 > Takeout > The Last in Line.
- Our 1-game arm agrees with the earlier 20-game judge (`data/runs/noprior/judge`) within noise, so the our-bot side of this
  comparison is representative.
- Real-34 drops (paired, t over 34): Takeout −38 [−61, −16], I2T1 −35 [−58, −13], I1T5 −50 [−72, −29], I1T2 −47 [−69, −26],
  The Last in Line −3 [−25, +19].

**Changed rankings** (pre-registered: the order differs and the difference-in-differences 95% CI excludes 0):

| pair | FP gap | ours gap | DiD [95%] | |
| --- | --- | --- | --- | --- |
| Takeout vs I2T1 | +5.4 | −9.2 | +14.7 [+1.1, +28.2] | **changed** |
| Takeout vs I1T5 | +5.4 | −6.5 | +12.0 [+0.2, +23.7] | **changed** |
| Takeout vs I1T2 | +8.2 | −3.3 | +11.4 [−3.0, +25.8] | within noise |
| I2T1 vs I1T5 / I1T2, I1T5 vs I1T2 | small | small | all CIs span 0 | within noise |
| The Last in Line vs I2T1, I1T5, I1T2 | same order (last) | | +22.3 to +25.5, CIs exclude 0 | same order; the gap shrinks |
| Takeout vs The Last in Line | same order | | −10.9 [−25.4, +3.7] | same order |

- Two of ten pairs meet the rule, both barely. The rule has no correction across the ten pairs, so treat "Takeout first
  under Foul Play" as likely, not settled.

**Seat-bias control.** In step 5 the team's side is always p1, and it's always the worker that challenges and reseeds.
To check that this alone doesn't cost games, I played the 184 held-out pairs in both seat orders with the same seed:
- Foul Play both sides: p1 won 185 of 368, 50.3% [45.2, 55.4]. So the seat setup does not explain the drop.
- Our bot both sides: p1 won 186 of 368, 50.5% [45.5, 55.6].
- `fp_rescore.py fp|ours ... --control`; this control wasn't pre-registered.

**Why the teams drop.** The data can't separate these explanations; I list them in order of how much the logs support them.
1. **Selection on our bot.** The four search teams were found and ranked by playing our bot on both sides, and they kept
   whatever beats it. The Last in Line, a user team that wasn't selected that way, barely moves (−4).
2. **Foul Play brings and Megas differently.**
   - It often leaves out the members our scorer always brings. I2T1: Basculegion 154 and Tauros-Aqua 145 of 184 games,
     vs ours Dragonite 173, Mimikyu 150 and Kangaskhan 83. The Last in Line: Sceptile 33 vs 173.
   - It Mega Evolves far less: team side 22–162 games per team vs 143–175; held-out side 84–109 vs 159–166.
   - Earlier, a uniform random bring cost these teams 12–29 points (`2026-12-14-singles-bring.md`), so preview alone can
     move them this much. Whether Foul Play's preview is worse or just different isn't measured here.
3. **Set guesses favour the held-out teams' opponents, not them.** The held-out teams are usage-built, so Foul Play
   guesses them well, and it guesses our five unusual teams poorly. That should help our teams, so it doesn't explain the drop.
4. **Engine gaps touching the five teams are few:** Psychic Fangs screens (3), Sparkling Aria's burn cure (2), Bright
   Powder (2), Dire Claw's slicing flag (1), Last Resort (1), Sand Veil (1), and Shed Tail with no teammate (The Last in Line).

**Trick and Shed Tail (The Last in Line, 184 games per pilot; `fp_logs.py trickshed`):**

| | Foul Play | our bot |
| --- | --- | --- |
| Rotom-Mow (Scarf Trick) brought | 97 (won 27) | 36 (won 14) |
| Orthworm (Shed Tail) brought | 99 (won 31) | 13 (won 4) |
| Trick | 8 uses in 6 games (won 1); 7 swaps landed, 1 failed | **never** |
| Shed Tail | 46 uses in 34 games (won 15); 23 worked, 23 failed | 1 use (sub to Skeledirge, then Earth Power) |
| Shed Tail substitute went to | Skeledirge 14, Rotom-Mow 4, Weavile 2, Chandelure / Sceptile / Sceptile-Mega 1 each | Skeledirge 1 |

Key turns:
- **Sound Trick, md-held-036, turn 9.** Rotom-Mow Tricks its Scarf onto Primarina and gets Choice Specs back. Primarina,
  now locked, Aqua Jets. Rotom's Specs Volt Switch KOs it.
- **Sound Trick, md-held-108, turn 9.** Same play: Scarf onto Primarina, then Thunderbolt KOs it the next turn. Staraptor
  then KOs Rotom, and the game is lost.
- **Mixed, md-held-143.**
  - Turn 5: Trick takes Gliscor's Toxic Orb in exchange for the Scarf. Rotom gets badly poisoned; Gliscor is locked into
    a Toxic that fails.
  - Turn 8: Rotom passes the Orb on to Hippowdon for a Sitrus Berry, a decent recovery.
  - The game is lost.
- **Wasted, md-held-009, turn 5.** Trick with no target, then Rotom is KO'd by Latias.
- **Sound Shed Tail, md-held-019, turn 3.** Orthworm passes the sub to Skeledirge (Unaware). Behind it, Skeledirge's most
  common follow-ups are Will-O-Wisp (6) and Torch Song (5). This is the play the team was built for.
- **Shed Tail failures:**
  - 13 failures came at or below half HP. The engine treats that Shed Tail as a no-op, and the search picked it when
    nothing else looked better.
  - 10 came with Orthworm as the last Pokémon: this is the engine gap above.

Verdict on these two moves:
- Foul Play uses Trick for its real purpose: locking a foe into a Choice item and taking a useful item back.
- It gets the substitute pass to Skeledirge that our bot almost never attempts.
- Half its Shed Tails are wasted turns, mostly from the engine's model.
- Neither use is enough to lift The Last in Line: it stays last under both pilots.

## 6. Verdict

**Pre-registered verdict: Adopt.** 300 ms passes the strength part (≥ 55% with the adjusted lower bound above 50%) at
1,103 games/h, with 0 failures, which meets the protocol's "usable speed" of ≥ 1,000 games/h.

Caveats on the pass:
- The margin is thin: adjusted lower bound 50.4%.
- This is seed 0 only (stage A). Stage B, below, would tighten it.
- 1000 ms did not beat 300 ms. The real-team edge isn't significant on its own.

How to use it, given that:
- **Not as the search's bot.** At 1,103 games/h vs about 130,000 for ours, a search that plays tens of thousands of games
  per generation is out of reach.
- **As the singles re-check for finalists and held-out judges.** A 3,680-game judge of one team (184 × 20), Foul Play on both sides, takes about
  4 h at 300 ms (970 games/h).
- Step 5 shows why this matters. The four search teams lose 15–30 points when both sides are piloted by a different,
  slightly stronger bot, and Takeout moves to the top. Our singles held-out numbers are partly a measure of how well a team
  exploits our own bot.
- **No default changed:** the search, judge and `my_teams.txt` names are untouched. Wiring Foul Play in as a
  `teamfinder` judge option is the next step if you want it.

## Follow-up (same evening): Mega audit, engine gaps, overnight run

The verdict above is for the **stage-A package**. The fixes below change Foul Play, so its strength is re-tested from
scratch by the overnight run (protocol addendum 2, committed with the frozen code before any overnight game). The
overnight run has not been played yet.

### Mega audit

**Per pilot and per Mega** (`mega_audit.py table`; stage A 300 ms + step 5 logs, 3,644 holder-games per pilot):
- *brought* means sent out at least once.
- A *chance* is the start of a turn with the holder active, not yet evolved, and no Mega used yet. Showdown offers Mega
  Evolution at exactly these decisions.

| | brought | games with a chance | evolved | at first chance | evolve turn (median) |
| --- | --- | --- | --- | --- | --- |
| Foul Play, all Megas | 40% | 1,273 | 89% | 74% | 2 |
| our bot, all Megas | 70% | 1,930 | 99% | 97% | 3 |

Largest per-Mega gaps:

| Mega | Foul Play: brought / evolved / at first chance | Ours: brought / evolved / at first chance |
| --- | --- | --- |
| Garchomp | 37 / 56 / 37 | 78 / 100 / 100 |
| Sceptile | 15 / 96 / 78 | 94 / 100 / 95 |
| Metagross | 38 / 90 / 79 | 72 / 100 / 100 |
| Gyarados | 94 / 84 / 56 | 96 / 95 / 92 |

Every Mega is in `results/data/2026-12-31/mega_audit/`.

**Why it doesn't evolve.**
- I added an opt-in decision log to `fp_worker.py`. It records every search's per-option visits and mean scores, the pick,
  the command sent and the request's `canMegaEvo`.
- I played two 120-game diagnostic batches against our bot (first 60 held-out pairs, seeds 90 and 91, unused elsewhere).
- They had **84 decisions where Foul Play could Mega Evolve and didn't**. I sorted them with rules fixed before reading
  the results (`mega_audit.classify`):

| category | n | cause |
| --- | --- | --- |
| good reason to wait | 59 | 37 switches the search preferred over every move; 16 where the search clearly prefers waiting (≥ 1.33× the Mega twin's share and a mean score ≥ 0.02 higher); 6 with a second Mega Stone holder alive in the back |
| no real difference | 7 | game decided (best option's mean score ≥ 0.95 or ≤ 0.05) |
| mistake | 18 | 13 random picks between near-equal twins; 5 where visits split between a move and its Mega twin, so another option won |

Examples (logs in the data folder):
- **Good wait.** Gyarados vs Meganium-Mega (battle 3144404, turn 2): Avalanche 93% of visits (score 0.69), its Mega twin
  2% (0.55). Mega Gyarados becomes Water/Dark and loses the Flying type that makes it neutral to Grass.
- **Split.** Metagross vs Latios-Mega (3144378, turn 7): switching to Garchomp won with 16% of visits, while Ice Punch
  and Ice Punch-Mega together had 30%.
- **Random pick between twins.** Staraptor vs Mimikyu-Busted (3144411, turn 3): Blaze Kick 71% (0.53) vs Blaze Kick-Mega
  19% (0.52). Foul Play picks at random among options within 75% of the best, so near-equal twins split the choice.

**Each suspected cause, checked:**
1. **The search splitting its visits between a move and its Mega twin. Real.** It accounts for all 18 mistakes.
   - Fixed by runtime fix 6 (`FP_MEGA_MERGE=1`): Foul Play's pick rule is applied to move families. Inside the chosen
     family it evolves unless the search clearly prefers waiting, by the same threshold as above.
   - Unit tests are in `engine_followup_test.py`.
2. **The evolved form's stats, typing, ability or speed being wrong in the engine. Only Lucario-Mega-Z's ability (now fixed).**
   - I Mega Evolved all 47 Megas in our pools inside the engine through Foul Play's own state conversion, with 3
     spreads each, and compared them with Showdown (`mega_engine_check.py`).
   - All stats including Speed, types and abilities match, except Lucario-Mega-Z's Aura Guard. That is now built
     (below).
   - Mega Greninja reads Normal-type, which is correct: Protean reacts to the Splash used in the test.
   - Stat points reach the engine as stat points, and opponent spreads in the usage file are stat points too.
3. **The Mega choice getting lost between the search and Showdown. No.**
   - The search had Mega options in exactly the 226 decisions where the request said `canMegaEvo`, and in no others.
   - All 142 Mega choices carried `mega` in the command, and Showdown showed `-mega` on that same turn 142 of 142 times.
4. **Team preview undervaluing Mega holders. Not a bug.**
   - Foul Play brings holders less (40% vs 70%) because its preview is neutral to them.
   - On 36 logged preview states, a holder's bring probability is 0.50 at 300 ms (uniform for 3 of 6). At 3,000 ms it
     is 0.48: change −0.03 (se 0.03). So a longer search doesn't value holders more.
   - The engine's evaluation scores HP, status, items and Pokémon alive, with no stat or Mega term. Leaves are scored
     by that evaluation directly, with no rollouts.
   - Our bot's 80% is a design choice, not a measured optimum, so I left preview alone.

**After fix 6** (batch 3: the same 60 pairs and seeds as batch 2, with the new engine build):

| | Mega available | evolved | could but didn't | of which mistakes | at first chance | Mega chosen → `-mega` in Showdown |
| --- | --- | --- | --- | --- | --- | --- |
| before (batch 2) | 124 decisions | 71 | 53 | 11 | 67% | 71 / 71 |
| after (batch 3) | 80 decisions | 68 | 12 (11 switches the search preferred, 1 clear wait) | 0 | 85% | 68 / 68 |

Neither batch had a crash or an illegal Foul Play choice. Foul Play won 76 of 120 in batch 3 vs 65 of 120 in batch 2.
That's too few games to read as a strength change; the overnight part a tests it.

### Engine gaps: how often they come up, and what I built

Activations in all 4,431 games played so far (`ability_counts.py`):

| gap | activations | games with one | games with the holder out | done |
| --- | --- | --- | --- | --- |
| Emergency Exit | 207 | 204 | 1,227 (Golisopod, Mega or not) | **listed:** needs a mid-turn forced switch, which the engine's turn structure doesn't have |
| Stance Change | 188 | 147 | 165 (Aegislash) | **built**, with King's Shield |
| Aura Guard | 95 contact hits on Mega Lucario-Z | 56 | 127 | **built** |
| Cursed Body | 77 | 74 | not visible in the log | **listed:** needs a 4-turn Disable on the attacker's move; the engine's Disable has no duration, so the move would stay disabled until a switch |

Built, in `patch_engine.followup()` and the new build `vendor/fp/.venv-md2`:
- **Stance Change:**
  - Aegislash takes Blade forme before a damaging move and Shield forme before King's Shield, with stats recalculated.
  - It returns to Shield forme on switch-out.
  - The engine had no base stats for either forme. Before, it attacked with Shield-forme Attack: 129 vs 167 HP damage
    in the test.
- **King's Shield:** it was a volatile nothing read, so it didn't protect. Now it protects, and lowers a contact
  attacker's Attack by 1.
- **Aura Guard:** contact damage taken ×0.5, and Mold Breaker ignores it. Lucario-Mega-Z now gets it on Mega Evolution.
- **Shed Tail:**
  - It now fails with no teammate able to switch in, or with a Substitute already up.
  - It needs HP > ceil(maxhp/2) and costs ceil(maxhp/2); the engine used floor.
  - A Shed Tail that must fail is dropped from the move options (unless it is the only one), so neither side's search
    picks it.
- **Tests** (`engine_followup_test.py`):
  - 20 engine checks plus 6 checks of fix 6.
  - **0 failures** on the new build, and 14 failures on the stage-A build.
  - Each Showdown rule is tested on both sides of its boundary, for example Shed Tail at HP exactly ceil(max/2) and one
    above it.

### Overnight run (protocol addendum 2)

- **Package:**
  - Foul Play at 300 ms, engine build `.venv-md2`, fix 6 on.
  - Our bot `search-d1-allystay`, unchanged.
  - `fp_overnight.py` refuses to start with uncommitted changes in the frozen code, and refuses to resume if the code
    changed (manifest of file, engine and protocol hashes).
- **a. Foul Play vs our bot:**
  - The 184 held-out pairs, fresh seeds 1–4, both seatings: 1,472 games.
  - Same pass rule: ≥ 55% and lower 95% CI end > 50%, at most 2% failed games, at least 1,000 games/h.
- **b. Foul Play on both sides:**
  - The five teams vs the 184 held-out teams, 6 games each (5,520 games), then our bot on both sides with the same seeds.
  - Paired differences between teams, Bonferroni over the 10 pairs, on all opponents and on the 34 real teams.
- **c. Mixed pilots,** 1 game per direction (1,840 games): Foul Play on the team vs our bot, and our bot on the team vs
  Foul Play, with the same seeds as b.
  - Two effects come out: what a team gains when its opponent is our bot, and what it gains when Foul Play pilots it.
  - Each is compared with Foul Play's generic edge from part a.
  - **"Tuned to beat our bot"** if the four search teams gain more than the generic edge when the opponent is our bot.
  - **"Foul Play doesn't know how to play them"** if they gain less than the generic edge when Foul Play pilots them.
  - Both are judged on 95% CIs.
- **Quick test, 6 games per part (pipeline check):**
  - Stopped during part b: no worker was left running.
  - Resumed with the same command: part a was skipped, part b was topped up, and no job ran twice.
  - A partial line and a truncated log member were repaired.
  - The report ran on the partial data.
  - It found two harness bugs, both fixed before freezing: the resume check refused every resume, and the report hid the
    mixed-pilot table.
- **Expected time:**
  - a about 1.2 h, b about 5.5 h (plus about 3 min for our bot's arm), c about 1.5 h.
  - **Total about 8.3 h** with margin, 7.8 h at the measured speeds (Foul Play vs our bot about 1,210 games/h; Foul
    Play vs Foul Play 1,109 games/h on the new build).
  - Under 9 h, so nothing is cut.

Commands (from `teamfinder/`):

```bash
# start (and resume: the same command continues where it stopped); caffeinate keeps the Mac awake
nohup caffeinate -i nice -n 19 .venv/bin/python -u scripts/foulplay/fp_overnight.py run > data/runs/overnight.out 2>&1 &
.venv/bin/python scripts/foulplay/fp_overnight.py status    # games per part and hours left
.venv/bin/python scripts/foulplay/fp_overnight.py stop      # stops the driver and every Foul Play worker
.venv/bin/python scripts/foulplay/fp_overnight.py report    # the pre-registered analysis -> data/runs/overnight/report.md
```

- The Showdown server should already be running on port 8000. If it isn't, the driver starts it inside its own process
  group, so `stop` stops it too.
- This replaces the stage-B and judge-sized step-5 commands below for the new package.

## Follow-up 2 (2027-01-01): overnight results, brings, real teams, re-check tool, search plan

The user started the overnight run, and it finished in 8.0 h (a 1.19 h, b 5.40 h, c 1.43 h). The pre-registered report is
`results/data/2027-01-01/overnight/report.md`; its numbers are repeated here. Everything after it is new analysis of the
saved games, plus new tools. No new search was run.

### 1. Overnight results

**a. Foul Play vs our bot (new package): passes.**

| games | failed | Foul Play win % [95%, pair-clustered] | real-team pairs (63) | games/h | passes |
|---|---|---|---|---|---|
| 1,472 | 1 (0.1%) | **55.9 [53.1, 58.7]** | 59.5 [54.6, 64.3] | 1,234 | **yes** |

- This is a fresh replication on seeds 1–4 with the fixed engine and fix 6. It is tighter than stage A's
  56.2 [51.4, 61.1], and Foul Play's edge is, if anything, larger on the real teams.
- **The failed game** (and a second one in part b, I1T5 vs md-held-107, which dropped I1T5's count to 1,103) was a crash
  inside Foul Play, not in the harness. Both came from the same bug:
  - Both opponents carried Zoroark-Hisui, and in both games the opponent's Illusion broke while Zoroark was disguised as
    a teammate that had already Mega-evolved (Golisopod-Mega in part a, Salamence-Mega in part b). The worker logs show
    Foul Play's Illusion handler resetting "golisopodmega" / "salamencemega".
  - Foul Play then acted as if no opposing Mega had been seen: on its next decision it sampled a second Mega ("Sampled
    mega evolution clefable->clefablemega" / "meganium->meganiummega") and marked that Pokémon as revealed.
  - The opponent then had more "revealed" Pokémon than a bring of 3 allows. Foul Play's sampler
    (`fp/search/bss.py: sample_pkmn_to_remove`) found no unrevealed Pokémon to drop and raised IndexError.
  - 3 Illusion breaks on a Mega disguise appear in the overnight logs, and 2 of them crashed.
  - Under the pre-registered rule, the part-a game and its partner seating were dropped.
  - **Fixed for future runs (fix 7, `FP_ILLUSION_GUARD`):** when no unrevealed candidate is left, Foul Play samples
    from all reserve Pokémon with the same weights. Otherwise its behaviour is unchanged (3 new tests in
    `engine_followup_test.py`, 0 failures). The overnight run itself used the code without fix 7, as frozen.

**b. Foul Play on both sides (6 games × 184 opponents per team):**

| team | Foul Play both sides | our bot both sides | FP − ours [95%] | real 34: FP / ours |
|---|---|---|---|---|
| Takeout | **50.1** [47.1, 53.0] | 69.7 | −19.6 [−24.4, −14.7] | 46.6 / 73.0 |
| I1T2 | 48.8 [45.9, 51.8] | 67.8 | −18.9 [−23.7, −14.1] | 48.5 / 77.9 |
| I2T1 | 45.2 [42.3, 48.1] | 70.0 | −24.8 [−29.8, −19.8] | 40.7 / 76.0 |
| I1T5 | 39.2 [36.3, 42.1] | 69.2 | −30.0 [−34.8, −25.2] | 35.3 / 74.0 |
| The Last in Line | 36.2 [33.4, 39.1] | 51.1 | −14.9 [−20.2, −9.5] | 45.1 / 44.1 |

- **Rankings.** Under Foul Play the order is Takeout > I1T2 > I2T1 > I1T5 > The Last in Line. Under our bot it is
  I2T1 > Takeout > I1T5 > I1T2 > The Last in Line.
- **All opponents, Foul Play, Bonferroni over 10 pairs:** Takeout beats The Last in Line (+13.9) and I1T5 (+10.9).
  I1T2 beats The Last in Line and I1T5, and I2T1 beats The Last in Line. **Takeout vs I1T2 (+1.3 [−6.2, +8.7]) and
  Takeout vs I2T1 (+4.9 [−2.5, +12.3]) are not separated.**
- **Real 34 only:** no pair is separated under Foul Play (half-widths 13–20 points). That is why part 3 looks for more
  real teams.

**c. Mixed pilots (1 game per direction per opponent).** Cells: FF = Foul Play pilots both sides, OO = our bot pilots
both, FO = Foul Play on the team vs our bot, OF = our bot on the team vs Foul Play. The two effects are measured
against Foul Play's generic edge from part a (+5.9, se 1.4), giving an "excess" for each:
- **opponent-pilot excess:** how much more the team gains from facing our bot instead of Foul Play than a generic team
  would. Positive means tuned to beat our bot.
- **team-pilot excess:** how much more the team gains from Foul Play piloting it instead of our bot than a generic team
  would. Negative means Foul Play misplays it.

| team | FF / OO / FO / OF | opponent-pilot excess [95%] | team-pilot excess [95%] | reading (uncorrected 95%) |
|---|---|---|---|---|
| 4 search teams pooled | 45.8 / 69.2 / 59.0 / 52.3 | **+9.1 [+4.8, +13.4]** | **−14.2 [−18.1, −10.3]** | pre-registered: **both yes** |
| Takeout | 50.1 / 69.7 / 60.9 / 57.6 | +5.5 [−0.7, +11.8] | −14.0 [−20.0, −8.1] | misplayed; tuning not shown |
| The Last in Line | 36.2 / 51.1 / 42.9 / 36.4 | +4.8 [−1.3, +10.9] | −10.1 [−16.7, −3.4] | misplayed; tuning not shown |
| I2T1 | 45.2 / 70.0 / 53.8 / 51.1 | +7.9 [+1.4, +14.3] | −16.9 [−22.8, −11.1] | both |
| I1T5 | 39.2 / 69.2 / 60.3 / 49.5 | +14.5 [+8.1, +20.9] | −15.5 [−21.3, −9.6] | both |
| I1T2 | 48.8 / 67.8 / 60.9 / 51.1 | +8.5 [+2.0, +14.9] | −10.5 [−16.8, −4.1] | both |

The saved data agrees with the user's reading: I2T1, I1T5 and I1T2 were both tuned to beat our bot and misplayed by
Foul Play, while Takeout and The Last in Line were misplayed with tuning not shown. Three caveats:
- **Only the pooled verdict was pre-registered.** The per-team rows are descriptive and uncorrected. With a correction
  for 5 teams (99% intervals), misplay still holds for all five teams (upper ends −6.2 to −1.3). On tuning, only I1T5
  holds clearly, at +6.1 to +23.0. I1T2 sits exactly at 0 (+0.0 to +16.9), and I2T1 crosses it (−0.6 to +16.4).
- **"Tuning not shown" doesn't mean "not tuned".** Takeout's +5.5 and The Last in Line's +4.8 are not significantly
  smaller than I2T1's +7.9 or I1T2's +8.5. Only I1T5 stands out.
- **The two readings are not exclusive, and both point the same way:** scores from our bot overrate the search teams
  relative to what a stronger pilot gets out of them.

### 2. Brings and leads by pilot (saved games only; a hint, not proof)

`scripts/foulplay/fp_brings.py` needs no new games.
- **Our bot:** its exact three come from its own `|request|` lines in the saved logs.
- **Foul Play:** its preview pick comes from its worker log, matched to the game by worker name and start time. All
  5,519 part-b games and all 920 part-c Foul Play games matched, and every pick contains every Pokémon that
  side showed.
- **Opponent pilot held fixed:** both pilots are compared with the same kind of opponent:
  - against our bot: FO (part c) vs OO (part b);
  - against Foul Play: FF (part b) vs OF (part c).
- **Confounding:** brings are chosen per opponent, so a bring's win rate mixes bring quality with matchup.

Full tables: `results/data/2027-01-01/brings/brings.md`.

**The pilots bring very differently:**

| team | Foul Play: distinct brings, top lead | our bot: distinct brings, top lead | FP uses our bot's top-3 brings | games with ≥ 1 Mega holder: FP / ours |
|---|---|---|---|---|
| Takeout | 20, Charizard 57–61% | 3–5, Mimikyu 78–79% | 21–22% | 91–95% / 100% |
| The Last in Line | 18–20, Chandelure/Skeledirge ~35% | 9–10, Sceptile 65–68% | 5–9% | 15–21% / 100% |
| I2T1 | 15–20, Basculegion 75–77% | 6–10, Mimikyu 79–80% | 6% | 55–59% / 100% |
| I1T5 | 19–20, Mimikyu 63–64% | 8–10, Mimikyu 73–74% | 12–26% | 58–63% / 100% |
| I1T2 | 19–20, Mimikyu 49–51% | 9–11, Mimikyu 77–79% | 15–17% | 52–53% / 100% |

- Our bot always brings a Mega holder, as designed. Foul Play leaves every holder at home in 5–85% of games.
- Leaving the holders home isn't clearly costly under Foul Play:
  - I2T1 against Foul Play wins 50.0% with a holder vs 39.4% without;
  - I1T5 and I1T2 do slightly better without (43.0 vs 36.9, 49.6 vs 48.1).

**Takeout.** The gap is split into two parts:
- **play:** the same bring played differently;
- **bring mix:** how often each bring is chosen.
The play part reweights Foul Play's per-bring win rates to our bot's bring mix.

| opponent | Takeout: FP on team vs ours on team | play (same bring) | bring mix | same opponent + same bring, matched cells |
|---|---|---|---|---|
| our bot | 60.9 vs 69.7 = −8.8 | +0.0 | **−8.8** | −11.8 [−34.3, +10.7] (27 cells) |
| Foul Play | 50.1 vs 57.6 = −7.5 | **−8.3** | +0.8 | +12.4 [−4.5, +29.2] (62 cells) |

- **Against our bot,** the whole hint is in the brings.
  - Our bot always brings Charizard plus two of Mimikyu, Metagross and Sneasler: Charizard/Mimikyu/Sneasler 43%
    (71.8% wins), Charizard/Metagross/Mimikyu 39% (68.0%), Charizard/Metagross/Sneasler 18% (67.9%).
  - Foul Play picks those three only 22% of the time. It often brings Primarina and Quaquaval instead, and it leads
    Charizard instead of Mimikyu.
  - When it does use our bot's brings, it wins about as often.
- **Against Foul Play,** the brings don't explain it.
  - With the same brings, Foul Play does worse, mainly with Charizard/Metagross/Mimikyu: 41.7% (n = 144) vs 59.2%
    (n = 71).
  - The opponent-matched comparison points the other way, with a wide CI, so the "play" part isn't robust either.
- **Conclusion:** brings explain part of why Foul Play does worse with Takeout when our bot is the opponent, but not
  when Foul Play is. Part of the drop is in-game play, and these data can't pin down how much.

**Takeout against Foul Play opponents, both pilots pooled (1,288 games):**

| bring | n | win % [Wilson] | | lead | n | win % [Wilson] |
|---|---|---|---|---|---|---|
| **Charizard / Mimikyu / Sneasler** | 127 | **58.3** [49.6, 66.5] | | **Metagross** | 148 | **60.1** [52.1, 67.7] |
| Metagross / Mimikyu / Primarina | 74 | 56.8 [45.4, 67.4] | | Quaquaval | 47 | 55.3 [41.2, 68.6] |
| Charizard / Metagross / Primarina | 101 | 51.5 [41.9, 61.0] | | Primarina | 90 | 54.4 [44.2, 64.3] |
| Charizard / Mimikyu / Primarina | 233 | 51.1 [44.7, 57.4] | | Charizard | 652 | 49.8 [46.0, 53.7] |
| Charizard / Metagross / Mimikyu | 215 | 47.4 [40.9, 54.1] | | Mimikyu | 345 | 48.7 [43.5, 54.0] |

- **Best bring:** Charizard / Mimikyu / Sneasler looks best. It is the only bring that does about equally well under
  both pilots (Foul Play 58% of 52, our bot 59% of 75), and Foul Play rarely picks it (5%).
- **Best lead:** Metagross looks best, though almost all of those games are Foul Play's.
- **Caveat:** every CI overlaps 50–55%, and the brings were picked per matchup. Treat these as leads for a designed
  test (force each bring against the same opponents), not as findings.

### 3. More real singles teams

**Found: 133 complete, legal, non-duplicate real Champions BSS teams,** which quadruples the real pool from 34 to 167.
Another 10 teams are kept but flagged because a field had to be filled in.
- **Where the teams are:** `benchmarks/real_bss/teams.json`, with names `rbss-*`. Each team records its source URL,
  author, date, regulation label, context (ladder rank or event placing) and any fields that were filled in.
- **Who reads them:** `benchmarks/real_bss/import_report.json` lists every rejection with its reason. The pool is
  held-out only: `teamfinder search` never reads `benchmarks/real_bss`, and only `fp_recheck.py` loads it, as opponents.

**Sources** (collected by a helper agent; the scrapers are in the gitignored `data/runs/realbss/tools/`):
- **pokesol.app (Japanese team-report site), 166 collected:**
  - Found through the champs.pokedb.tokyo index of 2,487 singles team reports.
  - Each Pokémon is stored as structured data (species, item, ability, moves, nature, stat points). The helper converted
    it to Showdown format, translating names with PokeAPI's name tables and Showdown's Champions dex.
  - The top 16 by final rank per ladder season (M-1 to M-8), plus top Monthly Challenge finishes.
  - So the teams are transcriptions, not verbatim pastes. One spot check (rank #22, August Monthly Challenge) matched the
    article's text on every move and teammate it names.
- **Japanese blogs, 7 Reg M-D teams:** the December Monthly Challenge reports, transcribed by hand. The other 7 reports
  had their sets only in images. 1 of the 7 survived the checks.
- **Smogon:** 3 pastes from a "rate my team" thread, all dropped because they were a rater's suggestions, not played
  teams. Also the one new pkmn/teams file, dropped as a near-duplicate of a team already in the 34.
- **Dead ends:** Reddit (403), yakkun (Cloudflare), pokechamp.gg (loaded by browser script only), pokechamdb (usage
  only). No Champions OU/UU teams were found.

**Checks (`scripts/import_real_bss.py`):**

| step | rule | removed |
|---|---|---|
| collected | 177 teams, all with stat-point spreads | — |
| played teams only | a rater's suggestions are not real teams | 3 |
| legality | Showdown's validator for Reg M-D (pinned checkout). M-A/M-B teams are checked against M-D, since the rules only added things | 3 (Archaludon with Mirror Coat ×2; a Corviknight with no spread and 1 move) |
| near-duplicates | shares ≥ 5 of 6 species with an earlier kept team (16), a **training-pool** team (7), one of the 34 pkmn/teams real teams (3) or a generated held-out team (2) | 28 |
| completeness | item, ability, 4 moves, nature and spread for all 6 sets | 10 flagged (kept separately, not used by default) |
| **kept** | | **133** (M-A 25, M-B 47, M-C 52, M-D 9; 92 ladder finishes, 41 event finishes) |

**What counts as filled in:**
- Posts often give only a Mega's ability. The species' first ability is filled in and marked, e.g. Mawile "Hyper
  Cutter", Lucario "Steadfast". Those teams go to the flagged list.
- A species with only one possible ability (Gengar: Cursed Body) counts as complete, and so does a Ditto with only
  Transform.
- The other flags are 4 teams with an item left blank, 2 blog teams with a move missing, and one blog team with natures
  missing.
- **Caveat:** the regulation label on pokesol is chosen by the author.

**How many real teams are needed to separate two teams by 7 points?**
- **Noise model:** from part b, the per-opponent matchup variance of a team difference is 286 pct² on the 34 real teams
  (noisy, since it comes from only 34) and 472 on all opponents, plus 2,139 pct² per game.
- **Design:** the re-check's main score, with G games per pilot per opponent, 80% power, two-sided 5%.

| games per pilot per opponent | 1 comparison | corrected for 4 finalists |
|---|---|---|
| 2 | 220–250 | 310–350 |
| 3 | 160–190 | 230–270 |
| 4 | 130–160 | 190–230 |
| 6 | 100–130 | 150–190 |
| unlimited | 50–75 | 65–110 |

- **Roughly 130–190 real teams** at 3–4 games per opponent for a single comparison. More games per opponent only help
  down to a floor of about 50–75 teams, because matchups differ between opponents.
- **Where that leaves us:** with 167 real teams now, a one-night re-check of 3 finalists at G = 3 can detect about
  7.9 points on the real teams alone (section 4). That is close to the target, but not there. Reaching it needs about
  60–100 more real teams, or fewer finalists per night.

### 4. Re-check tool for singles finalists (`fp_recheck.py`, pre-registered)

- **Protocol:** `benchmarks/preregistered/singles_recheck_protocol.md`, committed in eb957ac before any re-check game.
  Changed before any real run: the real pool is stored as JSON, and amendment 1 sets G = 3 for the 317-opponent pool.
- **Design:**
  - Foul Play at 300 ms always pilots the opponents.
  - Each team plays every opponent G times with Foul Play piloting it (FF), and G times with our bot piloting it (OF).
  - Main score = (FF + OF) / 2 per opponent.
  - Takeout is always included, on the same opponents and the same seeds (seed = sha256("recheck|opponent|k"), shared
    by all teams and both pilots).
  - Opponents: the 184 held-out teams plus the new real pool. Real teams are reported separately.
- **Pass rule:** a finalist passes if all three hold:
  1. its main-score difference vs Takeout, paired over opponents, has its lower end above 0, using a two-sided t
     interval corrected for the N finalists (level 1 − 0.05/N);
  2. its real-team point estimate isn't below Takeout's;
  3. at most 2% of games failed.
- **Output:** the report shows all opponents, generated only and real only, with the FF-only and OF-only differences
  alongside.
- **Resumable:**
  - Opponents run in blocks of 23, in a fixed shuffled order, so a stopped run covers a balanced subset.
  - Job ids make the resume exact.
  - A manifest of code, engine, protocol, teams and opponents blocks resuming with changed settings.
  - `stop` kills the whole process group.
- **Quick test** (2 finalists, 24 + 24 games):
  - Stopped mid-block: no Foul Play worker left.
  - Resumed with the same command: it topped up the block with no duplicate job ids, and repaired a deliberately broken
    last line.
  - A resume with different teams was refused.
  - `status` and `report` ran on the partial data. 0 failed games. Report: `results/data/2027-01-01/recheck_quick/`.
- **Real pool check:** 5 direct games each way against new `rbss` teams played cleanly (0 errors).
- **One night (about 8.5 h) at the measured speeds:** 1,029 FF and 1,286 OF games/h, so one team × opponent × k costs
  6.3 s. The noise model comes from part b: matchup variance of a team difference 472 pct² on all opponents and 286 on
  real ones; 2,139 pct² per game. **With the real pool there are 317 opponents (167 real):**

| finalists (+ Takeout) | games per pilot per opponent | hours | gap detectable, all opponents (80% power, corrected) | real 167 only |
|---|---|---|---|---|
| 1 | 7 | 7.8 | 4.4 | 5.3 |
| 2 | 5 | 8.3 | 5.2 | 6.4 |
| **3** | **3** | **6.7** | **6.3** | **7.9** |
| 4 | 3 | 8.3 | 6.5 | 8.2 |
| 5 | 2 | 6.7 | 7.5 | 9.7 |

**Recommendation: 3 finalists plus Takeout, 3 games per pilot per opponent** (the default, about 6.7 h). This was
recorded as protocol amendment 1 before any real run. Without the real pool (184 opponents), the same 3 finalists would
need G = 6 for 7.7 h and detect 6.9 points, but only 14.1 points on the 34 real teams.

### 5. Search plan (proposal only, not built)

The aim is to stop a search from tuning teams to our bot as cheaply as possible.
- **Cost of the last search:** 4 islands × 50 generations × 4,480 games, 11.8 h.
- **Why not during every game:** Foul Play is about 100× slower, so even 1% of the search's games piloted by Foul Play
  would add about 7 h.
- **Which games to use:** part c shows the tuning is on the opponent side: the teams gain most when our bot pilots the
  opponent. The cheapest signal is therefore **our bot on the team vs Foul Play on the opponent** (OF, 1,286 games/h),
  played against *training-pool* opponents. The held-out and real pools stay untouched.
- **A. Leader check (main proposal).**
  - Every 10 generations, take each island's top 4 by search score.
  - Play each against 32 fresh training opponents, with Foul Play piloting the opponent: 512 games, 0.4 h per checkpoint.
  - Carry a leader's Foul Play games forward while it survives.
  - Rank elites and migrants by the mean of the search score and the accumulated Foul Play score.
  - 5 checkpoints add **about 2.0 h**; every 5 generations would add 4.0 h.
- **B. Finalist pre-screen (cheapest).**
  - At the end, re-score the top 20 candidates against 64 training opponents × 2 games (OF).
  - Pick the 3 finalists for `fp_recheck` by that score instead of by search score.
  - 2,560 games add **about 2.0 h**. This removes tuning from the final pick, but not from evolution.
- **Recommendation: A + B, about 4 h on top of an 11.8 h search (+34%),** then the 6.7 h re-check night.
- **Not the two-worker rule:** the Foul Play games must run serially with the search (no concurrent games), so these
  are added hours, not overlapped ones.
- **Open question:** A uses our bot to pilot the team, so it does nothing about Foul Play misplaying the teams. If the
  team-pilot gap matters for the real game, B could use the main score (FF + OF), which doubles its cost to about 4 h.

### Commands (from `teamfinder/`)

```bash
# plan: games per opponent that fit a night, and the detectable gap
.venv/bin/python scripts/foulplay/fp_recheck.py plan --finalists 3 --hours 8.5
# start; resume after a stop with the same command (it continues where it stopped); ~6.7 h for 3 finalists + Takeout at G = 3
nohup caffeinate -i nice -n 19 .venv/bin/python -u scripts/foulplay/fp_recheck.py run --finalists data/runs/<search-run>/finalists.txt > data/runs/recheck.out 2>&1 &
#   (or --names "Name A;Name B;Name C" from my_teams.txt; Takeout is added automatically)
.venv/bin/python scripts/foulplay/fp_recheck.py status    # games done and hours left
.venv/bin/python scripts/foulplay/fp_recheck.py stop      # stops the driver and every Foul Play worker
.venv/bin/python scripts/foulplay/fp_recheck.py report    # pre-registered analysis -> data/runs/recheck/report.md
.venv/bin/python scripts/foulplay/fp_brings.py            # brings/leads from a run's saved games (overnight by default)
```

- A full run refuses to start with uncommitted changes under `scripts/foulplay`, the protocol or `benchmarks/real_bss`.
- `finalists.txt` is what `teamfinder search` writes into its run folder.
- The tool plays every team in the file, so trim `finalists.txt` (or use `--names`) to the 3 you want.

## Follow-up 3 (2027-01-01 evening): re-check result, search safeguard, new search set up

### 1. Re-check of The Last in Line, I1T2 and I2T1 against Takeout (pre-registered, done)

- **Run:** `fp_recheck.py`, protocol `benchmarks/preregistered/singles_recheck_protocol.md` with amendment 1. 3 finalists +
  Takeout × 317 held-out opponents (150 generated, 167 real: the 34 pkmn teams + the 133 real_bss teams) × 3 games per
  pilot = 7,608 games in 7.3 h (1,040 games/h; the plan said 6.7 h). Report and rows: `results/data/2027-01-01/recheck/`.
- **Verdict: no finalist passes. Takeout stays first.**

| team | main score, all (95%) | main, real 167 | Foul Play on team | our bot on team |
|---|---|---|---|---|
| Takeout | 52.2 [49.5, 54.9] | 50.0 [46.2, 53.7] | 52.6 | 51.9 |
| I1T2 | 48.3 [45.6, 51.0] | 46.8 [43.1, 50.5] | 48.7 | 47.8 |
| I2T1 | 44.7 [42.0, 47.4] | 43.0 [39.6, 46.5] | 42.9 | 46.5 |
| The Last in Line | 34.2 [31.6, 36.8] | 31.2 [27.8, 34.7] | 33.2 | 35.1 |

Finalist − Takeout, paired over opponents, main score, corrected two-sided 98.33% (N = 3):

| finalist | all 317 | generated 150 | real 167 | FF only (95%) | OF only (95%) | pass |
|---|---|---|---|---|---|---|
| The Last in Line | −18.1 [−22.5, −13.6] | −17.3 [−24.0, −10.7] | **−18.7 [−24.7, −12.7]** | −19.3 | −16.8 | no |
| I1T2 | −4.0 [−8.3, +0.3] | −4.9 [−11.4, +1.6] | −3.1 [−8.9, +2.6] | −3.9 | −4.0 | no |
| I2T1 | −7.5 [−12.0, −3.1] | −8.2 [−15.0, −1.4] | −6.9 [−12.8, −1.1] | −9.7 | −5.4 | no |

- **The Last in Line is clearly behind Takeout on real teams: −18.7 [−24.7, −12.7]** (and on all opponents). The
  overnight run's "can't tell on the 34 real teams" is settled by the 167-team real pool.
- **I1T2 vs Takeout is unresolved:** −4.0 [−8.3, +0.3] on all opponents and −3.1 [−8.9, +2.6] on real teams. The data
  can't separate it from Takeout, and can't rule out a gap of about 8 points in Takeout's favour.
- **I2T1 is behind Takeout** (−7.5 [−12.0, −3.1], real −6.9 [−12.8, −1.1]).
- Both pilots agree: the FF-only and OF-only differences put the three teams in the same order.
- **One failed game (0.01%):** `Takeout | rbss-80939e29 | 2 | OF` (our bot on Takeout, Foul Play on a real Mawile /
  Salamence / Pawmot / Mimikyu / Glimmora / Hydreigon team). Pawmot used **Revival Blessing**; on the next decision (pick
  the fainted ally to revive) Foul Play's search returned an option with 0 visits and Foul Play's own log line divided by
  zero (`ZeroDivisionError` in `select_move_from_mcts_results`). It is the only Revival Blessing choice in the run's
  worker logs, so this is an engine gap (the revive choice isn't modelled), not a recurring crash. Dropped as the
  protocol says; listed, not fixed.

### 2. Search safeguard (score and checks built in `fp_safeguard.py` and `teamfinder.search`; the driver that runs them is a draft, see 4)

- **Checks during the search:** after generations 10, 20, 30 and 40, each island's top 4 by current score play 32 fresh
  TRAINING opponents with Foul Play (300 ms) piloting the opponent and our bot on our team (OF), 1 game each, shared
  seeds. Foul Play games accumulate while a team stays in the top 4.
- **How it is combined with our bot's score.** s_o = search score (our bot), s_f = Foul Play win share. Every team
  scores lower against Foul Play, so only the excess counts: offset = mean of s_o − s_f over the island's checked teams
  (weighted by Foul Play games), and b = s_o − s_f − offset is the team's extra tuning to our bot. It is shrunk for noise:
  w = 0.05² / (0.05² + 0.25/n_f + 0.25/(n_o + 2)), **score = s_o − w·b**. w = 0.24 after one check (32 games), 0.39
  after two, 0.55 at 128. A team with no Foul Play games keeps s_o (treated as average). This score is the search score
  everywhere: parent tournaments, halving survivors, the population and the islands' top lists. The 5-point prior sd is
  fixed in the protocol (the five overnight teams' our-bot − re-check spread is about 4 points sd including noise).
  A plain mean of the two scores (the Follow-up 2 sketch) was dropped: it would mostly add the pilot offset and the
  noise of 32 games.
- **Pre-screen:** top 5 of each island (20, Takeout itself excluded) + Takeout as reference, 64 training opponents × 2
  games, OF, shared seeds. Ranked by the same combined score over all their Foul Play games; keep the best 3 that share
  at most 3 species with each other, at most one of them a Takeout variant (shares ≥ 4 species with Takeout). The
  paired gap vs Takeout is reported but does not decide.
- **Pilot:** OF (our bot on our team) in both steps. The re-check doesn't show a better setup: FF-only and OF-only
  give the same order of the three teams, and OF games are about 25% cheaper.
- **Held-out teams are never used:** all Foul Play opponents come from `mdusage.load_pool("train")`, and the search's own
  held-out evaluation is switched off (`--heldout-games 0`).

### 3. Does the new score order the four re-checked teams more like the re-check? (short run; sanity check only)

- **Run:** `fp_safeguard.py check`. Takeout, I1T2, I2T1 and The Last in Line each played the same 64 TRAINING
  opponents × 2 games with our bot on the team and Foul Play (300 ms) on the opponent (the pre-screen's setup). That is
  512 games in about 29 min (~1,050 games/h), 0 failed. Our bot's score is the search's: all 300 training opponents × 4
  games, our singles blend on both sides. "Combined" is the new search score (shrinkage above, w ≈ 0.55 here). Data:
  `results/data/2027-01-01/fpsafe_check/`.

| team | re-check main gap vs Takeout | our bot's score (gap) | Foul Play score (gap) [95%] | combined (gap) |
|---|---|---|---|---|
| Takeout | 0 | 66.7 | 56.2 | 64.4 |
| I1T2 | −4.0 | 59.7 (−7.0) | 53.9 (−2.3) [−17.0, +12.3] | 59.9 (−4.5) |
| I2T1 | −7.5 | 64.1 (−2.6) | 60.2 (+3.9) [−8.8, +16.6] | 65.3 (+0.9) |
| The Last in Line | −18.1 | 47.1 (−19.6) | 43.0 (−13.3) [−26.5, −0.1] | 48.2 (−16.2) |

| score | Kendall tau with the re-check order | RMS error of the gaps vs Takeout |
|---|---|---|
| our bot's score | **+0.67** | **3.4 points** |
| Foul Play score alone | +0.33 | 7.2 |
| combined (new) | +0.33 | 5.0 |

- **The new score is no better. On both measures it is worse than our bot's score.** Our bot's score gets the
  re-check order right except for swapping I1T2 and I2T1, and the re-check doesn't separate those two anyway. The Foul
  Play score puts I2T1 above Takeout (+3.9), where the re-check has it 7.5 points below. That pulls the combined score the
  same way.
- **Four teams is only a sanity check.** Each team's Foul Play gap has a 95% interval about ±13 points wide at
  64 × 2 games, so this can't show the new score is worse either. What it does show is that, on these four teams, the
  Foul Play signal at pre-screen size is too noisy to improve on our bot's score on training opponents.
- Our bot's score on training opponents orders these teams fairly well. The overnight run found the tuning mostly on
  held-out opponents (our bot piloting the *opponent*), and on training opponents it shows less here.
- **Per the instruction, I stopped here, before part 4.**

### 4. The new search: not set up (stopped after part 3)

- No search settings were committed and no search was started. Drafts of the driver (`fp_search.py`: islands with the
  checks, pre-screen and finalist pick as one resumable command; island 1 seeded from Takeout plus one-step mutations)
  and of its protocol are kept outside git in `data/runs/fpsearch_draft/`. They have **not** been quick-tested, and the
  search.py hook has not run inside a real search yet.
- Planned size, for when it's decided: search 896,000 games (about 4.2 h at 75 s per generation), Foul Play checks
  2,048 games (1.9 h) and pre-screen 2,688 games (2.4 h), about 8.5 h in all.
- `teamfinder/search.py` has the opt-in pieces only: `Record.ext_*` + `shrunk_score`, `run_search(after_generation=...)`
  (checkpointed, re-run on resume), `SearchConfig.seed_mutants`, and `heldout_games = 0` skipping the held-out step.
  Defaults and existing checkpoint keys are unchanged; 443 tests pass.

### 5. What the re-check can detect

Using the re-check's actual spread (per-opponent sd of the finalist − Takeout main-score difference 31.8–32.9 points,
pooled 32.5; se 1.82 on 317 opponents, 2.43 on the 167 real ones), a finalist must really be **about 5.9 points better
than Takeout** to have an 80% chance of passing with 3 finalists (simulated with both conditions; the real-team
condition costs almost nothing). Chance of passing at a true +3: 22%; +5: 63%; +7: 92%. With 1 finalist the bar is
5.1 points, with 5 it is 6.3. The Follow-up 2 plan's 6.3 used a slightly larger variance than the re-check showed.

## Follow-up 4 (2027-01-01, late): the new search, set up with a two-stage pre-screen (not started)

User's decision after Follow-up 3: no Foul Play checks during the search; spend that time on a bigger pre-screen at the end.

### Settings and protocol (committed in 0d5b94b before any search game)

- **Protocol:** `benchmarks/preregistered/singles_md_fpsafe_protocol.md`. **Driver:** `scripts/foulplay/fp_search.py`
  (one resumable command).
- **Search:** the 2026-12-25 Reg M-D singles search (same config and legality rules, training pool, our bot's singles
  blend, population 32 / offspring 32 / immigrants 8, 32 opponents per round, eta 2, 2 workers). 4 islands × 50
  generations, seeds 101–104.
  - **Island 1 is seeded from Takeout** plus 31 one-step mutations of it (`my_teams.txt` has no other Takeout variant).
  - Islands 2–4 start from random teams with no usage prior.
  - No Foul Play games during the search, and no held-out evaluation (`heldout_games = 0`).
- **Two-stage pre-screen** (our bot on our team, Foul Play on the opponent, training opponents only, shared seeds):
  - **Stage 1:** top 5 per island (Takeout itself excluded) + Takeout, 64 training opponents × 2 games.
  - **Stage 2:** the best 8 by combined score + Takeout, the other 236 training opponents × 2 games.
  - **Ranking:** all 20 by combined score = s_o − w·(s_o − s_f − offset), with w from the Foul Play games each team
    actually played (about 0.55 at 128 games, 0.85 at 600).
  - **Kept:** the best 3 that share at most 3 species with each other, at most one Takeout variant.
  - **Reported alongside:** each team's paired gap vs Takeout on the same opponents (stage 1, stage 2, all).
  - **Saved** in `prescreen.json`: the orders by our bot's score, by the Foul Play score and by the combined score, so the
    re-check can show which one predicts best.
- **Held-out teams** (the 184, and the 133 real_bss) are never played or read. The pre-screen asserts its opponents are
  the 300 `md-train-*` teams.
- **Final test:** the existing re-check against Takeout, pass rule unchanged. It needs a true gap of about +5.9 points
  for 80% power (Follow-up 3, part 5).
- **One thing to know:** islands tend to converge to one core each. If the best 8 after stage 1 come from only one or
  two cores, the third finalist can be a stage-1-only candidate (128 Foul Play games, lower weight). The final ranking
  covers all 20 candidates for exactly that reason.

### Crash guard (fix 8)

- `fp_worker.py` now guards the Revival Blessing crash. When a search sample has no visited option, it is left out of
  the pick. If no sample is left, one of the listed options is picked uniformly at random. Every other decision goes to
  Foul Play's pick unchanged. `FP_ZERO_VISIT_GUARD=0` turns it off.
- Tests in `engine_followup_test.py`:
  - the unguarded pick reproduces the ZeroDivisionError;
  - the guarded pick returns a listed option;
  - with a dead sample, the pick equals Foul Play's on the other samples;
  - with every sample visited, picks are identical to Foul Play's (same seeds).
- 0 failures.

### Time

- Timing run today: 3 real-size generations of a random-start island at 53 s each. The 2026-12-25 medians were 59–75 s,
  before the 2026-12-26 memory-leak fix.
- **My estimate: about 10.5 h** at 75 s per generation:

| part | games | hours |
|---|---|---|
| search | 896,000 | 4.2 |
| pre-screen stage 1 | 2,688 | 2.4 |
| pre-screen stage 2 | 4,248 | 3.9 |
| **total** | | **10.5** |

- At today's 53 s it would be 9.2 h. Foul Play is taken at 1,100 games/h. Under 12 h, so no stage-2 opponents are cut.
- The re-check afterwards: about 7.3 h (the last one took 7.3 h for 3 finalists + Takeout).

### Quick test (2 islands × 3 generations, tiny population, stage 1 = 3 opponents, stage 2 = best 3 on 3 others)

- **First stop:** stopped after island 1's generation 2 event, with no Python, worker or Foul Play process left.
- **Resume:** continued at island 1 generation 3 from the checkpoint, then ran island 2.
- **Second stop:** stopped partway through stage 1 (6 of 21 games).
- **Changed-settings check:** a resume with changed settings in the manifest was refused.
- **Repair:** a deliberately broken last line was repaired on resume.
- **Finish:** the run completed with 33 Foul Play games, no duplicate job ids and 0 failed. All opponents were
  `md-train-*`.
- **Output:** `prescreen.md/json` and `finalists.txt` (3 teams, the core and Takeout-variant rules applied).
- **Re-check link:** `fp_recheck.py run --finalists data/runs/fpsearch_quick/finalists.txt --quick 4` read the 3
  finalists and added Takeout.
- Outputs: `results/data/2027-01-01/fpsearch_quick/`.

### Commands (from `teamfinder/`)

```bash
# start (about 10.5 h); the same command resumes after a stop
nohup caffeinate -i nice -n 19 .venv/bin/python -u scripts/foulplay/fp_search.py run > data/runs/fpsearch.out 2>&1 &
.venv/bin/python scripts/foulplay/fp_search.py status   # generations, pre-screen games, measured speed, hours left
.venv/bin/python scripts/foulplay/fp_search.py stop     # stops the search, its battle workers and Foul Play
# afterwards: the re-check of the 3 finalists (about 7.3 h), then its report
nohup caffeinate -i nice -n 19 .venv/bin/python -u scripts/foulplay/fp_recheck.py run --finalists data/runs/fpsearch/finalists.txt --dir data/runs/recheck2 > data/runs/recheck2.out 2>&1 &
.venv/bin/python scripts/foulplay/fp_recheck.py report --dir data/runs/recheck2
```

## Follow-up 5 (2027-01-02): the new search's result

The run finished in 8.8 h (search 4 × 50 generations, 3.2 h at 52–60 s per generation; stage 1 2.2 h; stage 2 3.4 h).
**Failed games: none.** 0 of 896,000 search games (`failed_jobs` is 0 in every generation of all four islands) and 0 of
6,936 Foul Play pre-screen games. No hang records. All pre-screen opponents were the 300 `md-train-*` teams; no
held-out team was used. Full table: `results/data/2027-01-02/fpsearch/prescreen.md`.

### Finalists (chosen by the pre-registered rule; the re-check has not been run)

The gap is the paired difference vs Takeout on the same training opponents (our bot on the team, Foul Play on the
opponent), with a 95% t interval over opponents. It doesn't decide anything; the re-check does. Foul Play share is
with a Wilson 95% CI.

| finalist | team | core | Foul Play games | reached stage 2 | Foul Play share | gap vs Takeout, all 300 opp. | stage 2 only (236 fresh opp.) |
|---|---|---|---|---|---|---|---|
| 1 | I1 g48-8 | A (Takeout's; shares 5 species with it) | 600 | yes | 54.8 [50.8, 58.8] | +1.0 [−4.7, +6.7] | +2.8 [−3.7, +9.2] |
| 2 | I4 g50-18 | D (shares 0 with Takeout) | 600 | yes | 60.5 [56.5, 64.3] | +6.7 [+0.7, +12.6] | +5.9 [−0.8, +12.7] |
| 3 | I3 g50-28 | C (shares 1, Mimikyu) | 600 | yes | 49.2 [45.2, 53.2] | −4.7 [−10.5, +1.2] | −5.5 [−12.2, +1.2] |
| ref | Takeout | A | 600 | yes | 53.8 [49.8, 57.8] | — | — |

- All three reached stage 2. The finalists share at most 1 species with each other.
- Finalist 2 is the only team ahead of Takeout on all 300 opponents with a CI above 0. It was picked from 20 candidates
  on these same games, so expect some winner's curse; its stage-2-only gap (opponents it was not selected on in stage 1)
  is +5.9 [−0.8, +12.7]. That is right at the +5.9 the re-check needs for 80% power.
- Finalist 3 ranked 9th on the combined score. The four teams above it that aren't finalists are all core-A Takeout
  variants, and I4 g49-18 is core D, so the diversity rule skipped them. It is behind Takeout on training opponents.
- Search scores (our bot, Wilson): I1 g48-8 75.3 [70.1, 80.0] (288 games), I4 g50-18 66.7 [56.8, 75.3] (96),
  I3 g50-28 69.8 [60.0, 78.1] (96), Takeout 68.2 [65.4, 70.9] (1,120).

The sets are in `results/data/2027-01-02/fpsearch/finalists.txt` (not yet appended to `my_teams.txt`; that waits for
the re-check's held-out rate). Set quirks worth a look: finalist 2's Scizor runs both Superpower and Close Combat, and
its Kangaskhan has no stone (Dragonite is the Mega); finalist 3's Contrary Serperior holds Rocky Helmet.

### Top 8 in each order

Cores: teams linked by sharing 4 or more species (the finalist rule). Core A is Takeout's (all island-1 candidates),
B is island 2, C island 3, D island 4 (plus I4 g50-14 alone as E). Takeout counts as one of the 8.

| # | our bot | Foul Play | combined |
|---|---|---|---|
| 1 | I1 g49-1 (A) | I4 g50-18 (D) | I1 g48-8 (A) |
| 2 | I1 g48-8 (A) | I4 g50-15 (D) | I1 g49-1 (A) |
| 3 | I1 g49-28 (A) | I4 g49-18 (D) | I1 g47-27 (A) |
| 4 | I1 g50-16 (A) | I1 g48-8 (A) | I1 g49-28 (A) |
| 5 | I1 g47-27 (A) | I1 g47-27 (A) | I4 g50-18 (D) |
| 6 | I3 g50-28 (C) | Takeout (A) | I1 g50-16 (A) |
| 7 | I3 g50-24 (C) | I1 g49-1 (A) | Takeout (A) |
| 8 | Takeout (A) | I1 g49-28 (A) | I4 g49-18 (D) |
| cores | 2 (A, C) | 2 (A, D) | 2 (A, D) |

- The orders disagree mostly on core D: our bot puts I4 g50-18 10th, Foul Play 1st. Core C is the reverse (our bot 6th,
  Foul Play 15th).
- Caveat on the Foul Play order: 11 candidates have 128 Foul Play games, the other 9 (and Takeout) 600, so the 128-game
  ones have wider noise; I4 g50-15 and I4 g49-18 are 2nd–3rd on 128 games.
- Island 2 (core B) has no team in any top 8 and is 8.6–11.7 points behind Takeout in stage 1.
- The saved orders are in `prescreen.json` for the re-check's "which predicts best" comparison.

### Not done

The re-check was not started (the user wants to look at the finalists first). Its command:
`fp_recheck.py run --finalists data/runs/fpsearch/finalists.txt --dir data/runs/recheck2` (about 7.3 h).

## Commands for the rest (stage-A package; superseded by the overnight run above)

- **Stage B** (seeds 1–3; the rest of the pre-registered 4-seed comparison): about 1 h per 1,104 games at 300 ms, so
  about 4 h for all three times (100 ms about 35 min, 300 ms about 1 h, 1000 ms about 2.4 h):

  ```bash
  cd teamfinder
  for ms in 100 300 1000; do
    FP_GAME_TIMEOUT=900 nice -n 19 .venv/bin/python -u scripts/foulplay/fp_match.py duel $ms \
      data/runs/foulplay/duel_${ms}.jsonl --seeds 3 --first-seed 1
  done
  .venv/bin/python scripts/foulplay/fp_analyse.py data/runs/foulplay/duel_{100,300,1000}.jsonl
  ```

- **Step 5 at judge size** (seeds 1–19, so 20 games per opponent with seed 0): 17,480 games at about 970 games/h with
  Foul Play on both sides, about **18 h**. Our arm takes a few minutes.

  ```bash
  FP_GAME_TIMEOUT=900 nice -n 19 .venv/bin/python -u scripts/foulplay/fp_rescore.py fp 300 \
    data/runs/foulplay/rescore_fp300.jsonl --seeds 19 --first-seed 1
  nice -n 19 .venv/bin/python -u scripts/foulplay/fp_rescore.py ours data/runs/foulplay/rescore_ours.jsonl --seeds 19 --first-seed 1
  .venv/bin/python scripts/foulplay/fp_rescore.py report data/runs/foulplay/rescore_fp300.jsonl data/runs/foulplay/rescore_ours.jsonl
  ```

  The runs resume by job id. Both commands append to the existing files.

## Data (`results/data/2026-12-31/`, `2027-01-01/` and `2027-01-02/`)

- `2027-01-01/overnight/`: the overnight run's rows (gzipped), report, manifest and events. The full game logs stay in
  the gitignored `data/runs/overnight/`.
- `2027-01-01/brings/`: `brings.md` and the per-game bring records (`brings_games.jsonl.gz`).
- `2027-01-01/recheck_quick/`: the re-check tool's quick-test report, manifest and events.
- `2027-01-01/recheck/`: the finalist re-check (report, manifest, events, rows gzipped; `power.py` for part 5). Game
  logs stay in `data/runs/recheck/`.
- `2027-01-01/fpsafe_check/`: the part-3 check (table, JSON, our-bot scores, Foul Play rows).
- `2027-01-01/fpsearch_quick/`: the new search driver's quick test (pre-screen report and JSON, events, finalists).
- `2027-01-02/fpsearch/`: the new search's pre-screen (report, JSON, rows gzipped), finalists, events, manifest,
  per-island histories/top lists/configs, and `summary.py` (cores, overlaps). Game logs stay in `data/runs/fpsearch/`.
- `benchmarks/real_bss/`: the real held-out pool (`teams.json`) and its import report.


- Run files are gzipped (`*.jsonl.gz`); gunzip them into `data/runs/foulplay/` to rerun the analysis scripts.
- Stage A: `duel_{100,300,1000}.jsonl.gz`, the 300 ms logs (`duel_300.jsonl.logs.gz`), and `stageA_analysis.json`.
- Step 5: `rescore_fp300.jsonl.gz` with its logs (`rescore_fp300.jsonl.logs.gz`, used for the Trick / Shed Tail turns),
  `rescore_ours.jsonl.gz`, and `control_{fp300,ours}.jsonl.gz`.
- Step 1: `megacheck_100{,_latest}.jsonl.gz`.
- Step 2: `engine_gaps.json`, `md_inventory.json`.
- Not committed (size): the other logs, which stay in `data/runs/foulplay/`.
- Follow-up: `mega_audit/`: per-Mega tables, the 84 + 12 classified decisions, decision-log extracts (decisions with
  Mega available), the 47-Mega engine check on both builds, the preview-horizon run, ability counts, and engine test outputs.
