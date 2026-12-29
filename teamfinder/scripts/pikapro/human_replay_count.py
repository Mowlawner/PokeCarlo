"""Counts public Showdown replays per format by walking replay.pokemonshowdown.com/search.json back in time (51 per request, `before=<oldest upload time>`),
at one request every 2.5 s with a descriptive User-Agent. Writes one JSON line per replay (id, uploadtime, rating, players) so the counts can be re-cut.
  human_replay_count.py OUTDIR FORMAT [FORMAT ...] [--max-requests N]
Stops at the end of the format's history, at --max-requests, or when a request fails twice. A fixed time-of-run is recorded in OUTDIR/<format>.state.json."""
import json, sys, time, urllib.request, urllib.error
from pathlib import Path

UA = "pikapro-research-script (polite: 1 request per 2.5 s; contact via repo owner)"


def get(url):
    for k in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=30) as r: return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code in (429, 503): time.sleep(30 * (k + 1)); continue
            raise
        except Exception: time.sleep(5)
    return None


def main():
    out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True); args = sys.argv[2:]
    mx = 100000
    if "--max-requests" in args: i = args.index("--max-requests"); mx = int(args[i + 1]); del args[i:i + 2]
    for fmt in args:
        f = out / f"{fmt}.jsonl"; before = None; n = 0; req = 0; seen = set(); t0 = time.time()
        if f.exists():                                 # resume
            rows = [json.loads(l) for l in f.read_text(encoding="utf-8").splitlines() if l.strip()]; seen = {r["id"] for r in rows}; n = len(rows)
            before = min(r["uploadtime"] for r in rows) if rows else None
        with f.open("a", encoding="utf-8") as fh:
            while req < mx:
                url = f"https://replay.pokemonshowdown.com/search.json?format={fmt}" + (f"&before={before}" if before else "")
                d = get(url); req += 1
                if d is None: print(fmt, "request failed; stopping", flush=True); break
                if not d: break
                new = [x for x in d if x["id"] not in seen]
                for x in new:
                    seen.add(x["id"]); n += 1
                    fh.write(json.dumps({"id": x["id"], "t": x["uploadtime"], "rating": x.get("rating"), "players": x.get("players"), "private": x.get("private", 0)}) + "\n")
                fh.flush()
                nb = min(x["uploadtime"] for x in d)
                if before is not None and nb >= before and not new: break
                before = nb if before is None or nb < before else before - 1
                if req % 50 == 0: print(fmt, req, "requests", n, "replays, oldest", time.strftime("%Y-%m-%d %H:%M", time.gmtime(before)), flush=True)
                time.sleep(2.5)
        (out / f"{fmt}.state.json").write_text(json.dumps({"format": fmt, "replays": n, "requests": req, "finished": req < mx, "oldest": before, "when": time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime()), "seconds": round(time.time() - t0)}), encoding="utf-8")
        print(fmt, "done:", n, "replays,", req, "requests", flush=True)


if __name__ == "__main__":
    main()
