# The 91% no-prior team: does the bot handle Disguise and Illusion? (2026-12-11)

## What the logs showed

12 logged games per finalist (`data/runs/no-prior/logs`), the core Tyranitar + Mimikyu + Mega Charizard is brought in 100% of games, Zoroark-Hisui in 32-39%,
Mamoswine in 4-6%. The ablation had Mimikyu worth +26.0 points [+19.3, +32.7], the largest of any member.

**Disguise: a model gap, on both bots.** The damage model returned "0 damage" for any hit into an intact Disguise, and both the greedy scorer and the
search simulation then skipped that target. So the opposing bot never attacked an intact Mimikyu on purpose: only 4, 3 and 7 of the 65, 52 and 61 attacks made while
Mimikyu was intact were aimed at it (6%), and nearly all were spread moves (Rock Slide, Water Spout, Blizzard) that happened to include it. A human pops Disguise
with the cheaper hit, with a spread move, or with the first hit of a multi-hit move, and the second attacker then hits the busted form in full. The bot treated Mimikyu as
untouchable until a spread move hit it. That is a real advantage that does not exist in the game.

**Illusion: modelled, small effect.** An open-sheet opponent Zoroark is handled as a mixture (the displayed foe is the impostor with probability
about 1/(Pokemon still to come)), and our own Zoroark-Hisui is brought in about a third of games, so it explains little of the 91%. The search simulation does not model
Illusion; it plays the displayed Pokemon. I did not change that.

## Fix

- Greedy scorer: a damaging move at an intact Disguise is worth the 1/8 HP chip plus a shield-removal value (0.12), never a KO; extra hits of a multi-hit move land in full.
- Search simulation: the first hit in the action order pops it (1/8 HP), later hits that turn are calculated against the busted form (`MonView.busted`); popping is tracked as a probability in
  expected-value mode.
- Tests: `tests/test_disguise.py` (view flags, busted form takes full damage, a hit on an intact Disguise has value and is never a KO).

After the fix, 40 logged games of the best team: the opponent aims 23 of 131 attacks (18%, up from 6%) at an intact Mimikyu, now including single-target pops
(Thunderbolt, Psychic, Iron Head, Knock Off, Brave Bird, Darkest Lariat), and the busted Mimikyu then takes full hits (Ampharos Thunderbolt: 119 -> 4 of 132).
Pilot `search-d1-allystay`, 30 of 40 games won (75%, small sample).

## Re-score (pilot `search-d1-allystay`; opponents greedy and `search-d1` after the fix; 400 games per cell, CRN)

| team | Battle Lab mean / min, before -> after | M-D smoke pool mean / min (reported only), before -> after |
| --- | --- | --- |
| No prior Top 3 (g8-4) | 83.7 / 77.8 -> **71.3 / 65.5** | 94.3 / 92.2 -> 82.3 / 77.4 |
| No prior Top 1 (g7-17) | 83.4 / 78.2 -> 70.6 / 64.8 | 94.0 / 92.2 -> 83.0 / 76.5 |
| No prior Top 2 (g8-79) | 82.0 / 75.5 -> 65.3 / 58.9 | 92.2 / 88.2 -> 82.0 / 76.2 |
| Sand (same run) | not measured before | 64.2 / 56.2 ; smoke 73.9 / 64.3 |
| Pest Control (same run) | not measured before | 54.2 / 45.3 ; smoke 61.9 / 53.5 |

About 12 points of the Battle Lab score came from the bot gap: the teams drop from 83 to 71. They still beat Sand (64.2) by 7 points on Top 3 and 6 on Top 1 (the intervals,
about +-1.5 per cell mean, exclude 0), and Pest Control (54.2) clearly; Top 2 is level with Sand. So the no-prior teams remain strong, but the 91% held-out number
was inflated by the bot gap; I have not re-run the 150-opponent held-out under the fixed bot (it would be a new, unselected evaluation, worth doing before quoting a headline number).
Caveat: "before" used the pre-fix code for both bots; Sand and Pest Control have no "before" in this protocol.

## Sheet of the best team (stat points; the EVs line is Champions stat points)

```
Tyranitar @ Shuca Berry
Ability: Sand Stream
Level: 50
EVs: 28 HP / 32 Atk / 2 SpD / 4 Spe
Adamant Nature
- Rock Slide
- Knock Off
- Ice Punch
- Protect

Mimikyu @ Life Orb
Ability: Disguise
Level: 50
EVs: 2 HP / 32 Atk / 32 Spe
Adamant Nature
- Play Rough
- Will-O-Wisp
- Shadow Sneak
- Trick Room

Zoroark-Hisui @ Choice Scarf
Ability: Illusion
Level: 50
EVs: 2 HP / 32 SpA / 32 Spe
Hasty Nature
- Icy Wind
- Shadow Ball
- Hyper Voice
- Bitter Malice

Mamoswine @ Leftovers
Ability: Oblivious
Level: 50
EVs: 2 HP / 32 Atk / 32 Spe
Jolly Nature
- High Horsepower
- Icicle Crash
- Ice Shard
- Protect

Empoleon @ Chople Berry
Ability: Competitive
Level: 50
EVs: 32 HP / 29 SpA / 5 Spe
Modest Nature
- Hydro Pump
- Protect
- Flash Cannon
- Ice Beam

Charizard @ Charizardite Y
Ability: Solar Power
Level: 50
EVs: 32 HP / 22 Def / 1 SpA / 11 Spe
Modest Nature
- Heat Wave
- Protect
- Weather Ball
- Ancient Power
```
Top 3 is the same team with Blaze instead of Solar Power on Charizard (71.3 vs 70.6, no difference). Play: Tyranitar's Sand Stream and Rock Slide make the sand
core; Mimikyu is the Trick Room / Will-O-Wisp / Shadow Sneak attacker that the old bot could not touch; Charizard-Y is the sun Mega (Heat Wave, Weather Ball); Zoroark-Hisui (Scarf Illusion)
and Empoleon are the bring-4 flex slots. Mamoswine is almost never brought (4-6%).
