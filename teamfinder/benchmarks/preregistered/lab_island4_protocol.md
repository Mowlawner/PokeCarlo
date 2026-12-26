# Lab study of Island 4 (pre-registered 2026-12-14, before any game)

Team: `Search No Prior Long/2 Island 4 Top 1 (g27-40) Mega Salamence Snorlax Sylveon (79.0%)`. Real Battle Lab result:
535-657-8 (44.6%). The lab never brought Sylveon.

This replicates the 1b study (`lab_1b_protocol.md`) with the same pilot, seeds and design, on the current bot (before the
mechanics changes of the same day):

1. **Score.** Lab copy (12 teams × 60 games) and pkmn M-C pool (180 × 4), `search-d1-allystay` on both sides, CRN 1.
   These numbers become the "current scoring" values for Island 4 in the six-team validation.
2. **Bring.** 60 logged games per lab opponent with free bring. Report our bot's brought and led rates per member,
   overall and per opponent, next to the lab's (Sylveon 0%).
3. **Random bring.** The same 720 games with a uniformly random bring of 4 and lead pair (`search-d1-allystay-randprev`).
   Report free minus random, paired over the 12 opponents with a t interval, and the per-matchup MAE vs real for both arms.

Reading, fixed in advance (same rule as 1b): the bring explains the gap "mostly" if the paired drop's CI lower bound is at
least half the free-copy-minus-real gap, "partly" if the drop's CI excludes 0 but that bound doesn't hold, and "not" if the
drop's CI includes 0. Sylveon is a filler our bot under-uses if it is brought in under 10% of free-arm games.
