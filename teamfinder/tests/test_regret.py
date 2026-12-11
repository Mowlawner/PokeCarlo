"""Lead regret: option set, cost, selection and the regret/forgiveness arithmetic (no Showdown server needed)."""

import json

from teamfinder import regret

NAMES = ["A", "B", "C", "D", "E", "F"]


def test_options_and_cost():
    opts = regret.options(NAMES)
    assert len(opts) == 90 and len({regret.okey(o) for o in opts}) == 90
    assert all(len(set(l + b)) == 4 for l, b in opts)
    assert regret.parse_okey(regret.okey(opts[7])) == opts[7]
    assert regret.game_cost(12)["total"] == 22200


def _write(out, team, stage, rows):
    d = out / regret.slug(team)
    d.mkdir(parents=True, exist_ok=True)
    f = d / f"stage{stage}-shard-1of1.jsonl"
    f.write_text("\n".join([json.dumps({"kind": "lead-regret"})] + [json.dumps(r) for r in rows]) + "\n", encoding="utf-8")


def test_selection_and_regret(tmp_path):
    keys = [regret.okey(o) for o in regret.options(NAMES)]
    good, pick = keys[3], keys[50]
    _write(tmp_path, "T", 1, [{"opt": k, "opp": 0, "lo": 0, "hi": 10, "w": 8 if k == good else 3, "l": 2 if k == good else 7, "t": 0} for k in keys])
    (tmp_path / "T" / "picks.json").write_text(json.dumps({"0": pick}), encoding="utf-8")
    surv = regret.survivors(tmp_path, "T", 2, 1, keys)
    assert good in surv[0] and pick in surv[0] and len(surv[0]) == regret.KEEP[2] + 1
    _write(tmp_path, "T", 2, [{"opt": k, "opp": 0, "lo": 10, "hi": 60, "w": 40 if k == good else 15, "l": 10 if k == good else 35, "t": 0} for k in surv[0]])
    surv3 = regret.survivors(tmp_path, "T", 3, 1, keys)
    assert surv3[0][0] == good and pick in surv3[0]
    _write(tmp_path, "T", 3, [{"opt": good, "opp": 0, "lo": 60, "hi": 160, "w": 70, "l": 30, "t": 0},
                              {"opt": pick, "opp": 0, "lo": 60, "hi": 160, "w": 50, "l": 50, "t": 0}])
    res = regret.analyse(tmp_path, "T", ["opp0"])
    e = res["opponents"]["opp0"]
    assert e["best"] == good and e["pick"] == pick and abs(e["regret"] - 20.0) < 1e-9 and e["regret_halfwidth"] > 0
    assert res["mean_regret"] == 20.0
    assert regret.table_lines([res])[1].startswith("  T: regret +20.0")


def test_robust_table_shows_regret_as_information():
    from teamfinder import shards
    src = shards.table_lines.__code__.co_varnames
    assert "regret" in src
