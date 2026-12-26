# Starts or resumes the Takeout-only pilot (3 training hours by default). Run from the repo root:
#   powershell -NoProfile -ExecutionPolicy Bypass -File .\teamfinder\scripts\pikapro\run_takeout.ps1
# Stop (saves first): create vendor\pikapro\work\takeout\STOP, or press Ctrl+C in this window. Resume: run the same command again.
param([double]$Hours = 3)
Set-Location (Resolve-Path "$PSScriptRoot\..\..\..")
$out = "vendor\pikapro\work\takeout"
New-Item -ItemType Directory -Force $out | Out-Null
Remove-Item "$out\state.tmp" -ErrorAction SilentlyContinue
& vendor\pikapro\venv\Scripts\python.exe -I -u teamfinder\scripts\pikapro\train_takeout.py --out $out --hours $Hours 2>&1 | Tee-Object -FilePath "$out\train.log" -Append
