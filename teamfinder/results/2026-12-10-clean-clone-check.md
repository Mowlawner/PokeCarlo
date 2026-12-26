# Clean-clone check (2026-12-10)

Fresh directory `C:\Users\elias\clean-clone-check`, `gh repo clone Mowlawner/PokeCarlo -- --branch feature/sharded-search`
(commit 3a3ad23), own venv (Python 3.13.2), then SETUP.md step by step, Windows 11, Node present.

| step | result |
|---|---|
| clone, `python -m venv .venv`, `pip install -e .` | works; installs poke-env 0.17.0 and dependencies |
| `python scripts/setup.py` | works: clones Showdown at 59d1ddf and the client at ce010f8, `npm install` + `node build` for both (about 1-2 min), writes `config/config.js` with simulator 8, validator 4 and `forcewin: true` on the default group, creates `local.toml` |
| `pytest` | **259 passed in 100 s** (after installing pytest by hand, see 1); it starts the server on the port in `local.toml` |
| `eval --pool battle-lab "Sand" --games 4 --crn 1` | runs and prints the table; downloads Smogon stats on first use |

## Things that assume this machine or were missing

1. **pytest was not installed**: SETUP.md said `pip install -e .`, but pytest is in the `dev` extra. Fixed: SETUP.md now says
   `pip install -e ".[dev]"`.
2. **Ports 8000 and 8080** are the defaults in `local.example.toml`; with a Showdown server already running on 8000 (as on
   this machine) the clone would talk to the wrong server. I set `port = 8010` and `client_port = 8090` in the clone's
   `local.toml` before running the tests. Not a bug, but SETUP.md should tell a second checkout to do this (added below).
3. **First run needs network**: Smogon stats (and Pikalytics for the `pikalytics`/`hybrid` modes) are fetched into `data/cache`;
   Showdown and client come from GitHub; `gh` (logged in) was only needed for the private clone.
4. **Node 24.12+** is required for the client build (`setup.py` checks it; `--no-client` needs only 20+).
5. **Not carried by a clone** (gitignored, by design): `vendor/`, `data/cache`, `data/runs`, `local.toml`, and the user's
   `md_opponents/*.txt` if they hold private teams (the five MD teams are committed; later ones may not be). Held-out M-D results
   from another machine need the same `md_opponents/` files and the same commit.
6. Python on PATH was 3.13.2; with several Pythons installed, `python -m venv` uses whichever is first on PATH (the repo needs
   3.13+).
7. Not run in the clone: the full multi-hour searches and the spectator server (`spectate`), only tests and the smoke run.
