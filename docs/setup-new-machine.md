# Setting up on a new machine (travel laptop)

This repository holds two independent projects; for the team finder you only need `teamfinder/`. Everything below is run from a
shell on the new machine. Windows notes are marked; macOS/Linux commands are the same except the venv path
(`.venv/bin/python` instead of `.venv\Scripts\python`). Repository: `https://github.com/Mowlawner/PokeCarlo` (branch
`wip/travel-2026-12-11`; the work is not on `master`).

## 1. Clone and branch

```bash
git clone https://github.com/Mowlawner/PokeCarlo.git
cd PokeCarlo
git checkout wip/travel-2026-12-11
```

This branch is `feature/bot-lead-mega` + `feature/sharded-search` merged, plus the uncommitted work from the overnight session
(Disguise fix, set-sanity rules and tests, `greedy-mt`). Anything that runs from the branch tip matches the results notes in
`teamfinder/results/2026-12-11-*.md`.

## 2. Requirements

- Python 3.13+ (the `teamfinder` project pins `requires-python >= 3.13`), Git, Node.js 20+ (24.12+ only if you also build
  the spectator client). The whole stack needs network access once (Showdown clone, `npm install`, Smogon stats).
- Dependencies: `poke-env >= 0.17` and `certifi` (dev: `pytest >= 8.4`), declared in `teamfinder/pyproject.toml`.

## 3. Python environment

```bash
cd teamfinder
python -m venv .venv
.venv/bin/pip install -e ".[dev]"          # Windows: .venv\Scripts\pip install -e ".[dev]"
```

(`uv` also works: `uv sync` reads `teamfinder/uv.lock` if you keep it; an untracked `teamfinder/uv.lock` exists on the
original machine only.)

## 4. Pokemon Showdown server (pinned) and local config

The team finder needs the pinned Showdown checkout `59d1ddf` at `vendor/pokemon-showdown` (gitignored). One command does the
clone, `npm install`, build and writes `config/config.js` (including `forcewin`, which common random numbers need, and
`simulator: 8` / `validator: 4`, which large parallel runs need; with one validator big generations stall):

```bash
python scripts/setup.py            # idempotent; --no-client skips the spectator client; --no-install only checks out
```

Gitignored files you must have (created by the script, never committed):

| file | what it is |
| --- | --- |
| `vendor/pokemon-showdown/` | Showdown at the pinned revision; never test against another revision |
| `vendor/pokemon-showdown/config/config.js` | written by `setup.py` from `config-example.js` (workers, `forcewin`) |
| `teamfinder/local.toml` | machine-local paths/ports, created from `local.example.toml` |
| `teamfinder/.venv/` | the Python environment |

`local.toml` keys (all optional): `[showdown] dir, port, simulators, validators`, `[paths] cache_dir, runs_dir`,
`[run] workers`. On a laptop set `simulators`/`workers` to your core count (the overnight runs used 8 workers on a
desktop at 80-90 battles/s; expect a fraction of that). `TEAMFINDER_LOCAL=/path/to/other.toml` selects another local config
(the overnight session used one config for several worktrees that shared one server on port 8000).
The Showdown server starts automatically (`ensure_server()`) or by hand:
`cd vendor/pokemon-showdown && node pokemon-showdown start --no-security 8000`. Restart it after editing `config.js`.

Windows: use PowerShell or Git Bash; there is no `pkill` (use `Stop-Process`); a `/tmp` written by Python is not the shell's `/tmp`;
put multi-line scripts in files instead of heredocs with backslashes.

## 5. Caches (not in git; rebuilt automatically, or by one command)

`teamfinder/data/cache/` (about 37 MB on the original machine) is created on first use:

| cache | rebuilt by | note |
| --- | --- | --- |
| `dex-<format>-<showdown rev>-v3.json` | the first command that loads a format (node bridge) | seconds |
| `stats/` Smogon usage (Reg M-C 2026-11, cutoff 1630 stands in for M-D) | downloaded on first use; needs network | keep the same month/cutoff or results change |
| `pikalytics/` | downloaded if `stats_source = pikalytics/hybrid` (polite, cached; attribution "According to Pikalytics") | optional |
| `opgg-singles/` | only needed to rebuild `benchmarks/singles_pool.json` (committed, so not needed) | optional |
| `results.sqlite` | cache of finished games keyed by (policy hash, team, opponent) | **not rebuildable except by replaying**; it also makes repeated runs on the same bot code return the *same* 300 games (see `results/2026-12-11-sand-baseline.md`) |
| `throughput.json` | updated after each run | `--estimate` is only accurate after one run on the new machine |

Committed and therefore present after the clone: `teamfinder/my_teams.txt` (every team, including the `Search Clean/...`,
`Search No Species Prior/...`, `Search Mono Grass/...`, `Search Singles/...` folders), `benchmarks/` (Battle Lab lineups,
`singles_pool.json`), `md_opponents/`, `configs/*.toml`, `results/`. `teamfinder/data/runs/` (search output, shard files, logs,
about 290 MB) is not shipped; the merged tables worth keeping are in `results/data/2026-12-11/`.

## 6. Tests

```bash
cd teamfinder
.venv/bin/python -m pytest -q          # 299 tests, about 3 minutes; battle tests start/need the Showdown server on :8000
.venv/bin/python -m pytest -q tests/test_setsanity.py tests/test_disguise.py     # quick: no server needed for the pure ones
```

## 7. Smoke search (about a minute)

```bash
.venv/bin/python -m teamfinder search --config configs/mono_grass_offmeta.toml --name smoke \
    --population 8 --offspring 8 --immigrants 2 --generations 1 --opponents-per-round 4 --games 1 \
    --heldout-opponents 10 --ablate 0 --exploit-check 0 --run-dir data/runs/smoke --estimate     # drop --estimate to run
```

Always run with `--estimate` first for anything longer than a few minutes. Real searches: `configs/normal_no_top10.toml`,
`no_species_prior.toml`, `usage_prior.toml`, `mono_grass*.toml`; singles: `configs/singles_md.toml --opponent-pool singles
--heldout-opponents 19 --baselines --ablate 0 --exploit-check 0` (the overnight runs used `--population 48 --offspring 96
--immigrants 12 --generations 8 (doubles) / 6 (singles) --opponents-per-round 24 --games 1 --diversity-penalty 0.04`, island
`--island i/n` for independent seeds). Python's stdout to a file is block-buffered: use `python -u` to watch it.

## 8. Robust check (sharded, resumable)

A robust check plays our pilot `search-d1-allystay` against greedy and `search-d1` opponents on the Battle Lab (12 lineups) and the
M-D smoke pool (`md_opponents/`), 400 games per cell with common random numbers:

```bash
.venv/bin/python -m teamfinder shard plan "Search No Species Prior/Top 1 (g7-17) (91.0%)" --format doubles-md --games 400 --crn 1 \
    --pairs search-d1-allystay:greedy search-d1-allystay:search-d1 --pool both
.venv/bin/python -u -m teamfinder shard run "Search No Species Prior/Top 1 (g7-17) (91.0%)" --format doubles-md --games 400 --crn 1 \
    --pairs search-d1-allystay:greedy search-d1-allystay:search-d1 --pool both --out data/runs/robust-shards --label robust \
    --budget-minutes 80 --shard 1/1
# resume: run the same command again.  Merge:
.venv/bin/python -m teamfinder shard merge data/runs/robust-shards
```

Team names are `Folder/Name` from `my_teams.txt` (names contain `/` and parentheses; quote them). Shard files are valid only
for the commit and bot code that made them (`merge` refuses mixed ones; `--allow-dirty` accepts a modified tree). Keep each piece under about 90
minutes (`--budget-minutes 80`), and never edit `teamfinder/bot/*.py` or `calc.py` while a sharded run is in flight (the policy hash covers them).
Singles check: `scripts/overnight/singles_robust.py` (all finalists x the 59-team singles pool x five bot variants).

## 9. Things to know before continuing

- The default search pilot is `greedy-mt` (partner-aware drops + timed Mega); plain `greedy` is unchanged and is still the opponent bot in the checks.
- After the Disguise fix (both the greedy scorer and the search simulation), scores involving Mimikyu are about 12 points lower than in the earlier notes;
  see `results/2026-12-11-disguise-check.md`. Baseline win rates quoted from one 300-game draw carry +-5.5 points of noise
  (`results/2026-12-11-sand-baseline.md`).
- Overnight drivers and analysis scripts are in `scripts/overnight/` (absolute paths of the original machine; edit before use).
- `AGENTS.md` and `teamfinder/README.md` hold the fixed project decisions (stat points not EVs, Megas never capped, one team file, held-out reporting rules).
