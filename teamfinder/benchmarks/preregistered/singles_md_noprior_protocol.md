# Pre-registered: Reg M-D singles no-prior search vs "The Last in Line" (2026-12-25)

Written and committed before any search game. The pool-building and pilot-check games (no outcomes used for anything but
the pilot description) and the baseline held-out runs (step 3, descriptive; they fix The Last in Line's per-opponent numbers
used by the pass rule) were played before this commit, with the code and pools fixed here.

## State
- Machine Mac.lan. Branch `feature/singles-md-noprior`, from `feature/pkmn-teams-opponents` at 511b8bf (Dec 16). The learned
  per-team bring policy failed its validation (`results/2026-12-16-learned-bring.md`), so **the current singles default is used**:
  `search-d1-allystay` (flat preview scorer, choice_lock on, revenge 0). No default changes in this study.
- Our team: "User Singles/The Last in Line" in `my_teams.txt`, imported unchanged (Showdown validator: legal in Reg M-D singles).

## Opponents (the only place usage is used)
- Built by `teamfinder/mdusage.py` / `scripts/experiments/md_opponents.py build` into `benchmarks/singles_md_usage.json`.
- Sources:
  - main, Reg M-D: pokemon-zone ranked singles, Season 9, ranks 1-37. The site blocks scripted access (Cloudflare 403), so
    the user's copy `benchmarks/sources/singles-usage-reg-md.md` is used.
  - second, Reg M-C: Smogon `gen9championsbssregmc-1500` 2026-11 chaos (`benchmarks/sources/...json`).
- Rank to weight: M-D rank r gets the M-C usage % of rank r (species merged over formes). M-C species outside the M-D top 37
  with M-C usage >= 1% continue the ranking (38-101) in M-C order, on the same curve.
- Team building: the anchor is drawn by weight. The other five members are drawn by weight × the geometric mean, over the
  members already chosen, of the M-C teammate lift (clipped to [0.2, 5]), × 2 when the M-D page lists the pair.
- Sets are drawn from the per-species shares, with nature-consistent spreads. Species clause and item clause apply, at most
  2 Mega Stones per team (M-C averages 1.9 Mega formes per team), and every team passes Showdown's validator.
- **TRAINING:** 300 teams, seed 20261225. **HELD-OUT:** 150 teams, seed 20261226, sharing no 6-species set with TRAINING,
  plus the 34 real pkmn/teams singles teams. The real teams are held-out only, for 184 held-out opponents in total.

## Search (no prior, training pool only)
- Config `configs/singles_md_noprior.toml`:
  - `usage_free` (no candidate reads usage stats) and `species_prior = "even"`, so every legal species is equally likely,
    then a forme of it, Megas included.
  - Sets come from Showdown's Champions random-battle sets (`rb_sets`), with the dex prior as a thin tail.
  - `sane_sets` and set sanity are on.
  - There are no Mega or other caps.
- Fresh opponents come from TRAINING only (`--opponent-pool md-usage`).
- Score: the singles blend. Our side plays `search-d1-allystay+lab50b0`: own bring in half the games and a uniform random
  bring of 3 (and lead) in the other half. Opponents play `search-d1-allystay`. Score = Beta(1,1) posterior mean, no other
  tie-break.
- 4 independent islands (`--island I/4`, seeds 1-4), none seeded with The Last in Line, Takeout or any earlier team.
- Population 32, offspring 32, immigrants 8, 32 fresh opponents per halving round, 1 game, eta 2.
- GENERATIONS: fixed in the addendum below, after the timing test and before any search game.
- 2 workers, nice 19. Each island is checkpointed every generation and resumable.

## Finalists and judging (held-out)
- Finalists: the top 3 by search score of each island (`--final-top 3`), so 12 teams, chosen on training games only.
- Judge play: each finalist, The Last in Line and the baselines play all 184 held-out opponents, 20 games each (3,680 games
  per team).
  - Pilots: `search-d1-allystay` on both sides, with our own bring.
  - CRN 1 with **shared seeds**: game k against opponent o gets the same battle seed for every team of ours.
- **Pass rule.** A finalist *outperforms The Last in Line* only if the 95% CI of its paired difference vs The Last in Line is
  entirely above 0, after a Bonferroni adjustment for 12 finalists.
  - The difference is the mean over the 184 opponents of the per-opponent win-rate difference.
  - The CI uses the t distribution with 183 df, at two-sided level 0.05/12.
  - Nothing else counts toward passing.
- Reported but not part of the rule:
  - difference vs Takeout with a 95% CI;
  - the 5 worst matchups;
  - per-member bring and lead rates, flagging members brought under 5%;
  - head to head vs The Last in Line, 200 games, CRN 1;
  - log reading for wins that come from bot mistakes (Illusion, Choice lock).
- Best-of-12 note: the "top 3 passing" are selected on the same held-out games they are reported on, which carries a mild
  optimism. The Bonferroni rule covers the pass/fail decision, not the ranking.

## Sanity check
The user was 21-22 with The Last in Line on the Showdown M-C ladder (Nov 13). If our sim puts it far above 50% on held-out,
absolute win rates are too generous and only paired differences are reported as meaningful.

## Pilot limits found before any search game
These come from 544 logged games of The Last in Line vs the 34 real teams (`scripts/experiments/lil_pilot_check.py`):
- Trick is used almost never: once in 136 games with Rotom-Mow always brought.
- Shed Tail fails in about 2/3 of uses, often below the 50% HP it needs.
- About 25% of Protects fail, mostly consecutive ones.
- Volt Switch goes into Lightning Rod and other absorbers.

The Last in Line is therefore piloted below its strength, and the comparison favours teams the bot plays well. This is
reported with the result.

## Addendum: generations (fixed after the timing test, before any search game)
- The timing test ran 1 generation of island 1 with the settings above in a scratch run dir, and its games are discarded. It
  took 47 s per generation (4,480 games, about 96 games/s on 2 workers), and the population's mean score was 0.27, starting
  from random teams.
- **GENERATIONS = 50 per island**, giving 4 × 50 × 4,480 = 896,000 search games. Expected time is about 40 min per island
  and **about 2.7 h** for all four in sequence. That is over 2 hours, so the search runs in the user's terminal:
  `bash scripts/experiments/noprior_islands.sh` (resumable: rerun the same command).
- Judging afterwards: `scripts/experiments/noprior_judge.py eval 20 <finalist pastes>`, then
  `table "User Singles/The Last in Line" "<Takeout>" <finalists>` and `h2h 200 "User Singles/The Last in Line" <finalists>`.

## Addendum 2 (user's additions, committed while the search runs and before any search result was looked at)
1. **Second bar: Takeout.** The pass rule vs The Last in Line is unchanged.
   - Each finalist also gets its paired difference vs Takeout ("Search Singles/Island 2 Top 4 (g6-42)") on the same 184
     held-out opponents with the same shared seeds.
   - That difference uses the same method: the per-opponent mean and a t CI with 183 df, Bonferroni-adjusted for 12
     finalists (two-sided level 0.05/12).
   - Labels: **beats Takeout** (adjusted CI entirely above 0), **level with Takeout** (adjusted CI includes 0) or **worse
     than Takeout** (adjusted CI entirely below 0).
   - Only "beats Takeout" counts as a real upgrade. "Level" teams are listed as alternatives.
2. **Generated vs real opponents.** Win rates are reported separately for the 150 generated held-out opponents and the 34
   real pkmn teams, each with a Wilson 95% CI over games. Paired differences vs The Last in Line and vs Takeout are also given
   per subset, as unadjusted 95% t CIs with 149 and 33 df.
   - The generated opponents come from the same recipe as the training pool, so a finalist is **flagged** as doing clearly
     worse on the real teams if either holds:
     - (a) its paired difference vs Takeout on the 34 real teams has a 95% CI entirely below 0; or
     - (b) its real-team win rate is lower than its generated-team win rate by a margin whose 95% CI excludes 0. That CI is a
       Welch two-sample CI over per-opponent win rates, 34 vs 150 opponents.
   - Flags are reported and don't change the pass rule. The width of the 34-opponent CIs is stated next to them.
3. **Bot bring vs random bring.**
   - Every finalist, The Last in Line and Takeout are also played with a uniform random bring of 3 and lead:
     `search-d1-allystay+lab100b0`. That means the same 184 opponents × 20 games, CRN 1 with shared seeds, and opponents on
     `search-d1-allystay`.
   - Both win rates are reported, plus the paired random − bot difference (95% t CI, 183 df), with the members brought
     under 5% by the bot next to them.
   - This is information only. The pass rule and both bars use the bot's bring.
