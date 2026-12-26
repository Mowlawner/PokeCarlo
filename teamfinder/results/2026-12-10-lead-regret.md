# Lead regret of the two finalists (2026-12-10)

**Definition.** For one of our teams against one Battle Lab opponent: regret = win rate of the best (bring 4 + lead pair) minus the
win rate of the bring+lead our preview scorer picks (`greedy` preview, as `search-d1` uses it). Forgiveness = the spread (SD) of the
win rates over all 90 options (15 brings x 6 lead pairs), corrected for binomial noise: a low value means the choice hardly matters.
Only finalists were measured (Anti25 Top 2 fixed, Top 7 Glimmora), never during a search.

**Method and cost.** Our side is forced to each option (`search-d1-forced`, which also designates the best Mega among the brought
ones); the opponent is `search-d1-labopp` (the lab's fixed lineups, the calibration baseline). Common random numbers: every option
sees the same seeds. Successive halving: stage 1 = all 90 options x 12 opponents x 10 games (10,800); stage 2 = the top 10 per
opponent plus the scorer's pick x 50 more games (6,600); stage 3 = the top 3 of stages 1+2 plus the pick x 100 *fresh* games
(4,800). **22,200 games per team**, run in 3 shards per stage (each piece well under 90 min; the two teams ran side by side, with other jobs sharing the machine).
Regret is (best by stages 1+2, scored on the fresh stage-3 games) minus (the pick on the same fresh games). The selection never sees
the stage-3 games, so the best option's rate has no winner's curse, but the best of 90 may still not be the true best: **regret is a
lower bound**. Per-opponent half-widths are about 6-14 points (100 games per option, paired); the team means are tighter.

| team | mean regret (95% CI half-width) | forgiveness SD | scorer's pick wins (fresh games) |
| --- | --- | --- | --- |
| Anti25 Top 2 fixed | +9.4 +/- 3.5 | 17.5 | 60.5% |
| Top 7 Glimmora | +17.5 +/- 3.0 (11 of 12 opponents; see below) | 19.5 | 70.5% |

Both regrets are clearly above zero; Glimmora's team loses more to its scorer than Anti25 does. Forgiveness is high for both: the
choice of bring+lead moves a matchup by about 17-20 points (SD), so previews matter on these teams.

## Where the scorer misses most

Per opponent (regret, pick -> best, +/- half-width):

| opponent | Anti25 Top 2 | Top 7 Glimmora |
| --- | --- | --- |
| Raichu Salamence | **+42** (24 -> 66) +/-12 | **+48** (40 -> 88) +/-12 |
| Gengar Perish | -5 | **+35** (52 -> 87) +/-12 |
| Sun TR | +7 | **+33** (60 -> 93) +/-11 |
| Staraptor Raichu | +1 | **+26** (56 -> 82) +/-12 |
| Tailroom | 0 | +18 (75 -> 93) +/-10 |
| Sand | **+30** (44 -> 74) +/-13 | +7 |
| Snow | **+21** (38 -> 59) +/-14 | +8 |
| Charizard Tailwind | +8 | +5 |
| other 4 | 0 to +7 | 1 to 8 (Blastoise Salamence: best option missed stage 3, see below) |

- **Raichu Salamence is the worst miss for both teams** (42 and 48 points). The scorer leads Dragonite with a partner that is not
  the best one (Anti25: Drampa + Dragonite; Glimmora: Dragonite + Incineroar) and brings the wrong backline.
- **Top 7 Glimmora: the scorer underuses Glimmora.** It brings Glimmora in 3 of 12 matchups; the best options bring it in 11 of 12
  (almost always in the back pair, with Dragonite/Rillaboom/Garchomp leading). The scorer's pick for Glimmora's team is almost
  always Dragonite + Incineroar or Rillaboom + Dragonite up front, where the best options lead Rillaboom/Garchomp/Mudsdale + Dragonite.
  Incineroar is brought 12 times by the scorer, 6 times by the best options.
- **Anti25 Top 2: the scorer is nearly right except against Sand, Snow and Raichu Salamence**: the best options lead Glimmora
  (Sand: Glimmora + Samurott-Hisui; Raichu Salamence: Glimmora + Dragonite) or Aerodactyl + Dragonite (Snow) where the scorer leads
  Dragonite + Samurott-Hisui or Drampa + Dragonite.
- These 12 opponents replay the lab's fixed lineups, so a good fixed answer exists for each. Against an unknown opponent the scorer's
  robust brings (`greedy-rp`) may be better; this was not measured here.

**Stage-3 bug found and fixed.** Stage 3 chose its top 3 from rates pooled over stages 1+2, so an option that only played stage 1
(10 games) could take a slot with a lucky rate. For Top 7 Glimmora vs Blastoise Salamence the best option by stages 1+2 was not
replayed, so that opponent has no regret estimate (the mean covers 11 of 12). `regret.survivors` now ranks only options that played
the whole previous stage. Anti25's 12 opponents all had their best option replayed.

## Reading the numbers

The regret is measured with the bot as the pilot of both sides, so it says how much the scorer loses relative to the best forced
line *for this bot*, not what a human would gain. The per-opponent best lines are selected from 90 options with 60 games each, so
read differences of a few points between neighbouring options as ties. The preview guide below lists the top three options per
opponent with all games pooled (these rates are selected on the same games and are optimistic by a few points).

## Preview guide

Per opponent, the best bring (lead pair / back pair) and the next two options, with the scorer's own pick for comparison, are in
`results/2026-12-10-preview-guide.json` (machine readable) and the tables below. The Mega is not part of the guide: the forced policy
designated the best Mega among the four brought. Bring the Mega-capable member you intend to evolve and evolve it on the first turn
it matters.

### Anti25 Top 2 fixed

| opponent | best bring (lead pair / back pair) | next | our scorer's pick |
| --- | --- | --- | --- |
| Charizard Tailwind | Glimmora + Dragonite / Drampa + Aerodactyl (72%, n=160) | Aerodactyl + Dragonite / Drampa + Samurott-Hisui (71%, n=160)<br>Aerodactyl + Dragonite / Glimmora + Samurott-Hisui (61%, n=160) | Aerodactyl + Dragonite / Glimmora + Samurott-Hisui (61%, n=160) |
| Raichu Salamence | Glimmora + Dragonite / Aerodactyl + Samurott-Hisui (64%, n=160) | Aerodactyl + Dragonite / Glimmora + Samurott-Hisui (42%, n=160)<br>Drampa + Samurott-Hisui / Aerodactyl + Dragonite (39%, n=160) | Drampa + Dragonite / Aerodactyl + Glimmora (23%, n=160) |
| Archaludon Rain | Glimmora + Dragonite / Drampa + Aerodactyl (69%, n=160) | Aerodactyl + Dragonite / Drampa + Glimmora (69%, n=160)<br>Drampa + Dragonite / Aerodactyl + Glimmora (66%, n=160) | Aerodactyl + Dragonite / Drampa + Glimmora (69%, n=160) |
| Staraptor Raichu | Glimmora + Dragonite / Aerodactyl + Samurott-Hisui (50%, n=160) | Drampa + Dragonite / Aerodactyl + Glimmora (48%, n=160)<br>Dragonite + Kommo-o / Glimmora + Samurott-Hisui (44%, n=160) | Drampa + Dragonite / Aerodactyl + Glimmora (48%, n=160) |
| Volcarona Glimmora | Aerodactyl + Dragonite / Drampa + Samurott-Hisui (96%, n=160) | Aerodactyl + Dragonite / Drampa + Glimmora (96%, n=160)<br>Aerodactyl + Dragonite / Glimmora + Samurott-Hisui (94%, n=160) | Aerodactyl + Dragonite / Glimmora + Samurott-Hisui (94%, n=160) |
| Sand | Glimmora + Samurott-Hisui / Aerodactyl + Dragonite (74%, n=160) | Glimmora + Samurott-Hisui / Drampa + Dragonite (73%, n=160)<br>Glimmora + Dragonite / Aerodactyl + Samurott-Hisui (64%, n=160) | Dragonite + Samurott-Hisui / Aerodactyl + Glimmora (44%, n=160) |
| Gengar Perish | Drampa + Dragonite / Aerodactyl + Samurott-Hisui (96%, n=160) | Aerodactyl + Dragonite / Drampa + Glimmora (95%, n=160)<br>Drampa + Dragonite / Glimmora + Samurott-Hisui (92%, n=160) | Aerodactyl + Dragonite / Drampa + Glimmora (95%, n=160) |
| Blastoise Salamence | Drampa + Dragonite / Aerodactyl + Kommo-o (58%, n=160) | Aerodactyl + Dragonite / Glimmora + Samurott-Hisui (56%, n=160)<br>Drampa + Dragonite / Glimmora + Kommo-o (50%, n=160) | Aerodactyl + Dragonite / Glimmora + Samurott-Hisui (56%, n=160) |
| Golisopod Raichu | Drampa + Dragonite / Samurott-Hisui + Kommo-o (96%, n=110) | Aerodactyl + Dragonite / Drampa + Kommo-o (96%, n=160)<br>Drampa + Dragonite / Glimmora + Samurott-Hisui (94%, n=110) | Drampa + Dragonite / Aerodactyl + Glimmora (86%, n=160) |
| Sun TR | Dragonite + Samurott-Hisui / Aerodactyl + Glimmora (73%, n=160) | Drampa + Aerodactyl / Glimmora + Dragonite (69%, n=160)<br>Dragonite + Samurott-Hisui / Drampa + Aerodactyl (69%, n=160) | Glimmora + Dragonite / Aerodactyl + Samurott-Hisui (56%, n=160) |
| Tailroom | Glimmora + Dragonite / Aerodactyl + Samurott-Hisui (65%, n=160) | Glimmora + Dragonite / Aerodactyl + Kommo-o (46%, n=160)<br>Glimmora + Samurott-Hisui / Aerodactyl + Dragonite (46%, n=160) | Glimmora + Dragonite / Aerodactyl + Samurott-Hisui (65%, n=160) |
| Snow | Aerodactyl + Dragonite / Glimmora + Kommo-o (64%, n=160) | Aerodactyl + Dragonite / Drampa + Glimmora (62%, n=160)<br>Aerodactyl + Dragonite / Glimmora + Samurott-Hisui (62%, n=160) | Dragonite + Samurott-Hisui / Aerodactyl + Glimmora (36%, n=160) |

### Top 7 Glimmora

| opponent | best bring (lead pair / back pair) | next | our scorer's pick |
| --- | --- | --- | --- |
| Charizard Tailwind | Dragonite + Garchomp / Glimmora + Incineroar (88%, n=160) | Glimmora + Garchomp / Dragonite + Incineroar (88%, n=160)<br>Dragonite + Garchomp / Glimmora + Mudsdale (82%, n=160) | Rillaboom + Dragonite / Glimmora + Incineroar (79%, n=160) |
| Raichu Salamence | Rillaboom + Dragonite / Glimmora + Garchomp (91%, n=160) | Glimmora + Dragonite / Rillaboom + Garchomp (82%, n=160)<br>Rillaboom + Dragonite / Mudsdale + Garchomp (81%, n=160) | Dragonite + Incineroar / Rillaboom + Garchomp (44%, n=160) |
| Archaludon Rain | Dragonite + Incineroar / Glimmora + Garchomp (95%, n=160) | Garchomp + Incineroar / Glimmora + Dragonite (94%, n=160)<br>Dragonite + Garchomp / Glimmora + Rillaboom (88%, n=160) | Rillaboom + Dragonite / Glimmora + Incineroar (87%, n=160) |
| Staraptor Raichu | Rillaboom + Dragonite / Glimmora + Mudsdale (81%, n=160) | Glimmora + Dragonite / Rillaboom + Garchomp (81%, n=160)<br>Rillaboom + Dragonite / Glimmora + Garchomp (77%, n=160) | Dragonite + Incineroar / Rillaboom + Garchomp (54%, n=160) |
| Volcarona Glimmora | Glimmora + Rillaboom / Dragonite + Garchomp (99%, n=160) | Glimmora + Dragonite / Rillaboom + Garchomp (98%, n=160)<br>Dragonite + Incineroar / Glimmora + Garchomp (96%, n=160) | Dragonite + Incineroar / Glimmora + Garchomp (96%, n=160) |
| Sand | Dragonite + Garchomp / Glimmora + Rillaboom (93%, n=160) | Mudsdale + Dragonite / Glimmora + Garchomp (91%, n=160)<br>Dragonite + Garchomp / Glimmora + Mudsdale (89%, n=160) | Rillaboom + Dragonite / Mudsdale + Incineroar (85%, n=160) |
| Gengar Perish | Dragonite + Garchomp / Glimmora + Rillaboom (95%, n=160) | Mudsdale + Dragonite / Glimmora + Garchomp (89%, n=160)<br>Mudsdale + Dragonite / Glimmora + Rillaboom (73%, n=110) | Rillaboom + Dragonite / Mudsdale + Incineroar (48%, n=160) |
| Blastoise Salamence | Mudsdale + Dragonite / Rillaboom + Garchomp (97%, n=110) | Dragonite + Incineroar / Rillaboom + Garchomp (97%, n=160)<br>Mudsdale + Dragonite / Glimmora + Rillaboom (94%, n=110) | Dragonite + Incineroar / Rillaboom + Garchomp (97%, n=160) |
| Golisopod Raichu | Glimmora + Dragonite / Rillaboom + Incineroar (98%, n=160) | Glimmora + Dragonite / Mudsdale + Garchomp (94%, n=160)<br>Rillaboom + Dragonite / Garchomp + Incineroar (91%, n=160) | Rillaboom + Dragonite / Garchomp + Incineroar (91%, n=160) |
| Sun TR | Mudsdale + Garchomp / Glimmora + Dragonite (96%, n=160) | Glimmora + Dragonite / Garchomp + Incineroar (86%, n=110)<br>Rillaboom + Garchomp / Glimmora + Dragonite (79%, n=110) | Dragonite + Incineroar / Rillaboom + Garchomp (56%, n=160) |
| Tailroom | Rillaboom + Dragonite / Garchomp + Incineroar (92%, n=160) | Rillaboom + Garchomp / Dragonite + Incineroar (88%, n=160)<br>Rillaboom + Dragonite / Glimmora + Garchomp (82%, n=160) | Dragonite + Incineroar / Rillaboom + Garchomp (70%, n=160) |
| Snow | Garchomp + Incineroar / Glimmora + Rillaboom (59%, n=160) | Rillaboom + Incineroar / Glimmora + Garchomp (59%, n=160)<br>Garchomp + Incineroar / Glimmora + Mudsdale (56%, n=160) | Dragonite + Incineroar / Rillaboom + Garchomp (49%, n=160) |

## In the robust table

`python -m teamfinder shard merge <shards> --regret regret-report.json` prints, beside each team's robust mean/min, `lead regret
+x +/- y, forgiveness SD z`. It is information and a tiebreak only: for two teams within noise on the robust score, prefer the lower
regret (the bot will pilot it closer to its best) and the higher forgiveness (an error in preview costs less). The two finalists measured:

| team | robust mean / min (search-d1 pilot; from the earlier re-check) | lead regret | forgiveness SD |
| --- | --- | --- | --- |
| Top 7 Glimmora | 76.7 / 70.1 | +17.5 +/- 3.0 | 19.5 |
| Anti25 Top 2 fixed | 71.0 / 61.6 | +9.4 +/- 3.5 | 17.5 |
