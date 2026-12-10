# Why every team loses to MD Tourney Winner and MD Regirock Floette (hypotheses)

Held-out M-D pool, search-d1 pilot on both sides. Nothing here was used to tune or select anything.
Evidence: 60 logged games (6 per team and opponent, seed 21, `data/runs/md-logs/`), of which I read
about six in full and counted events in all of them. **Everything below is a hypothesis**: six games
per cell cannot separate these causes, and the opponent teams share members, so one effect can show
up in several places.

Counts over all 10 log files: the opponent Mega Evolves in all 6 games of every cell; Grassy Terrain
(ours or theirs) shows up in 6-8 of 6 games for Glimmora/Top 7/Sand vs both teams.

## Common to all teams

- Both opponents bring a Mega plus a Fake-Out/Intimidate or Zap Cannon user, and both are
  stall-capable (Protect + terrain recovery / Leftovers). Our greedy-derived bot does not plan around
  that: it keeps attacking into Protect and Intimidate.
- Opposing leads adapt to our team preview (the bot picks 4 of 6 after seeing ours), while our
  leads are chosen the same way, so the matchup is closer to even than the greedy-pilot numbers
  (65-90%) suggest. Against the greedy pilot we win far more, which points at play quality, not raw
  team strength.

## Per team (hypotheses)

- **Top 7 Glimmora / Top 7 (Sneasler)**: Intimidate from Mega Salamence plus Fake Out/Zap Cannon
  from Raichu take down the physical attackers (Rillaboom, Staraptor, Beedrill) early. Our Grassy
  Surge also heals their Primarina. Against Regirock Floette the Mega Floette's Fairy moves
  (Moonblast, Draining Kiss) hit the Dragon-heavy core, and Basculegion + Raichu lead can stall under Protect.
- **Sand**: Zap Cannon paralysis cripples a speed-dependent team (9-11 paralysis events in the
  Regirock Floette logs). Sand's Protect usage is highest there (31), which suggests it is being outlasted.
- **Pest Control**: already weak vs search-d1 (see its 11% vs Regirock Floette): the support plan
  (Follow Me / Helping Hand) is blanked by Fake Out and paralysis, and the bot does not plan multi-turn.
- **Anti25 Top 2 Repaired**: no Grassy Terrain against Tourney Winner (so no heal for Primarina),
  which fits its relatively better result there; against Regirock Floette it loses to Floette-Eternal's
  Fairy moves into its Dragon-type core (Drampa, Dragonite).

## What would test these

Run the same matchups with the opposing Mega forbidden, or with Zap Cannon / Fake Out removed from a
copy of the opponent, on **Battle Lab copies only** (never tune on the M-D pool). Not done.
