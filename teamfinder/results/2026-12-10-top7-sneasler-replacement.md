# Top 7 (Search MD Screen): replacing Sneasler

Sneasler was brought 2-9% of the time in Top 7 and its Psychic Seed cannot trigger Unburden. I replaced it with the 48
most-used non-clashing species of the Reg M-D pool (usage-weighted set from the pool sampler; the other five members
unchanged) and screened them.

**Screen:** greedy vs greedy, 12 Battle Lab teams x 50 games, CRN seed 1, open sheets (29,400 games, 81 min). Top 7 itself:
62.0% [58.1, 65.8]. Candidates were selected on this same screen, so the best ones are optimistic (best of 48).

**Robust re-check of the five best (excluding Kingambit, 26% vs Tailroom):** search-d1 as our pilot, 400 games per opponent,
CRN seed 1, both opponent policies. The Base row reproduces the earlier 71.1 / 62.7 exactly.

| replacement | screen | vs greedy | vs search-d1 | robust mean | robust min | Snow (g / d1) | Tailroom (g / d1) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Glimmora | 66.5 | 83.4 | 70.1 | 76.7 | 70.1 | 72.8 / 67.8 | 68.5 / 57.0 |
| Gholdengo | 66.7 | 83.0 | 68.5 | 75.8 | 68.5 | 76.0 / 66.8 | 61.3 / 57.5 |
| Arcanine-Hisui | 70.3 | 82.6 | 64.5 | 73.6 | 64.5 | 69.8 / 57.5 | 75.2 / 59.2 |
| Primarina | 65.3 | 81.0 | 64.5 | 72.7 | 64.5 | 70.8 / 49.0 | 70.2 / 49.0 |
| Archaludon | 64.7 | 80.2 | 63.0 | 71.6 | 63.0 | 71.0 / 57.5 | 74.8 / 50.2 |
| Sneasler (Top 7) | 62.0 | 79.6 | 62.7 | 71.1 | 62.7 | 65.8 / 55.0 | 56.8 / 54.8 |

Reading: every one of the five beats Sneasler on robust mean, but with 400 games per opponent the noise is about +-1.5
points per cell mean and the candidates were picked from 48, so only Glimmora and Gholdengo (+5.6 and +4.7 mean, +7.4 and
+5.8 min) are clearly above the base. Glimmora (the sampled set: Focus Sash, Toxic Debris, Power Gem / Earth Power / Sludge Bomb / Spiky Shield) lifts
Snow and Tailroom against both pilots; Gholdengo (Choice Scarf, Good as Gold) helps Snow most. I have not read battle logs
to say why, so treat the mechanisms as hypotheses. The screen's winner Arcanine-Hisui (Intimidate) did not hold up against search-d1 opponents
(screen 70.3 -> 64.5), a winner's curse. All teams still lose to Staraptor Raichu against search-d1 (25-33%).
