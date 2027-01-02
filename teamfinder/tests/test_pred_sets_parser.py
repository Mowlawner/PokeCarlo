"""The real-winner prediction test's set-id parser, on a REAL Reg M-D best-of-three (three downloaded replay logs of one set, tests/data/bo3_real_set.json).
The first version of the parser expected `Game 3 of <a ...>` but the real log says `Game 3</strong> of <a ...>`, so every set was dropped and only single-game checks had been run."""
import json, sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "pikapro"))
pytest.importorskip("pred_sets", reason="needs the cached dex (teamfinder/data/cache)") if not list((Path(__file__).resolve().parents[1] / "data" / "cache").glob("dex-gen9championsvgc2026regmd-*.json")) else None
import pred_sets as P

FIX = Path(__file__).parent / "data" / "bo3_real_set.json"
SID = "gen9championsvgc2026regmdbo3-2734888837"


def test_real_log_has_the_markup_the_parser_must_read():
    logs = [g["log"] for g in json.loads(FIX.read_text(encoding="utf-8"))["games"]]
    assert all("|uhtml|bestof|" in l and "</strong> of <a href=\"/game-bestof3-" in l for l in logs)


def test_read_game_gets_set_id_and_game_number():
    games = json.loads(FIX.read_text(encoding="utf-8"))["games"]
    got = [P.read_game(g["log"]) for g in games]
    assert [r["sid"] for r in got] == [SID] * 3
    assert [r["gn"] for r in got] == [1, 2, 3]
    assert all(len(r["sheets"]) == 2 and all(len(t) == 6 for t in r["sheets"].values()) and r["turn"] >= 3 for r in got)
    assert [r["winner"] for r in got] == ["stonesoup24", "PressWideGuard404", "stonesoup24"]


def test_real_set_survives_regrouping_and_the_filters(tmp_path):
    d = tmp_path / "sets"; d.mkdir(); (d / "00000.json").write_text(FIX.read_text(encoding="utf-8"), encoding="utf-8")
    raw, drop = P.sets_from_dir(d)
    assert drop == {} and len(raw) == 1 and raw[0]["id"] == SID and len(raw[0]["games"]) == 3
    assert raw[0]["wins"] == {"PressWideGuard404": 1, "stonesoup24": 2}
    recs, drop = P.build(raw, {}, caps=True)
    assert len(recs) == 1 and recs[0]["n_games"] == 3 and {recs[0]["X"], recs[0]["Y"]} == {"PressWideGuard404", "stonesoup24"}
    assert recs[0]["x_won"] == int(recs[0]["X"] == "stonesoup24") and recs[0]["rx"] and recs[0]["ry"]


def test_two_of_three_games_from_different_files_are_regrouped_by_set_id(tmp_path):
    games = json.loads(FIX.read_text(encoding="utf-8"))["games"]; d = tmp_path / "sets"; d.mkdir()
    (d / "0.json").write_text(json.dumps(dict(window="new", games=games[:1])), encoding="utf-8"); (d / "1.json").write_text(json.dumps(dict(window="old", games=games[1:])), encoding="utf-8")
    raw, drop = P.sets_from_dir(d)
    assert len(raw) == 1 and len(raw[0]["games"]) == 3 and drop == {}
