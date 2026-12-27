# Short test of the one fix (doubles pilot, 2 training hours per arm, same seed and settings except the fix). Run from the repo root:
#   powershell -NoProfile -ExecutionPolicy Bypass -File .\teamfinder\scripts\pikapro\run_short_test.ps1 -Arm A     control: as the 12-hour run
#   powershell -NoProfile -ExecutionPolicy Bypass -File .\teamfinder\scripts\pikapro\run_short_test.ps1 -Arm B     fix: proven train teams with 1-2 members swapped, members and moves shuffled
#   -Arm C   optional, only if B passes: shuffle only (nothing swapped), to see which half of the fix does the work
#   -Arm A2  optional second control (different training seed) to measure run-to-run noise
#   -Arm AB  runs A, then B
# Stop an arm (saves first): create vendor\pikapro\work\short_<arm>\STOP, or press Ctrl+C. Re-running the same command resumes it.
# Each arm: 2 training hours, a check every 20 minutes (unseen and train pairs vs simple_heuristics, 4,000 games each; no bot games during training), about 2 h 10 min wall.
param([ValidateSet("A", "B", "C", "A2", "AB")][string]$Arm = "A")
Set-Location (Resolve-Path "$PSScriptRoot\..\..\..")
function Run-Arm([string]$name) {
    $out = "vendor\pikapro\work\short_$name"
    New-Item -ItemType Directory -Force $out | Out-Null
    Remove-Item "$out\state.tmp" -ErrorAction SilentlyContinue
    $extra = @()
    if ($name -eq "B") { $extra = @("--augment") }
    if ($name -eq "C") { $extra = @("--augment", "--aug-keep", "1.0") }
    if ($name -eq "A2") { $extra = @("--seed", "5200000") }
    & vendor\pikapro\venv\Scripts\python.exe -I -u teamfinder\scripts\pikapro\train_doubles.py --out $out --hours 2 --hourly-every-minutes 20 --hourly-pairs 100 --heur-games 20 --no-bot @extra 2>&1 | Tee-Object -FilePath "$out\train.log" -Append
}
if ($Arm -eq "AB") { Run-Arm "A"; Run-Arm "B" } else { Run-Arm $Arm }
