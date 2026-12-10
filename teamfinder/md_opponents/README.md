# Your Reg M-D opponent pool (held out)

Put your own Reg M-D teams here as `.txt` files. They are used only to **score** finished teams (`eval --pool md`,
`shard run --pool md|both`); the search and generator never read this folder, so nothing is tuned or selected on it.

Two accepted shapes (mix them freely, one file can hold one team or many):

1. **One Showdown paste per file.** The team is named after the file (`sand-rain.txt` -> `sand-rain`).
2. **Several teams in one file** in Showdown's multi-team format, with a header per team:

       === [gen9championsvgc2026regmd] Folder/Team name ===

       Garchomp @ Life Orb
       Ability: Rough Skin
       Level: 50
       EVs: 2 HP / 32 Atk / 32 Spe
       Jolly Nature
       - Protect
       - Earthquake
       ...

`EVs:` lines are Champions **stat points** (0-32 per stat, at most 66 in total, IVs 31), not classic EVs; a team whose
`EVs:` line has 252s is rejected with a message. Every team is validated against the M-D format when loaded (learnsets,
item and species clause, banned items...). Illegal teams are reported and left out. Check the folder any time with:

    python -m teamfinder md-pool

Where the folder lives is `paths.md_opponents_dir` in `teamfinder/local.toml` (default `teamfinder/md_opponents`).
