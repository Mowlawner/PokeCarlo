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

## Commands for the rest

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

## Data (`results/data/2026-12-31/`)

- Run files are gzipped (`*.jsonl.gz`); gunzip them into `data/runs/foulplay/` to rerun the analysis scripts.
- Stage A: `duel_{100,300,1000}.jsonl.gz`, the 300 ms logs (`duel_300.jsonl.logs.gz`), and `stageA_analysis.json`.
- Step 5: `rescore_fp300.jsonl.gz` with its logs (`rescore_fp300.jsonl.logs.gz`, used for the Trick / Shed Tail turns),
  `rescore_ours.jsonl.gz`, and `control_{fp300,ours}.jsonl.gz`.
- Step 1: `megacheck_100{,_latest}.jsonl.gz`.
- Step 2: `engine_gaps.json`, `md_inventory.json`.
- Not committed (size): the other logs, which stay in `data/runs/foulplay/`.
