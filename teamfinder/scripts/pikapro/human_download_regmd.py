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
    stop_t = st.get("stop_t") or (a.until_ts if getattr(a, "until_ts", None) else time.time() - a.days * 86400); st["stop_t"] = stop_t; pages0 = st["pages"]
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
        if getattr(a, "max_pages", None) and st["pages"] - pages0 >= a.max_pages: print("page limit reached; re-run to continue"); return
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


# ---- whole best-of-3 sets for the held-out prediction test (added 2027-01-02) -------------------------------------------------------------------------------------------------------------------
OLD_END = 1798561424          # the training listing (regmd_bo3/listing.jsonl) started here (2026-12-29 16:23 UTC): newer games cannot be in it
SET_GAP = 45 * 60             # games of one set are uploaded within this many seconds of each other


def group_sets(rows):
    """listing rows -> candidate sets: the same two players, games at most SET_GAP apart, at most 3 games"""
    by = {}
    for r in rows:
        if r.get("private") or not r.get("players") or len(r["players"]) != 2: continue
        by.setdefault(tuple(sorted(r["players"])), []).append(r)
    out = []
    for pl, rs in by.items():
        rs.sort(key=lambda r: r["t"]); cur = []
        for r in rs:
            if cur and (r["t"] - cur[-1]["t"] > SET_GAP or len(cur) == 3): out.append((pl, cur)); cur = []
            cur.append(r)
        if cur: out.append((pl, cur))
    return out


def cmd_plan(a):
    """candidate sets (players + time grouping; a rematch can put one game of a neighbouring set in a group, the real set id is in each log's "Game n of a best-of-3" line and the analysis regroups by it), in priority order: (1) sets entirely after the training listing (time-disjoint), (2) older rated sets that contain none of the trained games; random inside each, seed fixed;
    at most PER_PLAYER sets per player and one set per pair of players; sets with at least one rated game (the listing shows a rating on one game of most sets), 2 or 3 games (a set of fewer games is incomplete)"""
    import random
    d = Path(a.dir); old = Path(a.old_dir); rows = {}
    for f in (d / "listing.jsonl", old / "listing.jsonl"):
        if f.exists():
            for l in f.open(encoding="utf-8"): r = json.loads(l); rows[r["id"]] = r
    trained = {p.stem for p in (old / "replays").glob("*.json")}
    sets = [(pl, g) for pl, g in group_sets(list(rows.values())) if 2 <= len(g) <= 3 and any(r.get("rating") for r in g) and not any(r["id"] in trained for r in g)]
    new = [x for x in sets if min(r["t"] for r in x[1]) > OLD_END + 3600]; older = [x for x in sets if x not in new]; rng = random.Random(a.seed); plan = []; cnt = {}; pairs = set()
    for tag, grp in (("new", new), ("older", older)):
        rng.shuffle(grp)
        for pl, g in grp:
            if pl in pairs or any(cnt.get(p, 0) >= a.per_player for p in pl): continue
            pairs.add(pl); [cnt.__setitem__(p, cnt.get(p, 0) + 1) for p in pl]; plan.append(dict(window=tag, players=list(pl), games=[r["id"] for r in g], t=min(r["t"] for r in g), ratings=[r["rating"] for r in g]))
            if len(plan) >= a.target: break
        if len(plan) >= a.target: break
    (d / "plan.json").write_text(json.dumps(plan))
    nreq = sum(len(x["games"]) for x in plan)
    print(f"{len(rows)} listings, {len(sets)} eligible sets ({len(new)} new after {time.strftime('%Y-%m-%d %H:%M', time.gmtime(OLD_END))} UTC, {len(older)} older); plan: {len(plan)} sets ({sum(x['window'] == 'new' for x in plan)} new), {nreq} replays, about {nreq * GAP / 3600:.1f} h at one request per {GAP:.0f} s")


def cmd_getsets(a):
    d = Path(a.dir); rp = d / "sets"; rp.mkdir(parents=True, exist_ok=True); plan = json.loads((d / "plan.json").read_text()); n = 0; req = 0; t0 = time.time(); done_sets = 0
    for i, s_ in enumerate(plan[: a.max_sets]):
        f = rp / f"{i:05d}.json"
        if f.exists(): done_sets += 1; continue
        games = []
        for gid in s_["games"]:
            j = get_json(f"https://replay.pokemonshowdown.com/{gid}.json", d); req += 1
            if j is None: games = None; break
            log = j.get("log", ""); games.append(dict(id=gid, players=j.get("players"), uploadtime=j.get("uploadtime"), set=parse_set(log), ots="|showteam|" in log, log=log))
        tmp = f.with_suffix(".tmp"); tmp.write_text(json.dumps(dict(index=i, window=s_["window"], players=s_["players"], listing_ratings=s_["ratings"], missing=games is None, games=games or [])), encoding="utf-8"); tmp.replace(f); n += 1
        if n % 25 == 0: print(f"{done_sets + n}/{min(len(plan), a.max_sets)} sets, {req} requests this run, {(time.time() - t0) / 3600:.2f} h", flush=True)
    print(f"downloaded {n} sets this run; {done_sets + n} of {min(len(plan), a.max_sets)} planned sets on disk")


def cmd_run(a):
    """everything in one resumable command: listing back to the end of the training listing, the plan, the sets"""
    d = Path(a.dir); d.mkdir(parents=True, exist_ok=True)
    st_f = d / "list_state.json"
    if not (st_f.exists() and json.loads(st_f.read_text()).get("done")): a.until_ts = OLD_END - 1800; a.max_pages = None; cmd_list(a)
    if not (d / "plan.json").exists(): cmd_plan(a)
    cmd_getsets(a)


def cmd_setstatus(a):
    d = Path(a.dir); st = json.loads((d / "list_state.json").read_text()) if (d / "list_state.json").exists() else {}
    plan = json.loads((d / "plan.json").read_text()) if (d / "plan.json").exists() else []; files = list((d / "sets").glob("*.json")) if (d / "sets").exists() else []
    have = sum(len(json.loads(f.read_text(encoding="utf-8"))["games"]) for f in files); need = sum(len(x["games"]) for x in plan); left = max(need - have, 0)
    print("listing:", {k: st.get(k) for k in ("pages", "rows", "done")}, "| planned sets", len(plan), "| sets on disk", len(files), "| replays on disk", have, "of", need, f"| about {left * GAP / 3600:.1f} h left at one request per {GAP:.0f} s")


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
    sp.choices["list"].add_argument("--days", type=float, default=14.0); sp.choices["list"].add_argument("--until-ts", type=float, default=None); sp.choices["list"].add_argument("--max-pages", type=int, default=None)
    for n, f in (("plan", cmd_plan), ("getsets", cmd_getsets), ("run", cmd_run), ("setstatus", cmd_setstatus)):
        p = sp.add_parser(n); p.add_argument("--dir", required=True); p.set_defaults(f=f)
        if n in ("plan", "run"): p.add_argument("--old-dir", default="vendor/pikapro/work/human/regmd_bo3"); p.add_argument("--target", type=int, default=3400); p.add_argument("--seed", type=int, default=1); p.add_argument("--per-player", type=int, default=3)
        if n in ("getsets", "run"): p.add_argument("--max-sets", type=int, default=10 ** 9)
        if n == "run": p.add_argument("--days", type=float, default=14.0)
    sp.choices["get"].add_argument("--max", type=int, default=10000); sp.choices["get"].add_argument("--limit", type=int, default=None)
    a = ap.parse_args()
    try: a.f(a)
    except KeyboardInterrupt as e: print("stopped:", e or "Ctrl-C", "(resume with the same command)")
    except RuntimeError as e: print("stopped:", e); sys.exit(2)
