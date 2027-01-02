# AGENTS.md

Notes for coding agents working in this repository. Read this first, then the README of
the part you're touching: `README.md` (the PokeCarlo simulator) or
`teamfinder/README.md` (the team finder: usage, module layout, verified mechanics facts).

## Two independent projects

| path | what | env |
| --- | --- | --- |
| `src/`, `tests/`, `main.py` | PokeCarlo: a hand-written Pokémon Champions battle simulator | root `pyproject.toml` / `uv.lock` |
| `teamfinder/` | Team finder: poke-env against a local Pokémon Showdown server, Smogon usage stats, a greedy bot, generator, search | own `teamfinder/.venv` (Python 3.13, poke-env 0.17) |
| `vendor/pokemon-showdown` | Showdown checkout used by teamfinder (gitignored) | node |

The team finder does **not** use the PokeCarlo sim, and work on one shouldn't touch the
other. The brief requires poke-env against local Showdown so that mechanics come from
Showdown itself.

## Team finder: goal and fixed decisions

The goal is to find strong Pokémon Champions teams by simulating battles. Doubles
(VGC, bring 6 pick 4) is primary, with singles (BSS, pick 3) also supported. These
decisions came from the user; don't reopen them:

- **Megas are never capped.** Multi-Mega teams are a core design goal. `min_megas` is a
  floor only, and the bot designates one Mega per battle at team preview.
- **One team file.** Every team lives in `teamfinder/my_teams.txt` in multi-team format
  with `=== [format] Folder/Name ===` headers. Append to it (`TeamFile.append`) and don't
  create other team files. Tests must not assume it holds only the fixtures.
- **Fixtures** "Sand" and "Pest Control" (folder `Fixtures`) are canonical in stat-point
  form. The user's 512-EV versions are one point lower in maxed stats, so ignore them.
- **Stats source:** the default is still Smogon: Reg M-D runs use Reg M-C stats (2026-11,
  cutoff 1630) until Smogon publishes M-D stats. `stats_source = "pikalytics"` / `"hybrid"` use
  Pikalytics (top 50 only, politely cached, "According to Pikalytics" attribution required) with
  Smogon filling gaps; singles stay on Smogon. See the teamfinder README.
- **Showdown checkout:** pinned to `59d1ddf` at `vendor/pokemon-showdown`; setup steps (including the
  Windows notes) are in the teamfinder README. Don't test against an unpinned Showdown.
- **Constraints/modes** are fields of `Constraints` that compose. Each is a pool
  filter plus a validity check, shared by generator, mutator and optimizer. CLI flags merge
  on top of a TOML config (`teamfinder/configs/*.toml`), and the result is at least as
  strict as both.
- **Damage calc:** `calc.py` matches Showdown 100% roll-for-roll (`calc-check`). The
  user treats Showdown as matching the real game, so the real-game roll check is closed.
  Don't ask for in-game rolls.
- **Known limitation:** Pest Control (Follow Me / Helping Hand support) scores below
  median with the greedy bot because it needs multi-turn planning. Re-test it if a
  stronger bot is built, but don't tune the bot just to lift one team.

## Mechanics traps (details in `teamfinder/README.md`)

- Champions uses **stat points**, not EVs: 0–32 per stat, 66 total, IVs 31. HP =
  base + 75 + SP, other stats = (base + 20 + SP) × nature. Classic EVs convert by
  SP = (EV//4 + 1)//2, so 252 → 32 but 244/248 → 31. The sim's `evs` field and the
  `EVs:` line already use SP.
- Smogon stats key Megas by Mega forme (`Floette-Mega`). The pool maps them to the
  out-of-battle species (`Floette-Eternal`) plus the stone.
- Champions learnsets differ from SV. Always filter moves through Showdown's
  learnset checker (`tools/bridge.js validate`), never by assumption.
- poke-env's own stat/damage helpers assume the 252/510 formula, so don't use them.
  After an opposing Mega Evolution, `pokemon.species` keeps the base name.

## Running things

```bash
cd teamfinder
.venv/bin/python -m pytest            # ~96 tests (Windows: .venv/Scripts/python); battle tests need the Showdown server on :8000
.venv/bin/python -m teamfinder search --config configs/normal_no_top10.toml --estimate
```

- **Showdown server:** `node pokemon-showdown start --no-security 8000` in
  `vendor/pokemon-showdown`, or let `ensure_server()` start it. For parallel runs
  (`ProcessBattlePool`, 8 workers, about 80–88 battles/s), `config/config.js` needs
  `simulator: 8` and `validator: 4`. With one validator, large generations (thousands of
  one-game jobs) stall on challenge validation and workers time out. That file is
  gitignored, so a fresh checkout must be edited by hand. Restart the server after
  changing it.
- Known issues (fixed and open, e.g. poke-env battle-parser tracebacks) are listed at the end of
  `teamfinder/README.md`; check there before debugging them.
- `BattlePool` replaces a stuck player pair and retries a job once, then counts it in
  `failed_jobs`. A run that reports failed jobs should be investigated, not ignored.
- Caches: `teamfinder/data/cache/` (dex per Showdown revision, Smogon stats, SQLite
  results, `throughput.json` for `--estimate`). Run outputs go to `teamfinder/data/runs/`.
  Both are gitignored.
- Long runs: always show the user `--estimate` before starting anything longer than a
  few minutes, and do a small pipeline check first. Python's stdout to a file is
  block-buffered, so to watch a background run, use `python -u` or wait for the process
  to exit. Don't rely on line-by-line tailing.
- Shells differ per machine (macOS bash 3.2 can't run a heredoc inside `$(...)`; on Windows use Git Bash or
  PowerShell, and a `/tmp` written by Python is not the shell's `/tmp`). Put multi-line scripts in a file under
  `teamfinder/data/runs/` and run them; avoid backslash escapes inside heredoc patch scripts.

## How results must be reported

The user cares about statistical honesty more than headline numbers:

- Report final win rates **on the held-out pool only** (seed 9001, never seen by the
  search), with 95% Wilson CIs, against the Sand and Pest Control baselines. Search
  scores show a real winner's curse: the search's #1 came last of the finalists on
  held-out.
- Prefer many opponents with 1–2 games each over many games against few opponents.
  Successive-halving rounds draw fresh opponents.
- Say when the top teams were selected on the same pool they're reported on (a mild
  best-of-N optimism).
- Ablation: per member, the paired delta vs the best alternative, with a CI. Call a member
  "pulling weight" only when the CI excludes 0.
- Guard against exploiting the greedy bot: run the exploit check against all bot variants
  (argmax, switchy, protective, noprotect), and read battle logs (`data/runs/<run>/logs/`).
  Quote key turns, and separate sound play from bot quirks on both sides.
- Results summaries go in `teamfinder/results/<date>-<mode>.md`. Top teams are appended
  to `my_teams.txt` under a `Search <Mode>` folder with descriptive names that include the
  held-out rate.

## Worktrees and `vendor/` links (do not repeat 2026-12-29)

Never link `vendor/pokemon-showdown`, `teamfinder/.venv` or `teamfinder/data/cache` (or anything else untracked) into a linked worktree with a junction or symlink. `git worktree remove`
(and `rm -r`, `Remove-Item -Recurse`) follows Windows junctions and deletes the target's contents: that emptied all three in the main folder. Use the `SHOWDOWN_DIR` environment variable for the Showdown checkout, make a
separate `.venv` per worktree, and copy the (small) cache; if a link is unavoidable, remove a link with `cmd /c rmdir <link>` (which only removes the link) before removing the worktree.

## Git workflow

- One feature branch per milestone/task (`feature/<kebab-name>`), with a PR to `master`
  opened via `gh pr create` (`gh` is logged in as Mowlawner). PRs may be stacked, and
  the user merges them in order with merge commits.
- **Commit when a task is done, then ask before pushing**, unless the user has
  explicitly said to push. Never push results the user said they want to see first.
- Before pushing to an existing PR, check it's still open (`gh pr view N --json state`).
  The user sometimes merges and deletes the branch first, in which case open a follow-up PR.
- Don't commit `vendor/`, any `.venv/`, or `teamfinder/data/{cache,runs}/`.

## Status (2026-12-09)

- Milestones 0–5 are done: pool and battles, damage calc and greedy bot, support/Mega
  heuristics, generator and modes, search with ablation and exploit checks (PRs #25–#29).
- First real search, Normal + exclude top 10 + min 2 Megas
  (`teamfinder/results/2026-12-09-normal-notop10-2megas.md`): the top teams reach
  59.5% [55.5, 63.4] held-out. That beats Pest Control (45.0%) and matches but doesn't
  significantly beat Sand (56.3%). The population converged to 8 species, so a future
  run could raise `prior_free_rate` or the number of immigrants.
- 2026-12-14 (`teamfinder/results/2026-12-14-bring-robust.md`): our sim overrates teams against the real Battle Lab,
  largely because our bot's team-preview bring differs from the lab's. Searches now play a lab-like preview
  (`bot/labbring.py`, fitted on the real reports) in half of our games (`--lab-bring-share 0.5`, the default). This was
  adopted because it passed a pre-registered six-team check. Finalists list members our scorer brings in under 10%.
  Rage Fist, Glaive Rush, two-turn semi-invulnerable moves and Contrary self-drops are now modeled; they did not
  change the lab gap.
- 2026-12-14 (`teamfinder/results/2026-12-14-singles-bring.md`): the doubles-fitted bring model is not used in singles,
  because there is no real singles data. Under a uniform random bring of 3, all 10 singles finalists lose 12-29 points;
  Takeout loses the least and ranks first on the 50/50 blend. Singles defaults are unchanged (`+lab<pct>` is a no-op in
  singles; `+lab<pct>b<beta>` sets β explicitly). 18 of the 60 finalist members are never or almost never brought.
- 2026-12-15 (`teamfinder/results/2026-12-15-takeout-bring.md`, `2026-12-15-speed-scorer.md`): in our sim, Takeout's
  playbook Quaquaval brings lose 11-17 points to our scorer's pick.
  - The bring scorer has an opt-in `ko` mode (first-strike OHKOs, Moxie, pivots; `search-d1-allystay-ko`). It passed a
    "doesn't drop" check but was reverted to opt-in, because that rule was too weak for a change that is neutral on
    average and costs Takeout. `flat` stays the default in both formats.
  - Fixed: the pivot bonus was given with no teammate left.
  - The Choice-lock model is the **singles default** since a powered pre-registered test with the holder always brought:
    +0.8 [+0.3, +1.2] (`results/2026-12-15-choice-lock-power.md`). The first, underpowered test failed
    (`2026-12-15-choice-lock.md`). It stays off in doubles until a matching doubles test passes.
  - Exploratory: forcing the Scarf holder in beats our scorer's own pick by 5–6 points for I1T5, I2T1 and I2T3.
- 2026-12-16 (`teamfinder/results/2026-12-15-revenge-scorer.md`): the scorer leaves those holders out mostly through the
  support term (Fake Out, Intimidate and Aurora Veil teammates). The holders win through revenge KOs after a faint.
  - A general revenge-kill bring term failed validation (pooled −0.3, I1T2 and I2T5 down, I1T5 +3.9), so it stays opt-in.
  - Doubles `choice_lock` with holders forced in failed (+0.0), so it stays off in doubles.
  - Next candidate: singles-specific support weights (pre-register first).
  - Fixed: teams with our own Mimikyu + Zoroark-H were not run-to-run deterministic. An `id()`-keyed damage memo served
    freed temporaries' calcs, and the fix is in the README known issues.
- 2026-12-29 (`teamfinder/results/2026-12-29-pikapro-human-start.md`, branch `feature/pikapro-human-start`): pikapro self-play is not shelved. Input audit, switch test (a switch was really better in about a fifth of positions, +1.5 points on average; repeated Protect +5.9), human-game stage (a) (VGC-Bench is Champions M-A/M-B only, median rating about 1150), `richer` observation + Net2 (ids, memory, opponent heads), stage (b) trainer and the pre-registered plan. The stage (a) net matches the human choice 25.7% vs 18.6% baseline on held-out games but wins only 17% vs simple_heuristics. No long run was started; the user starts it. Follow-up: the first stage (a) net's training inputs leaked the foe's open team sheet and had wrong own stats/HP (fixed; sheet is now an explicit hideable input); replayed positions in the switch test lacked the preview request (fixed; switch gain falls to +0.5 [-0.9, +2.0], repeated Protect +2.7 [+1.4, +4.0]); Reg M-D Bo3 downloader and `human_train_a2.py` written, pass rules in section 12 of the note. `git worktree remove` can empty a linked `vendor/` dir of the main folder: check `vendor/pokemon-showdown` afterwards. 2026-12-30 (`results/2026-12-30-pikapro-input-parity.md`): the +0.5 switch gain and +2.7 Protect gain above were wrong (a `Seat` log-index bug); the corrected re-run is switch +3.1 [+1.6, +4.6], repeated Protect +5.0 [+3.8, +6.3]. Log-built and live inputs now agree on the top choice in 95.4% of positions (96.9% where the whole team is visible); matching inputs did not change the win rate vs simple_heuristics (about 20-22%), so more stage (a) imitation is not the next step. 2026-12-30 (`results/2026-12-30-pikapro-stage-b-ready.md`): stage (b) self-play from Net 2 is ready for the user to start (`train_doubles_b.py`, text-channel rollouts because only that path can feed the last-move-result input; about 250 games/s; self-play and live paths agree on the top choice in 99.95% of positions; exact own stats; value-only phase first, then a fading pull toward Net 2 with a floor; checks every hour on validation/unseen teams; 2-hour stop rule; pass rule: +5 points over the overnight net's 25.8% against our bot, Net 2 is at 11.8%).
- 2026-12-31 (`results/2026-12-31-pikapro-winner-limits.md`, `results/2026-12-31-pikapro-temperature-and-teacher.md`): the stage (b) winner (no pull) did NOT pass the final rule (+0.6 [-3.8, +4.9] vs our bot). Switching dies in 200 updates without a pull; a lower sampling temperature (0.5, loss on the tempered distribution) keeps it alive in a 14-minute test (switch mass 23% vs 10%), so an 8-hour run with it is set up for the user to start. The lookahead search is a large upper bound (+19 to +40 vs simple_heuristics, leaks hidden state) but a student trained on its labels (79,000, GPU search at ~105,000 labels/h) did not learn it (agreement +0.3 points, vs heuristics -1.7 [-3.7, +0.2]); a legitimate search needs a hidden-information sampler the engine lacks.
- 2027-01-01 (`results/2027-01-01-pikapro-ots-vs-bot-and-ranking-setup.md`): open-sheet lookahead belief losses fixed (public-log opponent choices, per-decision updates, rejuvenation): alive 94.6%, invariance 40/40, +21.0 [+12.5, +29.0] vs simple_heuristics; Showdown version (`dbl_eval.py --search ots`) and lab-ranking harness (`lab_rank_b.py`, `lab_rank_bot.py`, `lab_rank_score.py`) built; one resumable overnight command `overnight_b.py` (bot games, then ranking). Only 2 of 10 ranking-team sheets exist in the repo; the user pastes the rest into `my_teams.txt`. No result yet: the run is the user's.
- 2027-01-02 (`results/2027-01-02-pikapro-overnight-ots-bot-and-ranking.md`): overnight run. Open-sheet lookahead vs our bot PASSED (+20.9 [+17.8, +23.9] over the plain net; 45.6% vs 24.7%, still below 50%; belief alive 91.9%). Lab ranking NOT PASSED (team-order correlation 0.41 < 0.6; matchup correlation 0.22 vs our bot 0.21; plain net 0.72). Error is dominated by the 6 guessed-set opponents (Gardevoir Psychic Terrain alone is 4 of the 10 biggest misses). Next: matched-opponents-only rerun with fresh seeds (pass rule in the note); don't use the lookahead to re-rank finalists yet.
- 2027-01-03 (`results/2027-01-02-pikapro-real-winner-prediction-prereg.md`, `...-setup.md`): new test, can each pilot (lookahead, plain net, our bot) predict real Reg M-D Bo3 set winners beyond the rating difference, vs a roster baseline? Rules pre-registered; downloader `human_download_regmd.py run` (about 9.5 h, user starts), overnight `overnight_pred.py` (<= 9 h, user starts). Belief alive raised 75% -> 89% on lab games (spread-target display fix, species-keyed opponent switches, looser-tolerance recovery); invariance 40/40 from both sides. The matched-opponents ranking rerun was dropped by the user.
- 2027-01-03 (`results/2027-01-02-pikapro-real-winner-prediction-setup.md`, amendments 1-2 in the prereg): download done (2,080 set files); roster cap stays 3 (cap 10 left an 86% player+roster cluster; kept 914 sets, 877 rated, lookahead covers 641). Official CI = widest of player bootstrap, roster bootstrap and dyadic sandwich; coverage on fake outcomes 96.1% (b_z) / 96.6% (paired gain), power 19% / 89% (b_z 0.10 / 0.25, all sets) and 16% / 76% (lookahead sets). Set-id parser bug fixed with a real-log test. Run still the user's (`overnight_pred.py start`, about 9 h).
- Known bot blind spots worth fixing: contact recoil (Rocky Helmet, Rough Skin) isn't
  modeled, so Population Bomb can self-KO; Overheat is spammed despite SpA drops; a
  second consecutive Protect is sometimes chosen when it's likely to fail.
- 2027-01-01 (`results/2027-01-01-pikapro-run-failure-teacher-scale-ots.md`): the temperature run stopped only on its added switch floor (0.26 < 0.3 per game; the win-rate gain passed, +12.9 [+9.7, +16.0]); it was 4 points behind the no-pull arm after 2 h and its switching still halved per hour. Teacher labels: 8x more labels = +0.8 points of agreement, not worth generating. A fair open-sheet lookahead (particle filter by engine replay, belief from the public log, stat points/nature/bring hidden, invariance test 40/40 with a failing negative control) beat the plain winner by +19.4 [+15.5, +23.4] vs simple_heuristics (same as the leaky search); not tested against our bot (needs a Showdown-bridge version). Next step and its pass rule are in the note.
