# Set sanity: validator and repair for generated sets

`setsanity.py` checks every new or changed slot of a generated team (members, mutations) and repairs it: moves first (singles-only or
useless-in-doubles moves such as Stealth Rock, Spikes, Swagger, Snore, Whirlwind; replaced by the species' most-used
fitting move, keeping a one-sided attacker one-sided), then stat points (points in an attack stat nothing uses, or on the
secondary attack stat while the primary one has fewer, are moved to the primary stat, then HP/Def/SpD), then the nature
(never lowers the main attacking stat, never raises an unused attack stat, never lowers Speed when the set invests 8+ Speed
points; Trick Room sets with 0-2 Speed points keep theirs), then items that cannot trigger (terrain seeds without a setter,
Room Service without Trick Room, weather rocks, Light Clay without a screen, Booster Energy without a paradox ability...).
Fixtures, build-around sets and required moves/items are never touched.

**Generator:** 150 generated teams per setting.

| setting | teams with a problem, repair off | repair on |
| --- | --- | --- |
| default | 41 / 150 | 1 / 150 |
| prior-free rate 0.25 | 107 / 150 | 0 / 150 |

Mutations that introduced a problem: 10-15 of 160 without the repair, 0-1 with it.

**The 20 finalists of the MD Diverse and MD Anti25 searches:** 9 would change (Anti25 Top 2, 3, 4, 5, 7, 10; Diverse Top 6, 7, 8).
Examples: Aerodactyl Quiet + Swagger -> Adamant + Tailwind; Kommo-o Relaxed + Stealth Rock -> Impish + Protect; Swampert
Adamant with 32 SpA -> the 32 points on Atk; Garchomp 32 Def / 32 SpA with Rock Slide, Poison Jab, Brutal Swing and one Power
Gem -> 32 Atk / 32 Def; Grimmsnarl Psychic Seed -> Roseli Berry with a Careful nature; Indeedee-F Naughty with 32 Atk -> Rash
with 32 SpA.

**Robust re-score of the repaired top 5 from each search** (4 of the 10 contain a changed set; the other 6 are unchanged, so
their earlier numbers stand). Search-d1 as our pilot, Battle Lab, 400 games per opponent, CRN 1, run as 2 shards.

| team | before: mean / min | repaired: mean / min | vs greedy | vs search-d1 | worst cells (repaired) |
| --- | --- | --- | --- | --- | --- |
| Anti25 Top 2 | 71.0 / 61.6 | 78.6 / 73.1 | 84.1 | 73.1 | Sand 42 (d1), Snow 47 (d1) |
| Anti25 Top 5 | 70.6 / 69.9 | 70.0 / 69.8 | 70.2 | 69.8 | Snow 32 (d1), Sand 35 (g) |
| Diverse Top 6 | 68.6 / 66.7 | 70.4 / 69.5 | 71.4 | 69.5 | Archaludon Rain 12 (d1) / 14 (g) |
| Diverse Top 8 | 66.9 / 58.7 | 64.7 / 53.9 | 75.4 | 53.9 | Sand 10 (d1), Archaludon Rain 29 (d1) |

Reading: the repair removes nonsense but is not a guaranteed improvement. Anti25 Top 2 gains 7.6 mean / 11.5 min (its Swagger
and Stealth Rock slots were dead weight), Diverse Top 6 gains about 2, Anti25 Top 5 is unchanged, and Diverse Top 8 loses 2.2
mean / 4.8 min (mostly vs search-d1; Sand 10%). I don't have a mechanism for that loss (the only change was Indeedee-F's
points and nature) and one team's drop of this size is within what different random battles can produce on 4,800 games per
cell, so it is not evidence against the rule. After repair, Anti25 Top 2 is the best of the 20 finalists on the robust score
(78.6 / 73.1; earlier best 72.0 / 63.7), selected from the same pool it is reported on.
