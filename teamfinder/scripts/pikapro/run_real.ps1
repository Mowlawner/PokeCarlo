# Starts or resumes the pikapro real run. From the repo root:  .\teamfinder\scripts\pikapro\run_real.ps1   (add -Hours 12 to raise the cap)
param([double]$Hours = 8)
Set-Location (Resolve-Path "$PSScriptRoot\..\..\..")
$out = "vendor\pikapro\work\real"
New-Item -ItemType Directory -Force $out | Out-Null
Remove-Item "$out\state.tmp" -ErrorAction SilentlyContinue
& vendor\pikapro\venv\Scripts\python.exe -I -u teamfinder\scripts\pikapro\train_real.py --out $out --hours $Hours *>> "$out\train.log"
