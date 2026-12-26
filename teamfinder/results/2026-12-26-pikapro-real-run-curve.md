# Pikapro real run: health and hourly curve (training stopped at its 8-hour cap; no final test yet)

Protocol: `2026-12-25-pikapro-real-run-protocol.md` (addendum committed before this note, after the run ended). Run dir `vendor/pikapro/work/real` (gitignored).

## Health
- Final checkpoint `final.pt` (update 25,005) saved, loads, all weights finite. 7 evaluations (`eval_01..07.pt`), `STOPPED.txt`: wall-clock cap 8.00 h, 468.5 training minutes.
- 0 tracebacks, 0 errors, 0 NaN/non-finite losses. 3 starts, 2 resumes, both after manual stops by the user in the first 5 minutes (STOP file at update 159, an earlier stop at update ~20); no crashes.
- Every bot evaluation: 0 invalid choices, 0 fallbacks, 0 unfinished games (the `bridge_problems` field of each eval).
- About **51.5 million games** (sum of the logged 10-update windows; includes the 10% against `simple_heuristics`; the last 5 updates and the few updates lost at the two resumes are not counted).
  **1,830 games/s** of training time (28,110 s), 1,790 games/s over the 8 h wall clock; each evaluation cost about 100 s.
- Time split of the run: policy inference 18,506 s (66%), learning 6,813 s (24%), battles 1,931 s (7%).

## Hourly curve (win rate of the net, same team on both sides; vs bot n=300 per evaluation = 25 games per direction on each of 6 teams)
The per-team cells are percentages of 50 games each (Wilson CI about ±13 points). The `vs ...` columns are Wilson 95% CIs over 1,200 games on the six mirror teams.

| eval | update | vs bot pooled (n) | Takeout | I1T5 | I2T3 | I1T1 | TheLastInLine | I1T2 | vs heuristics | vs anchor | vs prev | vs 3 back |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 3206 | 17.7 [14,22] (n=300) | 24 | 4 | 16 | 14 | 46 | 2 | 35.8 [33,39] | 43.5 [41,46] | - | - |
| 2 | 6429 | 39.3 [34,45] (n=300) | 56 | 8 | 94 | 26 | 52 | 0 | 45.7 [43,48] | 54.0 [51,57] | 67.7 [65,70] | - |
| 3 | 9672 | 43.3 [38,49] (n=300) | 76 | 14 | 96 | 12 | 62 | 0 | 52.5 [50,55] | 55.0 [52,58] | 60.5 [58,63] | - |
| 4 | 12906 | 50.7 [45,56] (n=300) | 86 | 10 | 98 | 52 | 58 | 0 | 50.5 [48,53] | 49.8 [47,53] | 58.3 [56,61] | 70.3 [68,73] |
| 5 | 16143 | 41.7 [36,47] (n=300) | 80 | 12 | 68 | 18 | 72 | 0 | 50.2 [47,53] | 66.3 [64,69] | 62.2 [59,65] | 73.2 [71,76] |
| 6 | 19369 | 45.0 [39,51] (n=300) | 70 | 24 | 98 | 16 | 62 | 0 | 52.2 [49,55] | 48.5 [46,51] | 50.0 [47,53] | 53.0 [50,56] |
| 7 | 22498 | 50.0 [44,56] (n=300) | 82 | 62 | 84 | 22 | 50 | 0 | 60.2 [57,63] | 54.0 [51,57] | 44.2 [41,47] | 47.2 [44,50] |

Takeout (23.0% [17.7, 29.3] at the 45-minute checkpoint, 200 games): 24, 56, 76, 86, 80, 70, **82** (n=50 each, last one [69, 90]). I1T2 (never trained on) is 0/50 at every evaluation from the second on.
I1T5 and I1T1 were 73.5% and 76.5% at the 45-minute checkpoint (4 teams only); the 400-team net is at 62% and 22% on them at evaluation 7.

## Verdict on the bot curve
Pooled vs our bot: 17.7, 39.3, 43.3, **50.7**, 41.7, 45.0, 50.0. The last three (41.7, 45.0, 50.0) pooled are 45.6% [42.3, 48.8]; the three before them (evaluations 2-4) are 44.4% [41.2, 47.7]. That is a +1.2 point difference with a standard error of about 2.3, and the best single evaluation (4) is as high as the last.
Head to head, evaluation 7 loses to evaluation 6 (44.2% [41, 47]) and does not beat evaluation 4 (47.2% [44, 50]); evaluation 6 vs 3 back is 53.0% [50, 56]. **Verdict: flat against our bot since evaluation 4** (still rising only against `simple_heuristics`, 52% to 60% over the last two, which the protocol ignores).
The pre-registered early stop did not fire: the past-checkpoint criterion was not met at evaluation 5 (73% vs 3 back).
