# The Sand baseline swing (55.7 - 66.7%) (2026-12-11)

## What was reported

Sand on the shared held-out pool (seed 9001, 150 teams x 2 games = 300 games, pilot `greedy` on both sides): 56.3, 62.3, 66.7, 55.7, 61.3, 60.0 in different runs. Pest Control: 44.0, 58.3, 58.7, 51.0, 55.0, 55.7.

## Cause: the same 300 games, redrawn only when the bot code changes

The held-out opponents are identical in every run (seed 9001), so pool composition cannot explain the swing. Results are cached per (policy hash, team, opponent):
runs on the same bot code reuse the very same 300 games (all three mono-Grass islands, no-prior, usage-prior and off-meta printed exactly 66.7 / 58.7), and every commit that
touches `bot/*.py` or `calc.py` changes the hash and draws a new 300 games. So the "swing" is a handful of independent draws, each with a standard error of about 2.8 points
(95% CI half-width 5.5): 66.7 is one lucky draw (+2.4 SE above the pooled mean) that was displayed nine times, and 55.7 an unlucky one.

## Measured per pool (fresh games, 4 game seeds each, `greedy` vs `greedy`; Wilson CI on the pooled games)

| pool | Sand, current code | Sand, code of the 66.7 runs | Pest Control, current | Pest Control, old |
| --- | --- | --- | --- | --- |
| held-out 9001 (150 usage-sampled teams x 2) | 59.3% [56.5, 62.1] (n=1200) | 61.4% [58.6, 64.1] | 53.2% [50.4, 56.1] | 56.8% [53.9, 59.5] |
| resample 9002 (150 teams) | 62.9% [60.1, 65.6] | 60.9% [58.1, 63.6] | 54.3% [51.5, 57.1] | 55.4% [52.6, 58.2] |
| resample 9003 (150 teams) | 58.9% [56.1, 61.7] | 58.7% [55.9, 61.4] | 54.8% [51.9, 57.5] | 55.0% [52.2, 57.8] |
| Battle Lab (12 lineups x 100 games) | 59.8% [57.0, 62.6] | 59.1% [56.3, 61.8] | 47.6% [44.8, 50.4] | 52.0% [49.2, 54.8] |
| M-D smoke pool (5 teams x 60 games) | 57.3% [51.7, 62.8] | 50.7% [45.0, 56.3] | 61.7% [56.1, 67.0] | 51.0% [45.4, 56.6] |

(Per-run SD with 300 games is 2-4 points, consistent with binomial noise; the smoke pool has only 5 opponents.)

## Findings

- Sand is about **60%** against the usage-sampled pools whatever the resample (58.7-62.9%) and 59-60% on the Battle Lab; the old and the new code agree within noise.
  The reported 66.7% was the high end of one draw. Pest Control is about 54-55% on the usage pools and 48-52% on the Lab.
- Pool composition is not the cause: three independent 150-team pools give the same Sand rate within 2 points.
- Consequence for the earlier write-ups: baselines quoted from a single 300-game draw have +-5.5 points of noise, and finalists are compared against a baseline that can sit up to
  6 points above or below its true rate. Rates for teams and baselines should be compared from runs of the same bot code (as the searches do) and the claim "does not beat Sand"
  should use a baseline measured on more games. The mono-Grass conclusion (about 40% vs about 60%) is unaffected; the "no-prior beats Sand" comparison is made in the robust check, where both are measured on the same cells.
