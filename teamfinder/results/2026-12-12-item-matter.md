# Did the held item matter? Item-matter diagnostic on 10 finalist teams (2026-12-12)

Rules: `docs/item-activation.md` (written before the run). Tracker: `teamfinder/itemmatter.py`. 480 games per team (40 per opponent x 12), pilot `search-d1-allystay` (greedy in singles) vs the greedy bot, open sheets, `scripts/experiments/item_matter.py`, data `data/2026-12-12/item-matter.json`.
Doubles teams: Search Mono Grass/Off-meta Top 1-5 (latest doubles search) vs the 12 Battle Lab teams. Singles teams: Search Singles/Island 2 Top 1-5 vs the first 12 real op.gg teams of the singles pool (singles has no lab).
"Mattered" = mean over the games the member was brought of the probability that its item changed something (95% Wilson interval). Flag = under 10% with at least 30 games brought. Damage and bulk items count only a hit's KO outcome, so their rates are lower bounds (an item that turns a 3-hit kill into a 2-hit kill scores 0).

## doubles-md: Off-meta Top 1 (g8-18) (41.0%) (win 31.9%, 480 games)

| member | item | rule | brought | item mattered in | flag |
|---|---|---|---|---|---|
| Sinistcha-Masterpiece | Choice Scarf | speed | 128 | 10.2% [6.0%, 16.6%] |  |
| Chesnaught | Sitrus Berry | activated | 464 | 47.8% [43.3%, 52.4%] |  |
| Venusaur | Venusaurite | mega | 480 | Mega stone (designated Mega) |  |
| Rillaboom | Miracle Seed | damage | 480 | 1.9% [1.0%, 3.5%] | **under 10%** |
| Vileplume | Big Root | None | 0 | unobservable |  |
| Meowscarada | Expert Belt | damage | 368 | 0.9% [0.3%, 2.4%] | **under 10%** |

## doubles-md: Off-meta Top 2 (g8-32) (36.0%) (win 26.3%, 480 games)

| member | item | rule | brought | item mattered in | flag |
|---|---|---|---|---|---|
| Whimsicott | Fairy Feather | damage | 480 | 6.7% [4.8%, 9.3%] | **under 10%** |
| Chesnaught | Sitrus Berry | activated | 460 | 54.4% [49.8%, 58.9%] |  |
| Abomasnow | Focus Sash | activated | 2 | 50.0% [9.4%, 90.5%] | (n < 30) |
| Rillaboom | Miracle Seed | damage | 480 | 3.3% [2.1%, 5.3%] | **under 10%** |
| Venusaur | Venusaurite | mega | 480 | Mega stone (designated Mega) |  |
| Appletun | None | None | 18 | unobservable |  |

## doubles-md: Off-meta Top 3 (g8-92) (32.0%) (win 23.3%, 480 games)

| member | item | rule | brought | item mattered in | flag |
|---|---|---|---|---|---|
| Sinistcha-Masterpiece | Choice Scarf | speed | 78 | 7.7% [3.6%, 15.8%] | **under 10%** |
| Whimsicott | Fairy Feather | damage | 480 | 8.2% [6.2%, 11.2%] | **under 10%** |
| Venusaur | Venusaurite | mega | 480 | Mega stone (designated Mega) |  |
| Chesnaught | Sitrus Berry | activated | 402 | 53.2% [48.4%, 58.1%] |  |
| Abomasnow | Focus Sash | activated | 0 | never brought |  |
| Rillaboom | Miracle Seed | damage | 480 | 5.9% [4.2%, 8.5%] | **under 10%** |

## doubles-md: Off-meta Top 4 (g8-58) (38.0%) (win 36.7%, 480 games)

| member | item | rule | brought | item mattered in | flag |
|---|---|---|---|---|---|
| Rillaboom | Miracle Seed | damage | 480 | 9.2% [6.9%, 12.1%] | **under 10%** |
| Virizion | Expert Belt | damage | 336 | 3.9% [2.3%, 6.5%] | **under 10%** |
| Rotom-Mow | Choice Scarf | speed | 131 | 13.0% [8.3%, 19.8%] |  |
| Hydrapple | Life Orb | damage | 405 | 17.6% [14.1%, 21.5%] |  |
| Venusaur | Venusaurite | mega | 480 | Mega stone (designated Mega) |  |
| Meowscarada | Focus Sash | activated | 88 | 60.2% [49.8%, 69.8%] |  |

## doubles-md: Off-meta Top 5 (g5-80) (36.7%) (win 19.8%, 480 games)

| member | item | rule | brought | item mattered in | flag |
|---|---|---|---|---|---|
| Tsareena | Focus Sash | activated | 446 | 65.9% [61.4%, 70.2%] |  |
| Sinistcha-Masterpiece | Choice Scarf | speed | 119 | 8.4% [4.6%, 14.8%] | **under 10%** |
| Flapple | Life Orb | damage | 14 | 0.0% [0.0%, 21.5%] | (n < 30) |
| Meowscarada | Expert Belt | damage | 381 | 4.0% [2.4%, 6.4%] | **under 10%** |
| Sceptile | Sceptilite | mega | 480 | Mega stone (designated Mega) |  |
| Venusaur | Venusaurite | mega | 480 | Mega stone (designated Mega) |  |

## singles-md: Island 2 Top 1 (g6-36) (19-opp held-out 79%) (win 64.4%, 480 games)

| member | item | rule | brought | item mattered in | flag |
|---|---|---|---|---|---|
| Dragonite | Dragoninite | mega | 480 | Mega stone (designated Mega) |  |
| Tauros-Paldea-Aqua | Rocky Helmet | activated | 381 | 19.2% [15.5%, 23.4%] |  |
| Mimikyu | Life Orb | damage | 403 | 22.2% [18.5%, 26.7%] |  |
| Greninja | Greninjite | mega | 3 | Mega stone (designated Mega) |  |
| Basculegion | Choice Scarf | speed | 0 | never brought |  |
| Kangaskhan | Silk Scarf | damage | 173 | 8.9% [5.3%, 13.8%] | **under 10%** |

## singles-md: Island 2 Top 2 (g4-22) (19-opp held-out 68%) (win 60.2%, 480 games)

| member | item | rule | brought | item mattered in | flag |
|---|---|---|---|---|---|
| Volcarona | Lum Berry | activated | 407 | 0.5% [0.1%, 1.8%] | **under 10%** |
| Sneasler | Mirror Herb | activated | 46 | 8.7% [3.4%, 20.3%] | **under 10%** |
| Mimikyu | Bright Powder | None | 480 | unobservable |  |
| Greninja | Focus Sash | activated | 26 | 50.0% [32.1%, 67.9%] | (n < 30) |
| Starmie | Starminite | mega | 480 | Mega stone (designated Mega) |  |
| Zoroark-Hisui | Focus Band | activated | 1 | 0.0% [0.0%, 79.3%] | (n < 30) |

## singles-md: Island 2 Top 3 (g6-39) (19-opp held-out 79%) (win 62.7%, 480 games)

| member | item | rule | brought | item mattered in | flag |
|---|---|---|---|---|---|
| Mimikyu | Life Orb | damage | 480 | 16.8% [13.8%, 20.5%] |  |
| Ninetales-Alola | Light Clay | None | 464 | unobservable |  |
| Politoed | Rocky Helmet | activated | 0 | never brought |  |
| Archaludon | Expert Belt | damage | 5 | 0.0% [0.0%, 43.5%] | (n < 30) |
| Garchomp | Garchompite Z | mega | 480 | Mega stone (designated Mega) |  |
| Basculegion | Choice Scarf | speed | 11 | 18.2% [5.1%, 47.7%] | (n < 30) |

## singles-md: Island 2 Top 4 (g6-42) (19-opp held-out 82%) (win 75.8%, 480 games)

| member | item | rule | brought | item mattered in | flag |
|---|---|---|---|---|---|
| Primarina | Sitrus Berry | activated | 0 | never brought |  |
| Charizard | Charizardite Y | mega | 480 | Mega stone (designated Mega) |  |
| Quaquaval | Choice Scarf | speed | 0 | never brought |  |
| Metagross | Metagrossite | mega | 309 | Mega stone (designated Mega) |  |
| Mimikyu | Life Orb | damage | 354 | 22.8% [18.8%, 27.5%] |  |
| Sneasler | Air Balloon | activated | 297 | 68.0% [62.5%, 73.1%] |  |

## singles-md: Island 2 Top 5 (g6-68) (19-opp held-out 84%) (win 72.3%, 480 games)

| member | item | rule | brought | item mattered in | flag |
|---|---|---|---|---|---|
| Charizard | Charizardite Y | mega | 480 | Mega stone (designated Mega) |  |
| Sneasler | Normal Gem | activated | 197 | 0.0% [0.0%, 1.9%] | **under 10%** |
| Greninja | Greninjite | mega | 213 | Mega stone (designated Mega) |  |
| Hippowdon | Metal Coat | damage | 0 | never brought |  |
| Mimikyu | Life Orb | damage | 463 | 19.0% [15.7%, 22.8%] |  |
| Sylveon | Fairy Feather | damage | 87 | 6.8% [3.2%, 14.2%] | **under 10%** |

## Flagged items (under 10%, at least 30 games brought)

| format | team | member | item | mattered | n |
|---|---|---|---|---|---|
| doubles | Off-meta Top 1 (g8-18) (41.0%) | Rillaboom | Miracle Seed | 1.9% | 480 |
| doubles | Off-meta Top 1 (g8-18) (41.0%) | Meowscarada | Expert Belt | 0.9% | 368 |
| doubles | Off-meta Top 2 (g8-32) (36.0%) | Whimsicott | Fairy Feather | 6.7% | 480 |
| doubles | Off-meta Top 2 (g8-32) (36.0%) | Rillaboom | Miracle Seed | 3.3% | 480 |
| doubles | Off-meta Top 3 (g8-92) (32.0%) | Sinistcha-Masterpiece | Choice Scarf | 7.7% | 78 |
| doubles | Off-meta Top 3 (g8-92) (32.0%) | Whimsicott | Fairy Feather | 8.2% | 480 |
| doubles | Off-meta Top 3 (g8-92) (32.0%) | Rillaboom | Miracle Seed | 5.9% | 480 |
| doubles | Off-meta Top 4 (g8-58) (38.0%) | Rillaboom | Miracle Seed | 9.2% | 480 |
| doubles | Off-meta Top 4 (g8-58) (38.0%) | Virizion | Expert Belt | 3.9% | 336 |
| doubles | Off-meta Top 5 (g5-80) (36.7%) | Sinistcha-Masterpiece | Choice Scarf | 8.4% | 119 |
| doubles | Off-meta Top 5 (g5-80) (36.7%) | Meowscarada | Expert Belt | 4.0% | 381 |
| singles | Island 2 Top 1 (g6-36) (19-opp hel | Kangaskhan | Silk Scarf | 8.9% | 173 |
| singles | Island 2 Top 2 (g4-22) (19-opp hel | Volcarona | Lum Berry | 0.5% | 407 |
| singles | Island 2 Top 2 (g4-22) (19-opp hel | Sneasler | Mirror Herb | 8.7% | 46 |
| singles | Island 2 Top 5 (g6-68) (19-opp hel | Sneasler | Normal Gem | 0.0% | 197 |
| singles | Island 2 Top 5 (g6-68) (19-opp hel | Sylveon | Fairy Feather | 6.8% | 87 |

16 flagged (team, member, item) slots. They are mostly items whose effect is a small damage boost (Miracle Seed on Rillaboom, Expert Belt, Fairy Feather, Silk Scarf), a Scarf that rarely lands the KO-before-the-foe-moves case, and three dead or near-dead items (Sneasler's Normal Gem with no Normal move, Lum Berry on Volcarona, Mirror Herb).
Not flagged but notable: Choice Scarf items in doubles sit at 8-13% (the rule is strict: speed order changed AND a KO landed before the foe acted); Life Orb 17-23%; Sitrus Berry 48-54%; Focus Sash 50-66%; Air Balloon 68%.
Items seen in fewer than 30 games (Abomasnow Focus Sash, Zoroark-Hisui Focus Band, Archaludon Expert Belt, Basculegion Scarf, Flapple Life Orb, ...) are not scored; the Mega stones and unobservable items (Big Root, Light Clay, Wide Lens, Bright Powder) are listed above and never flagged.
