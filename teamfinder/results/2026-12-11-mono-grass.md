# Mono-Grass doubles, Reg M-D (2026-12-11)

Every member is Grass in the form it battles in (Megas included) and in its out-of-battle form: `type_forme = "both"`, `type_match = "any"`,
types read from the pinned Showdown dex, so nothing is Grass through terrain or weather. Opponents: the Battle Lab lineups (robust check)
and fresh usage-sampled teams (search). Config `configs/mono_grass.toml`; three islands (seeds 1-3), population 48, 8 generations,
diversity penalty 0.04, ~54,000 search games and 2,100 held-out games per island (each island under 60 minutes; shared held-out pool, seed 9001).

## Legal Grass species searched (40 formes, 30 species)

Rillaboom, Whimsicott, Sinistcha (+ Masterpiece), Venusaur (+ Mega), Tsareena, Meganium (+ Mega), Meowscarada, Sceptile (+ Mega),
Abomasnow (+ Mega), Decidueye-Hisui, Decidueye, Vileplume, Victreebel (+ Mega), Chesnaught (+ Mega), Hydrapple, Serperior, Arboliva,
Rotom-Mow, Torterra, Flapple, Appletun, Leafeon, Gourgeist (Average, Small, Large, Super), Trevenant, Gogoat, Roserade, Simisage,
Virizion, Scovillain (+ Mega). Megas available to the search: Venusaur, Meganium, Sceptile, Abomasnow, Victreebel, Chesnaught, Scovillain.
Whimsicott, Sinistcha, Vileplume, Victreebel, Trevenant etc. are Grass/Fairy, Grass/Ghost, Grass/Poison... (dual types count as Grass); Rotom-Mow
is Electric/Grass, Gourgeist and Trevenant Ghost/Grass, Leafeon pure Grass. Species with no usage data (Virizion, Serperior,
Roserade, Simisage, ...) only enter through `include_unused` and prior-free mutations; the second pass (below) tests whether that
starved them.

## Result

Held-out (150 opponents x 2 games, pilot greedy, never seen by the search; 95% Wilson CIs). **No Grass team comes near the baselines:**
Sand 66.7% [61.2, 71.8], Pest Control 58.7% [53.0, 64.1]; the best finalists 39.7% [34.3, 45.3] and 39.0% [33.7, 44.6]. 0 of 15 finalists
beat the best baseline. The top of the list is the best of 15 (a mild best-of-N optimism). Mono-Grass is a hard restriction: a single
type is weak to Fire, Ice, Flying, Poison and Bug and cannot cover them.

Robust check (pilot `search-d1-allystay`; opponents greedy and `search-d1`; Battle Lab, 12 opponents x 400 games each; M-D smoke pool
reported only, never used to select; commit of the shards: see `data/runs/grass-robust-shards`):

| team | Battle Lab mean / min | M-D smoke pool mean / min |
| --- | --- | --- |
| 3 Top 1 (g6-11) | **23.6 / 20.6** | 55.6 / 47.6 |
| 3 Top 4 (g5-9) | 22.0 / 16.3 | 45.5 / 38.3 |
| 2 Top 4 (g8-40) | 17.9 / 13.2 | 60.4 / 51.0 |
| 3 Top 2 (g8-88) | 17.4 / 11.2 | 47.4 / 43.5 |
| 1 Top 1 (g8-69) | 15.5 / 11.0 | 40.4 / 36.7 |

The Battle Lab (strong meta lineups) is brutal for Grass: 11-27%. Your M-D smoke pool is far kinder (40-60%). The ranking by Battle Lab robust
score (the rule) puts 3 Top 1 first; 2 Top 4 is the best on your smoke pool (reported, not used). The 5 teams are in `my_teams.txt` under
`Search Mono Grass` (held-out rates in the names).

## The five teams and how they play

Each is one block to copy; the order is the Battle Lab robust ranking.

### 1. Search Mono Grass/3 Top 1 (g6-11) — held-out 39.7%
```
Appletun @ Hard Stone
Ability: Thick Fat
Level: 50
EVs: 32 HP / 32 Atk / 2 SpD
Naive Nature
- Giga Drain
- High Horsepower
- Leech Seed
- Pounce

Meowscarada @ Focus Sash
Ability: Protean
Level: 50
EVs: 2 HP / 32 Atk / 32 Spe
Jolly Nature
- Flower Trick
- Triple Axel
- Protect
- Low Kick

Rillaboom @ Miracle Seed
Ability: Grassy Surge
Level: 50
EVs: 32 HP / 32 Atk / 2 SpD
Adamant Nature
- Fake Out
- Grassy Glide
- Low Kick
- Wood Hammer

Chesnaught @ Chesnaughtite
Ability: Bulletproof
Level: 50
EVs: 32 HP / 3 Atk / 30 SpD / 1 Spe
Adamant Nature
- Body Press
- Grassy Glide
- Spiky Shield
- Wide Guard

Gourgeist-Small @ Expert Belt
Ability: Pickup
Level: 50
EVs: 2 HP / 32 Atk / 32 Spe
Jolly Nature
- Power Whip
- Protect
- Giga Drain
- Brutal Swing

Venusaur @ Venusaurite
Ability: Chlorophyll
Level: 50
EVs: 30 HP / 18 SpA / 18 Spe
Modest Nature
- Sludge Bomb
- Earth Power
- Giga Drain
- Protect
```
Play: Rillaboom leads with Fake Out and Grassy Terrain; Grassy Glide gets priority from that terrain. Meowscarada (Focus Sash, Protean) is
the fast Flower Trick/Triple Axel attacker and Venusaur is the Mega: Chlorophyll in sun is not part of it, so Earth Power/Sludge Bomb
(neither resisted by Grass-only coverage) are the point of the Mega. Chesnaught is the wall (Spiky Shield, Wide Guard against spread
moves like Rock Slide/Hyper Voice/Heat Wave). Appletun is slow, bulky, a Leech Seed/Giga Drain grinder. Weak points: Fire/Flying/Ice
leads with spread moves; keep Wide Guard for them and bring Venusaur on the back line.

### 2. Search Mono Grass/3 Top 4 (g5-9) — held-out 36.0%
```
Sceptile @ Sceptilite
Ability: Unburden
Level: 50
EVs: 2 HP / 32 SpA / 32 Spe
Timid Nature
- Dragon Pulse
- Earth Power
- Protect
- Leaf Storm

Decidueye @ Choice Specs
Ability: Long Reach
Level: 50
EVs: 2 HP / 32 Atk / 32 Spe
Adamant Nature
- Pluck
- Air Slash
- Grassy Glide
- Knock Off

Gourgeist @ Mental Herb
Ability: Insomnia
Level: 50
EVs: 32 HP / 32 Atk / 2 SpD
Adamant Nature
- Power Whip
- Protect
- Seed Bomb
- Poltergeist

Chesnaught @ Leftovers
Ability: Bulletproof
Level: 50
EVs: 29 HP / 28 Def / 9 SpD
Impish Nature
- Wide Guard
- Spiky Shield
- Close Combat
- Body Press

Rillaboom @ Miracle Seed
Ability: Grassy Surge
Level: 50
EVs: 32 HP / 3 Atk / 1 Def / 30 SpD
Sassy Nature
- Fake Out
- Grassy Glide
- Wood Hammer
- High Horsepower

Venusaur @ Venusaurite
Ability: Chlorophyll
Level: 50
EVs: 32 HP / 1 Def / 18 SpA / 3 SpD / 12 Spe
Modest Nature
- Sludge Bomb
- Giga Drain
- Protect
- Earth Power
```
Play: two Megas to choose from (Sceptile, Venusaur); the bot picks one at preview. Sceptile is Grass before Mega and Grass/Dragon after
(Lightning Rod), so Mega it when Electric moves or Dragon STAB help, not into Ice or Dragon attackers. Rillaboom Fake Out plus Grassy Glide
opens, Chesnaught holds Wide Guard/Spiky Shield behind. Odd item: Choice Specs on Decidueye with Pluck (a physical move) and Air Slash; Specs only
help the special move and the set wastes Adamant on Specs. Treat that slot as the weakest.

### 3. Search Mono Grass/2 Top 4 (g8-40) — held-out 36.3% (best on the M-D smoke pool, 60.4 / 51.0)
```
Meganium @ Meganiumite
Ability: Overgrow
Level: 50
EVs: 20 HP / 32 SpA / 14 Spe
Modest Nature
- Solar Beam
- Weather Ball
- Protect
- Dazzling Gleam

Tsareena @ Choice Scarf
Ability: Queenly Majesty
Level: 50
EVs: 32 Atk / 2 Def / 32 Spe
Jolly Nature
- Low Kick
- Zen Headbutt
- Triple Axel
- High Jump Kick

Gourgeist @ Focus Sash
Ability: Frisk
Level: 50
EVs: 32 HP / 32 Atk / 2 SpD
Adamant Nature
- Protect
- Power Whip
- Energy Ball
- Will-O-Wisp

Venusaur @ Venusaurite
Ability: Overgrow
Level: 50
EVs: 24 HP / 2 Def / 24 SpA / 7 SpD / 9 Spe
Modest Nature
- Sludge Bomb
- Giga Drain
- Earth Power
- Weather Ball

Rillaboom @ Miracle Seed
Ability: Grassy Surge
Level: 50
EVs: 32 HP / 32 Atk / 2 Spe
Adamant Nature
- Fake Out
- Protect
- U-turn
- Wood Hammer

Decidueye @ Choice Band
Ability: Long Reach
Level: 50
EVs: 32 HP / 32 Atk / 2 SpD
Adamant Nature
- Poltergeist
- Acrobatics
- Sucker Punch
- Psycho Cut
```
Play: Meganium and Venusaur are both Mega; Weather Ball on each is the Fire/Water/Ice answer under Sun (set it yourself with Chlorophyll
Venusaur only if you have the sun; here Weather Ball is mostly Normal). Tsareena (Choice Scarf, Queenly Majesty) blocks priority such as Fake Out for the
whole side and is the fast revenge attacker; Rillaboom pivots with U-turn. Decidueye with Choice Band is a hit-and-run Poltergeist/Sucker Punch user.

### 4. Search Mono Grass/3 Top 2 (g8-88) — held-out 37.3%
```
Sinistcha @ Colbur Berry
Ability: Hospitality
Level: 50
EVs: 29 HP / 14 Def / 23 SpD
Bold Nature
- Matcha Gotcha
- Rage Powder
- Trick Room
- Shadow Ball

Meganium @ Meganiumite
Ability: Overgrow
Level: 50
EVs: 32 HP / 32 SpA / 2 Spe
Modest Nature
- Solar Beam
- Weather Ball
- Protect
- Dazzling Gleam

Tsareena @ White Herb
Ability: Queenly Majesty
Level: 50
EVs: 2 HP / 32 Atk / 32 SpD
Careful Nature
- Power Whip
- Trop Kick
- Zen Headbutt
- High Jump Kick

Rillaboom @ Life Orb
Ability: Grassy Surge
Level: 50
EVs: 24 HP / 32 Atk / 1 Def / 1 SpD / 8 Spe
Adamant Nature
- Fake Out
- Grassy Glide
- Wood Hammer
- Superpower

Scovillain @ Scovillainite
Ability: Moody
Level: 50
EVs: 32 HP / 9 Def / 25 SpD
Calm Nature
- Rage Powder
- Protect
- Leech Seed
- Giga Drain

Roserade @ Sitrus Berry
Ability: Technician
Level: 50
EVs: 2 HP / 32 SpA / 32 Spe
Timid Nature
- Petal Dance
- Leaf Storm
- Hyper Beam
- Uproar
```
Play: a Trick Room team: Sinistcha sets Trick Room (and Rage Powder), Scovillain Mega is a second Rage Powder redirector, Meganium the
special attacker, Tsareena blocks priority. Roserade is a weak slot (Hyper Beam/Uproar from the old prior-free draw; Technician Petal Dance
is the real move). Two redirectors and a Trick Room setter make this the most coordinated team of the five but also the slowest.

### 5. Search Mono Grass/1 Top 1 (g8-69) — held-out 39.0%
```
Rillaboom @ Miracle Seed
Ability: Grassy Surge
Level: 50
EVs: 17 HP / 31 Atk / 10 SpD / 8 Spe
Adamant Nature
- Fake Out
- Grassy Glide
- High Horsepower
- U-turn

Venusaur @ Venusaurite
Ability: Chlorophyll
Level: 50
EVs: 29 HP / 20 SpA / 17 Spe
Modest Nature
- Sludge Bomb
- Protect
- Earth Power
- Giga Drain

Serperior @ Sitrus Berry
Ability: Contrary
Level: 50
EVs: 2 HP / 32 Def / 32 SpD
Bold Nature
- Leaf Storm
- Protect
- Dragon Pulse
- Synthesis

Meowscarada @ Focus Sash
Ability: Overgrow
Level: 50
EVs: 2 HP / 32 Atk / 32 Spe
Adamant Nature
- Flower Trick
- Sucker Punch
- Triple Axel
- Knock Off

Decidueye-Hisui @ Scope Lens
Ability: Scrappy
Level: 50
EVs: 32 HP / 32 Atk / 2 SpD
Adamant Nature
- Leaf Blade
- Triple Arrows
- Protect
- Taunt

Abomasnow @ Leek
Ability: Soundproof
Level: 50
EVs: 2 Atk / 32 SpD / 32 Spe
Hasty Nature
- Facade
- Ice Punch
- Solar Beam
- Body Slam
```
Play: the "Rillaboom + Venusaur" core again with Serperior (Contrary Leaf Storm: it gets stronger every cast) as the bulky special wincon and
Decidueye-Hisui (Grass/Fighting, Scrappy) as the Taunt attacker. Weak slot: Abomasnow holding Leek (an item that does nothing here)
with Facade/Body Slam is a leftover of the search, not a considered set (the set-sanity rules do not catch dead Leek or a Hasty Abomasnow;
a repaired version would take Abomasite and Blizzard/Wood Hammer/Aurora Veil). Meowscarada's ability is Overgrow where Protean is better.
Ablation on island 1: Rillaboom +10.7 [+4.7, +16.6] pulls weight; Venusaur and Serperior show no clear difference.

## Reading

- The Battle Lab robust score is low for all five (23.6 best): Grass is a tier below the Normal/Sand/Rain teams of the earlier searches.
- Common core across islands: Rillaboom (Fake Out, Grassy Glide), Venusaur or Meganium as the Mega, Meowscarada/Tsareena as the fast physical attacker,
  Chesnaught/Sinistcha as the support. These are the species with real usage data; the zero-usage species reached the finalists only as
  weak slots (Roserade, Serperior with a Sitrus bulky set).
- Selection note: the teams were chosen by the search on fresh opponents, evaluated on the held-out pool (best of 15, mild optimism),
  ranked for this write-up on the Battle Lab robust score, and the M-D smoke pool was only read.
