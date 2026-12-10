# Opponent bring/lead fix: no effect on calibration (2026-12-10)

Commit under test: `87f37097e1` (clean). Battle Lab copy, 12 opponents x 400 games, CRN 1, open sheets.
Our side is `search-d1` in every cell. Only the opponent policy changes.

## What was changed

`greedy-rp` / `search-d1-rp` add a **robust preview mode** (`preview_mode="robust"`); greedy stays the default.
The opponent still picks bring-4 and leads from the six it has, but it now scores each candidate four against
the specific team in front of it:

- The opposing brings are weighted by a softmax (temperature 0.15) of how well each threatens our six, so the
  likely brings count more.
- A bring is valued at 0.5 x the weighted mean + 0.5 x the mean of the worst quarter of its matchups.
- The same weights drive the Mega designation and the lead choice.
- Deterministic, no RNG, so CRN is unaffected.

## Test 1: Electric hypothesis on Battle Lab copies (Anti25 vs forced opponents, 100 games, search-d1 both)

| opponent | free (as played) | forced line A | forced line B | real lab |
| --- | --- | --- | --- | --- |
| Raichu Salamence | 56% | Raichu leads + Raichu Mega: **28%** | Raichu leads + Salamence Mega: 66% | 16% |
| Staraptor Raichu | 62% | Raichu Mega: 61% | Staraptor Mega: 65% | 12% |
| Archaludon Rain | 91% | Archaludon + Politoed lead: 73% | Archaludon brought, Golisopod lead: 69% | 17% |

(100 games each, sd about 5 points.)

- Raichu-Mega-Y is the one case that moves toward the real lab (56 to 28), so the Electric/Raichu-Mega hypothesis is
  plausible for Raichu Salamence. It does not reach 16, and it needs the opponent to designate Raichu rather than
  Salamence, which our bots never do (6/6 games).
- Staraptor Raichu does not move at all (61 vs real 12). Raichu is not the explanation there.
- Forcing Archaludon in moves the copy 91 to 69-73, still far from 17.

## Test 2: does the robust preview bring and lead the right Pokemon?

No. In 6 games per opponent with `search-d1-rp` against Anti25 (logs in `data/runs/lab-logs-rp/`), the opponent
**still never brings Archaludon** (0/6), **never leads Raichu** (first-turn sends in the logs; Raichu appears later in the Raichu games) and never Mega-evolves
Raichu. The old preview behaved the same. I did not dig into why the bot's matchup score ranks these Pokemon below the others (not verified); the
robust preview reaches the same choice as the old one. The real lab AI evidently does not pick that way (it may bring and lead by a fixed or role-based
rule), and this experiment cannot observe what it actually does.

## Test 3: calibration after the fix

Anti25 and Glimmora, copy vs real lab (full tables in `data/runs/calib_rp.txt`):

| | copy, old opp | copy, rp opp | real | gap old | gap rp |
| --- | --- | --- | --- | --- | --- |
| Anti25 Top 2 Repaired | 73.1 | 73.1 | 45.3 | +27.8 | **+27.8** |
| Top 7 Glimmora | 70.1 | 70.2 | 61.0 | +9.1 | **+9.2** |

- The mean gap did not shrink for either team.
- Suspect cells: the same set of 11 of 12 cells is flagged as before. Per-cell copy values (Anti25): Raichu
  Salamence 60 (real 16), Archaludon Rain 96 (17), Staraptor Raichu 56 (12), Sand 44 (25), Snow 48 (57).
  The shape is unchanged: the copy overrates Anti25 most against the Electric and Rain cells.
- Rank dependence is unchanged: without the suspect cells Anti25 drops from rank 1 to rank 4 (73.1 to 43.5) and
  Glimmora moves from 2 to 1, so the Anti25-over-Glimmora ordering still leans on cells where the copy is known
  to be wrong. The real lab put Glimmora first.

## Test 4: re-scores with the new opponent

`search-d1` vs `search-d1-rp` against the old `search-d1` (d1 numbers from the earlier robust checks), overall win rate
over the 12 lab opponents, 4800 games each, 95% Wilson half-width about 1.4 points:

| team | search-d1 opp (old) | search-d1-rp opp | delta |
| --- | --- | --- | --- |
| Anti25 Top 2 Repaired | 73.1 | 73.1 | 0.0 |
| Top 7 Glimmora | 70.1 | 70.2 | +0.1 |
| Top 7 (Sneasler) | 62.7 | 62.4 | -0.3 |
| Sand | 53.9 | 53.9 | 0.0 |
| Pest Control | 45.6 | 45.3 | -0.3 |
| Anti25 Top 5 fixed | 69.8 | 69.3 | -0.5 |
| Diverse Top 6 fixed | 69.5 | 69.7 | +0.2 |
| Diverse Top 8 fixed | 53.9 | 54.4 | +0.5 |

Every change is within noise. The new opponent does not change any score.

## Rank flips

None. The ordering under the d1 opponent (Anti25 Top 2 > Glimmora > Anti25 Top 5 > Diverse 6 > Top 7 Sneasler >
Sand = Diverse 8 > Pest Control) is the same under the rp opponent. These teams were selected on this
pool, so the absolute numbers carry the usual best-of-N optimism.

## Conclusion

The opponent bring/lead selection is not what separates the copy from the real lab, at least not in the way the
tests could probe. The robust preview is a harmless alternative (kept as `greedy-rp`/`search-d1-rp`, default
unchanged). What remains unexplained, in rough order of how much evidence there is:

1. Raichu Mega designation and lead (Raichu Salamence: 56 to 28 when forced, real 16).
2. In-battle piloting or move choices on the lab teams (Staraptor Raichu 61 vs real 12 is unaffected by any
   bring or Mega forcing).
3. The 10 of 12 lab sheets that are guessed spreads.

Next step suggestions (not done): log the real lab's brings and leads for a few of the worst cells, since the AI's
selection rule cannot be inferred from win rates alone.
