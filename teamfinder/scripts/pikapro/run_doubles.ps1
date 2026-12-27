# Starts or resumes the doubles pilot (Reg M-D VGC, two-stage curriculum). Run from the repo root:
#   powershell -NoProfile -ExecutionPolicy Bypass -File .\teamfinder\scripts\pikapro\run_doubles.ps1            (12 training hours by default; -Hours 6 for less)
# Stop (saves first): create vendor\pikapro\work\doubles\STOP, or press Ctrl+C in this window. Resume: run the same command again.
# Force the switch to stage 2 (normally the 80% gate decides): create vendor\pikapro\work\doubles\FORCE_STAGE2.
param([double]$Hours = 12)
Set-Location (Resolve-Path "$PSScriptRoot\..\..\..")
$out = "vendor\pikapro\work\doubles"
New-Item -ItemType Directory -Force $out | Out-Null
Remove-Item "$out\state.tmp" -ErrorAction SilentlyContinue
& vendor\pikapro\venv\Scripts\python.exe -I -u teamfinder\scripts\pikapro\train_doubles.py --out $out --hours $Hours 2>&1 | Tee-Object -FilePath "$out\train.log" -Append
