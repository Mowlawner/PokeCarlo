# Pre-registration: "Search No Prior Long/1b" (island 2 + Serperior) vs the real Battle Lab, written 2026-12-14 before any game

Real lab (user, 1200 games): 532-667-1 = 44.3%. Per opponent: Charizard Tailwind 17, Raichu Salamence 36, Archaludon Rain 36,
Staraptor Raichu 39, Volcarona Glimmora 52, Sand 51, Gengar Perish 62, Blastoise Salamence 53, Golisopod Raichu 49, Sun TR 44,
Tailroom 38, Snow 55. Lab notes: the opponents' Charizard got 203 KOs in 100 games; Serperior led 50 games with 2 KOs; games where
Serperior used Leaf Storm went 2-30. Our 150-opponent held-out number was 80.0% (fixed bot, greedy-mt both sides).

Team legality: the sheet validates in Reg M-C and M-D, so every arm plays `doubles-mc` like the other lab-reference teams.
Settings everywhere: nice 19, 2 concurrent battles, CRN 1. Bot code: this branch (includes the Illusion and bare-name fixes; no lab
opponent and no 1b member has Illusion, so the fixes don't change these games).

## 1. Score (same protocol as `strong_opponent_protocol.md`)
- Lab copy (12 teams x 60 games) and pkmn M-C held-out pool (180 x 4), pilot `search-d1-allystay`, opponents `search-d1-allystay`
  (strong) and `greedy` (for the old tables).
- Per matchup: copy vs real, copy minus real, MAE and Spearman over the 12 cells; side by side with the Dec 11 no-prior Top 1
  (real cells known for 5 opponents) and the other lab-reference teams from `results/data/2026-12-13/strong-rescore.json.gz`.

## 2. Lab-gap dataset and pool tracking
- Add 1b to `benchmarks/battle_lab_results.json`.
- Recompute predicted vs real (MAE, bias, Spearman) for pkmn M-C strong / lab copy strong / pkmn M-C greedy / lab copy greedy
  with five teams; report whether the source with the lowest MAE, and the Spearman order of sources, changes from the four-team
  result (pkmn M-C strong MAE 12.1 lowest). n = 5: no significance claim.

## 3. Diagnostic (descriptive): how our bot plays this team on the lab copy
60 logged games per opponent (strong opponents, seed 5). Counted from the logs:
- bring and lead rate per member; Mega use (none on this team);
- Serperior: games led, Leaf Storm uses, highest Sp. Atk stage reached (Contrary), KOs, win rate when it uses Leaf Storm;
- Annihilape: Rage Fist uses, times hit before each Rage Fist, Choice-locked repeats; Slowbro-Galar: Stored Power uses and the
  boosts it had; Baxcalibur: Glaive Rush uses and damage taken the following turn;
- the opponents' Charizard: KOs per 100 games against us.
Code review (no games): how calc/greedy/search model Contrary + self-dropping moves, Rage Fist, Stored Power and Glaive Rush.

## 4. One test: does a lab-like bring explain the extra gap?
Hypothesis H: the lab picks our bring and leads without knowing that two of the six (Slowbro-Galar, Serperior) are never-brought
fillers in our sim (island 2's search brought Slowbro-Galar in 6% of games and Cryogonal, which Serperior replaced, in 3%).
Arm R: our pilot's bring + lead replaced by a uniformly random one of the 90 options each game (everything after preview is
normal `search-d1-allystay` play), strong opponents, lab copy, 60 games per opponent, for 1b **and** for the Dec 11 no-prior
Top 1 (one dead slot, Mamoswine 4-6%).
Rule, fixed now: H "explains the extra gap" if (free copy - R) for 1b is at least half of 1b's (free copy - real) gap **and** the
paired 95% interval of (free - R) over the 12 opponents excludes 0, **and** the drop for 1b exceeds the drop for Dec 11 Top 1
(paired by opponent, interval excludes 0). Partial credit is reported as "partly", otherwise "does not explain".
Also reported (descriptive, from R's games): win rate when Serperior / Slowbro-Galar is brought or led vs not.

Nothing is selected on these numbers and no default changes.
