# Pre-registration: Choice-lock model. Written 2026-12-15 before any game of this study

Follow-up to `results/2026-12-15-speed-scorer.md`. That study's Choice audit found the bot ignores what a Choice item
locks it into. It only sees the one move Showdown offers once it is locked.

Before this study, the singles bring-scorer default went back to `flat`. The `ko` scorer stays opt-in, and the Flip Turn
fix for a last Pokémon stays.

## 1. The change (bot/greedy.py, `choice_lock`; parameters fixed now)
The change applies to the move scorer, in both formats, for a holder of Choice Band, Specs or Scarf.

**Choosing a move is a commitment.** Each move option is charged `act × min(LOCK_EXIT, regret)`:
- `act` is the existing chance the user gets to act this turn.
- `regret` is next turn's expected loss from being locked into the move rather than choosing freely. One choice is
  scored as E[frac] + 0.6 × P(KO) against the foe's current HP.
- With chance `P(KO this turn) + (1 − P(KO)) × 0.3`, the foe in front of us next turn comes from its bench, as a
  switch-in or a replacement. The bench regret is 0.5 × the worst switch-in for that move + 0.5 × the bench mean.
- Otherwise the current foe stays. In doubles the locked move can aim at either foe.
- `LOCK_EXIT = 0.35` is the cost of getting out (switch cost 0.25 + the free hit), so it caps the charge.
- No charge applies to Trick or Switcheroo (they pass the item on), or to U-turn, Flip Turn or Volt Switch while a
  teammate is left.

**When locked** (Choice item, the request offers one move, the Pokémon knows more than one):
- The stay option, which is the locked move, carries the same charge for next turn.
- The switch value compares the switch-in against the **locked** move's damage, not the user's best move.

**Variants.** `search-d1-allystay-choice` turns the model on, and `-nochoice` turns it off. The default is
`CHOICE_LOCK_DEFAULT`, off in both formats until this protocol passes. Unit tests are in `tests/test_choice_lock.py`.

## 2. Singles test (decides the singles default)
**Setup**
- Pool: singles M-D (34 teams), 50 games per opponent, CRN 1. These are the same seeds as the 2026-12-15 runs.
- Opponents play `search-d1-allystay` with the model off, the same in both arms. Only our side changes.
- The bring scorer is `flat` in every arm.

**Arms, each played with the model off and on, paired by seed**
- The 10 singles finalists (`scripts/experiments/singles_bring.py` TEAMS), each with its own pick.
- Takeout (b): Quaquaval (Choice Scarf) lead + Charizard + Mimikyu, forced.
- Takeout (d): Charizard + Mimikyu + Sneasler, forced bring, with the lead from the flat scorer.

**Size and sanity check**
- 12 arms × 2 × 1,700 = 40,800 games.
- Sanity check: an arm with no Choice holder on the field must give identical games in both settings. If it doesn't,
  the run stops and is investigated.

**Pass rule.** The singles default turns on only if both conditions hold:
- **Pooled.** Over all 12 arms, on − off is computed per opponent, summing wins and games over arms. The paired 95% CI is
  clustered by opponent (t, df 33), and its **lower bound must be > 0**.
- **No significant drop.** For every one of the 12 arms (the 10 finalists, (b) and (d)), the same per-arm CI's upper
  bound must be ≥ 0. This is slightly stricter than "no finalist", because it includes (b) and (d).

**Reported**
- Win rates with Wilson CIs.
- Per-arm paired CIs.
- The pooled CI over only the arms with a Choice holder, as secondary.
- A few turns where the choice differs, from logged games of (b).

## 3. Doubles check (pkmn M-C pool)
**Setup**
- Pool: doubles M-C (180 teams), 4 games per opponent, CRN 1.
- Opponents play `search-d1-allystay` with the model off. Our pilot is `search-d1-allystay` (own bring), with the model
  off and on, paired by seed.

**Teams.** These are 8 doubles teams with a Choice Scarf user, all legal in M-C, chosen now for distinct holders:
1. Search No Species Prior/Top 1 (g7-17) (91.0%): Zoroark-Hisui
2. Search Normal-NoTop10-2Megas/Normal 2 - Mega Staraptor + Mega Pyroar, Scarf Zoroark-H (held-out 59.3%): Zoroark-Hisui
3. Search MD Screen/Top 1 (g8-82): Politoed
4. Search MD Anti25/Top 1 (g8-46): Annihilape
5. Search MD Diverse/Top 9 (g7-34): Flapple
6. Search MD Diverse/Top 7 (g8-44): Garchomp
7. Search Mono Grass/Off-meta Top 1 (g8-18) (41.0%): Sinistcha-Masterpiece
8. Search No Prior Long/1b Island 2 Top 1 with Serperior for Cryogonal: Annihilape

**Size.** 8 × 2 × 720 = 11,520 games.

**Rule.** This is a check and does not gate the singles decision. The doubles default turns on only if the same rule
holds in doubles: the pooled CI is clustered by opponent (df 179) with its lower bound > 0, and no team's upper bound is
< 0. A significant pooled doubles drop is reported as a caveat on the singles change.

## Not changed
- Opponents' play, the bring scorer, and every other default.
- If the model becomes a default, later opponents playing the default pilot will use it too. That is not tested here.

Run settings: nice 19, 2 concurrent battles.
