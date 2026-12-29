"""Statistics of the VGC-Bench Champions logs (cameronangliss/vgc-battle-logs, MIT): logs, ratings, Open Team Sheets, length, results. Any python; repo root.
  human_dataset_stats.py OUT.json FILE.json [FILE.json ...]"""
import json, sys, collections, re
from pathlib import Path
import numpy as np

res = {}
for f in sys.argv[2:]:
    d = json.load(open(f, encoding="utf-8")); name = Path(f).stem.replace("logs_", "")
    c = collections.Counter(); rat = []; turns = []; times = []
    for bid, (t, log) in d.items():
        c["logs"] += 1; times.append(int(t))
        ots = "|showteam|p1|" in log and "|showteam|p2|" in log; c["ots_both"] += ots
        m = re.search(r"\|player\|p1\|[^|]*\|[^|]*\|(\d*)", log); m2 = re.search(r"\|player\|p2\|[^|]*\|[^|]*\|(\d*)", log)
        r = [int(x.group(1)) for x in (m, m2) if x and x.group(1)]
        if r: rat.append(min(r)); c["rated"] += 1
        if re.search(r"\|rated\|", log): c["rated_line"] += 1
        tt = re.findall(r"\|turn\|(\d+)", log); turns.append(int(tt[-1]) if tt else 0)
        if "|win|" in log: c["finished"] += 1
        if "\n|tie\n" in log or log.endswith("\n|tie"): c["tie"] += 1
        if "|-mega|" in log: c["has_mega"] += 1
        if "|forfeit" in log or "forfeited" in log: c["forfeit"] += 1
        if "Commander" in log: c["commander"] += 1
    bands = collections.Counter(("unrated" if x is None else f"{min(x // 100 * 100, 1800)}+" if x >= 1800 else f"{x // 100 * 100}") for x in [None] * (c["logs"] - len(rat)) + rat)
    res[name] = dict(c) | dict(turns_mean=float(np.mean(turns)), turns_median=float(np.median(turns)), turns_lt3=int(sum(t < 3 for t in turns)), rating_bands=dict(sorted(bands.items())),
                       first=min(times), last=max(times), rating_min_of_players_median=float(np.median(rat)) if rat else None)
    print(name, json.dumps(res[name]), flush=True)
Path(sys.argv[1]).write_text(json.dumps(res, indent=1))
