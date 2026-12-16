# Pre-registration: why the singles bring scorer undervalues Scarf revenge-killers; one scorer change; doubles Choice-lock test

Written 2026-12-15, before any game of this study.

## Background
Follow-up to `results/2026-12-15-choice-lock-power.md`. In exploratory, same-seed comparisons, forcing the Choice Scarf
holder into the bring beat our scorer's own pick for three teams and lost for two:

| team | forced holder − own pick |
|---|---|
| I1T5 (Garchomp) | +6.4 [+2.0, +10.9] |
| I2T1 (Basculegion) | +5.1 [+0.6, +9.5] |
| I2T3 (Basculegion) | +6.2 [+0.9, +11.4] |
| I1T1 (Staraptor) | −5.6 |
| Takeout (b) | −13.8 |

**Bot used everywhere.** Every arm of every part uses the current default bot: search-d1 pilot, `ally_cost`,
`ally_stay`, `choice_lock` on in singles (the default since 30b8b9c), and the bring scorer in `flat` mode unless the arm
says otherwise. Opponents play `search-d1-allystay` (the default pilot).

**Run settings.** nice 19, 2 concurrent battles.

## Part 1. Diagnostics (descriptive, not a test)
**Teams and arms.** Each of five teams is played two ways, with CRN 1 and 34 opponents × 10 games (the first 10 seeds of
the usual 50). Both arms are logged, and the own arm also records the scorer's per-member values.

| team | own pick | forced |
|---|---|---|
| I1T5 | our scorer's bring | `force_include` Garchomp |
| I2T1 | our scorer's bring | `force_include` Basculegion |
| I2T3 | our scorer's bring | `force_include` Basculegion |
| I1T1 | our scorer's bring | `force_include` Staraptor |
| Takeout | our scorer's bring | (b): Quaquaval lead + Charizard + Mimikyu |

That is 5 × 2 × 340 = 3,400 games.

**Reported, per team**
- The scorer's mean per-member values: matchup, off, dfn, support and lead.
- The subset-value gap between our best bring and the best bring that contains the holder, with the gap per part
  (cover, avg, mega, support, synergy, extra).

**Reported, for the forced holder in every forced game, read from the logs**
- KOs it scored.
- Revenge kills: KOs on the first action after it came in to replace a fainted teammate.
- Whether it was our last Pokémon alive, and whether the game was won then.
- Whether it fainted.
- Turns on the field.

**Paired "forcing won" games** are the seeds where the forced arm won and the own arm lost. For a sample of up to 8 per
winning team (the first by opponent order), the report shows:
- that preview's per-member values;
- the own and forced lineups;
- what the forced holder did.

The losing teams (I1T1, Takeout (b)) are reported the same way for contrast: seeds where forcing lost.

## Part 2. One general scorer change, validated
**What is fixed now**
- **Kind of change.** The change is one new bring-value term for singles previews. It is general: it values a member that
  moves first and KOs the foe's fastest threats once they are weakened (a revenge-kill / speed-tier term). It uses speed
  as already computed (Scarf, Mega, nature, priority moves), with no item- or species-specific case.
- **When the details are fixed.** The term's exact definition and constants will be fixed in an addendum to this file. The
  addendum is committed and pushed after Part 1 and **before any Part 2 game**. Part 1 may inform the definition.
- **Tests.** Unit tests cover the term.
- **Variants.** The new term is opt-in through a policy variant. The old behaviour stays available.

**Validation setup**
- Pool: singles M-D (34 teams), 50 games per opponent, CRN 1.
- Arms: own pick for all 10 singles finalists. Takeout's own pick is the I2T4 arm.
- Each arm is played with the current scorer (off) and with the new term (on), paired by seed.
- Size: 10 × 2 × 1,700 = 34,000 games.

**Pass rule.** The new term becomes the singles default only if both conditions hold:
- **Pooled.** on − off is computed per opponent, summing wins and games over the 10 arms. The paired 95% CI is clustered
  by opponent (t, df 33), and its **lower bound must be > 0**.
- **No significant drop.** For every finalist, the same CI's upper bound must be ≥ 0.

Otherwise nothing changes. Doubles bring scoring is not touched whatever the result.

**Known risk.** Three of the 10 validation teams also inform Part 1, and Part 1's 10 seeds are among the 50. The pooled
rule over all 10 teams and the no-drop rule limit, but do not remove, that optimism. It will be stated in the results.

## Part 3. Doubles Choice-lock test with the holders forced in
**Setup**
- Pool: pkmn M-C (180 teams), 4 games per opponent, CRN 1.
- Our side: `search-d1-allystay` (own lead and rest of the bring) with `force_include` of the Choice holder, played with
  `choice_lock` off and on, paired by seed.

**Teams and holders.** These are the same 8 teams as in `choice_lock_protocol.md`:

| team | Choice Scarf holder |
|---|---|
| No Species Prior Top 1 | Zoroark-Hisui |
| Normal 2 | Zoroark-Hisui |
| MD Screen Top 1 | Politoed |
| MD Anti25 Top 1 | Annihilape |
| MD Diverse Top 9 | Flapple |
| MD Diverse Top 7 | Garchomp |
| Off-meta Top 1 | Sinistcha-Masterpiece |
| No Prior Long 1b | Annihilape |

**Size.** 8 × 2 × 720 = 11,520 games.

**Pass rule.** `CHOICE_LOCK_DEFAULT["doubles"]` turns on only if both conditions hold:
- the pooled on − off CI (clustered by opponent, df 179) has its lower bound > 0;
- no team's upper bound is < 0.

**Reported.** Per-team and pooled CIs, and how often the holder is in the lead pair.

## Addendum (written after Part 1 and Part 3, before any Part 2 game): the exact Part 2 change
**Part 1 in brief** (`results/2026-12-15-revenge-scorer.md` will give the details)
- Where forcing won, the gap between our best bring and the best bring with the holder came mostly from the support term
  (I2T1: +0.14 of a 0.14 gap; I2T3: +0.09 of 0.07).
- The losing teams show the same support gap (+0.08), so support doesn't separate them.
- What separates them is the holder's play once it is on the field.
  - Revenge KOs per game: 0.44–0.50 for Garchomp and Basculegion, against 0.37 for Staraptor and 0.22 for Quaquaval.
  - Win rate while on the field: 73–75%, against 52% and 60%.
- So the pre-registered kind of term stands.

**Definition** (`bot/greedy.py`: `_revenge_ko`, `_revenge_tables`, the `revenge` bring part; singles only)
- `rk(i, j)` = P(our member i KOs foe j from REVENGE_HP = 0.5 of its max HP before j moves). This is the best over i's
  damaging moves of accuracy × P(KO from the 16 rolls) × `first`, taking the better of i's plain and Mega forms.
  - `first` = 1 if i outspeeds j (Scarf, Mega and nature included) or the move has positive priority.
  - `first` = 0.5 on a speed tie, and 0 otherwise.
  - An intact Disguise is never KO'd.
- `w_j` = mean over our six members k of [j moves first vs k: 1, tie 0.5, else 0] × min(1, j's best damage fraction into
  k). This is foe j's speed threat to our team.
- The bring part `revenge(S)` = REVENGE_WEIGHT × (1/6) Σ_j w_j × max_{i ∈ S} rk(i, j).
- REVENGE_WEIGHT = 0.5 was set before any game, about the scale of the `avg` part. It is not tuned.
- The term only enters the bring value. The lead choice and in-battle play are unchanged.
- Off arm: `search-d1-allystay-norevenge` (revenge = 0). On arm: `search-d1-allystay-revenge` (revenge = 0.5). Both use
  the flat scorer and `choice_lock` on, the singles defaults.
- `REVENGE_DEFAULT` stays at 0 in both formats unless Part 2 passes. Unit tests are in `tests/test_revenge_term.py`.

**Calibration (bring rates only, no outcomes kept)**
- One preview per opponent (34 per finalist), off → on.
- Large moves:
  - I1T5: Garchomp 38→74%, Primarina 26→6%.
  - I1T2: Delphox 15→32%, Primarina 44→32%.
  - Takeout: Metagross 53→71%, Sneasler 62→47%.
  - I2T5: Greninja 65→85%, Sylveon 21→6%.
- Small moves:
  - Basculegion: I2T1 3→6%, I2T3 9→9%.
  - Staraptor: 0→0%.
  - Quaquaval: 0→0%.
- So the term is not expected to close the Basculegion gap. Part 2 tests it as defined, without changes.

**Part 3 outcome** (decided before Part 2, recorded here): pooled +0.0 [−0.6, +0.6], so it fails and
`CHOICE_LOCK_DEFAULT["doubles"]` stays off.
