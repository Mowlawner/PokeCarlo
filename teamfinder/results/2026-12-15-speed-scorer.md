# Bring scorer speed/KO fix, singles Choice-item audit, Takeout re-run

Follow-up to `results/2026-12-15-takeout-bring.md`.
- **Protocol:** `benchmarks/preregistered/speed_scorer_protocol.md` (commit 110b9e8, before any game).
- **Scripts:** `scripts/experiments/speed_rerun.py`, `choice_audit.py` and `choice_audit_*.py`.
- **Data:** `results/data/2026-12-15/speed-rerun*`, `choice-audit-*`.

Setup:
- Pool: the singles M-D pool, 34 teams × 50 games per arm, CRN 1, the same seeds as the 2026-12-15 run.
- Pilots: opponents use `search-d1-allystay`.
- Run settings: 39,100 games plus 2 × 204 logged ones, nice 19, 2 concurrent battles, no failed jobs.

## 1. Scorer change (preview mode `ko`)
- **First-strike KO:** if our member moves first and likely OHKOs the foe, the foe's hit counts only partly. "Moves
  first" means it outspeeds the foe (a tie counts half) or uses a priority move. "Likely OHKOs" means accuracy ×
  P(OHKO from the 16 rolls). The defence term becomes dfn × (1 − 0.8 × p).
- **Speed edge:** the flat +0.1 is removed.
- **Moxie:** off += 0.10 × p.
- **Pivot moves:** U-turn, Flip Turn and Volt Switch get +0.10 in the support term.
- **Old mode:** stays available as `flat`.
- **Code:** the pieces are `GreedyPolicy._first_ko`, `_preview_pair` and `_preview_support`. The defaults are in
  `PREVIEW_SPEED_DEFAULT`, and `search-d1-allystay-ko` / `-flat` are the explicit variants.
- **Tests:** `tests/test_preview_speed.py`, 8 tests:
  - a faster OHKO counts, a slower one doesn't;
  - priority counts even when slower;
  - an intact Disguise is never OHKO'd;
  - the defence discount, and the flat edge dropped;
  - no discount without a KO;
  - Moxie only for Moxie users;
  - the pivot bonus only in ko mode;
  - the modes and defaults.

Effect on Takeout's scorer values, averaged over 1,700 previews. Each cell is the member's overall score, with our hit /
the foe's hit in brackets:

| member | flat | ko |
| --- | --- | --- |
| Quaquaval | 0.278 (0.783 / 0.721) | **0.327** (0.720 / **0.562**), plus 0.10 support |
| Mimikyu | 0.708 | 0.670 |
| Charizard | 0.447 | 0.427 |
| Metagross | 0.388 | 0.355 |
| Primarina | 0.327 | 0.304 |
| Sneasler | 0.307 | 0.273 |

Quaquaval moves from last to 3rd-4th. **With the ko scorer, our pick brings Quaquaval in 593 of 1,700 games** (35%)
and leads with it in 142; the old scorer brought it in 0. It never brings Primarina.

## 2. Choice-item audit (204 logged games of arm (b), pre-fix bot)
**How the bot handles Choice items.** The bot has no notion of a Choice lock. While locked it sees only the locked move,
because Showdown's request restricts the options, and it weighs that move against switching every turn as usual. It does
not consider what it will be locked into when it picks a move.

Counts from the logs:

| | pre-fix | post-fix |
| --- | --- | --- |
| Quaquaval locked turns (2nd+ use of the same move) | 116 | 116 |
| ... into a resist | 53 | 53 |
| ... into a resist with a teammate available | 33 | 33 |
| Voluntary switch-outs while locked | 48 | 48 |
| Flip Turns | 29 | 22 |
| **Flip Turns with no teammate left** | **19** (10 lock starts) | 12 (5 lock starts) |

- **Turn 1:** the forced Quaquaval lead switched out on turn 1 in 88 of 204 games. These were mostly against Mimikyu
  (33/36), Metagross (17/24), Mawile (6/6) and Starmie (6/6). Read: matchup switches out of a lead that is hit
  super-effectively or Intimidated. Defensible, not clear misplays.
- **Flagged locked turns:** 19 turns (locked, under 15% dealt or an immunity). I read every one. Most were sound play:
  finishing a Focus Sash (Garchomp ×5, Ceruledge), hitting into Protect, the foe switching into the lock, or
  Quaquaval being our last Pokémon.
  - **Arguable 1:** 1678458 T7-T11. Locked into a resisted Ice Spinner for five turns (12-19% per turn) against a rain
    Politoed while being worn down. Charizard was healthy, but switching it in meant taking a super-effective rain
    Weather Ball before Mega Charizard-Y's Drought turned the rain to sun.
  - **Arguable 2:** 1678526. Three Aqua Steps at 13-25% into Golisopod as it drained back.
- **Clear general bug, fixed:** every self-switching move (U-turn, Flip Turn, Volt Switch, ...) got the +0.05 pivot bonus
  in `_damaging_extras` even with no teammate left to switch to.
  - When several moves KO, this made Flip Turn win the tie, and a Choice user then locked into a 60 BP move.
  - Example: 1678387 T10-T12. Quaquaval was our last Pokémon and KO'd a 3% Delphox with Flip Turn. It then used Flip
    Turn twice into Gyarados, resisted (24% → 11% → KO), and lost to Mega Mawile's Sucker Punch.
  - **The fix:** the bonus now needs a live bench member. Tests: `tests/test_pivot_bench.py`, 2 tests; both fail without
    the fix.
- **Not fixed: remaining last-Pokémon Flip Turns.** The 12 left come from the bot's normal softmax sampling (temperature
  0.08) among moves of nearly equal value. Several were the game-winning KO on the opponent's last Pokémon.
- **Not fixed: lock-blind move choice.** It is a design gap rather than a bug, and a fix would change every Choice user's
  play, so it would need its own pre-registered check.

## 3. Re-run (final bot = pivot fix; same seeds)
Takeout, with Wilson 95% CIs:

| arm | final bot | old bot (2026-12-15) |
| --- | --- | --- |
| own, flat scorer | 74.9 [72.8, 76.9] | 74.9 |
| own, ko scorer | 72.2 [70.0, 74.3] | – |
| (b) Quaquaval + Charizard + Mimikyu | 61.1 [58.8, 63.4] | 60.8 |
| (c) Quaquaval + Charizard + Primarina | 58.0 [55.6, 60.3] | 58.4 |
| (d) Charizard + Mimikyu + Sneasler (ko lead) | 77.5 [75.5, 79.5] | 77.5 |

The pivot fix barely moves the forced arms, final bot minus old bot on the same seeds:
- (b) +0.4 [−0.0, +0.7]
- (c) −0.4 [−0.8, +0.0]
- (d) +0.1 [−0.2, +0.3]

Own-flat is identical to the old run (74.9%): it never brings Quaquaval, so it never meets the bug.

**The Quaquaval gap** (own − forced; CIs clustered by opponent):

| | own − (b) | own − (c) |
| --- | --- | --- |
| (i) old bot, old scorer | +14.1 [+6.1, +22.1] | +16.5 [+7.5, +25.5] |
| (ii) final bot, old scorer | +13.8 [+5.8, +21.7] | +16.9 [+7.9, +25.9] |
| (iii) final bot, new scorer | **+11.1 [+3.1, +19.0]** | +14.2 [+5.7, +22.6] |

**The gap shrinks by about 3 points, but for the wrong reason.**
- The Quaquaval brings played no better: (b) moved by only +0.3.
- Our own pick got worse under the ko scorer: 72.2 vs 74.9, −2.7 [−6.1, +0.7]. It now brings Quaquaval in a third of
  games.
- (d), our usual trio, now beats our own pick by +5.4 [+1.4, +9.3].
- Quaquaval brings are still clearly worse than our pick in our sim.

## Decision rule
own-ko − own-flat. CIs are opponent-clustered; the pooled one first averages over teams per opponent.

| team | flat | ko | ko − flat |
| --- | --- | --- | --- |
| I1T1 | 70.2 | 62.9 | **−7.3 [−12.0, −2.5]** |
| I1T2 | 72.7 | 73.4 | +0.7 [−1.5, +2.9] |
| I1T3 | 61.5 | 64.8 | **+3.3 [+0.1, +6.5]** |
| I1T4 | 66.1 | 68.1 | +2.1 [−1.1, +5.2] |
| I1T5 | 74.4 | 75.5 | +1.1 [−2.0, +4.3] |
| I2T1 | 76.4 | 74.8 | −1.6 [−6.1, +2.9] |
| I2T2 | 65.1 | 65.6 | +0.6 [−0.4, +1.6] |
| I2T3 | 70.0 | 74.6 | **+4.6 [+0.9, +8.3]** |
| **Takeout** | 74.9 | 72.2 | −2.7 [−6.1, +0.7] |
| I2T5 | 71.4 | 67.4 | **−4.0 [−7.0, −1.0]** |
| **pooled (10 teams)** | | | **−0.3 [−1.3, +0.7]** |

**Both conditions pass**: both upper bounds are at least 0. So, as pre-registered, **the ko scorer is now the singles
default** (`PREVIEW_SPEED_DEFAULT["singles"] = "ko"`). Doubles stay `flat`.

Caveats on this decision:
- The rule was "doesn't drop". It had no margin and did not require a gain. The change is **neutral on average**, not an
  improvement.
- Team effects range from −7.3 to +4.6, with two significant drops and two significant gains, so a given team can gain
  or lose.
- Takeout's own estimate is −2.7, with a CI that only just includes 0.
- To revert, set the singles default back to `flat`, or pin `search-d1-allystay-flat`.

**Reverted (later on 2026-12-15, user decision).** The singles default is back to `flat`. The "doesn't drop" rule was too
weak for a change that is neutral on average and hurts Takeout. `ko` stays available as the opt-in variant
`search-d1-allystay-ko`. The pivot fix (no pivot bonus without a teammate) stays. Follow-up studies use a pass rule that
requires a gain: `benchmarks/preregistered/choice_lock_protocol.md`.
- Old singles search checkpoints and cached results won't carry over, because the bot changed (`policy_version`).

## Reading
- **The scorer's handling of speed was a real blind spot, but fixing it doesn't help Takeout.** Valuing a first-strike
  OHKO lifts Quaquaval in the scorer, and the bot then brings it more often. In our sim those games go worse. That
  agrees with the forced-bring result that Quaquaval brings are weaker here.
- **The pivot fix is a correct general bug fix with a small effect.**
- **Choice items:** the bot is blind to what it locks into. Combined with softmax sampling, that still produces some
  weak locks. This is the main remaining reason to doubt how well our bot pilots a Scarf cleaner.
- **Not tested:** whether a human gets more out of the playbook bring. This remains a statement about our sim.
