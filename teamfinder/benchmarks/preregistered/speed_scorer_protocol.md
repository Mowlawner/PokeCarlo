# Pre-registration: bring scorer speed/KO fix, Choice-item audit, Takeout re-run. Written 2026-12-15 before any game of this study

Follow-up to `results/2026-12-15-takeout-bring.md`. Our scorer's pick (74.9%) beat the playbook's Quaquaval brings (60.8%
and 58.4%). The scorer's matchup term (off − 0.7 × dfn) counts a faster OHKO as if the foe still hit back, and gives
speed only a flat +0.1. It does not value Moxie or pivot moves.

## 1. Scorer change (preview only; parameters fixed now)
A new preview mode `preview_speed = "ko"` (the old mode is `"flat"`). Per member a and foe b, in both the plain and the
Mega matchup:
- **First-strike KO.** `p_first` = the highest, over a's damaging moves, of accuracy × P(the move OHKOs b from full HP,
  from its 16 rolls). A move counts only if a moves first: it outspeeds b (Scarf, Mega and nature included; a speed tie
  counts as half), or the move has positive priority. An intact Disguise is never OHKO'd.
- **Defence.** dfn(a, b) becomes dfn × (1 − 0.8 × p_first). The 0.2 left over stands for switches, Protect, Focus Sash
  and the foe's own priority.
- **Speed.** The flat +0.1 speed edge on off is removed in this mode.
- **Moxie.** off += 0.10 × p_first for a member with Moxie (a modest snowball value).
- **Pivot.** A member with U-turn, Flip Turn or Volt Switch gets +0.10 in the support term. For scale, Fake Out is 0.15.
- **Lead value.** The lead value uses the same matchup table.
- Unit tests cover each piece. The old mode stays available and unchanged.

## 2. Choice-item audit (singles)
- **Logged games.** 204 games of arm (b) (Quaquaval lead + Charizard + Mimikyu, forced) are played and logged: 34
  opponents × 6 games, CRN 1, the pre-fix bot.
- **What is checked:** how the bot handles a Choice lock (it sees only the locked move), when it switches out of a bad
  lock, and when it uses Flip Turn.
- **Misplays.** Turns flagged by script are read by hand. Only clear misplays are listed:
  - attacking into an immunity or a 4× resist while locked, with a switch available;
  - staying locked into a move that does under 15% while a teammate does far better and is not threatened with a KO on
    the switch;
  - Flip Turn when no teammate is better placed than the user, or never pivoting when it would.
- **Bot fixes.** A general bug gets a fix and a unit test. "General" means not specific to Quaquaval or Takeout. No
  tuning to lift this one team. If nothing qualifies, the bot is unchanged.

## 3. Re-run (after 1 and 2; the final bot plays every arm)
- **Setup.** Singles M-D pool (34 teams), 50 games per opponent, CRN 1: the same seeds as the 2026-12-15 run. Opponents
  `search-d1-allystay`; all arms play like it after preview.
- **Takeout arms:**
  - **own-flat** (own pick, old scorer);
  - **own-ko** (own pick, new scorer);
  - (b) Quaquaval + Charizard + Mimikyu;
  - (c) Quaquaval + Charizard + Primarina;
  - (d) Charizard + Mimikyu + Sneasler, with the lead from the new scorer.
- **The other 9 singles finalists:** own-flat and own-ko only.
- **Size.** 8,500 + 30,600 games, plus the 204 logged ones.
- **Reported:**
  - win rates with Wilson CIs, and paired opponent-clustered CIs for contrasts;
  - the Quaquaval gap, own − (b) and own − (c), under (i) the old bot and old scorer (2026-12-15: 14.1 and 16.5),
    (ii) the final bot with the old scorer, and (iii) the final bot with the new scorer;
  - whether own-ko now brings Quaquaval or Primarina, and how often.

## Decision rule (the default changes only if this passes)
The new scorer becomes the default **for singles only** if both conditions hold:
- **Pooled.** Over the 10 singles finalists, own-ko − own-flat does not drop. The paired 95% CI's upper bound must be
  ≥ 0. Differences are averaged over teams per opponent, then the CI is clustered by opponent (34, t with df 33).
- **Takeout.** For Takeout alone, the same CI's upper bound must also be ≥ 0.

Doubles keep the flat mode whatever the outcome; this study does not test doubles. Nothing else changes.
Run settings: nice 19, 2 concurrent battles.
