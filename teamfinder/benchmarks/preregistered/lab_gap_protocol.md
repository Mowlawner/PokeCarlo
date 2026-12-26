# Pre-registration: why do all our sim sources overestimate the real Battle Lab? Written 2026-12-14 before any game of this study

**Gap to explain.** Four teams have full real Battle Lab runs: no-prior Top 1 (66.9%, 30 games per opponent), `Search/Top 1` (30.9%), `Anti25 Top 2 Repaired` (45.3%), `Top 7 Glimmora` (61.0%), 100 games per opponent
for the last three. Our baseline copy (ours `search-d1-allystay` vs greedy opponents, `doubles-mc`, CRN 1, 60 games per opponent on the 12 lab teams; already played in `data/runs/pkmn_rescore.json`, key `lab|team`) gives
76.1 / 61.4 / 80.3 / 83.1: a mean gap (copy minus real) of **+24.2 points** (9.2, 30.5, 35.0, 22.1). Each factor below is one paired experiment on the lab copy: same teams, same 12 opponents, same dice (CRN 1), only the factor changes. Everything is
`nice 19`, 2 workers, 60 games per opponent per team (720 per team and arm).

## Factors (arms)
| id | factor | ours | opponents | teams |
|---|---|---|---|---|
| B | baseline | `search-d1-allystay` | `greedy` | all 4 |
| F1 | (1) opponent pilot strength | same | `search-d1-allystay` (same as ours) | 4 |
| F1b | (1b) our side's pilot strength (the lab, not our bot, pilots our team) | `greedy` | `greedy` | 4 |
| F2 | (2) opponent spreads | same as B | greedy, with the **standard spreads** below on the 10 lab teams that have guessed spreads (the 2 exact teams unchanged) | 4 |
| F3a | (3) opponent lineups: the lab's fixed bring/lead lineups (`benchmarks/lab_lineups.json`) | same as B | `greedy-labopp` (greedy pilot, lab's opponent lineups; isolates lineups from pilot strength) | Anti25, Glimmora (the only two with lineups) |
| F3b | (3) our lineups: the lab chooses our bring and leads | `search-d1-allystay-labours` | `greedy` | Anti25, Glimmora |
| F3 | (3) both | `search-d1-allystay-labours` | `greedy-labopp` | Anti25, Glimmora |
| ALL | everything that applies | `search-d1-allystay-labours` (lineup teams) or `search-d1-allystay` | `search-d1-allystay-labopp` (lineup teams) or `search-d1-allystay`, with standard spreads | 4 |

Lineups exist only for the two reported teams, so factor (3) is measured on those two (base gap 28.6 for them: 35.0 and 22.1). Factor (1b) is an addition to the request's list, justified by the earlier finding that the lab pilots our team too.

**Standard spreads (fixed now, applied to guessed sets only; nature, ability, item, moves unchanged):** count the set's damaging moves by category. Support (at most 1 damaging move): 32 HP, 17 Def, 17 SpD. Slow (has Trick Room, or a nature
that lowers Speed): 32 HP, 32 in the main attacking stat (Atk if physical moves >= special moves, else SpA), 2 Def. Otherwise (offence): 32 in the main attacking stat, 32 Spe, 2 HP. The existing guessed spread is the Smogon modal spread (about 3% usage per spread). The rule changes 42 of the 60 guessed sets; it is deliberately crude and maximises offence and Speed (it gives even slow bulky mons such as Kingambit 32 Speed), so F2 is an **upper bound on how much stronger spreads can matter**, not a best estimate of the lab's sets.

## What counts as explaining the gap
For each arm, the number of points closed = baseline mean minus arm mean over the teams measured (the mean gap over the same teams falls by that much), with a paired 95% interval over (team, opponent) cells (normal, 48 cells; 24 for the lineup factors).
- **partly closes**: at least 25% of the baseline gap of the teams measured (6.0 points on the four teams; 7.1 on the two lineup teams) and the interval excludes 0;
- **clearly closes**: at least 50% (12.1 points; 14.3 for the lineup factors) and the interval excludes 0;
- otherwise: does not explain.
Defaults change only for a factor that **clearly closes** the gap, and only in the lab-comparison tooling; I will report rather than guess what that change should be. Factors are not additive by assumption: ALL is its own arm (points closed together, and the unexplained remainder).

## (4) Mechanics and per-matchup residuals (descriptive; no intervention possible without real-game logs)
Per cell (the 12 opponents for three teams; the 5 cells no-prior Top 1 has real numbers for: Sand 16.7, Blastoise Salamence 43.3, Volcarona Glimmora 100, Sun TR 86.7, Golisopod Raichu 83.3): baseline copy minus real, the same after ALL, and which factor moved each cell most.
List the 10 cells furthest from the real lab (baseline and after ALL). Real cells have sd about 5 points (100 games), copy cells about 6 (60 games), so a cell gap under about 12 points is within noise. Mechanics hypotheses (Champions rules, items,
abilities) are listed with the evidence for and against and the one real-lab log that would settle each; the remainder after ALL is attributed to "lab AI and mechanics, not testable here". Also reported: Showdown's own validation of the 12 lab teams under M-C rules and the placeholder abilities.
