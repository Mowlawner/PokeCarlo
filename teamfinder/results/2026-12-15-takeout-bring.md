# Takeout forced brings: our scorer's pick vs the playbook's Quaquaval brings

Protocol: `benchmarks/preregistered/takeout_bring_protocol.md` (commit 7aa39e8, before any game).
Script: `scripts/experiments/takeout_bring.py`.
Data: `results/data/2026-12-15/takeout-bring.json.gz` (diagnostics trimmed to one record per opponent) and
`takeout-bring-analyse.txt`, the analysis run on the full diagnostics.

Setup:
- Takeout = `Search Singles/Island 2 Top 4 (g6-42)`.
- Pool: the singles M-D pool, 34 teams × 50 games per arm, CRN 1, so all four arms play the same seeds.
- Pilots: opponents use `search-d1-allystay`, and all arms play like it after team preview.
- Run settings: 6,800 games, nice 19, 2 concurrent battles, no failed jobs. Forced arms played exactly their forced
  lineups (1,700/1,700).

## Win rates
Wilson 95% CIs are over games. Contrasts are means over opponents, with opponent-clustered paired 95% CIs (df 33).

| arm (lead listed first) | win % | vs (a) |
| --- | --- | --- |
| (a) our scorer's pick | **74.9** [72.8, 76.9] | – |
| (b) Quaquaval + Charizard + Mimikyu (playbook default) | 60.8 [58.4, 63.1] | **−14.1 [−22.1, −6.1]**, worse |
| (c) Quaquaval + Charizard + Primarina (playbook alternative) | 58.4 [56.0, 60.7] | **−16.5 [−25.5, −7.5]**, worse |
| (d) Charizard + Mimikyu + Sneasler, our scorer's lead | **77.5** [75.4, 79.4] | +2.6 [+0.8, +4.4], better (weak evidence: the CI only just excludes 0, and there are 4 contrasts) |

(b) − (d) = −16.7 [−23.8, −9.6].

- **Arm (a)'s actual lineups (lead first):** Mimikyu-Charizard-Sneasler 823, Mimikyu-Charizard-Metagross 642, then
  Charizard or Metagross leading Charizard-Metagross-Sneasler 134 between them. Arm (d) led with Mimikyu 1,627 times
  out of 1,700.
- **Arm (a) reproduces exactly.** It gives 74.9%, the same as yesterday's own arm, because the same seeds give the same
  games.

**Per opponent, the playbook brings are not uniformly worse.** (b) beats (a) against 10 of 34 opponents, and (c)
against 9. Cells are 50 games each, so a cell's CI is about ±14 points.

| opponent (foes) | (a) | (b) | (c) | (d) |
| --- | --- | --- | --- | --- |
| pkmn-49003031 (Bellibolt, Floette-E, Garchomp, Gyarados, Scizor, Tyranitar) | 54 | **86** | **88** | 64 |
| pkmn-236f0374 (Baxcalibur, Gholdengo, Hippowdon, Lucario, Meowscarada, Salamence) | 66 | **90** | **88** | 68 |
| pkmn-9d07dd69 (Archaludon, Baxcalibur, Golisopod, Primarina, Pyroar, Rillaboom) | 84 | 98 | 96 | 84 |
| pkmn-f7a61beb (Garchomp, Hippowdon, Metagross, Skeledirge, Umbreon, Venusaur) | **82** | 20 | 8 | 74 |
| pkmn-1003e14a (Corviknight, Floette-E, Garchomp, Meowscarada, Metagross, Primarina) | **84** | 32 | 22 | 74 |
| pkmn-4d8a85c1 (Blaziken, Gholdengo, Gyarados, Hydreigon, Mamoswine, Metagross) | **58** | 8 | 4 | 60 |

The losses are large. Against the three teams in the table that carry Metagross (two also carry Garchomp), the Quaquaval
brings fall to 4-32%. Against Gyarados/Tyranitar or Baxcalibur/Salamence teams they win 86-90%,
where our scorer's pick wins 54-66%.

## Why the scorer rates Quaquaval and Primarina low
**Deviation from the protocol.** The protocol assumed the preview is deterministic per opponent. It is not: the bot
re-guesses each opponent's items and spreads every game (`bot/state.py`). The own bring varied across the 50 games
against the same opponent for 31 of 34 opponents. So the diagnostics below are means over the 50 previews per opponent
(1,700 in all).

How the scorer works:
- Per member and foe, `off` is our best hit as a fraction of the foe's HP, plus 0.1 when we are faster, and `dfn` is the
  foe's best hit on us.
- matchup = off − 0.7 × dfn.
- A bring's value = cover (the best matchup among the three, per foe) + ½ × the mean matchup + Mega optionality +
  support + weather synergy.

| member | matchup | off | dfn | lead value | other terms |
| --- | --- | --- | --- | --- | --- |
| Mimikyu | **0.708** | 0.714 | **0.008** | 0.711 | – |
| Charizard (Mega Y) | 0.447 | 0.787 | 0.485 | 0.449 | Mega value 0.696 |
| Metagross (Mega) | 0.388 | 0.769 | 0.543 | 0.394 | Mega value 0.638 |
| Primarina | 0.327 | **0.656** | 0.470 | 0.341 | – |
| Sneasler | 0.307 | 0.706 | 0.571 | 0.313 | support 0.15 (Fake Out) |
| Quaquaval (Scarf) | **0.278** | 0.783 | **0.721** | 0.290 | – |

- **Quaquaval** hits as hard as Charizard (off 0.78). But its 2 HP points make it the frailest member: the foes' best
  hit takes 72% of its HP on average. The −0.7 × dfn term costs it 0.50, so its matchup is the lowest of the six.
  - The scorer credits the Scarf only with the flat +0.1 speed edge. It does not discount dfn when Quaquaval moves
    first, so a KO before the foe moves still counts the foe's hit in full.
  - Moxie snowballing and Flip Turn's pivot are not valued at all.
  - So the scorer has a structural reason to underrate a Scarf cleaner.
- **Primarina** has the lowest offence (0.66). Its set has no SpA points (28 HP / 28 Def / 10 Spe, Modest, Sitrus
  Berry). It is fairly bulky (dfn 0.47), but not enough to make up for it.
- **Mimikyu** is scored as nearly untouchable (dfn 0.008), because Disguise absorbs the first hit. That is why it is
  always brought and almost always leads.
- **Bring values** (mean over opponents; rank among the 20 possible brings):

  | bring | value | rank | cover | avg | Mega | support |
  | --- | --- | --- | --- | --- | --- | --- |
  | (a) own | 1.726 | 1.0 | 0.812 | 0.252 | 0.419 | 0.092 |
  | (d) | 1.698 | 1.7 | 0.806 | 0.244 | 0.348 | 0.150 |
  | (b) | 1.545 | 5.3 | 0.808 | 0.239 | 0.348 | 0 |
  | (c) | 1.280 | 12.9 | **0.606** | 0.175 | 0.348 | 0 |

  - (b) covers foes almost as well as our pick. Its deficit is the second-Mega bonus our pick gets for bringing Metagross
    as well (0.419 vs 0.348), plus Sneasler's Fake Out support.
  - In games, (b) is 14 points worse, a much larger gap than the scorer's 0.18 suggests.
  - (c) loses on cover itself: with Quaquaval and Primarina, too many foes are covered only by Charizard.

The per-member tables for the six opponents above are in `takeout-bring-analyse.txt`. Two patterns stand out:
- **Where (b) wins** (pkmn-49003031): our scorer brought Charizard-Metagross-Sneasler without Mimikyu (48 of 50 games),
  because Gyarados is the one foe that hits Mimikyu (dfn 0.56). Quaquaval's off is 1.10 against both Gyarados and
  Tyranitar.
- **Where (b) collapses** (pkmn-1003e14a): Quaquaval's dfn is 0.91-1.00 against five of the six foes (matchup 0.055).

## Reading
- **In our sim, with our bot piloting, the playbook brings are clearly worse** overall (−14 and −17 points). Our
  scorer's usual trio (d) is at least as good as its own per-game pick.
- **The per-opponent split matters.** Against roughly a quarter of the pool the Quaquaval brings are much better, and in
  those matchups the scorer's pick is the weak one, e.g. it drops Mimikyu against Gyarados. The scorer does not price a
  Scarf cleaner's first move or Moxie snowball.
- **Not checked:** how well our bot pilots Scarf Quaquaval (Choice lock, when to Flip Turn, Moxie snowballing). No game
  logs were recorded. A human playing the playbook may get more out of Quaquaval than our bot does, so this result is
  about our sim, not the real game.
- **Dec 11 note:** its "bring Charizard + Quaquaval + Primarina by default" is not what our scorer does today, and in our
  sim it is the worst of the four brings tested.
- **No defaults changed.**
