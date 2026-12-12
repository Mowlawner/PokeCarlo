# Item 4: Mega Golisopod vs the top mono-Grass team (2026-12-11)

Team: Search Mono Grass/3 Top 1 (g6-11) (Appletun, Meowscarada, Rillaboom, Chesnaught Mega, Gourgeist-Small, Venusaur Mega), the best by Battle Lab robust score. Opponent: the Battle Lab "Golisopod Raichu" copy
(Raichu Mega Y, Farigiraf, Incineroar, Rillaboom, Milotic, Golisopod Mega). Pilot `search-d1-allystay`; opponent bots greedy and `search-d1`. This cell is already the team's worst: 8.2% vs greedy and 0.5% vs
`search-d1` in the merged robust check (400 games).

## Mega Golisopod and why Grass cannot beat it

Mega Golisopod is **Bug/Steel** (Tough Claws, 150 Atk, 175 Def, 120 SpD). Grass moves hit it for 0.25x; it is 4x weak to Fire and 2x to Ground, and Bug moves hit our Grass members for 2x. A mono-Grass team has Fire only
through Scovillain (Grass/Fire) and Gourgeist's weak special Flamethrower, so there is no practical Fire coverage; Ground comes from Earth Power/High Horsepower.

## How the bot plays it (30 logged games each, `scripts/experiments/log_games.py`, `gol_stats.py`)

| | vs greedy | vs search-d1 |
|---|---|---|
| our wins | 1/30 | 0/30 |
| games where Mega Golisopod fainted | 1 | 0 |
| Golisopod's own moves | Leech Life 282, Sucker Punch 17, Swords Dance 4 | Leech Life 244, Sucker Punch 17 |
| our moves aimed at Golisopod | Body Press 80, Fake Out 16, Earth Power 6, Low Kick 6, Giga Drain 6, Grassy Glide 3 | Body Press 19, Fake Out 8, Low Kick 4 |

Damage per hit on Mega Golisopod (percent of its HP): Body Press 21.0 (n=78), Earth Power 24.8, Low Kick 19.0, Giga Drain 8.5, Fake Out 3.8, Grassy Glide 3.3, Triple Axel 6.3, Flower Trick 7.0.
Golisopod heals **12.9% per recovery event** (Leech Life drains about half of the damage it deals, plus 1/16 from Grassy Terrain, which our own Rillaboom's Grassy Surge sets), so the only attacks that out-damage it are Body Press, Earth Power
and Low Kick. The bot's choices are sensible given that: it aims Chesnaught's Body Press at it (80 of Chesnaught's 140 uses) and Venusaur's Earth Power, and it does not waste Grass moves. What it cannot do is race
the drain: roughly one 21% hit per turn is cancelled by about 13% of healing, while Leech Life hits our Grass members for 2x (game 0: Chesnaught 195 -> 4 in four turns). It also spends many turns on Protect/Spiky Shield
(104 uses in 30 games against greedy). Nothing in the logs looks like a bot quirk that a small policy change would fix; the matchup is a type problem.

## Team changes (Scovillain, the only Grass/Fire; Mega Scovillain: Grass/Fire, 138 Atk/SpA, hits Mega Golisopod for 4x Fire and takes neutral Bug damage)

Variants are in `my_teams.txt` under `Search Mono Grass Variants`: Scovillain @ Scovillainite (Insomnia, Modest, 2 HP/32 SpA/32 Spe; Flamethrower, Giga Drain, Protect, Will-O-Wisp, which halves Tough Claws' Attack)
replacing Gourgeist-Small or Appletun. Greedy opponent, 200 games per cell (300 for the Golisopod cell):

| cell | base | Scovillain for Gourgeist | Scovillain for Appletun |
|---|---|---|---|
| **Golisopod Raichu, greedy** | 8.3 | **29.3** | **42.7** |
| Golisopod Raichu, search-d1 | 0.3 | 8.3 | 6.0 |
| Battle Lab mean (12 cells) | 28.4 | 22.1 | 25.3 |
| M-D smoke pool mean (5 teams, reported only) | 64.5 | 61.3 | 62.4 |

Per cell changes over 2 points: Staraptor Raichu -30/-28, Gengar Perish -14/-12, Snow -22/-12, Archaludon Rain -17/-4, Sun TR -8/-14, MD Psychic Terrain -25/-12, MD Tourney Winner -16/-15; gains: Golisopod +21/+34, MD Rain +27/+20, Tailroom +7/+3.
Each cell is 200 games (sd about 3 points), so the Golisopod gain and the Staraptor/Gengar/Snow losses are real, the small ones are not.

**Result: Scovillain solves the matchup it was added for (+21 and +34 points) and loses more elsewhere (lab mean -6.3 and -3.1), so neither variant is better overall.** The net is negative because Scovillain's slot was doing other
work (Gourgeist's Ghost typing and speed, Appletun's bulk and Dragon typing). Replacing Appletun is the cheaper trade (best Golisopod cell, smallest loss) but is still a loss of 3.1 on the lab mean. These were single sets
written by hand, not searched; Scovillain is in the search pool and two finalists carry it as a Rage Powder/Leech Seed supporter, but no finalist runs it as a Fire attacker; I did not check why.
Not tried: Earthquake/High Horsepower on more members (Ground hits Golisopod for 2x but Earthquake hits our own partner), a Taunt or anti-drain answer (none exists on Grass types), and a full re-search with a Golisopod-weighted opponent pool.
