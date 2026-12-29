"""Resumable, polite downloader for public Showdown replays of Reg M-D Bo3 (open team sheets), highest rated first (system python or pikapro venv; stdlib only).

  human_download_regmd.py list --dir DIR [--days 14]            walk replay.pokemonshowdown.com/search.json back in time, 51 listings per request, saving id / upload time / rating / players
  human_download_regmd.py get  --dir DIR [--max 10000] [--limit N]   download the replays with the highest rating first (listing needed), skipping what is already on disk
  human_download_regmd.py status --dir DIR

Rules followed: at most ONE request every 4.0 s (a shared clock covers the listing, the downloads and retries); a descriptive User-Agent; on HTTP 429 or a server error it waits 60 s,
then 120 s, and stops after 3 failures (re-run to resume); `DIR/STOP` (an empty file) stops it after the current request; Ctrl-C is safe. Everything is resumable: the listing keeps its
cursor in DIR/list_state.json, a replay is saved only when complete (written to .tmp, then renamed), and `get` skips replays already in DIR/replays/.
A saved replay is {id, players, rating, uploadtime, set, ots, log}; `set` is the id of its best-of-3 (parsed from the `bestof` line of the log; a game without one is its own set), so that
the dataset builder can keep every game of a set on the same side of the train / held-out split (human_build_dataset.py --set-split)."""
import argparse, json, re, sys, time, urllib.error, urllib.request
from pathlib import Path

FMT = "gen9championsvgc2026regmdbo3"
UA = "pikapro-research-script (polite: 1 request per 4 s; contact via repo owner)"
GAP = 4.0
_last = [0.0]


def get_json(url, d):
    """One request, at most one per GAP seconds overall; returns parsed JSON or raises RuntimeError after 3 failed tries."""
    for wait in (0, 60, 120):
        if (d / "STOP").exists(): raise KeyboardInterrupt("STOP file")
        if wait: print(f"  waiting {wait} s before retrying", flush=True); time.sleep(wait)
        dt = time.time() - _last[0]
        if dt < GAP: time.sleep(GAP - dt)
        _last[0] = time.time()
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=45) as f:
                return json.load(f)
        except urllib.error.HTTPError as e:
            if e.code == 404: return None
            if e.code not in (429, 500, 502, 503, 504): raise
            print(f"  HTTP {e.code}", flush=True)
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
            print(f"  {type(e).__name__}: {e}", flush=True)
    raise RuntimeError("3 failed tries in a row: stopping (re-run the same command to resume)")


def cmd_list(a):
    d = Path(a.dir); d.mkdir(parents=True, exist_ok=True); st_f = d / "list_state.json"; out = d / "listing.jsonl"
    st = json.loads(st_f.read_text()) if st_f.exists() else dict(before=None, pages=0, rows=0, done=False, started=time.time())
    stop_t = st.get("stop_t") or (time.time() - a.days * 86400); st["stop_t"] = stop_t
    if st["done"]: print("listing already complete:", st); return
    seen = set(json.loads(l)["id"] for l in out.open(encoding="utf-8")) if out.exists() else set()
    while True:
        url = f"https://replay.pokemonshowdown.com/search.json?format={FMT}" + (f"&before={st['before']}" if st["before"] else "")
        page = get_json(url, d)
        if not page: st["done"] = True; st_f.write_text(json.dumps(st)); break
        new = [r for r in page if r["id"] not in seen]
        with out.open("a", encoding="utf-8") as f:
            for r in new: f.write(json.dumps(dict(id=r["id"], t=r["uploadtime"], rating=r.get("rating"), players=r.get("players"), private=r.get("private", 0))) + "\n"); seen.add(r["id"])
        st["pages"] += 1; st["rows"] += len(new); oldest = min(r["uploadtime"] for r in page); st["before"] = oldest; st["oldest"] = oldest
        st_f.write_text(json.dumps(st))
        if st["pages"] % 10 == 0: print(f"{st['pages']} pages, {st['rows']} listings, oldest {time.strftime('%Y-%m-%d %H:%M', time.gmtime(oldest))} UTC", flush=True)
        if len(page) < 51 or oldest < stop_t: st["done"] = True; st_f.write_text(json.dumps(st)); break
    print("listing done:", st)


def parse_set(log):
    m = re.search(r"game-bestof3-([a-z0-9\-]+)", log)
    return m.group(1) if m else None


def cmd_get(a):
    d = Path(a.dir); rp = d / "replays"; rp.mkdir(parents=True, exist_ok=True)
    rows = [json.loads(l) for l in (d / "listing.jsonl").open(encoding="utf-8")]
    rows = [r for r in rows if r.get("rating") and not r.get("private")]
    rows.sort(key=lambda r: (-r["rating"], -r["t"]))
    have = {p.stem for p in rp.glob("*.json")}; target = rows[: a.max]; todo = [r for r in target if r["id"] not in have]
    print(f"{len(rows)} rated listings; top {len(target)} wanted (rating >= {target[-1]['rating'] if target else '-'}); {len(have)} on disk; {len(todo)} to download", flush=True)
    n = 0
    for r in todo:
        if a.limit is not None and n >= a.limit: break
        j = get_json(f"https://replay.pokemonshowdown.com/{r['id']}.json", d)
        if j is None: print("  not found:", r["id"]); (rp / (r["id"] + ".json")).write_text(json.dumps(dict(id=r["id"], missing=True))); continue
        log = j.get("log", ""); rec = dict(id=r["id"], players=j.get("players"), rating=j.get("rating", r["rating"]), uploadtime=j.get("uploadtime", r["t"]), set=parse_set(log) or r["id"], ots="|showteam|" in log, log=log)
        tmp = rp / (r["id"] + ".tmp"); tmp.write_text(json.dumps(rec), encoding="utf-8"); tmp.replace(rp / (r["id"] + ".json")); n += 1
        if n % 50 == 0: print(f"{n} downloaded this run ({len(have) + n} total), last rating {rec['rating']}", flush=True)
    print(f"downloaded {n} this run; {len(have) + n} on disk")


def cmd_status(a):
    d = Path(a.dir); rp = d / "replays"
    st = json.loads((d / "list_state.json").read_text()) if (d / "list_state.json").exists() else {}
    files = list(rp.glob("*.json")) if rp.exists() else []; ots = sets = 0; ss = set(); rts = []
    for f in files:
        j = json.loads(f.read_text(encoding="utf-8"))
        if j.get("missing"): continue
        ots += bool(j.get("ots")); ss.add(j.get("set")); rts.append(j.get("rating") or 0)
    print("listing:", {k: st.get(k) for k in ("pages", "rows", "done", "oldest")}, "| replays on disk", len(files), "| with open team sheet", ots, "| distinct sets", len(ss), "| rating min/median", (min(rts), sorted(rts)[len(rts) // 2]) if rts else None)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); sp = ap.add_subparsers(dest="cmd", required=True)
    for n, f in (("list", cmd_list), ("get", cmd_get), ("status", cmd_status)):
        p = sp.add_parser(n); p.add_argument("--dir", required=True); p.set_defaults(f=f)
    sp.choices["list"].add_argument("--days", type=float, default=14.0)
    sp.choices["get"].add_argument("--max", type=int, default=10000); sp.choices["get"].add_argument("--limit", type=int, default=None)
    a = ap.parse_args()
    try: a.f(a)
    except KeyboardInterrupt as e: print("stopped:", e or "Ctrl-C", "(resume with the same command)")
    except RuntimeError as e: print("stopped:", e); sys.exit(2)
