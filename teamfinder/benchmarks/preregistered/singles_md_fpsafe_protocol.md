# Reg M-D singles search with a two-stage Foul Play pre-screen: protocol

Written 2027-01-01 and committed before any search game. One resumable command, `scripts/foulplay/fp_search.py run`,
runs the search and the pre-screen. The combined score is `teamfinder.search.shrunk_score`; the Foul Play games use
`scripts/foulplay/fp_safeguard.py`. The final test is `scripts/foulplay/fp_recheck.py` under
`benchmarks/preregistered/singles_recheck_protocol.md`, **unchanged**.

## Why

The overnight run showed that our searches partly tune teams to beat our own bot. The 2027-01-01 re-check found that none
of The Last in Line, I1T2 and I2T1 beats Takeout with Foul Play piloting the opponents. Foul Play checks *during* the
search were dropped: a 512-game check on the four re-checked teams found their score no better than our bot's (results
note, Follow-up 3). That time goes into a larger pre-screen at the end instead. This was the user's decision.

## Search (the 2026-12-25 M-D search, except where marked)

- Config `configs/singles_md_noprior.toml`, with the same legality rules:
  - every Reg M-D legal species, Megas uncapped;
  - Showdown's Champions random-battle sets with set sanity;
  - `usage_free`, `species_prior = "even"`.
- Fresh opponents come from the TRAINING pool only (`--opponent-pool md-usage`: `mdusage.load_pool("train")`, 300 teams).
- Pilots: our side `search-d1-allystay+lab50b0`; opponents `search-d1-allystay`. Score = Beta(1,1) posterior mean.
- Sizes: population 32, offspring 32, immigrants 8, 32 fresh opponents per halving round, 1 game, eta 2. 2 workers,
  nice 19.
- **4 islands × 50 generations**, run one after another. Seeds 101–104 (**changed**: the last search used 1–4).
- **Island 1 is seeded from Takeout** (changed). Its initial population is Takeout plus 31 one-step mutations of it
  (`SearchConfig.seed_mutants`), because `my_teams.txt` holds no other Takeout variant. Islands 2–4 start from random
  teams with no usage prior, as before.
- **No Foul Play games during the search.** The in-search checks are off.
- **No held-out evaluation inside the search** (changed: `heldout_games = 0`).

## Pre-screen (our bot on our team, Foul Play on the opponent, training opponents only)

All games: our bot (`search-d1-allystay`, own bring) pilots our team; Foul Play (300 ms, `.venv-md2`, fixes 6–8) pilots
the opponent ("OF", as in the re-check). Game k against opponent O has the same seed for every team in a stage.

- **Candidates:** the top 5 of each island by search score among teams with at least 64 search games, excluding Takeout
  itself. That gives 20 candidates. Takeout is always added as the reference.
- **Stage 1:** the candidates plus Takeout play 64 training opponents (sample seed 20270102) × 2 games. That is 2,688
  games.
- **Stage 2:** the best 8 candidates by combined score after stage 1, plus Takeout, play the other 236 training
  opponents × 2 games. That is 4,248 games.
- **Combined score** (the same for both stages):
  - s_o = search score (our bot);
  - s_f = the team's win share over all the Foul Play games it actually played (128, or 600 with stage 2);
  - offset = the mean of s_o − s_f over the 20 candidates, weighted by Foul Play games;
  - w = 0.05² / (0.05² + 0.25/n_f + 0.25/(n_o + 2)), the noise weight for the games played: about 0.55 at 128 Foul
    Play games, 0.85 at 600;
  - **combined = s_o − w · (s_o − s_f − offset)**.
- **Final ranking:** all 20 candidates by combined score, each with the games it actually played.
- **Finalists:** go down the ranking and keep a candidate unless:
  - it shares 4 or more species with a finalist already kept; or
  - it would be a second Takeout variant (shares 4 or more species with Takeout).

  Stop at 3. If fewer than 3 qualify, the re-check runs with fewer, and its correction N shrinks with them.
- **Compared with Takeout on the same opponents:** the paired OF difference vs Takeout, with a 95% t interval over
  opponents, on stage 1, on stage 2, and on all the opponents the candidate played. This is reported and does not decide.
- **Saved for the re-check** (`prescreen.json`): the order of the candidates and Takeout by our bot's score, by the Foul
  Play score and by the combined score, so the re-check can show which one predicts it best.

## Held-out teams

Held-out teams are never played and never read for a decision in the search or the pre-screen. That covers the 150
generated held-out teams, the 34 real pkmn/teams teams and the 133 real_bss teams. The pre-screen asserts that its
opponents are the 300 `md-train-*` teams.

## Final test and pass rule (unchanged)

The finalists in `data/runs/fpsearch/finalists.txt` go to the existing re-check against Takeout. It uses its protocol,
G = 3, 317 held-out opponents (167 real) and its pass rule unchanged. A finalist passes if all three hold:
1. the paired main-score difference vs Takeout has the lower end of its two-sided 1 − 0.05/N t interval above 0, on all
   opponents;
2. the real-team point estimate is not below 0;
3. at most 2% of games failed.

Only that rule decides whether a finalist is better than Takeout. With the re-check's actual spread, a finalist must
really be about **5.9 points** better than Takeout to pass with 80% probability at N = 3.

## Size and time

- **Search:** 896,000 games.
  - A 3-generation timing run today took 53 s per generation.
  - The 2026-12-25 islands had medians of 59–75 s; their stalls came from a memory leak fixed on 2026-12-26.
  - At 75 s per generation: about 4.2 h.
- **Pre-screen:** 6,936 games at about 1,100 games/h (today's check ran at 1,050–1,100): 2.4 h + 3.9 h.
- **Expected total: about 10.5 h** (about 9.2 h if generations stay at 53 s). That is under 12 h, so no stage-2
  opponents are cut.
- The re-check afterwards is a separate run of about 7.3 h (the last one).

## Failed games and resume

- Search jobs that fail twice count as no games, as before. Failed Foul Play games (crash, timeout) are dropped, not
  counted as losses, and their count is reported. If more than 2% of the pre-screen's Foul Play games fail, that is
  investigated before the re-check.
- **Resume:** every island checkpoints after every generation, and Foul Play games resume by job id. Stage 2's teams
  follow deterministically from the finished stage-1 rows.
- **Freeze:** a manifest of code, engine, config, protocol, settings and Takeout blocks resuming if anything changed. A
  full run refuses to start with uncommitted changes to the frozen paths.
