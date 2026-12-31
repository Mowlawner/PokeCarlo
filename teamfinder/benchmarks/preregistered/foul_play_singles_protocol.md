# Pre-registered: Foul Play vs our bot as the Reg M-D singles pilot (2026-12-31)

Written and committed before any step-4 comparison game. Games played before this commit are setup checks only:
smoke games and the two-Mega-Stone check (`data/runs/foulplay/smoke_*`, `megacheck_*`). Their outcomes are not used for anything below.

## State
- Branch `feature/foul-play-singles` off master 62d1b9b. Local Showdown only (pinned 59d1ddf, port 8000, `--no-security`).
- **Foul Play** github.com/pmariglia/foul-play at **8f541f80f91f960603673796559f796b10ccf0fb** (2026-10-03), in its own venv
  `vendor/fp/.venv-latest` (Python 3.13, requests 2.33.0, websockets 14.1, python-dateutil 2.8.0).
- **poke-engine** github.com/pmariglia/poke-engine at **61a305ae0e143d1a10c070386166737f305f7ae1** (latest, 2026-12-26), built
  from source with `--features poke-engine/bss --no-default-features` (Champions + BSS team preview; not the terastallization
  build in requirements.txt).
  - Small Reg M-D data fixes are applied to the 61a305a sources by `scripts/foulplay/patch_engine.py` (diff in
    `scripts/foulplay/engine_md_fixes.patch`), each checked against Showdown 59d1ddf's Champions dex.
    - Mega abilities: Golisopod Tough Claws, Garchomp-Z Levitate, Absol-Z Sharpness, Heatran Water Compaction.
    - Mega Starmie base Attack 100.
    - Moves: Make It Rain 120 BP / 95%; Rock Slide 95% with a 20% flinch; Freeze-Dry without a freeze chance; Armor Cannon's Def/SpD drop.
    - Toxic Boost 2x, physical moves only.
  - Foul Play's requirements pin 0.0.48 (tag v0.0.48 = bcf1382, 2026-07-19). That build is kept in `vendor/fp/.venv` for the
    gap audit, but it lacks the Champions Megas added in September: Golisopod, Garchomp-Z, Baxcalibur, Excadrill and
    Lucario-Z never Mega Evolve. The latest commit adds them, so the comparison uses the latest commit.
- Runtime fixes, applied in `scripts/foulplay/fp_worker.py` (the vendor clone stays at the pinned commit):
  1. A Mega forme with no usage entry has count None, which crashed BSS team preview. Missing counts become 1.
  2. The moveset sampler loops until a move with chance ~1e-9 is accepted, which hung the worker. Chances are floored at 0.001.
  3. Foul Play's data: Heatran-Mega's ability is Water Compaction; Rock Slide is 95% with a 20% flinch.
  4. Opposing Garchomp, Lucario and Absol can now be guessed as their Mega-Z forme. Foul Play only looked up mega / megax / megay.
- Information: Foul Play logs in to the local server without the public login server. Its guesses for opponents' sets come
  from `fp/data/smogon_stats_cache/gen9championsbssregmd-0.json`, written by `scripts/foulplay/fp_usage.py`.
  - The per-species sets are the same Smogon M-C 2026-11 @1630 file our bot uses.
  - Species usage is rescaled to our Reg M-D weights (`benchmarks/singles_md_usage.json`).
  - Neither bot has set data for the 12 species new in M-D.
- **Our bot:** `search-d1-allystay`, the current singles default, with its own bring.

## Design (step 4)
- **Pairs:** the 184 held-out teams (150 usage-built + 34 real pkmn teams) in a fixed shuffled cycle (`random.Random(20261231)`).
  Pair i = (team i, team i+1), so there are 184 pairs and every team is in two of them.
- **Duplicate games:** for each pair (X, Y) and seed k, both seatings are played: Foul Play on X vs our bot on Y, then Foul Play
  on Y vs our bot on X.
  - Both games get the same battle seed (`/editbattle reseed`, sent by our player).
  - Each side picks its own bring of 3 and lead.
  - So only the piloting differs between the two games.
- **Thinking times:** Foul Play at 100, 300 and 1000 ms per decision (team preview uses the same time). One search thread, parallelism 1.
- **Hardware:** 2 slots (two games at once), each a Foul Play worker plus one of our players. Everything runs under nice 19, with
  no other games on the machine.
- **Timing pilot** (20 smoke games at 1000 ms, outcomes unused): 491 games/h. Earlier smoke games at 100 ms ran at about 2,400/h.
  - The full plan (4 seeds, 1,472 games per thinking time) is estimated at about 4.7 h, which is over 2 h.
- **Stage A (this study):** seed k = 0, all 184 pairs × 2 seatings = **368 games per thinking time**, 1,104 games in total.
  - If the full plan would take more than 2 hours, stage A is the smaller run.
  - Stage B (seeds 1–3, the rest of the full comparison) is listed with its command and time estimate, not run here.

## Measures
- **Foul Play score per pair:** the mean over its games in that pair (win 1, tie ½, loss 0).
- **Win rate:** the mean over pairs.
- **CI:** t interval over the 184 pairs (clustered by pair; 183 df). The Wilson CI over games is reported alongside.
- **Real teams:** the same measure over the pairs that contain at least one of the 34 real pkmn teams.
- **Failures:** Foul Play crashes, timeouts (900 s per game), worker deaths and harness errors are counted and listed.
  - A failed game is dropped together with its partner seating, so pairs stay balanced.
  - If more than 2% of games fail at a thinking time, that time cannot pass.
- **Illegal choices:** Showdown `|error|` replies to Foul Play, and separately to our bot, counted per game.
- **Speed:** games per hour over the whole run at each thinking time, with both slots busy. Mean Foul Play think time per decision is also reported.

## Pass rule (fixed here)
- Foul Play **passes at thinking time T** when all of these hold:
  - its win rate is at least 55.0%;
  - the lower end of its pair-clustered CI is above 50.0%. The CI is two-sided 1 − 0.05/3, Bonferroni over the three thinking times;
  - at most 2% of games failed;
  - the speed is usable.
- **Usable speed:** at least 1,000 games per hour on the 2-slot setup. That lets a 3,680-game judge of one team (184 × 20)
  finish in under 4 hours.
- **Verdict:**
  - **Adopt** as the singles pilot for team testing: it passes at some T with at least 1,000 games/h.
  - **Adopt only for re-checking finalists:** the strength part passes only at a T with 100 to 1,000 games/h.
  - **Don't adopt:** the strength part fails at every T, or passes only below 100 games/h.
- **Step 5** (both sides piloted by Foul Play, re-scoring Takeout, The Last in Line, I2T1, I1T5 and I1T2) runs only if some T passes the strength part.
  - It uses the fastest passing T.
  - Its design is fixed in an addendum before its games.
- Reported but not part of the rule: Foul Play's Mega use, and Trick / Shed Tail use (from logs), on both sides.

## Addendum 1: step 5 design (written after stage A at 100 and 300 ms, before any step-5 game)
- **Trigger:** 300 ms passed the strength part (56.2% [51.4, 61.1], adjusted CI [50.4, 62.1], 0 failures, 1,103 games/h).
  - 100 ms did not pass.
  - 1000 ms was still running when this addendum was written; per the protocol, step 5 uses the fastest passing time, 300 ms.
  - The 1000 ms run finished before this commit: 55.2% [50.1, 60.2], adjusted CI [49.0, 61.3], 455 games/h. It did not
    pass and does not change the choice of 300 ms.
  - Pipeline check (4 games per arm, `rescore_pipecheck_*`, not used): Foul Play vs Foul Play runs at about 900 games/h.
- **Teams:** Takeout (`Search Singles/Island 2 Top 4 (g6-42)`), The Last in Line (`User Singles/The Last in Line`), I2T1
  (`Island 2 Top 1 (g6-36)`), I1T5 (`Island 1 Top 5 (g6-92)`) and I1T2 (`Island 1 Top 2 (g6-70)`), each from `my_teams.txt`.
- **Games:** each team plays all 184 held-out teams, 1 game each (seed k = 0), so 920 games per pilot.
  - **Arm FP:** Foul Play at 300 ms pilots both sides.
  - **Arm ours:** `search-d1-allystay` pilots both sides.
  - Both arms use the same battle seed per game, sha256 of (team, opponent, k), sent as the reseed by the team's side.
  - Script: `scripts/foulplay/fp_rescore.py`. 2 games at a time, nice 19.
- **Timing:** estimated at 1 h for arm FP and a few minutes for arm ours. A judge-sized run (20 games per opponent, 18,400
  games per pilot) would take about 20 h, so this is the smaller first run. The command for the rest goes in the results note.
- **Reported (descriptive, no pass rule):**
  - per-team win % with Wilson CIs under each pilot;
  - the paired difference FP − ours per team (t over 184 opponents);
  - the rank order of the five teams under each pilot;
  - the real-34 split;
  - comparison with our bot's 20-game held-out judge numbers.
- **What counts as a changed ranking:** a team pair whose order differs between the pilots *and* whose
  difference-in-differences (team A's FP − ours minus team B's FP − ours) has a 95% CI excluding 0. Any other order change is
  reported as within noise.
- **Trick and Shed Tail:**
  - The Last in Line carries both (Orthworm: Shed Tail; Rotom-Mow: Choice Scarf Trick).
  - From the logs of its 184 games under each pilot: how often each move is used; whether Trick lands, and onto what; who
    receives the Shed Tail substitute and what it does next.
  - Key turns are quoted.

## Addendum 2: Mega audit fixes and the overnight run (written before any overnight game)
- **Why:** the 2026-12-31 results (stage A, step 5) were played with the old package. The Mega audit and the engine-gap
  follow-up changed Foul Play, so the overnight run tests the **new package** from scratch. Stage A is not pooled with it.
- **New package (frozen by the commit that adds this addendum):**
  - Engine: poke-engine 61a305a + `scripts/foulplay/patch_engine.py` (the stage-A data fixes plus `followup()`), built
    into `vendor/fp/.venv-md2` with `--features poke-engine/bss --no-default-features`.
    - Aura Guard (Lucario-Mega-Z) halves contact damage taken, and Mold Breaker ignores it.
    - Stance Change: Blade forme before a damaging move, Shield forme before King's Shield, and back to Shield on
      switch-out. King's Shield now protects and lowers a contact attacker's Attack by 1.
    - Shed Tail fails with no teammate able to switch in, needs HP > ceil(maxhp/2) and costs ceil(maxhp/2). A Shed
      Tail that must fail is dropped from the move options.
    - Tests: `scripts/foulplay/engine_followup_test.py`, 0 failures on .venv-md2. 14 of its checks fail on the stage-A build.
  - Foul Play runtime fix 6 (`fp_worker.py`, `FP_MEGA_MERGE=1`): Foul Play's pick rule is applied to move families (a
    move plus its Mega twin). Inside the chosen family it Mega Evolves unless the search clearly prefers waiting
    (≥ 1.33× the twin's share and a mean score ≥ 0.02 higher).
  - Our bot: `search-d1-allystay`, unchanged.
- **Freeze:** `scripts/foulplay/fp_overnight.py` writes a manifest at the first start: git HEAD, hashes of
  `scripts/foulplay/*.py`, the patch file, the protocol and the engine `.so`. A resume with different code is refused.
  The full run refuses to start with uncommitted changes under `scripts/foulplay` or in this file.
- **One command, in this order** (Foul Play at 300 ms only, since 1000 ms was no better in stage A; 2 games at a time;
  nice 19):
  - **a. Foul Play vs our bot:**
    - The same 184 held-out pairs as stage A, **fresh seeds 1–4**, both seatings: 1,472 games, played seed by seed.
    - Pass rule, unchanged:
      - Foul Play's win rate is ≥ 55%, and the lower end of its pair-clustered 95% t CI is > 50%. There is one
        thinking time, so no Bonferroni.
      - At most 2% of games failed (a failed game is dropped with its partner seating).
      - At least 1,000 games/h.
    - Also reported: real-team pairs, Wilson over games, illegal choices per side, and Mega use.
  - **b. Foul Play on both sides:**
    - Takeout, The Last in Line, I2T1, I1T5 and I1T2 vs the 184 held-out teams, seeds 1..G, with G = B_GAMES. Then
      our bot on both sides with the same seeds.
    - Per team: win % (Wilson) under each pilot, and FP − ours paired by opponent.
    - Paired differences between teams: for each of the 10 team pairs, the per-opponent difference of mean scores, t
      over opponents, **Bonferroni over the 10 pairs** (two-sided 99.5%). Done on all 184 opponents and on the 34 real
      teams, under each pilot.
    - A pair "differs" when its corrected CI excludes 0.
  - **c. Mixed pilots:**
    - Seeds 1..C_GAMES (the same seeds as b). For each team T and opponent O, two games: Foul Play on T vs our bot on
      O, and our bot on T vs Foul Play on O.
    - Per (T, O), with cells FF and OO from b (means over all their games), and FO and OF from c (FO: Foul Play pilots
      T; OF: our bot pilots T):
      - opponent-pilot effect = ((FO − FF) + (OO − OF)) / 2. This is how much T gains when its opponent is our bot
        instead of Foul Play.
      - team-pilot effect = ((FO − OO) + (FF − OF)) / 2. This is how much T gains when Foul Play pilots it instead of
        our bot.
    - For a generic team, both effects equal Foul Play's edge from part a (e = win rate − 50%). **Excess** = effect − e.
      Its 95% CI is normal, with the SE combining the t SE over opponents and part a's SE.
    - Pooled over the four search teams (Takeout, I2T1, I1T5, I1T2; per-opponent average), and per team, with The Last
      in Line as the non-search control.
    - **"Tuned to beat our bot":** the pooled opponent-pilot excess is > 0, with the CI excluding 0.
    - **"Foul Play doesn't know how to play them":** the pooled team-pilot excess is < 0, with the CI excluding 0.
    - Both, either or neither can hold.
- **Size and time:** B_GAMES = 6 and C_GAMES = 1, fixed in `fp_overnight.py`.
  - Speeds on `.venv-md2`, 2 games at a time:
    - Foul Play vs our bot: about 1,210 games/h (the two 120-game audit batches).
    - Foul Play vs Foul Play: 1,109 games/h (a 50-game timing run, outcomes unused).
  - Estimate with margin (1,200 / 1,000 / 1,200 games/h):
    - a: 1,472 games, about 1.2 h.
    - b: 5,520 games, about 5.5 h, plus our bot's arm in a few minutes.
    - c: 1,840 games, about 1.5 h.
    - Total about **8.3 h** (7.8 h at the measured speeds). That is under 9 h, so nothing is cut.
  - C_GAMES = 2 would add 1.5 h and need b cut to 5 games, so c stays at 1 game per direction (the 2x2 contrasts are
    still about ±4 points pooled over the four search teams).
  - If the total were over 9 h, games would be cut from b first.
- **Quick test (pipeline check, outcomes unused):** `fp_overnight.py run --quick 6` into `data/runs/overnight_quick`.
  - Stopped with `fp_overnight.py stop` during part b; no worker was left running.
  - Resumed with the same command: part a was skipped, part b was topped up from 2 to 6, and no job id repeated.
  - A partial last line and a truncated gzip member (a kill mid-write) were repaired on the next start.
  - The report ran on the partial data.
  - Two harness bugs it found were fixed before any overnight game:
    - the manifest check compared tuples with lists, so it refused every resume;
    - the report hid the mixed-pilot table unless all four search teams had data.
- **Reported, not part of any rule:**
  - Mega use per pilot (`mega_audit.py table`).
  - Trick and Shed Tail use (`fp_logs.py trickshed`) in part b.
  - The four abilities' activations (`ability_counts.py`).
