# Singles-specific support weights fail validation; the Off-meta Top 1 doubles stall does not reproduce (2026-12-16)

- Protocol: `benchmarks/preregistered/singles_support_protocol.md`. It was committed and pushed (8e40ecf) before any game. The
  derived weights were committed and pushed in an addendum (1175691) before any validation game.
- Scripts: `scripts/experiments/support_derive.py` (Part 1), `support_validate.py` (Part 2), `stall_hunt.py` (Part 3).
- Data: `results/data/2026-12-16/`.
- Bot: default `search-d1-allystay`, `choice_lock` on in singles, flat scorer, revenge term off. Opponents play
  `search-d1-allystay`. Test suite on this machine before starting: 394 passed (with the Showdown server up).

## Summary
- **Derived weights (3,400 logged games, CRN 2).** Fake Out 0.19 (doubles value 0.15), Intimidate 0.08 (0.15), Aurora Veil 0.16
  (0.12), Trick Room 0.00 (0.15). The premise that Fake Out and Aurora Veil are worth less in singles is not what the logs say.
- **Validation fails the pass rule.** Pooled on − off **+0.1 [−0.3, +0.4]**. No finalist drops significantly. **No default
  changes.** The weights stay opt-in (`search-d1-allystay-sgsupport`).
- **Why so flat.** In 7 of 10 arms the bring shifts by under 10 points for every member and the win rate is identical to the
  off arm. The weights change the bring only for I2T1, I2T3 and Takeout.
- **Stall.** Not reproduced. No game of the Off-meta Top 1 arm was slow here, and a watchdog now flags such a game if it happens.

## Part 1: derivation
| effect | games with a user brought | events | realized value | weight | doubles value |
|---|---|---|---|---|---|
| Fake Out | 552 | 222 flinches | 0.190 | 0.19 | 0.15 |
| Intimidate | 109 | 113 drops | 0.078 | 0.08 | 0.15 |
| Aurora Veil | 194 | 41 veils | 0.160 | 0.16 | 0.12 |
| Trick Room | 340 | 35 | 0.000 | 0.00 | 0.15 |

- A direct foe hit in these singles games takes 0.47 of our member's max HP on average (14,775 hits), and our hits take 0.45 of
  the foe's. So a flinch (a hit the foe never makes) is worth a lot, and so is a veil that halves such hits.
- Intimidate is worth less because few foes hit physically for long after the drop.
- Trick Room: our move came first in 29% of Trick Room turns (82) against 60% of the other turns (1,503) of the same games. Our
  Trick Room teams are not built to move second, so the rule gives no lift and weight 0. Only 35 events, so this is the least
  certain of the four.

## Part 2: validation (10 finalists, own pick, singles M-D pool 34 × 50, CRN 1, paired by seed; 34,000 games)
Wilson 95% CIs; on − off is clustered by opponent (t, df 33). The off arm reproduces the 2026-12-15 off arm exactly
(e.g. I1T1 69.7, I1T2 72.6, I1T3 63.4).

| finalist | off | on | on − off | bring shifts ≥ 10 points |
|---|---|---|---|---|
| I1T1 | 69.7 [67.5, 71.8] | 69.9 | +0.2 [−0.1, +0.4] | none |
| I1T2 | 72.6 [70.5, 74.7] | 72.6 | +0.0 [+0.0, +0.0] | none |
| I1T3 | 63.4 [61.0, 65.6] | 63.4 | +0.0 [+0.0, +0.0] | none |
| I1T4 | 65.9 [63.7, 68.2] | 65.9 | +0.0 [+0.0, +0.0] | none |
| I1T5 | 74.8 [72.6, 76.8] | 74.8 | +0.0 [+0.0, +0.0] | none |
| I2T1 | 75.9 [73.9, 77.9] | 76.9 | +0.9 [−1.4, +3.3] | Tauros-Paldea-Aqua 42→3, Kangaskhan 65→100 |
| I2T2 | 66.6 [64.3, 68.8] | 66.6 | +0.0 [+0.0, +0.0] | none |
| I2T3 | 70.0 [67.8, 72.1] | 68.9 | −1.1 [−2.7, +0.6] | Ninetales-Alola 78→95 |
| Takeout (I2T4) | 74.6 [72.5, 76.7] | 75.4 | +0.8 [−0.5, +2.0] | Metagross 51→31, Sneasler 61→85 |
| I2T5 | 70.9 [68.7, 73.0] | 70.9 | +0.0 [+0.0, +0.0] | none |
| **pooled** | | | **+0.1 [−0.3, +0.4]: FAIL** | |

- Pooled lower bound is not above 0, so the rule fails. The no-drop condition passes (no upper bound below 0).
- In the three teams that moved, the effects are small and not significant, and go both ways.
- The off-by-default status of the revenge term and of `singles_support` means no singles default changed in this study.

## Part 3: Off-meta Top 1 doubles stall
- In the 2026-12-15 doubles Choice-lock run, the arms for `Mono Grass/Off-meta Top 1` took 394 s (off) and 410 s (on), the resumed
  `No Prior Long 1b` off arm took 314 s for its 116 missing games, and every other arm took 71–88 s.
- **Replay here** (same team, `cld-6` policies, pkmn M-C pool 180 × 4, CRN 1, with protocol logs and a timer around every matchup):
  - off 222 s and on 227 s. A different team, Anti25 Top 1, takes 226 s and 232 s on this machine (also after a server restart),
    so this machine is about 3× slower than the one that produced the 80 s arms, and Off-meta Top 1 is not slower than the others.
  - The slowest matchup of the 180 takes 3 s (median 1.2 s). The longest game has 58 turns (median 8) and 839 messages. No matchup
    stalls, hits the 80 s matchup timeout, or is replayed.
  - The Showdown server's uptime is not the cause: the same arm on a freshly restarted server takes 232 s against 226 s.
- **Conclusion.** The stall is not a property of a game or of the team. It did not reproduce, so there is no root cause to fix in
  the simulator. On the original machine it was a window of about 18 minutes in which three consecutive arms (394, 410 and 314 s)
  ran about 5× slower and the arms before and after did not, which points to load on that machine.
- **What was added.** `evaluate.is_slow_matchup` and `EvalResult.slow`: a matchup above 20 s and 10× the median of its arm so far is
  recorded and logged as a warning. Test: `tests/test_singles_support.py::test_slow_matchup_flag`. If it happens again, run with
  `scripts/experiments/stall_hunt.py` (set `IDX`) to capture the logs.

## Not done / open
- Trick Room weight 0 rests on 35 events from teams that were not built around it. A check on teams that are would need them.
- The unit of the derivation (HP lost per brought game) was set before the run and is not validated on its own. Only the bring
  win rate is.
