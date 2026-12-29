# Overnight doubles run with the RICH inputs and the augmentation of Arms B and C: fresh weights, an 8-hour training budget (the cosine learning-rate schedule runs over the whole 8 hours,
# 3e-4 down to 10%), a check every 30 training minutes (100 unseen pairs vs simple_heuristics, 100 train pairs, and 1 game per direction per orientation per unseen pair vs our bot = 400 games),
# and stop rules. Run from the repo root of the worktree that holds the rich build (C:\Users\elias\PycharmProjects\PokeCarlo-rich):
#   powershell -NoProfile -ExecutionPolicy Bypass -File .\teamfinder\scripts\pikapro\run_rich_overnight.ps1
# The trainer starts and stops its own Showdown server for the bot games (port 8000 must be free). About 8.5 h wall.
# Output: vendor\pikapro\work\rich_overnight  (train.log, train_stats.jsonl, evals\eval_NN.json, STOPPED.txt with the reason).
# Stop (saves first): create vendor\pikapro\work\rich_overnight\STOP, or Ctrl+C; re-running the same command resumes (only if it stopped for STOP / Ctrl+C / the cap).
# Stop rules (all automatic): (1) PLATEAU: from check 10 (training hour 5) on, the 3-check mean of the unseen-pair rate vs simple_heuristics rose < 1 point over the previous 3-check mean, twice in a row;
# (2) COLLAPSE: mean policy entropy of the last 10 logged updates below 0.4 (Arm C ended at 1.48); (3) a non-finite loss; (4) the 8-hour cap.
# Manual gate (see teamfinder/results/2026-12-28-pikapro-arm-c-verdict.md): at check 8 (training hour 4), if the 3-check mean vs our bot (checks 6-8) is below 18% AND the 3-check mean vs
# simple_heuristics (unseen) is below 38%, create the STOP file: the run is not going to beat Arm A.
Set-Location (Resolve-Path "$PSScriptRoot\..\..\..")
$env:DBL_OBS = "rich"
$out = "vendor\pikapro\work\rich_overnight"
New-Item -ItemType Directory -Force $out | Out-Null
Remove-Item "$out\state.tmp" -ErrorAction SilentlyContinue
& vendor\pikapro\venv\Scripts\python.exe -I -u teamfinder\scripts\pikapro\train_doubles.py --out $out --hours 8 --hourly-every-minutes 30 --hourly-pairs 100 --heur-games 20 --bot-games 1 --augment --plateau-metric heur --plateau-from 10 --min-entropy 0.4 2>&1 | Tee-Object -FilePath "$out\train.log" -Append
