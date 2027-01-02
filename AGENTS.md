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
- Known bot blind spots worth fixing: contact recoil (Rocky Helmet, Rough Skin) isn't
  modeled, so Population Bomb can self-KO; Overheat is spammed despite SpA drops; a
  second consecutive Protect is sometimes chosen when it's likely to fail.
- 2026-12-26 (`teamfinder/results/2026-12-26-singles-bot-fixes.md`, branch `feature/singles-bot-fixes`):
  - The calc models Parental Bond (25% second hit) and Focus Sash / Sturdy in KO chances. Kept after a no-harm A/B test:
    −0.05 [−0.31, +0.21]. `calc-check --parental-bond` compares two-hit totals.
  - Dropping a foe's Mega belief after a whole turn without Mega Evolving failed its A/B test (−0.14 [−0.40, +0.11]), so
    it is opt-in (`~megastay`). The opposing bot's Ground moves into an on-field Gyarados come from that belief.
  - The search stalls were a memory leak: battle-pool runners kept every finished battle (~170 MB per 1,000 games per
    worker). Fixed. Timeouts now write `data/runs/hangs.jsonl`, and 1-game jobs time out after 90 s.
  - Policy `~` options (`~oldcalc`, `~nopb`, `~noendure`, `~megastay`) switch rules per player for A/B tests.
- 2026-12-26 (`teamfinder/results/2026-12-26-doubles-calc-check.md`): the calc fix is safe in doubles. A/B +0.07
  [−0.29, +0.43] over 6000 pairs. Sash/Sturdy changes 2.6% of doubles decisions. The real-lab MAE is unchanged
  (blend 12.05 → 11.98 lab copy, 10.88 → 10.48 pkmn M-C). Memory is flat over 8000 doubles games. `bot_ab.py --doubles`
  uses a saved 300-team doubles training pool.
- 2026-12-26 (`teamfinder/results/2026-12-26-defaults-audit.md`, branch `feature/defaults-audit`): master is 924ddc4
  (PR #36). The defaults without a gain test are listed in the teamfinder README.
  - Singles hazard terms on vs off: −0.25 [−0.56, +0.06], so they stay on.
  - Beat Up combo on vs off: −7.4 [−9.2, −5.6] on the only 4 such teams (descriptive). It is **off by default** since
    then (user decision), opt-in `~beatup`.
  - Stray-message leak fixed: late messages for battles `drop_finished` forgot are ignored, and the policy's per-battle
    generators are freed (`end_battle`). No fixed-seed result changed.
  - `--tech-rate` needs paired full searches.
  - The repo auto-deletes head branches on merge. Re-push them if they must be kept.
- 2026-12-31 (`teamfinder/results/2026-12-31-foul-play-singles.md`, branch `feature/foul-play-singles`): Foul Play
  (pmariglia, MCTS on poke-engine built with `bss`) tested as the singles pilot, in `vendor/fp` with its own venvs.
  - Pre-registered verdict **Adopt**: at 300 ms it beats our bot 56.2% [51.4, 61.1] (adjusted [50.4, 62.1]) at 1,103 games/h.
    Stage A only (seed 0); 100 ms and 1000 ms failed. It is ~100× slower than our bot, so use it to re-check finalists;
    no default changed.
  - With Foul Play piloting both sides, the five singles teams drop 20.7 points [16.1, 25.2] on held-out, and Takeout ranks first.
  - Out of the box it has no Reg M-D set data (Smogon 404s). `scripts/foulplay/fp_usage.py` feeds it our M-D usage.
    Engine gaps and fixes are in the note.
  - Follow-up (same note):
    - The Mega audit found that Foul Play's search splits visits between a move and its Mega twin (all 18 mistakes in 84
      non-Mega decisions). Fix 6 picks by move family.
    - Mega data (47 Megas), the search-to-Showdown path (142 of 142 Mega choices reached Showdown) and preview (neutral
      to holders, not a horizon bug) are fine.
    - Built: Stance Change + King's Shield, Aura Guard, Shed Tail fixes (`.venv-md2`). Listed: Emergency Exit (mid-turn
      switch) and Cursed Body (Disable duration).
    - Overnight re-test (addendum 2) done 2027-01-01. Part a passes again: 55.9% [53.1, 58.7]. Part c, pooled over the
      search teams: tuned to beat our bot (+9.1 excess) and misplayed by Foul Play (−14.2). Under Foul Play, Takeout is
      first but not separated from I1T2 or I2T1.
  - Follow-up 2 (same note):
    - Fix 7 guards a Foul Play crash on Zoroark Illusion + Mega.
    - `fp_brings.py`: brings explain Takeout's drop vs our bot, not vs Foul Play.
    - New real held-out pool: 133 BSS teams in `benchmarks/real_bss/` (held-out only; `scripts/import_real_bss.py`).
    - Finalist re-check: `fp_recheck.py plan|run|status|stop|report`, pre-registered in
      `benchmarks/preregistered/singles_recheck_protocol.md`; default 3 finalists + Takeout at G = 3, about 6.7 h.
      Not run on any finalists yet.
    - Search plan (proposal only): leader checks against Foul Play every 10 generations, plus a finalist pre-screen,
      about +4 h.
  - Follow-up 3 (same note): the re-check (7,608 games, 1 failed: a Revival Blessing engine gap) passes no finalist, so
    Takeout stays first.
    - The Last in Line is behind Takeout on real teams: −18.7 [−24.7, −12.7]. I1T2 is unresolved: −4.0 [−8.3, +0.3].
    - The safeguard score is built and opt-in (`search.shrunk_score`, `run_search(after_generation=)`, `seed_mutants`;
      `scripts/foulplay/fp_safeguard.py`). Its training-pool check on the four teams was no better than our bot's score
      (tau 0.33 vs 0.67), so the new search was not set up. Drafts are in `data/runs/fpsearch_draft/`.
    - The re-check needs a true +5.9 points vs Takeout for 80% power (3 finalists).
  - Follow-up 4: the new M-D singles search is set up but not started (`scripts/foulplay/fp_search.py run|status|stop`,
    protocol `benchmarks/preregistered/singles_md_fpsafe_protocol.md`). It runs 4 × 50 generations (island 1 from
    Takeout), then a two-stage Foul Play pre-screen on training opponents: 3 finalists, then `fp_recheck.py --finalists
    data/runs/fpsearch/finalists.txt`. About 10.5 h + 7.3 h. Fix 8 guards Foul Play's zero-visit crash.
  - Follow-up 5 (2027-01-02): finished in 8.8 h, 0 failed games. Finalists I1 g48-8 (Takeout variant), I4 g50-18
    (+6.7 [+0.7, +12.6] vs Takeout on training opponents, best-of-20) and I3 g50-28; top 8 from 2 cores in each order.
    Re-check not run yet (user reviews the finalists first).
