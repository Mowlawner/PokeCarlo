# teamfinder

Pokémon Champions team search using poke-env against a local Showdown server.
Independent of the PokeCarlo simulator in `../src`.

See [SETUP.md](SETUP.md) for setup (one command) and for watching bot battles from other machines.

## Setup

```bash
# 1. Python env (3.13+)
python3.13 -m venv .venv && .venv/bin/pip install -e . pytest      # Windows: .venv\Scripts\pip; then activate the venv (the commands below assume `python` is the venv's)

# 2. Showdown checkout - see "Local Pokemon Showdown checkout" below (about 2 minutes)
```

## Local Pokemon Showdown checkout

teamfinder needs a built Pokemon Showdown checkout for two things: the **battle server** that poke-env
connects to (`ws://localhost:8000`), and the **dex / validator** (`tools/bridge.js` loads Showdown's own
`dist/sim` to dump species, Megas, learnsets and bans, and to validate teams). Without it, the 61
tests marked `needs_showdown`/`needs_server` are skipped, and `pool`, `battle`, `evaluate`, `generate` and
`search` cannot run. The checkout lives at `../vendor/pokemon-showdown` (gitignored); set `SHOWDOWN_DIR`
to put it elsewhere.

Requirements: `git` and Node.js 18 or newer (tested on Node 24). No Python packages are involved.

```bash
# from the repository root
mkdir -p vendor && cd vendor

# A blobless clone lets you check out an exact commit; `--depth 1` cannot fetch a short hash.
git clone --filter=blob:none --no-checkout https://github.com/smogon/pokemon-showdown.git
cd pokemon-showdown
git checkout 59d1ddf          # the revision this repo's verified facts were measured on (see below)

cp config/config-example.js config/config.js     # Windows (cmd): copy config\config-example.js config\config.js
npm install                   # an "esbuild install-scripts" warning is harmless
node build                    # compiles to dist/; re-run after every checkout or pull
```

**Parallel runs.** The default config has one simulator and one validator process. For
`ProcessBattlePool` (8 workers, about 80 to 90 battles/s), edit `config/config.js` so that
`exports.subprocesses` has `simulator: 8` and `validator: 4`, then restart the server. With one validator, large
generations stall on challenge validation and workers time out.

```bash
sed -i -E 's/^(\s*simulator:) 1,/\1 8,/; s/^(\s*validator:) 1,/\1 4,/' config/config.js    # or edit by hand
```

**Starting the server.** You normally don't need to: `showdown.ensure_server()` (called by `battle`,
`evaluate`, `search`, the bench) starts it if nothing is listening on :8000 and writes its log to
`data/cache/showdown-server.log`. To run it yourself (for example to keep it up between test runs):

```bash
cd vendor/pokemon-showdown && node pokemon-showdown start --no-security 8000
```

`--no-security` skips login and rate limits, so only run it on localhost. To stop it, end the `node` process
that owns port 8000 (Windows PowerShell: `Get-NetTCPConnection -LocalPort 8000 -State Listen`, then `Stop-Process -Id <pid>`).

**Verify.**

```bash
python -m teamfinder pool --top 5      # builds the dex (cached per revision), prints a candidate pool
python -m pytest                        # with the checkout built: 128 passed, 0 skipped
```

**Pinned revision.** `59d1ddf` (Showdown master on 2026-12-08) is what the "Verified facts" section and
`calc-check` were measured against, and it contains the Champions Reg M-C and M-D formats
(`gen9championsvgc2026regmc`, `gen9championsvgc2026regmd`). The dex cache is keyed by revision, so moving
to a newer commit is safe: `git fetch && git checkout <sha> && node build`, then run `calc-check -n 5000` and the
test suite again before trusting results, since Champions rules and learnsets are still changing.

**Troubleshooting.**

| symptom | cause / fix |
| --- | --- |
| tests skipped as "built Showdown checkout not found" | `vendor/pokemon-showdown/dist/sim` is missing: run `node build` |
| `Cannot find module` on `node build` | `npm install` did not finish: re-run it |
| battle tests skipped as "no Showdown server on :8000" | start the server (above), or run a command that calls `ensure_server()` |
| workers time out on large generations | raise `validator` (see Parallel runs) and restart the server |
| stale species/learnsets after changing revision | the dex cache is per revision; `rm -r data/cache/dex*` forces a rebuild |

## Usage

```bash
python -m teamfinder teams                       # list + validate my_teams.txt
python -m teamfinder pool --top 30               # candidate pool (default: doubles-md, M-C stats)
python -m teamfinder pool --exclude-top-n 10 --allowed-types Normal --min-megas 2
python -m teamfinder battle Sand "Pest Control" -n 100
python -m teamfinder bench -n 300 --concurrency 1 4 10 20
python -m teamfinder evaluate Sand "Pest Control" sample:8 weak:4 --heldout-seed 12   # 150 opponents x 2 games
python -m teamfinder calc Sand Tyranitar "Rock Slide" "Pest Control" Dragonite --mega-attacker --spread --weather sandstorm
python -m teamfinder calc-check -n 5000            # Python calc vs Showdown, roll for roll
python -m teamfinder generate --config configs/normal_no_top10.toml -n 10 [--save Generated]
python -m teamfinder generate --build-around Sand/Tyranitar --min-megas 2 --ban-items "Focus Sash"
python -m teamfinder neighbors "Pest Control" -k 4 -n 5
python -m teamfinder mutate "Pest Control" -n 10 --prior-free-rate 0.3
python -m teamfinder search --config configs/normal_no_top10.toml --estimate   # cost first
python -m teamfinder search --config configs/normal_no_top10.toml --generations 15
python -m pytest                                  # battle tests need the server running
```

`evaluate` defaults to many opponents with few games each (150 x 2): the bot's games
against one opponent are strongly correlated, so breadth buys more information than
repeats. It accepts team names from the file plus baselines: `sample:N` (usage-sampled
teams) and `weak:N` (sampled only from species outside the top 150). Policies: `greedy`
(default) and `random`; `--policy`/`--opponent-policy` pick each side.

Formats: `doubles-md` (default), `doubles-mc`, `singles-md`, `singles-mc`. The stats
source is chosen separately: `--month 2026-11 --cutoff 1630 --stats-format ...`. M-D
reads M-C stats until Smogon publishes M-D ones.

## Layout

| module | role |
| --- | --- |
| `tools/bridge.js` | persistent node process: dex dump + team validation using Showdown's own code |
| `teamfinder/dex.py` | format data from Showdown (species, Megas, learnsets, bans), cached per revision |
| `teamfinder/stats.py` | Smogon chaos stats → per-species probability tables; `load_usage` picks the source |
| `teamfinder/pikalytics.py` | Pikalytics `/ai/` markdown → the same tables (cached, rate-limited), Smogon filling gaps |
| `teamfinder/statscompare.py` | Pikalytics vs Smogon agreement, and what a new regulation adds |
| `teamfinder/teams.py` | sets/teams, Showdown import/export, the multi-team file |
| `teamfinder/formats.py` | sim format ↔ stats source registry |
| `teamfinder/constraints.py` | composable modes: pool filter + team check shared by generator/mutator/optimizer |
| `teamfinder/pool.py` | candidates (one per forme) with legal, renormalised distributions |
| `teamfinder/battle.py` | swappable `Policy`, `PolicyPlayer`, reusable `MatchRunner` |
| `teamfinder/calc.py` | Champions damage calc (pure Python), mirrors Showdown's rounding |
| `teamfinder/calccheck.py` | usage-weighted scenarios compared roll-for-roll with Showdown's own `getDamage` |
| `teamfinder/generator.py` | constructive team generation under constraints, neighbours, mutations (usage-weighted or prior-free) |
| `teamfinder/config.py` | `RunConfig`: format + stats source + pool options + generation + constraints, from TOML |
| `teamfinder/bot/state.py` | per-turn battle view: own sheets, opposing sets from team sheets + usage prior |
| `teamfinder/bot/greedy.py` | greedy doubles/singles policy and team preview |
| `teamfinder/evaluate.py` | opponent pools, win rates with Wilson CIs, per-opponent breakdown, SQLite cache |

Teams live in one file, `my_teams.txt`, under `=== [format] Folder/Name ===` headers.

## Verified facts (2026-12-08, Showdown 59d1ddf, poke-env 0.17.0)

- Formats: `gen9championsvgc2026regmd` (current), `gen9championsvgc2026regmc`,
  `gen9championsbssregmd`, `gen9championsbssregmc`. Flat Rules: Lv50, species
  clause, item clause (1), bring 6 pick 4 (doubles) / 3 (singles). M-D has no
  extra bans; every M-C stats entry is legal in M-D.
- Stat points: the sim's `evs` field *is* the stat-point value (0–32 per stat,
  66 total, IVs must be 31). Smogon spreads use the same scale, and so does the
  `EVs:` line. Stats: HP = base+75+SP, other = (base+20+SP)×nature.
  A classic 0–252 EV value converts exactly via SP = (EV//4 + 1)//2: 252 → 32,
  but 244/248 → 31. The importer does this automatically and warns.
- Smogon stats key Megas by Mega forme (`Tyranitar-Mega`, `Charizard-Mega-Y`),
  with the stone as the item and the *Mega's* ability. The pool maps each one to the
  out-of-battle species (`Floette-Mega` → `Floette-Eternal`) and takes the base
  ability from the base forme's own entry, falling back to the dex's first ability.
- Champions learnsets differ from SV (e.g. Pinsir lacks Double-Edge). Move
  distributions are filtered with Showdown's own learnset checker.
- poke-env: on opponent Mega Evolution, types/base stats/ability update, but
  `pokemon.species` keeps the base name. Its own damage/stat helpers assume the
  252/510 formula, so they are not used for Champions. It also doesn't know the bring
  size for these formats, and the preview request arrives twice per battle (both
  are handled in `PolicyPlayer`).
- Throughput, random bots: ~70 doubles battles/s (levels off from concurrency 4,
  so one Python process is the limit), ~90 singles/s.

## Damage calc

`calc.py` reimplements Showdown's gen-9 damage pipeline (the Champions mod uses it
unchanged). `calc-check` samples usage-weighted attacker/defender sets and random state
(Megas, weather, terrain, boosts, status, HP, spread, crits, screens, Helping Hand) and
compares all 16 rolls with the simulator: 100% exact on ~25k scenarios across doubles
and singles. A few history-dependent moves/abilities (Stomping Tantrum, Beat
Up, Rivalry, ...) are flagged `unmodeled` instead of guessed. Showdown is treated as
matching the real game, so no separate real-game roll check is planned.

Battle-state mechanics (2026-12-14, `tests/test_mechanics_twoturn.py`):
- **Rage Fist:** base power 50 + 50 per hit taken, max 350. `CalcMon.times_hit` comes from
  `state.HitCounter`, which reads the battle messages. One hit is counted per damaging hit of another Pokémon's move,
  and the Champions mod resets the count when the Pokémon leaves the field.
- **Glaive Rush:** the user takes double damage until it next moves (`CalcMon.glaive_rush`, from poke-env's effect).
  Moves into it always hit.
- **Two-turn semi-invulnerable moves** (Phantom Force, Fly/Bounce, Dig, Dive): `CalcMon.invuln` is set while the
  user is charging (poke-env's `-prepare`). Only the exceptions connect: Earthquake into Dig and Surf into Dive
  (both for double damage), Thunder or Hurricane into Fly, or No Guard on either side. A charging foe is locked into
  its prepared move at its chosen target and can't Protect. Our own charge turn discounts the damage (it lands next
  turn) and values the dodge.
- **Contrary:** a self-lowering attack such as Leaf Storm is a gain, not a cost. The search applies a Contrary
  user's stat changes; for everyone else, self-drops keep the flat scorer cost.

## Greedy bot

One-turn lookahead, scored in units of "one opposing Pokémon's HP":
- damage: expected fraction and KO chance from the calc, accuracy, the chance the foe
  protects, the chance we're KO'd before moving (speed, priority, Tailwind, Trick Room)
- joint actions: per-target damage summed and capped (focus fire, no overkill), Helping
  Hand, spread-move ally damage, at most one Mega
- rules: Protect (consecutive-use odds, worth more when the partner KOs the attacker),
  Fake Out (first turn, immunities, priority blockers), Tailwind / Trick Room / speed
  drops, setup, status, healing, switching, Feint (hits through Protect), Fell Stinger
  (credit for +3 Atk on a KO); foes' priority moves into Queenly Majesty / Armor Tail /
  Dazzling are removed from the threat model
- Follow Me / Rage Powder: only when the partner is at KO risk from redirectable attacks
  or is setting up, and the user isn't in KO range of attacks redirection can't stop
  (spread moves, Stalwart/Propeller Tail, Snipe Shot; Grass/Overcoat/Goggles for Rage Powder)
- Helping Hand: real boosted damage calcs; used when it turns the partner's hit into a
  likely KO or when the user has no useful attack
- Megas: team preview designates the brought Mega with the best Mega-forme matchup
  against the opponent's six; the others hold their stones unless it faints. The
  opponent is assumed to Mega Evolve when it can
- choice: softmax (temperature 0.08) over the top 8 joint actions, so play isn't
  deterministic and an optimizer can't learn a single fixed line
- team preview: every 4-of-6 subset is scored on matchup coverage, Mega optionality
  (best Mega + a smaller credit for alternatives), support moves/abilities and weather
  synergy (setter + abusers); leads favour Fake Out, speed control and a Mega
- opposing sets: open team sheets (VGC) reveal everything but stat points; spreads come
  from the most common usage spread with that nature. Singles uses the usage prior
- rules added from Battle Lab calibration (`bot/rules.py`, tests in `tests/test_bot_rules.py`):
  - *foes' Follow Me / Rage Powder*: a single-target move aimed past a known redirector is split
    between its target and the redirector (55%), so spread moves and moves aimed at the redirector
    win; Rage Powder is ignored by Grass types, Overcoat and Safety Goggles, Stalwart / Propeller Tail /
    Snipe Shot ignore both
  - *contact recoil*: Rocky Helmet (1/6 of the attacker's HP), Rough Skin and Iron Barbs (1/8) are
    charged per hit, so Population Bomb into a Helmet is expensive; Long Reach and Protective Pads
    are exempt
  - *speed drops* (Icy Wind, Electroweb, Bulldoze ...) are worth less than nothing under Trick Room,
    where a slowed foe moves first
  - *Psychic Terrain* stops priority moves, including Prankster status moves, on grounded targets
    (Fake Out into it is scored as a wasted turn)
  - *Protect when low*: a Pokémon under 40% HP that is probably KO'd before it moves gets extra
    Protect value
  - *switching* compares the damage the slot is predicted to take now with what the switch-in
    would take from the same foes, using the foes' best move into it (it used to average over all foes)
  - *Illusion*: an enemy Zoroark/Zorua on the open team sheet that has never been seen as itself may be
    any displayed foe (1/3 each, 1/2 when a species shows twice); threat and damage estimates blend in
    its moves. poke-env reports the disguise as the active Pokémon, so without this the bot trusts it
  - one Mega per side is enforced by the team-preview designation and the joint-action check, and
    the opponent is not assumed to Mega again once it has
  - *archetype play* (general rules in `bot/rules.py`, the same for both sides, no per-team scripts):
    - **Perish Song** is worth its value only against foes that cannot switch (Shadow Tag, Arena
      Trap, Magnet Pull, or a trapping move; Ghosts and Shed Shell escape). A Pokémon at Perish 1
      switches out unless more trapped foes than ours expire that turn, and Protect gains value
      while trapped foes count down
    - **Protect stalling** also applies to an opposing Trick Room or Tailwind that favours the
      other side while turns remain
    - **Screens** are valued by the damage they would shave off the foes' predicted attacks (Reflect
      by the share of physical moves, Light Screen by special)
    - **Tailwind / Trick Room** setters are flagged: Fake Out beside one earns a cover bonus, and a
      redirector beside a setter or setup sweeper (Shell Smash, Dragon Dance) gets the danger-discounted
      part of the setup value back

## Search bot

`--policy search` (default stays `greedy`) wraps the greedy scorer in a shallow search over joint actions
(`bot/search.py`). Per turn, in doubles:

1. the scorer ranks every joint action for us and, through a mirrored view of the same battle, for the
   opponent; each side keeps its top 5;
2. every (ours, theirs) pair is simulated for one turn with the damage calc: priority and speed order
   (Trick Room, Tailwind), Protect, Follow Me / Rage Powder, Helping Hand, screens, weather and terrain,
   setup boosts, healing, switches, and one Mega per side. Damage is applied as expected values, and each
   Pokémon carries an alive probability so a KO'd attacker doesn't move;
3. the resulting position is scored by the greedy scorer's best joint value for us minus the opponent's
   (leaf, each side's value capped at 2 and discounted by `gamma` 0.6), which makes it two turns deep;
4. our action is the one with the best expected value over the opponent's replies, weighted by their scorer
   rating (`mode="expected"`), or by the worst reply (`search-minimax`), then the usual softmax.

Anything the simulator doesn't model (Perish Song, status moves, recoil, Fake Out value...) keeps the
scorer's own value. Singles, forced switches and one-option turns use the greedy choice. Variants:
`search`, `search-d1` (no leaf: one turn plus the scorer), `search-minimax`, `search-wide` (top 8), and
`search-pos` (depth 1 plus a static position evaluation; tried, did not beat greedy's ranking on held-out
opponents, so it is not recommended, see the results file).

Use: greedy for the broad search; `search-d1` only to re-check finalists, since it plays support lines
(Tsareena hard switch, Intimidate leads) that greedy can't. It does not rank opponents better than greedy on
the Battle Lab (Spearman -0.08 vs 0.59), and `search` (depth 2) is ~6x slower with no gain.

Speed: calcs are memoised across the positions of one search, and leaves are scored by the same scorer
with fewer options. Timings are in `results/2026-12-10-search-bot.md`.

## Cross-play and closed team sheets

- `eval --pool battle-lab ... --matrix greedy search-d1` plays every team with our policy x their policy for all
  pairs and prints the matrix with a robust score (mean and minimum across the opponent policies), plus Spearman
  and the Blastoise Salamence rate per cell. `--opponent-policy` sets one opponent policy for a single run.
- `--sheets open|closed` (default open, the VGC default). Closed makes both players reject Showdown's open-team-sheet
  request: a bot sees only species at preview and learns moves, items and abilities as they are revealed. The bot
  keeps a belief over each foe's set from the usage stats (`SetGuesser`: spread, ability, item, four moves, and whether
  it holds its Mega stone), samples one set per foe per game and corrects it on reveals; `greedy-mode` and
  `search-d1-mode` use the most likely set instead. Results are cached per sheets mode.
- `benchmarks/compare_sheets.py` compares two matrix files (open vs closed); `benchmarks/pest_lines.py` counts the
  Pest Control lines (Empoleon into Intimidate, Tsareena vs Fake Out) from battle logs. Results and caveats:
  `results/2026-12-10-cross-play-closed-sheets.md`.

## MCTS policy and the analysis tool

`--policy mcts` (also `mcts-fast`, `mcts-deep`, `mcts-closed`) is a determinized Monte-Carlo search (`bot/mcts.py`): the
greedy scorer's top 8 joint actions per side, UCB over ours, sampled one-turn simulations, greedy rollouts to the end
or a depth cap, and our action with the best win rate. Iterations, depth and a wall-clock budget are configurable;
about 1.2 decisions/s per process at 100 iterations (search-d1: about 80). With `--sheets closed` / `mcts-closed` the
foes' hidden sets are redrawn from the belief every iteration.

- `python -m teamfinder analyse benchmarks/positions/NAME.json --policies greedy search-d1 mcts [--iterations N]
  [--sheets closed]` prints each policy's best joint actions in a saved position (JSON schema in `position.py`),
  with win rates and standard errors for MCTS. Three Pest Control positions are included.
- `benchmarks/finalist_check.py "Top 1" greedy search-d1 mcts --games 100` runs a slow policy against greedy over
  worker processes and reports Spearman with a bootstrap interval and the practice check.

Options (`MCTSPolicy`): `rollout="search"` (policy `mcts-search`) plays the rollouts with a depth-1 search
instead of greedy; it puts the Tsareena switch on top in every seed on the Pest Control position but costs about 5x
(~30 s per decision at 600 iterations), so greedy rollouts stay the default. `opp_model="search"|"ucb"` and
`fakeout_threat=True` change the opponent model.

MCTS is **not** better than greedy or search-d1 as a finalist checker and is about 70x slower than search-d1, so it is
kept for analysis; see `results/2026-12-10-mcts.md`.

## Noise: common random numbers and paired comparisons

A win rate against one opponent is a binomial with a wide interval: +-5 points (95%) takes about 385 games at p = 0.5
(`benchmark.games_for_halfwidth`), fewer for lopsided matchups. To compare bots or scorers on the same teams:

- `eval --crn SEED` gives game k of every matchup the same Showdown battle PRNG and the same policy generators under
  every policy, so two policies differ only where their decisions differ. The bot sends `/editbattle reseed` before its
  first decision. That needs `forcewin: true` on the default group (`symbol: ' '`) in `vendor/pokemon-showdown/config/
  config.js`, which is gitignored; edit it by hand on a fresh checkout and restart the server. Same seed and index
  replays the same game at any concurrency (`tests/test_crn.py`). `--crn` is part of the cache key.
- Policies keep per-battle generators (`GreedyPolicy.begin_battle` / `focus`), so a battle's sampled choices don't depend
  on what other concurrent battles drew.
- `benchmark.paired_by_opponent` compares two evaluations opponent by opponent; the mean difference is paired across
  opponents so the large spread between opponents cancels.

## Battle Lab benchmark

`benchmarks/battle-lab-team-sheets.md` holds the 12 PokéSynergy Battle Lab opponents (Reg M-C): two exact
sheets with stat points (Blastoise Salamence, Sun TR) and ten open team sheets without spreads.
`benchmarks/battle_lab_mc.json` is the fixed pool built from them (`benchmark-build` rebuilds it):

- spreads for the ten partial teams are filled from **Smogon 2026-11 M-C** for that forme (a Mega's own
  entry for stone holders), taking the most common spread with the *sheet's nature*, which is never
  changed; if Smogon had none it would use Pikalytics' top M-C spread. All 60 filled spreads came from
  Smogon with matching natures, and each is marked `"status": "guessed"` with its source, probability and
  natures in the JSON; the 12 exact sets are `"exact"`
- abilities the sheet flags as placeholders (Salamence Intimidate and Blastoise Torrent on team 8,
  Charizard Blaze and Gardevoir Trace on team 10) stay as listed and are recorded as `"placeholder"`

```bash
python -m teamfinder eval --pool battle-lab Sand "Pest Control" "Search/Top 1" --games 100 \
    --json benchmarks/calibration/run.json
```

Each team plays `--games` games (default 100) against each of the 12, and the output uses the lab's layout:
the overall rate (the mean over the 12 opponents, as the lab computes it) and a win rate per opponent. When
`benchmarks/battle_lab_results.json` holds the real lab numbers for a team (currently `Search/Top 1`), they are
printed alongside with the gap, mean absolute difference and the Spearman / Pearson correlation of the
per-opponent ranking. `benchmarks/calibration/` keeps before/after runs of the bot changes.

## Stats sources: Smogon and Pikalytics

`stats_source = "smogon"` (default), `"pikalytics"` or `"hybrid"` in a config file, or `--stats-source` on any
command. Pikalytics is for Champions doubles (VGC) only; Reg M-D has no Smogon stats yet. Pikalytics
only has BSS singles for Reg M-A, so singles formats stay on Smogon M-C and the run results say so.

```bash
python -m teamfinder pool --format doubles-md --stats-source pikalytics
python -m teamfinder generate --config configs/pikalytics_md.toml -n 10
python -m teamfinder stats-compare        # Pikalytics vs Smogon M-C, then what Reg M-D adds
```

Data comes from Pikalytics' markdown endpoints for automated clients (`/ai/pokedex/{format}` and
`/ai/pokedex/{format}/{Species}`; `robots.txt` allows them, no terms page restricts scraping). It is
polite by construction: one request per page, at least 1.5 s between requests, a generic
User-Agent, and every response cached under `data/cache/pikalytics/` with its fetch date, so
re-runs never refetch (delete the directory to refresh). **Anything that cites this data says
"According to Pikalytics" and names the format.**

How it maps onto the Smogon tables, and what it lacks:

| field | from Pikalytics | where it lacks, falls back to |
| --- | --- | --- |
| species usage | share of teams (top 50 species only; the rest are not imported) | - |
| moves, items, abilities | top 10 each, normalised to ids | - (Mega formes get the base species' abilities) |
| Mega formes | species split into base + one forme per Mega stone, usage x stone share | stone -> forme from the dex, else Smogon's Mega entries, else team-list names, else a guess (flagged) |
| spreads | the single most common spread | Smogon's spreads for that forme; if Smogon has none, the Pikalytics spread alone |
| teammates | flat top 6 (no pairwise table) | Smogon's table for that forme with Pikalytics' six values laid over it |
| checks | not published | Smogon's, else none |
| Tera | not applicable in Champions | - |

The M-D pages are built from tournament team sheets, so move probabilities are P(move in set), the
same scale as Smogon's. The M-C pages are ladder data whose move rates sum to ~1.7 instead of ~4
(moves only count once revealed); the importer rescales any page under 2.5 and flags it.

Each run records its source in `run_config`-adjacent results: `stats_source.json` (search runs) and the
`stats` key of `report.json`, with the Pikalytics format name, data-updated and fetch dates, the
Smogon fallback, how many species/formes took each field from which source, and the species that fell back.

### `hybrid`: Pikalytics where it has data, the full Smogon M-C pool elsewhere

Pikalytics publishes only its top 50 species, which makes a thin candidate pool. `stats_source = "hybrid"` keeps the
Pikalytics data above for those species and then adds:

- **Newcomers below the cut.** Species that appear on Pikalytics' featured M-D teams but are in neither its top 50
  nor Smogon's M-C stats (Regirock and Cobalion in the 2026-12-09 data) get their own page fetched. Their
  Pikalytics page rounds usage to a whole percent, so it is clamped below Pikalytics' #50.
- **Every other Smogon M-C entry**, at its own moves/items/abilities/spreads/teammates, with usage multiplied
  by one constant so the largest is 90% of Pikalytics' #50 species (2.21%). The relative order among them is
  unchanged, and at species level every Pikalytics species outranks every Smogon-only one. (Forme-level `rank`
  can interleave, because a Pikalytics species' Mega split gives its formes smaller shares.) For a species
  Pikalytics covers, only Pikalytics' own base/Mega split is used and Smogon's forme entries for it are not
  added, except Smogon *Mega* formes missing from Pikalytics' stone split (its pages list only the top 10
  items, so a rarely held stone can drop out). Those are added at the same scale as the other Smogon-only
  entries, far below the species' own formes, and tagged `[smogon M-C]` with `mega_fill` in the provenance.
  In the 2026-12-09 M-D data none are missing.
- **A per-forme source log.** `pool` ends each row with `[pikalytics]`, `[pikalytics (outside top 50)]` or
  `[smogon M-C]` and prints the totals; `provenance["species_sources"]` in `stats_source.json` / `report.json`
  lists every forme with its source, plus `source_counts` and the scale applied.

```bash
python -m teamfinder pool --format doubles-md --stats-source hybrid --top 80
```

Entries Smogon M-C has that are illegal in Reg M-D are dropped by the pool with a reason, as for any source
(`pool --show-dropped`). Singles formats ignore `pikalytics` and `hybrid` and use Smogon, and say so.

## Modes and generation

A mode is just a field of `Constraints`, so modes compose. They can come from a TOML
file (`configs/*.toml`, see `teamfinder/config.py`) and/or CLI flags. Flags are merged
on top of the file and the result is at least as strict as both.

| field | effect |
| --- | --- |
| `exclude_top_n` | drop the N most-used *species* (forme usage summed) from candidates; opponents keep them |
| `allowed_types`, `type_forme`, `type_match` | type filter on the `base` (team-sheet) forme by default, or `battle`/`both`/`either`; `any` vs `all` types |
| `build_around` | species names, `Team/Species` references into `my_teams.txt`, or pasted sets (kept verbatim) |
| `banned_*` / `required_*` | species, items, moves; banned ones vanish from distributions, required ones are placed on a member that can use them |
| `min_megas` | a floor, never a cap |
| `min_usage` | drop rare candidates |
| `[pool] include_unused` | also allow format-legal species with no usage data (neutral priors, usage 0) |
| `[generation] prior_free_rate` | share of resampling (neighbours, mutations) that ignores the usage prior |

Generation is constructive: mandatory members first, then Megas up to `min_megas`, then
partners. Each partner is weighted by usage × the smoothed teammate lift with every
current member (strong cores like sand or rain stay together), then sets are filled
from usage distributions with item clause and move/item coherence, and finally the
constraint check and Showdown validation run. Only legal teams are returned. On 2,000 samples:
Megas per team 1.77 vs 1.78 implied by the stats; species frequency vs usage r = 0.99;
P(Excadrill | Mega Tyranitar) 0.61 (stats 0.74; averaging teammate weights gave 0.24).

`neighbor(team, k)` keeps k members (mandatory ones always) and resamples the rest.
`mutate(team)` changes one member, item, move, spread or ability. Both always return a
different, legal team that still satisfies the constraints. Species required by a
constraint but missing from the stats (e.g. Heatran, legal in M-D but banned in M-C)
get a dex-derived candidate automatically.

## Search, ablation and exploit checks

`teamfinder search` runs, in order:
1. evolutionary search: tournament-selected parents produce offspring via `neighbor` /
   `mutate`, plus fresh immigrants; each generation is pruned by successive halving where
   *every round draws fresh opponents* (1-2 games each, all candidates face the same
   ones), so the search can't overfit a fixed pool;
2. held-out report: finalists and baselines on a pool the search never saw (150 x 2);
3. ablation: per member, the held-out win-rate change when it's swapped for the best
   alternative (chosen on a separate selection stream), with a paired 95% CI;
4. exploit check: held-out win rate vs opponent-bot variants (argmax, switches freely,
   protects more, protects rarely) plus behaviour counts and readable logs in
   `data/runs/<run>/logs/`.

Bring robustness (`results/2026-12-14-bring-robust.md`):
- `--lab-bring-share S` plays the lab-like team preview (`bot/labbring.py`, a softmax over our scorer's own bring and
  lead values, fitted on the real lab reports) in a share S of our games. Opponents keep the plain policy.
- Any policy accepts the `+lab<pct>` suffix, e.g. `search-d1-allystay+lab50`.
- Finalists list their **dead members**: members our own scorer brings in under `--dead-member-rate` (10%) of games.
  `--dead-member-penalty P` subtracts P points per dead member during the search.
- The lab-bring share defaults to 0.5 since 2026-12-14: in the pre-registered six-team check it cut the MAE against
  the real lab from 16.8 to 12.1 (lab copy) and from 15.9 to 10.8 (pkmn M-C). The penalty defaults to 0, so dead
  members are only flagged. Searches started before this change resume only with `--lab-bring-share 0`, because the
  checkpoint key includes the config.
- Singles (`results/2026-12-14-singles-bring.md`): the fitted β come from doubles reports. There is no real singles
  data to show they transfer, so in singles `+lab<pct>` is a no-op and singles searches keep our own bring. An explicit
  β applies in either format: `+lab<pct>b<beta>`, e.g. `+lab100b0` for a uniform random bring of 3 and lead.
- Bring scorer speed (`results/2026-12-15-speed-scorer.md`): in `ko` mode, a member that moves first and likely OHKOs
  the foe takes only part of the foe's hit: dfn × (1 − 0.8 × P(first-strike OHKO)). Moxie adds to off, and U-turn,
  Flip Turn and Volt Switch add to support. The old `flat` mode adds +0.1 for being faster.
  - `flat` is the default in both formats (`PREVIEW_SPEED_DEFAULT`). `ko` passed a pre-registered "doesn't drop" check
    and was the singles default briefly on 2026-12-15. It was reverted because that rule was too weak: `ko` is neutral
    on average, team effects range from −7 to +5 points, and Takeout drops 2.7. `search-d1-allystay-ko` and `-flat` pin
    a mode.
- Choice lock (`results/2026-12-15-choice-lock.md`), opt-in through `choice_lock` / `search-d1-allystay-choice`.
  - A Choice holder's move is charged next turn's lock regret, against the current foe and its likely switch-ins, capped
    at the cost of switching out. When locked, staying carries that charge, and switching is compared against the
    locked move.
  - The first test failed the pre-registered gain rule (singles +0.1 [−0.0, +0.2], doubles +0.0 [−0.5, +0.5]), because
    the singles finalists seldom bring their Choice holders.
  - Since 2026-12-15 it is **on by default in singles** (`CHOICE_LOCK_DEFAULT`). A powered test with the holder always
    brought passed: +0.8 [+0.3, +1.2] (`results/2026-12-15-choice-lock-power.md`). It is off in doubles.
    `search-d1-allystay-choice` and `-nochoice` pin it.
- `ForcedSearch.force_include` always brings the named members, and our scorer picks the rest of the bring and the lead.
- Revenge-kill bring term (`results/2026-12-15-revenge-scorer.md`), opt-in through `revenge` /
  `search-d1-allystay-revenge`, singles only.
  - It credits a bring for members that move first and KO the foe's fast threats from half HP.
  - It failed its pre-registered validation: pooled −0.3 [−0.7, +0.2], with two finalists significantly down, although
    I1T5 gained +3.9. `REVENGE_DEFAULT` is 0.
  - Doubles `choice_lock` with Choice holders forced in also failed (+0.0 [−0.6, +0.6]) and stays off.

`--estimate` prints the cost from the last measured throughput. Battles run in 8 worker
processes (`battlepool.py`): ~80 battles/s vs ~22 in one process. This needs the
Showdown server's `simulator` subprocess count raised in `config/config.js` (8 here).

### Search islands: sharding and resuming the search itself

A search is resumable and splits into independent islands. After every generation `run_search` writes
`<run dir>/checkpoint.pkl` (population, every record, the RNG and opponent-stream state; atomic replace, so a kill during
the write keeps the previous generation). **To resume, rerun the same command with the same `--run-dir`**; a checkpoint is
used only if the configuration and seed teams match its key. A finished run restored this way plays 0 new games: the search
part comes from the checkpoint and the held-out part from the result cache (checked: identical finalists and held-out
numbers, 0 new games; and a run killed during generation 3 continued at generation 3).
Resuming is statistically equivalent, not bit-identical: the games of the interrupted generation are replayed with new seeds.

`--island I/N` runs search island I of N: an independent search with seed `base seed + I` (its own run dir suffix
`-islandIofN`; pass `--run-dir` to pick the folder), the same held-out pool (seed 9001) for all. Run islands on several
machines or windows, then `python -m teamfinder search-merge <island dirs> [--save FOLDER --top N]` ranks all finalists on
the shared held-out pool. The top of that list is the best of N finalists, so re-score the ones you keep on a fresh pool.

### Pair synergy

`python -m teamfinder synergy <run dirs or parents of island dirs> [--logs <earlier run dirs>] [--min-teams 30] [--out FILE]`
reads every team a search evaluated (from each `checkpoint.pkl`) plus the logged games of earlier runs, fits an additive
logistic model with one effect per species (ridge-penalised), and lists the pairs whose teams win more than the members'
individual effects predict (observed − predicted on the pair's own teams, team-clustered 95% CI). Pairs that almost never
appear apart are listed as inseparable instead. Lifts are conservative (the members' effects absorb part of a real
interaction) and search records over-represent strong lineages, so read them as leads, not measurements.

### Calibration against the real lab

`benchmarks/battle_lab_results.json` holds the real lab numbers (100 games per opponent) for Search/Top 1, Anti25 Top 2
Repaired and Top 7 Glimmora. `python -m teamfinder calibrate <eval --json files>` prints copy vs real per opponent for every
team that has real numbers, lists *suspect cells* (a team's difference from the real lab departs from its own mean gap by more
than 2.5 sd, with sd from 100 real and 400 copy games) and, for each team in the file, how its rank changes without them
(flagged: 2+ places or in/out of the top 3). The copy is too optimistic everywhere (the bots are weaker than the lab's
opponents), so only departures from the average gap count. Put this table in every results note and read finalists whose
rank flips with the suspect cells as unreliable.

### Set sanity advisories

`python -m teamfinder sanity [team ...]` reports set problems (repaired by the generator) and advisories that are only
reported: `uninvested-attack` (a set with 2+ attacks on a stat that has 0 points and no raising nature, e.g. Impish Kommo-o
with X-Scissor / Double-Edge).

### Defaults without a gain test

These defaults are on without a test showing they help. Each is kept until a test shows harm (95% CI entirely below 0):
- **`--tech-rate 0.05`** (search): 5% of mutations draw a rare move or ability from the full legal learnset. It changes
  what the search proposes, not how teams are scored, so a fair test needs paired full searches with and without it.
  Not tested yet.
- **Beat Up partner combo** (doubles bot): **off by default since 2026-12-26, opt-in with `~beatup`.** When on, Beat
  Up aimed at a Justified partner is valued by the Attack it gives, and the bring and lead scorers add a combo bonus
  (`results/2026-12-11-beatup.md` shows that it fires). Reason for switching it off: in the on/off A/B
  (`results/2026-12-26-defaults-audit.md`, the only 4 such teams, so descriptive) the Beat Up teams' win rate was
  −7.4 [−9.2, −5.6] points with the combo on vs off, with all four point estimates negative. The worst case is −18 with a
  Mega Absol-Z partner, whose Mega ability is not Justified. Re-test before switching it back on (fix the Mega/ability
  check first).
- **Singles hazard terms** (`bot/hazards.py`): setter and remover values, entry cost in switch decisions, and a hazard
  weight in the lead scorer. `~nohazards` switches them off. On/off A/B (`results/2026-12-26-defaults-audit.md`):
  −0.25 [−0.56, +0.06] points over 6000 singles pairs. That isn't harm by the rule, so they stay on, but there's no sign
  of a gain either. The
  audited `full` model on the unmerged `feature/singles-hazards` branch is not on master.
- **`greedy-mt` as the search pilot** (`SearchConfig.policy`): ally-stay pricing plus timed Mega, adopted on "no worse
  within noise" (`results/2026-12-10-allystay.md`, `results/2026-12-11-mega-timing.md`: +0.7 points mean, ±2.7 per team),
  not on a pre-registered gain test.

## Sharded, resumable benchmark runs

Long benchmark jobs (robust re-checks, matrices) are split into shards with `python -m teamfinder shard plan|run|merge`
(see SETUP.md, "Long jobs"). With `--crn` a (policy pair, team, opponent, game range) cell gives the same wins on any
machine, so a 2-way split merges to exactly the single-run result (checked on 48 cells, and against a plain
`eval --pool` run); each finished cell is appended to the shard file at once, so a killed run resumes where it stopped.

## Tech discovery and the M-D opponent pool

- **Tech mutation:** the search draws, at `--tech-rate` (default 0.05), a move or ability of a species from its full legal
  M-D learnset/abilities with under 5% usage. Legality (learnset, item clause, species clause) is decided by Showdown's
  validator like every other candidate. `python -m teamfinder tech report TEAM...` lists a team's rare options and writes the
  same team with the standard (most-used) option instead to a scratch file under `<runs_dir>/tech/`; run both through
  `shard run` (robust check) and `tech verdict` calls an option tech only if the paired-by-opponent interval of the
  difference excludes 0 on the positive side and no policy pair gets worse. Species with under 1% usage are skipped
  (too few sets to call an option rare) unless `--min-species-usage` is lowered; `--force NAME` ablates a named option
  whatever its usage. The bot has no model of some moves (e.g. Topsy-Turvy), so "no gain" can mean the bot can't use it.
- **M-D smoke pool:** your own Reg M-D teams in `md_opponents/` (see its README; stat points, validated on load). Score
  with `eval --pool md` or `shard run --pool md|both`; the merged table reports it next to the Battle Lab, always as a
  separate held-out column (never tuned or selected on; the search code never reads it).

### Real Battle Lab reports, lineup replay

`python benchmarks/labcompare.py audit|build` parses the exported lab reports in `benchmarks/lab_reports/` and derives each matchup's 2-3 fixed
lineups (`benchmarks/lab_lineups.json`). `search-d1-labopp` replays them for the lab's opponents, `search-d1-lab` for both sides (only for the
teams the reports cover; elsewhere the normal preview is used). `benchmarks/labmeasure.py` measures brought/led/Mega rates and credited KOs per
matchup. See `results/2026-12-10-lab-lineups.md`. `search-d1-noally` stops harmful single-target status moves being aimed at the partner
(`ally_status=False`; the default stays `True`).

Calibration baseline for the lab teams: `search-d1` vs `search-d1-labopp` (the opponents replay the lab's lineups). The both-sides run is fitted to the
same reports and is for diagnosis only. Policy tags are unique per policy (see `results/2026-12-10-calibration-followups.md`); `search-d1-allycost`
(`sdc`) prices Parting Shot at the partner and never aims other harmful status moves at a live partner.

## Lead regret

`python -m teamfinder regret plan|picks|run|report` measures, for a finalist, how much its preview scorer loses against the best
bring+lead per Battle Lab opponent (90 options, staged with common random numbers, 22,200 games per team, shardable; see
`results/2026-12-10-lead-regret.md`). `regret report TEAMS --json FILE` writes the numbers; `shard merge ... --regret FILE` shows
lead regret and forgiveness beside the robust score as information and a tiebreak. `regret.guide` gives the best bring+lead per
opponent as a team-preview guide (`results/2026-12-10-preview-guide.json`).

## Known issues

Fixed 2026-12-14 (branch `noprior-long-mac`, see results/2026-12-14-noprior-long.md):

- ~~Regional formes confuse poke-env's battle parser~~. Showdown names an un-nicknamed Arcanine-Hisui `Arcanine` in battle
  messages while poke-env keys it from the sheet as `Arcanine-Hisui`; lookups by identifier alone (`_pressure_on` ->
  `_get_target_mon` -> `get_pokemon`) tried to add a seventh member (`ValueError: ... cannot add p2: Arcanine`) and the
  battle stalled until the 300 s timeout. Fix: `battle.install_bare_name_fallback` (installed by `PolicyPlayer._create_battle`)
  resolves an unknown identifier with no details to the single member of that side whose base species it names
  (`Pokemon.identifies_as`); exact keys and ambiguous names are left to poke-env. The team text is unchanged.
  Test: `tests/test_bare_names.py`.
- ~~The opposing bot's Illusion model rewards an unbrought Zoroark~~. `BattleView._find_illusion` kept a 1/3 suspicion on
  every active foe all game whenever an unrevealed Zoroark was on the open sheet, even after all four brought Pokémon had
  been seen. Fix: the per-slot weight is scaled by `rules.illusion_brought_p` = (bring - r) / (team - r), with r the
  distinct other members seen (4/6 before anything is seen in doubles, 0 once the whole bring has been seen without it),
  and spread over the brought slots not confirmed off the field. A species shown in both slots still means 50% each.
  Tests: `test_illusion_brought_prior`, `test_no_illusion_suspicion_once_the_whole_bring_is_seen` (tests/test_bot_rules.py).

Fixed 2026-12-15 (results/2026-12-15-choice-lock-power.md):

- ~~Identical-seed runs differ for teams with our own Mimikyu and Zoroark-Hisui~~. `BattleView.dmg` memoised on `id()` of
  the two MonViews, and the temporaries built for an intact Disguise (`busted()`) and a hidden Illusion user
  (`illusion_view()`) are freed right after use. A later temporary could reuse an id and be served the earlier Pokemon's
  damage, which happened to the opponent's view of our Zoroark disguised as our Mimikyu. Whether ids were reused depended on
  the process's allocation history, so a full arm replayed twice in one process differed in 22 of 1,700 games.
  - Fix: memo entries keep both views alive, and the search's content-keyed memo keys on stat values instead of
    `id(stats)`. The same replay now differs in 0 of 1,700 games, for both I1T3 and I2T2.
  - Tests: `tests/test_calc_memo_ids.py`, and `test_damage_memo_matches_fresh_calcs_in_illusion_battles` /
    `test_illusion_and_disguise_team_replays_identically` (tests/test_crn.py).
  - Replay tool: `scripts/experiments/illusion_replay.py`.

Still open:

- `calc-check` (2026-12-14): one of 1978 scenarios mismatches, Whimsicott's Moonblast into Mega Meowstic in sand
  (calc 69-82, sim 58-69). It is already present before the 2026-12-14 mechanics changes. Not yet investigated.

- `IndexError: list index out of range` in poke-env's `showteam` handler (`preview_mon.identifies_as(m.nickname)` finds
  no sheet entry for a preview Pokémon). Six occurrences in 1.2M games. It is *not* the regional-forme naming issue
  (`identifies_as` matches Arcanine-Hisui to "Arcanine"); the cause is not identified yet. The battle stalls and is
  replayed like the one above.
- `KeyError: SideCondition.TAILWIND` in `side_end` (a Tailwind ending that poke-env never saw start; four occurrences).
  Suggested fix: `conditions.pop(condition, None)` in a battle-level override.
