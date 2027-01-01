# Singles finalist re-check against Foul Play: protocol

Written 2027-01-01 and committed before any re-check game. The tool is `scripts/foulplay/fp_recheck.py`, and its analysis
is `scripts/foulplay/fp_recheck_report.py`.

## Why

The overnight run (`results/2026-12-31-foul-play-singles.md`, follow-up 2) showed two things about the search teams:
they were partly tuned to beat our bot, and Foul Play plays them worse than our bot does. A singles search's finalists
are therefore re-checked with Foul Play always piloting the opponents. Takeout is the fixed baseline.

## Design

- **Teams:** the finalists of one singles search (its `finalists.txt` or a list of names in `my_teams.txt`) plus
  Takeout (`Search Singles/Island 2 Top 4 (g6-42) (19-opp held-out 82%)`), which is always included.
- **Opponents:** the 184 held-out singles teams (150 generated plus the 34 real pkmn/teams teams). If the file exists,
  the separate real held-out pool `benchmarks/real_bss/teams.json` (complete teams only, names `rbss-*`; built by
  `scripts/import_real_bss.py`) is added. (Amended before any real run: the pool is stored as JSON, not as a team file.) "Real" means the 34 plus
  that pool. None of these teams are ever used for training or search.
- **Pilots:** Foul Play at 300 ms per decision (build `vendor/fp/.venv-md2` with engine fixes, runtime fix 6) always
  pilots the opponent. Each team plays every opponent in G games with Foul Play piloting the team (**FF**) and G games
  with our bot (`search-d1-allystay`) piloting the team (**OF**).
- **Seeds:** game k against opponent O uses the battle seed sha256("recheck|O|k") for every team and both pilots. The
  team side challenges and reseeds.
- **Order:** the opponents are shuffled with a fixed seed (20270101) and split into blocks of 23. Each block runs its FF
  games, then its OF games, so a stopped run covers a balanced random subset of opponents. It runs 2 games at a time
  under nice 19.
- **Freeze:** the run writes a manifest with hashes of the code, the engine build, the protocol, the teams and the
  opponent list, plus the settings. It refuses to resume if any of these differ, and a full run refuses to start with
  uncommitted changes to the frozen paths.

## Scores and pass rule

- Per team T and opponent O, FF(T, O) and OF(T, O) are the mean results over the valid games (a win counts 1, a tie 0.5).
  The **main score** is (FF + OF) / 2. An opponent counts for a team only if both pilots have at least one valid game.
- **Finalist F vs Takeout:** per-opponent differences of the main score, main(F, O) − main(Takeout, O), over the
  opponents valid for both teams. The mean has a t interval over opponents, two-sided at level 1 − 0.05/N, where N is
  the number of finalists (Bonferroni).
- **F passes** if all three hold:
  1. on all opponents, the corrected lower end of the difference is above 0;
  2. on the real teams, the point estimate of the difference is not below 0 ("don't score lower than Takeout on the
     real teams"; with so few real teams, a CI rule here would have almost no power);
  3. at most 2% of all games failed (crash, timeout or harness error). Failed games are dropped.
- **Reported for every finalist:**
  - all opponents, generated only and real only (the real-only interval is corrected the same way);
  - the FF-only and OF-only differences, uncorrected 95%;
  - every team's absolute main score.
  Only the rule above decides.

## Size

Measured speeds (overnight, 2027-01-01) are 1,029 FF games/h and 1,286 OF games/h, so one (team, opponent, k) costs
about 6.3 s. The noise model comes from overnight part b. The per-opponent matchup variance of a team difference is
472 pct² on all opponents and 286 on the real ones; the per-game variance is 2,139 pct². The gap detectable with 80%
power after correction, at 184 opponents and about 8.5 h (`fp_recheck.py plan`):

| finalists (+Takeout) | games per pilot per opponent | hours | detectable gap, all opponents | real only (34) |
|---|---|---|---|---|
| 1 | 13 | 8.4 | 5.2 | 10.2 |
| 2 | 8 | 7.7 | 6.2 | 12.4 |
| **3** | **6** | **7.7** | **6.9** | 14.1 |
| 4 | 5 | 8.0 | 7.4 | 15.3 |
| 5 | 4 | 7.7 | 8.0 | 16.8 |

**Recommendation:** 3 finalists plus Takeout, with 6 games per pilot per opponent (the tool's default, about 7.7 h). If
a real pool is added, the opponent count grows; re-run `plan` and lower G so the total stays within one night.

### Amendment 1 (2027-01-01, before any real run): with the real pool

`benchmarks/real_bss/teams.json` now holds 133 complete real teams, so there are 317 opponents (167 real). Re-running
`plan` (same rates and noise model) gives:

| finalists (+Takeout) | games per pilot per opponent | hours | detectable gap, all opponents | real only (167) |
|---|---|---|---|---|
| 1 | 7 | 7.8 | 4.4 | 5.3 |
| 2 | 5 | 8.3 | 5.2 | 6.4 |
| **3** | **3** | **6.7** | **6.3** | **7.9** |
| 4 | 3 | 8.3 | 6.5 | 8.2 |
| 5 | 2 | 6.7 | 7.5 | 9.7 |

**Recommendation:** 3 finalists plus Takeout at G = 3 (the tool's default is now 3; about 6.7 h). The pass rule is
unchanged.
