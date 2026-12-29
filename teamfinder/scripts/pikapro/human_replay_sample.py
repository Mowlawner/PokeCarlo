"""Fetches a small random sample of public replay JSONs from the counted listing (1 request per 4 s, descriptive User-Agent) to see how many carry Open Team Sheets and what ratings they have.
  human_replay_sample.py LISTING.jsonl N OUT.json [--save DIR]   (any python)"""
import json, random, re, sys, time, urllib.request
from pathlib import Path
UA = "pikapro-research-script (polite: 1 request per 4 s; contact via repo owner)"
rows = [json.loads(l) for l in open(sys.argv[1], encoding="utf-8")]; n = int(sys.argv[2]); random.seed(7); pick = random.sample(rows, n)
save = Path(sys.argv[sys.argv.index("--save") + 1]) if "--save" in sys.argv else None
if save: save.mkdir(parents=True, exist_ok=True)
res = []
for r in pick:
    try:
        with urllib.request.urlopen(urllib.request.Request(f"https://replay.pokemonshowdown.com/{r['id']}.json", headers={"User-Agent": UA}), timeout=30) as f: d = json.load(f)
        log = d.get("log", ""); res.append(dict(id=r["id"], rating=r.get("rating"), ots=log.count("|showteam|") >= 2, turns=len(re.findall(r"\n\|turn\|", log)), forfeit="forfeited" in log, bytes=len(log)))
        if save: (save / f"{r['id']}.json").write_text(json.dumps({"id": r["id"], "log": log}), encoding="utf-8")
    except Exception as e: res.append(dict(id=r["id"], error=repr(e)[:100]))
    time.sleep(4)
Path(sys.argv[3]).write_text(json.dumps(res, indent=1))
ok = [x for x in res if "error" not in x]
print(len(ok), "fetched;", sum(x["ots"] for x in ok), "with OTS;", sum(x["forfeit"] for x in ok), "forfeits; median turns", sorted(x["turns"] for x in ok)[len(ok) // 2] if ok else None)
