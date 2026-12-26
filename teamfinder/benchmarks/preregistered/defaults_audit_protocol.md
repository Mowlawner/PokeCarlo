# Defaults without a gain test: on/off A/B tests (pre-registered 2026-12-26)

Written before any game of these tests. Branch `feature/defaults-audit` off `master` at 924ddc4. The off switches are
per-player policy options. They change nothing unless named: `~nohazards` switches the singles hazard terms off, and
`~nobeatup` switches the Beat Up partner combo off. Tests: `tests/test_hazards.py`, `tests/test_beatup_combo.py`.

## Why the singles hazard terms need a new test

The Dec 14 audit on `feature/singles-hazards` (`results/2026-12-14-singles-hazards.md`) is not a valid on/off test of
the code on master:
- Its primary comparison was `full` vs `none`, and `full` (the audited model with seven fixes) exists only on that
  unmerged branch. Master runs the earlier model, which that branch calls `basic`.
- Its `basic` vs `none` figure (+0.15 [+0.01, +0.30]) was a reference arm, on the Dec 14 bot. That bot predates the
  singles Choice-lock default and the 2026-12-26 calc rules.
- It used 10 finalists with opponents fixed at `basic`, not swapped sides on a training pool.

It is cited as background only.

## a. Singles hazard terms, on vs off

```
bot_ab.py run hazards search-d1-allystay search-d1-allystay~nohazards 6000 0
```

- **Teams:** 6000 pairs of distinct teams from the 300-team singles training pool (`mdusage.load_pool("train")`), pair
  seed 0.
- **Design:** each pair is played twice with the same seeds (CRN 20261226): ON pilots X against OFF, then OFF pilots X
  against ON. That gives 12,000 games. Workers 2, nice 19.
- **Statistic:** ON's win rate − 50%, in points, with a t 95% CI over pairs.

## b. Beat Up partner combo, on vs off (doubles)

```
bot_ab.py run beatup search-d1-allystay search-d1-allystay~nobeatup 1200 0 --beatup --games 5
```

- **Teams:** every team with Beat Up plus a Justified partner, played under Reg M-D rules. There are **4**: three in
  `my_teams.txt` (`Search Mono Grass/Beat Up Top 1, 3, 5`) and one in the pkmn M-C pool (`pkmn-126cd1c6`: Whimsicott +
  Absol), which is legal in M-D. The doubles training pool, the Battle Lab copy, the M-D smoke pool and the pkmn M-D pool
  have none.
- **Design:** each of the 4 teams plays each of the 300 doubles training-pool teams (seed 20261226), which gives 1200
  pairs.
  - Each pair is played as 5 games with different seeds, in both orientations with sides swapped. That gives
    6000 paired games per orientation, 12,000 in all.
  - 6000 distinct pairs aren't possible with 4 teams against a 300-team pool, so this is the closest equivalent.
- **Statistic:** ON's share − 50% over pairs, with a t 95% CI. Also reported: each Beat Up team's win rate with the
  combo on minus off (2 × the share), with a CI over its 300 opponents.
- **Descriptive only:** there are fewer than 10 such teams, so the result is reported descriptively, as the user asked.

## Rule (both tests)

Turn a default off only if its 95% CI is entirely below 0. Otherwise it stays on, and the result is recorded in the
README list "Defaults without a gain test". For the Beat Up combo, which is descriptive only, a CI entirely below 0 is
reported but doesn't by itself turn the combo off. The finding and the recommendation are put to the user instead.

## Not tested

`--tech-rate 0.05` changes what the search proposes, not how a fixed team plays, so a bot A/B can't test it. It needs
paired full searches with and without it. Not run now.
