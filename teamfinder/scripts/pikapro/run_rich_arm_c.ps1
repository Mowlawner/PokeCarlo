# Arm C of the doubles short test: the RICH inputs plus Arm B's per-game shuffling and member swaps, 2 training hours, same settings and seed as A and B.
# Run from the repo root of the worktree that holds the rich build (the pikapro in vendor\pikapro\venv must have been built there with maturin):
#   powershell -NoProfile -ExecutionPolicy Bypass -File .\teamfinder\scripts\pikapro\run_rich_arm_c.ps1
# Output: vendor\pikapro\work\short_C_rich (train.log, train_stats.jsonl = entropy / value loss / KL / clip fraction every 10 updates, evals\eval_NN.json every 20 minutes).
# Stop (saves first): create vendor\pikapro\work\short_C_rich\STOP, or Ctrl+C; re-running resumes. About 2 h 10 min wall.
Set-Location (Resolve-Path "$PSScriptRoot\..\..\..")
$env:DBL_OBS = "rich"
$out = "vendor\pikapro\work\short_C_rich"
New-Item -ItemType Directory -Force $out | Out-Null
Remove-Item "$out\state.tmp" -ErrorAction SilentlyContinue
& vendor\pikapro\venv\Scripts\python.exe -I -u teamfinder\scripts\pikapro\train_doubles.py --out $out --hours 2 --hourly-every-minutes 20 --hourly-pairs 100 --heur-games 20 --no-bot --augment 2>&1 | Tee-Object -FilePath "$out\train.log" -Append
