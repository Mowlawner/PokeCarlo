# Pre-registration: singles-specific support weights in the bring scorer; the Off-meta Top 1 doubles stall

Written 2026-12-16, before any game of this study. Follow-up to `results/2026-12-15-revenge-scorer.md` ("Next steps: support
term in singles").

## Background
The singles bring scorer's support term uses the doubles-tuned values `SUPPORT_MOVES` / `SUPPORT_ABILITIES`
(Fake Out 0.15, Intimidate 0.15, Aurora Veil 0.12, Trick Room 0.15). In the revenge diagnostics the support term was the
main reason the scorer left out Scarf holders that won when forced in (+0.08 to +0.14 subset value). In singles those effects
are not worth what they are worth in doubles:
- **Fake Out** is a one-time flinch on the turn the user enters. There is no partner whose turn it protects.
- **Intimidate** is one -1 on one foe, once per switch-in. It has no spread.
- **Aurora Veil** halves damage in singles (it is 2/3 in doubles) on one target for 5 turns, and needs snow.
- **Trick Room** reverses the order of one pair for up to 4 turns. It matters only if our active is the slower one.

## Bot used everywhere
The current default bot: `search-d1-allystay` pilot, `choice_lock` on in singles, flat scorer, revenge term off
(`REVENGE_DEFAULT` 0). Opponents play `search-d1-allystay`. nice 19 (low priority on Windows), 2 concurrent battles.
Opt-in only: the new weights are a policy option (`singles_support`), off by default until the pass rule below holds.

## Part 1. Derive the weights from logged games (not a test)
**Data.** The 10 singles finalists (the I2T4 arm is Takeout's own pick) are played by the default bot, singles M-D pool
(34 opponents) x 10 games each, **CRN 2** (the validation uses CRN 1, so no derivation game is a validation game).
Both players' protocol logs are kept (3,400 games). Script: `scripts/experiments/support_derive.py`. The logs from the
2026-12-15 diagnostic are not on this machine, so they are regenerated.

**Units.** Everything is in fractions of the *affected Pokémon's* max HP (the unit of the other bring-score parts). Our side's
HP is exact in the log. The value of an effect is the **realized value per game in which a user of it was brought**
(a member whose set has the move, or the ability for Intimidate; the game's brought set comes from the log). A game where the
user was brought and the effect never happened counts as 0. So `v = (sum of realized value over those games) / (number of those games)`.
Only our own side's use is counted.

**Realized value per effect** (all read from the protocol log):
- `d_us` = mean fraction of max HP our mons lose per direct damaging hit (a `-damage` right after a foe's move, no `[from]`),
  pooled over all 3,400 games. `d_foe` = mean fraction of the foe's max HP our hits take (the percent drop on the foe's `-damage`).
- **Fake Out.** Each of our Fake Outs after which the foe `cant` with `flinch` counts `d_us` (the hit the foe lost).
- **Intimidate.** Each foe that loses Atk to our Intimidate (`-unboost ... atk` after our `-ability ... Intimidate`; blocked
  or reversed drops do not count) counts, for every direct hit it then deals with a physical move before it leaves the field,
  half of the observed damage (at -1 the hit is 2/3 of the unboosted one, so the lost part is half of what landed).
- **Aurora Veil.** From our `-sidestart ... Aurora Veil` to its `-sideend`, every direct hit on our side counts its observed
  damage (singles: it is halved, so what was saved equals what landed).
- **Trick Room.** Over the turns where both sides used a move: let `f_tr` = share of Trick Room turns in which our move
  came first, and `f_0` = share of the other turns of the same games in which it came first. The value of one Trick Room
  is `max(0, f_tr - f_0) x (both-moved turns under it) x d_foe`.

**Rule.** `w = clip(round(v, 2), 0, 0.30)`. If an effect has fewer than **30 events** (flinches / drops / veils / Trick Rooms) in
the derivation logs, its weight stays at the current value and is reported as "not enough events". The new weights replace
only these four entries in singles (`SUPPORT_MOVES` fakeout, trickroom, auroraveil; `SUPPORT_ABILITIES` intimidate). Every other
support value stays as it is, and doubles is not touched.

**Addendum before Part 2.** The derived numbers go into an addendum to this file, committed and pushed **before any Part 2
game**. The derivation script is also committed with it. Unit tests: `tests/test_singles_support.py`.

## Part 2. Validation (the test)
- Pool: singles M-D (34 teams), 50 games per opponent, **CRN 1**, strong opponents (`search-d1-allystay`).
- Teams: the 10 singles finalists, own pick (Takeout's own pick is I2T4 of the 10; it is not an extra arm).
- Arms, paired by seed: **off** = `search-d1-allystay-norevenge` (current weights); **on** = the same bot with the singles
  weights and `revenge = 0` (`search-d1-allystay-sgsupport`). `choice_lock` on in both.
- Size: 10 x 2 x 1,700 = 34,000 games.
- **Pass rule.** The singles weights become the singles default only if both hold:
  - **Pooled:** on - off, summing wins and games over the 10 arms per opponent, with the paired 95% CI clustered by opponent
    (t, df 33): lower bound > 0.
  - **No significant drop:** for every finalist the same kind of CI has upper bound >= 0.
- Otherwise nothing changes, and the weights stay opt-in. Doubles is never touched.
- **Reported:** per-finalist and pooled on - off with CIs, and the per-member bring-rate shifts of 10 points or more.
- **Known optimism.** Nothing in Part 2 was seen by the derivation (different CRN seeds), but the teams are the same ones the
  earlier scorer studies used, and their weaknesses informed the idea. The pooled and no-drop rules limit that.

## Part 3. Off-meta Top 1 doubles stall (engineering, not a test)
In `results/2026-12-15-revenge-scorer.md` the Off-meta Top 1 arms of the doubles Choice-lock run took ~400 s instead of ~80 s.
- Find the game: replay that team's doubles M-C pool run (the same policy, seeds and CRN), timing each game, and capture the slow
  one (protocol log, both teams, seed, and the last turns).
- Find the root cause from the log. Fix it in the simulator code (not by raising a timeout) and add a regression test.
- Verify the same arm runs at about the normal speed. No result of the earlier study changes (a stalled game was replayed, not lost).

## Addendum (written after Part 1, before any Part 2 game): the derived weights
Derivation run: 10 finalists x 34 opponents x 10 games, CRN 2, default bot, 3,400 logged games
(`scripts/experiments/support_derive.py`; output `results/data/2026-12-16/support-derive-analyse.txt`). The rule above was applied
as written. One parser fix was made before the numbers were final: Trick Room turns count only our own Trick Rooms (a foe's are
excluded from both shares), as "only our own side's use is counted" says. It did not change any number.

| effect | games with a user brought | events | realized value v | weight (clip(round(v, 2), 0, 0.30)) | doubles value |
|---|---|---|---|---|---|
| Fake Out | 552 | 222 flinches | 0.190 | **0.19** | 0.15 |
| Intimidate | 109 | 113 drops | 0.078 | **0.08** | 0.15 |
| Aurora Veil | 194 | 41 veils | 0.160 | **0.16** | 0.12 |
| Trick Room | 340 | 35 | 0.000 (our move came first in 29% of Trick Room turns against 60% of the others: no lift) | **0.00** | 0.15 |

`d_us` = 0.472 of max HP per direct foe hit (14,775 hits), `d_foe` = 0.448 (20,831 hits).
Note that the premise "Fake Out is worth less in singles" is **not** what the logs say: the rule gives Fake Out and Aurora Veil
more than their doubles values (a singles hit takes about half the HP, so a flinch saves a lot), and only Intimidate and
Trick Room lower. The weights are used as derived and not adjusted.

These are `SINGLES_SUPPORT_MOVES` = {fakeout 0.19, auroraveil 0.16, trickroom 0.0} and `SINGLES_SUPPORT_ABILITIES` =
{intimidate 0.08} in `bot/greedy.py`, used only by the opt-in `singles_support` option. The on arm is
`search-d1-allystay-sgsupport`. Part 2 is run exactly as written above.
