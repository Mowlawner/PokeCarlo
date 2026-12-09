# teamfinder

Pokémon Champions team search using poke-env against a local Showdown server.
Independent of the PokeCarlo simulator in `../src`.

## Setup

```bash
# Showdown server (checkout is gitignored under ../vendor)
git clone --depth 1 https://github.com/smogon/pokemon-showdown.git ../vendor/pokemon-showdown
cd ../vendor/pokemon-showdown && cp config/config-example.js config/config.js
npm install && node build
node pokemon-showdown start --no-security 8000     # or let `teamfinder battle` start it

# Python env (3.13)
python3.13 -m venv .venv && .venv/bin/pip install -e . pytest
```

## Usage

```bash
.venv/bin/python -m teamfinder teams                       # list + validate my_teams.txt
.venv/bin/python -m teamfinder pool --top 30               # candidate pool (default: doubles-md, M-C stats)
.venv/bin/python -m teamfinder pool --exclude-top-n 10 --allowed-types Normal --min-megas 2
.venv/bin/python -m teamfinder battle Sand "Pest Control" -n 100
.venv/bin/python -m teamfinder bench -n 300 --concurrency 1 4 10 20
.venv/bin/python -m pytest                                  # battle tests need the server running
```

Formats: `doubles-md` (default), `doubles-mc`, `singles-md`, `singles-mc`. The stats
source is chosen separately: `--month 2026-11 --cutoff 1630 --stats-format ...`. M-D
reads M-C stats until Smogon publishes M-D ones.

## Layout

| module | role |
| --- | --- |
| `tools/bridge.js` | persistent node process: dex dump + team validation using Showdown's own code |
| `teamfinder/dex.py` | format data from Showdown (species, Megas, learnsets, bans), cached per revision |
| `teamfinder/stats.py` | Smogon chaos stats → per-species probability tables |
| `teamfinder/teams.py` | sets/teams, Showdown import/export, the multi-team file |
| `teamfinder/formats.py` | sim format ↔ stats source registry |
| `teamfinder/constraints.py` | composable modes: pool filter + team check shared by generator/mutator/optimizer |
| `teamfinder/pool.py` | candidates (one per forme) with legal, renormalised distributions |
| `teamfinder/battle.py` | swappable `Policy`, `PolicyPlayer`, reusable `MatchRunner` |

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
