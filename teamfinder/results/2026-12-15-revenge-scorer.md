# Why the singles bring scorer undervalues Scarf revenge-killers; the revenge-kill bring term fails; doubles choice_lock with holders forced in fails (2026-12-15/16)

- Protocol: `benchmarks/preregistered/revenge_scorer_protocol.md`, committed and pushed (6cd8154) before any game.
- Addendum fixing the exact term: 2c0b92c, pushed after Parts 1 and 3 and before any Part 2 game.
- Scripts: `scripts/experiments/revenge_diag.py` (Part 1), `revenge_validate.py` (Part 2), `choice_lock_doubles.py`
  (Part 3).
- Data: `results/data/2026-12-15/revenge-*`, `choice-lock-doubles*`.
- Bot: search-d1 pilot with `choice_lock` on in singles (the default), flat scorer. Opponents play `search-d1-allystay`.

## Summary
- **Diagnosis.** The scorer's preference for its own bring over a bring with the Scarf holder comes mostly from the
  support term, by +0.08 to +0.14 subset value (Fake Out, Intimidate and Aurora Veil users).
  - That gap is the same on the teams where forcing the holder won and where it lost, so support is not what tells them
    apart.
  - What differs is the holder's play. Garchomp and Basculegion score about 1 KO per game on the field, 0.44–0.50 of them
    revenge KOs, and the team wins 73–75% of the games they play in.
  - Staraptor scores 0.37 revenge KOs and the team wins 52% of its games. Quaquaval as a forced lead scores 0.22 and 60%.
- **The revenge-kill term fails.** The term is defined below.
  - Pooled over the 10 finalists it gives **−0.3 [−0.7, +0.2]**, and two finalists drop significantly: I1T2 −1.9 and
    I2T5 −2.5.
  - It works where it pulls in the diagnosed holder: I1T5 **+3.9 [+1.3, +6.4]**, with Garchomp brought 38→71%.
  - It hurts where it pulls in other fast members instead: Delphox for I1T2, Greninja for I2T5.
  - It barely changes Basculegion's bring rate (3→6%, 9→9%).
  - **No default changes.** The term stays opt-in (`search-d1-allystay-revenge`), with `REVENGE_DEFAULT` at 0.
- **Doubles choice_lock with the holder forced in fails.** Over 8 teams it gives **+0.0 [−0.6, +0.6]**, with no team
  significantly up or down. `CHOICE_LOCK_DEFAULT["doubles"]` stays off.

## Part 1: diagnostics (34 opponents × 10 games, CRN 1, both arms logged)

| team | holder | own pick | holder forced | paired seeds (forced won & own lost / the reverse) |
|---|---|---|---|---|
| I1T5 | Garchomp | 74.1 [69.2, 78.5] | 82.4 [77.9, 86.0] | 43 / 15 |
| I2T1 | Basculegion | 77.4 [72.6, 81.5] | 82.4 [77.9, 86.0] | 46 / 29 |
| I2T3 | Basculegion | 70.6 [65.5, 75.2] | 79.4 [74.8, 83.4] | 51 / 21 |
| I1T1 | Staraptor | 69.7 [64.6, 74.3] | 67.1 [61.9, 71.8] | 37 / 46 |
| Takeout | Quaquaval, forced lead (b) | 76.2 [71.4, 80.4] | 59.7 [54.4, 64.8] | 39 / 95 |

### What the scorer sees
The table compares our best bring with the best bring that contains the holder. A gap of 0 would mean the holder is in our
best bring.

| team | mean gap | from support | holder's rank (most common) |
|---|---|---|---|
| I1T5 | 0.025 | ~0 (cover +0.014, Mega +0.010) | 1–2 |
| I2T1 | 0.136 | +0.139 | 4 |
| I2T3 | 0.065 | +0.092 | 2–3 |
| I1T1 | 0.158 | +0.079 (cover +0.039, avg +0.025) | 4–5 |
| Takeout | 0.165 | +0.082 (Mega +0.042) | 4–5 |

The holder's own per-member values look ordinary next to its teammates':

| holder | matchup | off | dfn |
|---|---|---|---|
| Garchomp | +0.35 | 0.82 | 0.68 |
| Basculegion (I2T1) | +0.29 | 0.75 | 0.65 |
| Basculegion (I2T3) | +0.25 | 0.72 | 0.68 |
| Staraptor | +0.25 | 0.78 | 0.76 |
| Quaquaval | +0.28 | 0.78 | 0.72 |

- The matchup term counts the foe's full hit into the holder (high dfn), even when the holder moves first.
- Meanwhile the teammates collect support value: Kangaskhan (Fake Out) and Tauros-Paldea-Aqua (Intimidate) at 0.15 each,
  Ninetales-Alola (Aurora Veil) at 0.12, I2T3's Mimikyu (Trick Room) at 0.15, and Sneasler (Fake Out) at 0.15.

### What the forced holder did (forced arm, games where it reached the field)

| holder | on field | KOs/game | revenge KOs/game | last alive (won) | fainted | team win rate while it played |
|---|---|---|---|---|---|---|
| Garchomp | 245/340 | 0.97 | 0.44 | 54 (26) | 118 | 75.5% |
| Basculegion (I2T1) | 235/340 | 1.06 | 0.46 | 86 (58) | 101 | 74.5% |
| Basculegion (I2T3) | 256/340 | 1.09 | 0.50 | 116 (64) | 128 | 72.7% |
| Staraptor | 232/340 | 0.92 | 0.37 | 105 (30) | 161 | 51.7% |
| Quaquaval (lead) | 340/340 | 0.52 | 0.22 | 93 (25) | 227 | 59.7% |

**Seeds where forcing won.** The holder scored 1.42, 1.50 and 1.14 KOs per game, with a revenge KO in 21 of 43, 28 of
46 and 26 of 51 of these games. The full sample of per-preview values is in `revenge-diag-analyse.txt`. Some examples:
- **I1T5 vs Corviknight, Delphox, Garchomp, Gyarados, Mawile, Swampert (game 0).**
  - The scorer rates its own Metagross + Primarina + Mimikyu at 0.930, and the bring with Garchomp in place of Primarina
    at 0.915 (rank 2).
  - Forced, Garchomp came in twice after a faint and KO'd twice, and was the last one standing in a win.
- **I2T1 vs Archaludon, Garchomp, Lopunny, Mimikyu, Rotom-Wash, Scizor (game 7).** Our own pick was Dragonite +
  Mimikyu + Kangaskhan (1.494); the bring with Basculegion instead of Kangaskhan scored 1.325 (rank 5). Kangaskhan's Fake
  Out support makes most of that gap. Forced, Basculegion scored 2 KOs (1 revenge) and won as the last one standing.
- **I2T3 vs Corviknight, Floette-Eternal, Garchomp, Meowscarada, Metagross, Primarina (several games).** Our own pick was
  Mimikyu + Ninetales-Alola + Garchomp. With Basculegion in Ninetales' slot, Basculegion scored 3 KOs in 3–5 turns in
  4 of the 8 sampled games.

**Seeds where forcing lost.** Staraptor was last alive in 27 of 46 and fainted in all 46. Quaquaval fainted in all 95,
with 0.18 KOs per game.

**Reading.** The scorer rates a member by its full-HP matchups and its support. It has no notion of a fast cleaner coming
in after a faint against an already damaged foe. That is exactly where Garchomp and Basculegion earn their wins, while
Staraptor and Quaquaval do not: Staraptor runs a Reckless Brave Bird / Double-Edge set that pays recoil on every KO, and Quaquaval is forced to lead.

## Part 2: one general term, validated
**The term** (addendum; `bot/greedy.py` `_revenge_ko`, `_revenge_tables`; singles bring value only)
- `rk(i, j)` = P(our member i KOs foe j from half HP before j moves). It counts when i is faster (Scarf, Mega and nature
  included; a tie counts half) or the move has priority.
- `w_j` = foe j's speed threat to our six: the mean over our members k of [j moves first vs k] × min(1, j's damage into
  k).
- Bring part = 0.5 × mean over foes of w_j × max over the bring of `rk(i, j)`. The weight was fixed before any game.
- Unit tests: `tests/test_revenge_term.py`. These check that moving first is required, that priority counts, that the
  threat weight favours fast hard-hitters, that the term is singles-only and off by default, and that the revenge killer
  gets the credit.

**Setup.** 10 finalists, own pick, singles M-D pool 34 × 50, CRN 1, paired by seed (34,000 games). Wilson 95% CIs; on − off
is clustered by opponent (t, df 33).

| finalist | off | on | on − off | bring shifts ≥ 10 points |
|---|---|---|---|---|
| I1T1 | 69.7 [67.5, 71.8] | 69.4 | −0.4 [−1.0, +0.3] | none |
| I1T2 | 72.6 [70.5, 74.7] | 70.7 | **−1.9 [−3.2, −0.7]** | Delphox 17→31 |
| I1T3 | 63.4 [61.0, 65.6] | 63.5 | +0.2 [−0.1, +0.4] | none |
| I1T4 | 65.9 [63.7, 68.2] | 65.2 | −0.8 [−1.8, +0.3] | none |
| I1T5 | 74.8 [72.6, 76.8] | 78.6 | **+3.9 [+1.3, +6.4]** | Garchomp 38→71, Primarina 22→10, Feraligatr 29→17 |
| I2T1 | 75.9 [73.9, 77.9] | 74.8 | −1.2 [−2.5, +0.1] | none |
| I2T2 | 66.6 [64.3, 68.8] | 67.2 | +0.6 [−0.1, +1.3] | none |
| I2T3 | 70.0 [67.8, 72.1] | 70.2 | +0.2 [−0.2, +0.6] | none |
| Takeout (own pick) | 74.6 [72.5, 76.7] | 74.1 | −0.6 [−2.2, +1.0] | Metagross 51→62, Sneasler 61→50 |
| I2T5 | 70.9 [68.7, 73.0] | 68.4 | **−2.5 [−4.4, −0.6]** | Greninja 71→84, Sylveon 17→6 |
| **pooled** | | | **−0.3 [−0.7, +0.2]: FAIL** | |

- Two finalists drop significantly, so that condition fails too.
- As pre-registered, **no default changes**.

**Why it fails.** The term credits any fast member that can KO a weakened foe, and many finalists carry several. It
pulled in Greninja and Delphox, which are fast but fragile and add little that a cleaner does. It barely moved
Basculegion, because Mimikyu's Shadow Sneak already covers most of the same foes in the max over the bring. A term that
helps I1T5 by 4 points but costs two other teams 2–2.5 points is not a general improvement.

**Optimism note.** I1T5 also informed Part 1, and Part 1's 10 seeds are among the 50. The I1T5 gain should be read with
that in mind. The failures are not affected.

## Part 3: doubles choice_lock with the Choice holder forced in
**Setup.** pkmn M-C pool 180 × 4, CRN 1. `force_include` holder, our own lead and rest of the bring. 11,520 games. CI
clustered by opponent (df 179).

| team (holder) | off | on | on − off | holder in lead pair |
|---|---|---|---|---|
| No Species Prior Top 1 (Zoroark-H) | 61.1 [57.5, 64.6] | 62.1 | +1.0 [−0.6, +2.6] | 78/720 |
| Normal 2 (Zoroark-H) | 56.2 [52.6, 59.8] | 56.4 | +0.1 [−1.3, +1.6] | 0/720 |
| MD Screen Top 1 (Politoed) | 67.6 [64.1, 71.0] | 66.9 | −0.7 [−2.5, +1.1] | 5/720 |
| MD Anti25 Top 1 (Annihilape) | 66.5 [63.0, 69.9] | 66.5 | +0.0 [−2.0, +2.0] | 560/720 |
| MD Diverse Top 9 (Flapple) | 46.4 [42.8, 50.0] | 46.2 | −0.1 [−1.5, +1.2] | 15/720 |
| MD Diverse Top 7 (Garchomp) | 66.9 [63.4, 70.3] | 67.4 | +0.4 [−1.3, +2.1] | 35/720 |
| Off-meta Top 1 (Sinistcha-Masterpiece) | 43.6 [40.0, 47.3] | 43.3 | −0.3 [−1.8, +1.3] | 191/720 |
| No Prior Long 1b (Annihilape) | 75.3 [72.0, 78.3] | 75.0 | −0.3 [−2.2, +1.7] | ~90% |
| **pooled** | | | **+0.0 [−0.6, +0.6]: FAIL** | |

- **Decision.** No team changes significantly, so `CHOICE_LOCK_DEFAULT["doubles"]` stays off.
- **Why doubles differs from singles.** A locked holder still has a partner, and targets can be switched between the two
  foes, so a bad lock costs less.
- **Run notes**
  - The Off-meta Top 1 arms took about 400 s instead of about 80 s, in both off and on. This looks like one reproducible
    stalled game that was timed out and replayed. All 720 games were recorded in each arm, and no failed jobs were
    reported.
  - The first run hit the 30-minute background limit during the last team and was resumed from its result cache. That
    team's off-arm lineup count (604 of 720) reflects the resume, not missing games.

## Next steps (not done)
- **Support term in singles.** It is the largest single reason the holders are left out. Fake Out and Intimidate get
  doubles-tuned values in singles. A pre-registered singles-specific support weighting would test this directly.
- **Narrower revenge term.** A term limited to members that survive a hit, or that only adds what Mimikyu's priority
  doesn't cover, could keep the I1T5 gain without the I1T2 and I2T5 losses. That would be a new protocol, not a retune
  of this one.
