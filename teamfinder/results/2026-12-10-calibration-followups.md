# Follow-ups: ally targeting, the -rp breakdown, remaining lab gaps (2026-12-10)

Commits on `feature/sharded-search`. Calibration baseline from now on: **`search-d1` vs `search-d1-labopp`** (opponents replay the lab's lineups;
both-sides replay is fitted to the same reports and is not used as a baseline).

## Policy tags (unique, enforced by `tests/test_names_tags.py`)

Usernames read `<team> <tag> <token+serial>`. Defined in `teamfinder/names.py` (`POLICY_TAGS`); policies in `teamfinder/battle.py` (`POLICIES`).
Changed from before: `greedy-rp` is now `grr` (was `gr`, same as greedy), `search-d1-lab` is `sdb` (was `sdl`, same as `-labopp`), `mcts-closed` is `mcc` (was `mc`).

| tag | policy |
| --- | --- |
| `rnd` | `random` |
| `gr` | `greedy` |
| `gra` | `greedy-argmax` |
| `grs` | `greedy-switchy` |
| `grp` | `greedy-protective` |
| `grn` | `greedy-noprotect` |
| `grm` | `greedy-mode` |
| `gro` | `greedy-oldlead` |
| `grr` | `greedy-rp` |
| `sr` | `search` |
| `sd1` | `search-d1` |
| `mcts` | `mcts` |
| `mcf` | `mcts-fast` |
| `mcd` | `mcts-deep` |
| `mcc` | `mcts-closed` |
| `mcs` | `mcts-search` |
| `sdc` | `search-d1-allycost` |
| `sdn` | `search-d1-noally` |
| `sdr` | `search-d1-rp` |
| `sdl` | `search-d1-labopp` |
| `sdb` | `search-d1-lab` |
| `sdm` | `search-d1-mode` |
| `sp` | `search-pos` |
| `sm` | `search-minimax` |
| `sw` | `search-wide` |

## 1. Ally targeting, in the evaluation and in the search model (`search-d1-allycost`, tag `sdc`)

What the bots did: every legal target of a single-target status move was an option, the status value ignored the target, and the search
simulation applied an ally-targeted Parting Shot to a foe. Reading the games also showed the main failure: with the **partner fainted** the bot kept aiming
Parting Shot at the dead slot (the move fails), turn after turn.

`ally_cost=True`:
- the search applies the drop to the partner, not a foe (`search.py`, Parting Shot branch);
- the evaluation takes the foe-drop share off the move (0.10 of its 0.25) and charges the partner's lost offence: its best damage fraction per category times the
  lost share (Atk/SpA -1 = a third; Defiant/Competitive/Contrary/Clear Body/Mirror Armor handled), for about 1.5 turns, plus this turn's damage when the user moves first
  and the partner attacks; nothing if the partner switches;
- a fainted partner is never a target; harmful single-target status moves (Hypnosis, Strength Sap, ...) at a live partner are not options, and are valued at -1.0 if they ever were.
  Only Parting Shot may be aimed at a live partner, priced as above. The sim does not model sleep or paralysis for either side, so the removal at option level is what makes Hypnosis-on-partner disappear.

Counts (Top 7 Glimmora, both sides the same policy, 12 Battle Lab opponents x 40 games = 480 games per version, Parting Shot / Hypnosis aimed at ...):

| version | Parting Shot at partner | at foe | Hypnosis at partner | at foe |
| --- | --- | --- | --- | --- |
| `search-d1` | **219** (38%) | 364 | **14** (32%) | 30 |
| `search-d1-noally` (`sdn`, hard ban) | 0 | 449 (earlier run) | 0 | 36 |
| `search-d1-allycost` (`sdc`) | **5** (1%) | 438 | **0** | 39 |

What the partner was doing when Parting Shot was aimed at it (`search-d1`, 219 uses): no move at all (partner fainted or switching) 105, attacking 96
(Dragon Pulse 38, Heat Wave 24, Power Gem 6, ...), Fake Out or other support 14, Protect 4. The five remaining `sdc` uses: the partner attacked in 4 (Dragon Pulse x2, Weather Ball, Muddy Water),
and no move in 1. The good situations the user described (partner protecting or setting Tailwind) are **rare in these games** (18 of 219 uses in `search-d1`) and `sdc` took none of them: it prices the drop as lasting
(the partner keeps -1 after the turn), so a Protect turn is not free. If a Protect/Tailwind discount is wanted, that is a one-line change; I have not made it.

Win rate (Battle Lab copy, opponents replaying lab lineups, 4800 games per team, CRN, 95% half-width about 2.0 points):

| | `search-d1` | `search-d1-noally` | `search-d1-allycost` |
| --- | --- | --- | --- |
| Anti25 (no Parting Shot user) | 58.9 | 58.8 | 58.8 |
| Glimmora (Incineroar) | 71.6 | 72.1 | 72.0 |

No measurable difference (Glimmora +0.5 for both fixes, within noise).

## 2. `-rp`: the breakdown for Archaludon Rain vs Anti25

Top brings by total score, robust mode (`cover` is the robust matchup value, `avg` the mean matchup, then Mega, support, weather synergy):

| bring | total | cover | mega | support | synergy |
| --- | --- | --- | --- | --- | --- |
| Golisopod, Charizard, Politoed, Grimmsnarl | 2.008 | 0.799 | 0.379 | 0.230 | 0.600 |
| Golisopod, Charizard, Politoed, Farigiraf | 1.928 | 0.799 | 0.379 | 0.150 | 0.600 |
| Golisopod, Charizard, Politoed, **Archaludon** | 1.845 | **0.816** | 0.379 | 0.050 | 0.600 |
| Golisopod, Politoed, Grimmsnarl, Farigiraf | 1.675 | 0.815 | 0.330 | 0.380 | 0.150 |
| Charizard, Politoed, Grimmsnarl, Farigiraf | 1.673 | 0.553 | 0.140 | 0.380 | 0.600 |

(`best` mode gives the same order: 2.024, 1.943, 1.859.)

- The matchup score does not drop Archaludon (its bring has the best cover, 0.816 vs 0.799). It loses **0.16 to the support term** (Grimmsnarl 0.18 and Farigiraf 0.10 vs Archaludon 0.0).
- The Mega term is the same (0.379) in the top three, so it is not what swaps Archaludon out. What brings Charizard in at all is **weather synergy**: one Pokemon (Charizard) is worth 0.45 (0.60 vs 0.15).
- The synergy term looks overweighted and partly double counted. It adds 0.15 for every weather-abuser of a weather that some brought Pokemon sets; Weather Ball users count as abusers of *every* weather,
  and Charizard-Mega-Y sets sun while Politoed sets rain, so Politoed and Charizard are each counted in both. The whole spread between the top brings on coverage is 0.02 to 0.12; the synergy and support terms move the total by 0.45 and 0.18.
- The lab never brings Charizard in this matchup and always brings Archaludon (and Politoed).
- Not retuned. A change would be: count each Pokemon at most once, and cap synergy well below the coverage differences. I will show a before/after for that before changing anything.

## 3. Remaining gaps: how the lab's best killers play (`benchmarks/labmoves.py`, opponent lineups replayed, 100 games per matchup)

Lab = report's recurring-move lines (per 100 battles, whole opposing team); copy = log parse (KO = last mover on the other side when a Pokemon faints, approximate).

Anti25 vs Archaludon Rain (copy wins 54 to 56, real 17):

| move | uses lab / copy | KOs lab / copy |
| --- | --- | --- |
| Muddy Water (Politoed) | 151 / 6 | 75 / 0 |
| Electro Shot (Archaludon) | 145 / 9 | 67 / 2 |
| Dragon Pulse | 165 / 111 | 56 / 37 |
| Psychic (Farigiraf) | 159 / 175 | 53 / 51 |
| Ice Beam (Politoed) | 80 / 41 | 23 / 6 |
| Iron Head | 48 / 84 | 17 / 44 |
| Snarl | 17 / 44 | 0 / 21 |

Other matchups (uses lab / copy; KOs lab / copy): Volcarona Glimmora: Wave Crash 164/109, 79/27; Wood Hammer 89/19, 43/3; Draco Meteor 49/10; Last Respects 55/20. Glimmora vs Staraptor Raichu: Close Combat 279/164, 112/40;
Fake Out 15/119. Glimmora vs Mega Tyranitar Sand: Brave Bird (Corviknight) 365/205, 106/49; Bulk Up 119/3.
Total opponent move uses per 100 games, lab vs copy: 1289/1140, 1232/1053, 1202/1138, 1508/1091; of which Protect/Detect: 318/287, 447/300, 260/241, 479/261.

What our bots do differently (from the move table and the decision traces; hypotheses, not proofs):
1. **The lab's two main killers in Archaludon Rain are barely used.** Politoed's rain Muddy Water (151 uses, 75 KOs in the lab) is scored below Weather Ball and Ice Beam (traces: weatherball 1.28 to 1.60 vs muddywater 1.17 to 1.44), so the copy plays Weather Ball/Ice Beam (6 uses, 0 KOs).
   Archaludon's Electro Shot (rain: no charge turn) scored 0.02 to 0.37 in the turns I looked at, level with Dragon Pulse.
2. **Danger-driven retreats.** Archaludon at 36 to 46% HP was switched out (switch score 1.56 to 1.86 vs attack 0.02) or protected, where the lab keeps attacking with it. The copy's Archaludon spends its turns on Snarl/Dragon Pulse and comes off the field.
3. **The lab's opponents Protect/Detect more** (up to 1.8x in the sand matchup: 479 vs 261) and stay on the field longer: each matchup's total move uses is 5 to 40% higher in the lab. Our opponents lose more of their turns to quicker KOs.
4. **Narrow move variety in the lab, wide in the copy.** The lab repeats the main STAB (Close Combat, Brave Bird, Wave Crash 1.5 to 2x our counts) and uses setup (Bulk Up 119 uses; the copy 3); the copy spreads uses and spams Fake Out (119 vs 15).
Glimmora's cells did not shrink because the same effects apply to its matchups (Staraptor 91 vs 162 KOs, Corviknight 43 vs 109): the opposing killers are underplayed, and the lab-side AI also plays Glimmora's own team differently.

Nothing here is changed in the bots yet; items 1 and 4 are the cheapest to test (Muddy Water spread weighting, setup moves for non-setup-aware bots).
