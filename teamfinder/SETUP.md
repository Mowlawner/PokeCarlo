# Setup

## Requirements

- Python 3.13+ (the teamfinder venv: `teamfinder/.venv`), Git, and Node.js 24.12+ (the Showdown client build needs it;
  the server alone needs 20+).
- Machine-local settings live in `teamfinder/local.toml` (gitignored; created from `local.example.toml` by the setup
  script): Showdown checkout, server port and worker counts, client port, cache and output directories.

## One-command setup

```bash
cd teamfinder
python -m venv .venv && .venv/bin/pip install -e ".[dev]"   # Windows: .venv\Scripts\pip; [dev] adds pytest
source .venv/bin/activate                                # Windows PowerShell: .venv\Scripts\Activate.ps1
python scripts/setup.py                                  # server, client, config; idempotent
```

`scripts/setup.py` clones the pinned Showdown (`59d1ddf`) and client (`ce010f8`) into `vendor/` (gitignored), runs
`npm install` and `node build` in each, and writes the server's `config/config.js` with the worker counts from
`local.toml` and `forcewin` on the default group (needed for `/editbattle reseed`, which common random numbers use).
`--no-client` skips the client; `--no-install` only checks out and configures.

A second checkout on a machine that already runs a Showdown server must use other ports: set `port` and `client_port`
in its `local.toml` before the tests or any run.

## Tests and a smoke benchmark

```bash
python -m pytest -q                                              # starts the server if none is running
python -m teamfinder eval --pool battle-lab "Sand" --games 4 --crn 1 --rooms
```

## Long jobs and the spectator server in your own terminal

Jobs started by an assistant's background shell are killed after at most two hours, and so is anything started from
it (the spectator server too). Run long things in your own terminal window instead. Open one PowerShell window per job,
`cd` into `teamfinder`, and activate the venv once per window:

```powershell
cd <path to your clone>/teamfinder
.\.venv\Scripts\Activate.ps1           # macOS/Linux: source .venv/bin/activate
```

**Spectator server** (leave the window open; Ctrl+C stops it):

```powershell
python -m teamfinder spectate
```

**Rule: any job longer than about 90 minutes is sharded and resumable.** Ask for the plan first. It prints the estimated
play time, how many shards keep each piece under 90 minutes, and the exact command per shard:

```powershell
python -m teamfinder shard plan "Lead/Top 7 Glimmora" "Search MD Screen/Top 7 (g8-23)" --games 400 --pairs search-d1:greedy search-d1:search-d1
```

Then run one `shard run ... --shard i/n` per window or machine (the commands the plan printed). Each finished cell is
appended to `<runs_dir>/shards/shard-<label>-<i>of<n>.jsonl` straight away, so a killed or closed window loses at most
the cell in flight: **to resume, run the same command again** (it skips finished cells; it refuses if the commit or config
changed). `--budget-minutes 80` stops cleanly after that long. Shards are slices of the (team x opponent x policy pair x
game range) grid, `--by cell|team|opponent|pair|games`; with `--crn` a cell gives identical results on any machine, so
shards can run anywhere. Copy the shard files into one folder and merge:

```powershell
python -m teamfinder shard merge <folder with the shard files>
```

`merge` refuses files from different commits or configs, lists missing and duplicate shards and unfinished cells, and prints
the usual per-team table plus the robust mean/min when several opponent policies were played. Shard files are only valid for
the commit that made them: commit (or stash) before starting, and use the same checkout on every machine.

To keep a log and still see the output: `python -u -m teamfinder shard run ... 2>&1 | Tee-Object -FilePath run1.log`.

## Watching bot battles from another machine

Bot battles are public, so they appear under "Watch a battle". The public client (https) can't talk to our plain
ws:// server, so we serve our own build of the client over http:

```bash
python -m teamfinder spectate        # starts the Showdown server if needed and serves the client
```

It prints the URL to open on any machine on the network, of the form

    http://<server LAN IP>:8080/testclient-new.html?~~<server LAN IP>:8000

(`server_host = "auto"` in `local.toml` uses this machine's LAN address; set an IP or name to override, and
`client_port` to change 8080). Then click "Watch a battle", or type `/join <room id>`; `eval --rooms` prints each
battle's room id as it starts. You don't need to log in to spectate; the "Choose name" prompt is optional.

**Windows firewall:** allow inbound TCP on the client and server ports once, from an administrator PowerShell
(Private profile; adjust the ports if you changed them in `local.toml`):

```powershell
New-NetFirewallRule -DisplayName 'PokeCarlo spectator' -Direction Inbound -Protocol TCP -LocalPort 8080,8000 -Action Allow -Profile Private
```

Usernames: bots rename themselves per matchup to `<team tag> <policy> <suffix>` (at most 18 characters), e.g.
`PestCtl gr k2a7`, `BlastSala sd1 w1b0`, or `Bdrl#142 gr w1b0` for an unnamed optimizer candidate (Mega or lead
abbreviation plus candidate number). The suffix is a per-process token plus a serial, so parallel workers never share a
name. `eval` prints a username-to-team table at the end (and saves it in `--json`), `--rooms` lines show
`username [team id]` for both sides, and search runs append every name to `<run dir>/usernames.jsonl`.

Notes: the client page gets a small `crypto.randomUUID` polyfill from our static server (browsers hide that function
on plain-http, non-localhost origins, and the client crashes at start-up without it). Account actions on the test
client (logging in to registered accounts) don't work; spectating doesn't need them. Don't expose these ports beyond
your LAN: the server runs with `--no-security`.
