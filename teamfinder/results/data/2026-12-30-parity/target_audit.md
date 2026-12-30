# Move-target audit

## A. Human logs -> training labels

400 Reg M-D replays, both players, 8492 move choices checked (label decoded and compared with the move line of the log: which move, the target, Mega).
**Mismatches: 23 of 8492.**

| game | side | turn | slot | log line | label (move -> target) | ok |
|---|---|---|---|---|---|---|
| 2733296665 | p1 | 2 | a | `move|p1a: Indeedee|Helping Hand|p1b: Raichu` | HelpingHand -> partner (slot b) | yes |
| 2734142173 | p1 | 5 | a | `move|p1a: Salamence|Hyper Voice|p2b: Dragonite|[spread] p2a,p2b` | HyperVoice -> no target needed +Mega | yes |
| 2734637159 | p1 | 7 | a | `move|p1a: Kingambit|Kowtow Cleave|p2a: Ninetales` | KowtowCleave -> foe slot a | yes |
| 2734142173 | p1 | 7 | b | `move|p1b: Registeel|Body Press|p2a: Indeedee` | BodyPress -> foe slot a | yes |
| 2734270353 | p1 | 2 | b | `move|p1b: Charizard|Heat Wave|p2b: Ditto|[spread] ` | HeatWave -> no target needed +Mega | yes |
| 2731381058 | p1 | 2 | b | `move|p1b: Pudding|Helping Hand|p1a: Wapometal` | HelpingHand -> partner (slot a) | yes |
| 2731417666 | p1 | 6 | b | `move|p1b: Primarina|Moonblast|p1: Heatran|[notarget]` | Moonblast -> itself | **NO** |
| 2734196787 | p2 | 5 | a | `move|p2a: Ninetales|Blizzard|p1a: Basculegion|[spread] ` | Blizzard -> no target needed | yes |
| 2734142173 | p2 | 2 | a | `move|p2a: Indeedee|Helping Hand|p2b: Dragonite` | HelpingHand -> partner (slot b) | yes |
| 2731830074 | p2 | 7 | a | `move|p2a: Pelipper|Hurricane|p1b: Whimsicott` | Hurricane -> foe slot b | yes |
| 2734142173 | p2 | 6 | b | `move|p2b: Sneasler|Close Combat|p1a: Kingambit` | CloseCombat -> foe slot a | yes |
| 2734142173 | p2 | 2 | b | `move|p2b: Dragonite|Heat Wave|p1b: Registeel|[spread] p1b` | HeatWave -> no target needed | yes |

Coverage of the 8492 checked choices by (side, slot, target kind, context): p2b foe plain: 945, p1b foe plain: 865, p2a foe plain: 856, p1a foe plain: 806, p2b foe after faint: 379, p1b itself plain: 365, p2b itself plain: 361, p1a itself plain: 349, p2a foe after faint: 345, p1b foe after faint: 334, p1a foe after faint: 333, p2a itself plain: 323, p2a spread plain: 201, p1a spread plain: 179, p1a itself after faint: 152, p1b itself after faint: 141.

Mismatch categories: move had no target left (log shows [notarget]): 9; label has no move (species/forme lookup): 8; other: 6

Mismatches (first 15 of 'other' and all categories above):

- gen9championsvgc2026regmdbo3-2734578701 p1 t5 slot a Ceruledge: log `move|p1a: Ceruledge|Protect|p1a: Ceruledge` vs label BitterBlade -> no target needed
- gen9championsvgc2026regmdbo3-2735925035 p2 t4 slot a Basculegion: log `move|p2a: Basculegion|Protect|p2a: Basculegion` vs label Liquidation -> no target needed
- gen9championsvgc2026regmdbo3-2735514146 p1 t2 slot a Ceruledge: log `move|p1a: Ceruledge|Ally Switch|p1a: Ceruledge` vs label AllySwitch -> foe slot a
- gen9championsvgc2026regmdbo3-2734966829 p1 t5 slot b Ceruledge: log `move|p1b: Ceruledge|Ally Switch|p1b: Ceruledge` vs label AllySwitch -> foe slot b
- gen9championsvgc2026regmdbo3-2735478052 p1 t4 slot a Ceruledge: log `move|p1a: Ceruledge|Ally Switch|p1a: Ceruledge` vs label AllySwitch -> foe slot a
- gen9championsvgc2026regmdbo3-2735518534 p2 t5 slot a Ceruledge: log `move|p2a: Ceruledge|Ally Switch|p2a: Ceruledge` vs label BitterBlade -> foe slot a

## B. Live play: choice -> command -> simulator

80 games vs simple_heuristics, the net on p1 and p2 in turn; 822 move choices checked (move, target). **Unexplained mismatches: 0 of 822**; 3 choices were executed against a different target than chosen, each with a redirect (Follow Me, Rage Powder, Lightning Rod, Storm Drain, Spotlight) or a faint in that turn's log.

| game | side | turn | slot | net's choice | command sent | log line | note |
|---|---|---|---|---|---|---|---|
| 12 | p1 | 6 | a | Last Respects -> foe slot a | `move 3 1, pass` | `move|p1a: Basculegion|Last Respects|p2a: Indeedee` | ok |
| 0 | p1 | 1 | a | Shed Tail -> no target needed | `move 4 mega, move 4` | `move|p1a: Sceptile|Shed Tail|p1a: Sceptile` | ok |
| 2 | p1 | 2 | a | Tailwind -> no target needed | `move 3, move 1 1 mega` | `move|p1a: Pelipper|Tailwind|p1a: Pelipper` | ok |
| 2 | p1 | 3 | a | Weather Ball -> foe slot b | `move 4 2, move 1 1` | `move|p1a: Pelipper|Weather Ball|p2b: Aerodactyl` | ok |
| 78 | p1 | 10 | b | Ancient Power -> partner (slot a) | `move 2 2, move 1 -1` | `move|p1b: Camerupt|Ancient Power|p1a: Rillaboom` | ok |
| 2 | p1 | 1 | b | Fake Out -> foe slot a | `move 2, move 4 1` | `move|p1b: Sneasler|Fake Out|p2a: Sylveon` | ok |
| 16 | p1 | 3 | b | Helping Hand -> partner (slot a) | `move 1 2, move 3 -1` | `move|p1b: Indeedee|Helping Hand|p1a: Blaziken` | ok |
| 2 | p1 | 2 | b | Ice Spinner -> foe slot a | `move 3, move 1 1 mega` | `move|p1b: Starmie|Ice Spinner|p2a: Sylveon` | ok |
| 0 | p1 | 5 | b | Protect -> no target needed | `pass, move 2` | `move|p1b: Gengar|Protect|p1b: Gengar` | ok |
| 0 | p1 | 1 | b | Toxic Spikes -> no target needed | `move 4 mega, move 4` | `move|p1b: Gengar|Toxic Spikes|p2a: Staraptor` | ok |

Coverage by (side, slot, target kind, context): p1b no target needed after faint: 60, p1a no target needed plain: 58, p1b foe plain: 57, p1a foe after faint: 55, p2b foe plain: 54, p2a no target needed after faint: 54, p2b foe after faint: 54, p2b no target needed plain: 51, p2a no target needed plain: 48, p2b no target needed after faint: 47, p1b foe after faint: 47, p1a foe plain: 47, p2a foe plain: 46, p1b no target needed plain: 45.
