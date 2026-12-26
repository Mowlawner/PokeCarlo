"""Health + hourly-curve tables of a train_real.py run. python analyze_run.py <run dir>"""
import json, re, sys
from pathlib import Path
d = Path(sys.argv[1]); raw = (d / "train.log").read_bytes()
txt = raw.decode("utf-16") if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else raw.decode("utf-8", "replace")
lines = [l for l in txt.splitlines() if l.strip()]
print("log lines", len(lines))
for pat in ("RESUMED", "Traceback", "Error", "error", "nan", "non-finite", "stopped", "start:"):
    hits = [l for l in lines if pat in l]
    print(f"{pat!r}: {len(hits)}", *(h[:150] for h in hits[:6]), sep="\n   ")
ups = [(int(m.group(1)), float(m.group(2)), int(m.group(3))) for l in lines if (m := re.search(r"update\s+(\d+) train\s+([\d.]+) min \| win [\d.]+ \((\d+) eps", l))]
games = sum(e for _, _, e in ups)
last = ups[-1]
print("last update", last, "| games in 10-update windows summed (each window = 10 updates):", games, "-> approx total games", games)
