"""Audit of the downloaded Reg M-D replays (stdlib only; run with -X utf8).

  human_audit_regmd.py REPLAY_DIR OUT.json

Counts: files, complete (valid JSON, has a result line), broken (bad JSON / marked missing / no result / no |start|), duplicates (same id twice is impossible on disk, so: the same
two players + same upload time, or an identical log), games without an open team sheet (|showteam| lines for both sides), forfeits, rating spread, date range, set sizes."""
import json, sys, time, hashlib, collections
from pathlib import Path


def main():
    d = Path(sys.argv[1]); out = sys.argv[2]; files = sorted(d.glob("*.json")); tmp = list(d.glob("*.tmp"))
    c = collections.Counter(); ratings = []; times = []; seen_log = {}; seen_key = {}; sets = collections.Counter(); dup = []; broken = []; nosheet = []; ff = 0; turns = []
    for f in files:
        try: j = json.loads(f.read_text(encoding="utf-8"))
        except Exception as e: c["bad_json"] += 1; broken.append((f.stem, f"bad json: {e}")); continue
        if j.get("missing"): c["listed_but_404"] += 1; broken.append((f.stem, "404 on the site")); continue
        log = j.get("log", "")
        if "|start" not in log: c["no_start"] += 1; broken.append((f.stem, "no |start")); continue
        if "|win|" not in log and "|tie" not in log: c["no_result"] += 1; broken.append((f.stem, "no result line (unfinished)")); continue
        n_team = log.count("|showteam|")
        if n_team < 2: c["no_sheet"] += 1; nosheet.append(f.stem)
        h = hashlib.md5(log.encode()).hexdigest(); key = (tuple(sorted(j.get("players") or [])), j.get("uploadtime"))
        if h in seen_log: dup.append((f.stem, seen_log[h], "identical log")); c["dup_log"] += 1; continue
        if key in seen_key: dup.append((f.stem, seen_key[key], "same players and time")); c["dup_players_time"] += 1; continue
        seen_log[h] = f.stem; seen_key[key] = f.stem
        c["complete"] += 1; ratings.append(j.get("rating") or 0); times.append(j.get("uploadtime") or 0); sets[j.get("set")] += 1
        if "forfeited." in log: ff += 1
        turns.append(log.count("\n|turn|"))
    ratings.sort(); q = lambda a, p: a[min(len(a) - 1, int(p * len(a)))] if a else None
    res = dict(files=len(files), tmp_files_left=len(tmp), counts=dict(c), complete_unique=c["complete"], forfeits=ff, games_missing_sheet=len(nosheet), duplicates=len(dup), broken=len(broken),
               rating=dict(min=ratings[0], p10=q(ratings, .1), median=q(ratings, .5), p90=q(ratings, .9), max=ratings[-1], below_1200=sum(r < 1200 for r in ratings), above_1500=sum(r > 1500 for r in ratings)) if ratings else None,
               dates=dict(first=time.strftime("%Y-%m-%d %H:%M", time.gmtime(min(times))), last=time.strftime("%Y-%m-%d %H:%M", time.gmtime(max(times)))) if times else None,
               sets=dict(distinct=len(sets), games_in_biggest=max(sets.values()) if sets else 0, sets_with_2plus=sum(v > 1 for v in sets.values())),
               turns=dict(median=q(sorted(turns), .5), p10=q(sorted(turns), .1), p90=q(sorted(turns), .9)), examples=dict(broken=broken[:10], dup=dup[:10], nosheet=nosheet[:10]))
    Path(out).write_text(json.dumps(res, indent=1)); print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
