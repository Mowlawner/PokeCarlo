"""The Battle Lab benchmark pool: sheets, filled spreads and their provenance, lab comparison.

All offline: they read the team sheets and the stored pool JSON; no Smogon or Pikalytics requests."""

import json
from types import SimpleNamespace

import pytest

from teamfinder import benchmark as bm
from teamfinder.stats import Spread, SpeciesUsage, UsageStats
from teamfinder.teams import parse_set


@pytest.fixture(scope="module")
def stored():
    return bm.load_pool()


def test_sheets_parse_to_twelve_named_teams():
    teams = bm.parse_sheets()
    assert [t.number for t in teams] == list(range(1, 13))
    assert [t.name for t in teams] == list(bm.LAB_NAMES)
    assert [t.number for t in teams if t.status == "EXACT"] == [8, 10]
    assert all(len(t.sets_text.strip().split("\n\n")) == 6 for t in teams)


def test_stored_pool_has_twelve_legal_looking_teams(stored):
    teams, raw = stored
    assert len(teams) == 12 and raw["format"] == "gen9championsvgc2026regmc"
    for t in teams:
        assert len(t.sets) == 6
        for s in t.sets:
            assert all(v <= 32 for v in s.evs) and sum(s.evs) <= 66, (t.name, s.species, s.evs)
            assert len(s.moves) == 4 and s.nature != "Serious"


def test_exact_teams_keep_their_stat_points_and_placeholder_abilities(stored):
    teams, raw = stored
    by = {t.name: t for t in teams}
    blast = {s.species: s for s in by["Blastoise Salamence"].sets}
    assert blast["Basculegion"].evs == (13, 32, 4, 0, 3, 14)               # 13 HP / 32 Atk / 4 Def / 3 SpD / 14 Spe
    assert blast["Sneasler"].evs == (0, 32, 0, 0, 2, 32)
    assert blast["Blastoise"].ability == "Torrent" and blast["Salamence"].ability == "Intimidate"
    sun = {s.species: s for s in by["Sun TR"].sets}
    assert sun["Charizard"].ability == "Blaze" and sun["Gardevoir"].ability == "Trace"
    assert sun["Charizard"].evs == (15, 0, 18, 1, 0, 32)                    # 15 HP / 18 Def / 1 SpA / 32 Spe
    prov = {t["name"]: t["sets"] for t in raw["teams"]}
    assert all(s["spread"]["status"] == "exact" for s in prov["Sun TR"] + prov["Blastoise Salamence"])
    flagged = {(t["name"], s["species"]): s["ability"] for t in raw["teams"] for s in t["sets"] if "ability" in s}
    assert set(flagged) == {("Blastoise Salamence", "Salamence"), ("Blastoise Salamence", "Blastoise"),
                            ("Sun TR", "Charizard"), ("Sun TR", "Gardevoir")}
    assert all(v["status"] == "placeholder" for v in flagged.values())


def test_every_other_spread_is_marked_guessed_with_its_source(stored):
    teams, raw = stored
    assert bm.guessed_fields(raw) == 60                                   # 10 partial teams x 6 sets
    for t in raw["teams"]:
        for s in t["sets"]:
            sp = s["spread"]
            if t["status"] == "EXACT":
                assert sp["status"] == "exact"
                continue
            assert sp["status"] == "guessed" and sp["source"].startswith(("smogon", "pikalytics"))
            assert sp["sheet_nature"] and sp["nature_matched"] is True


def test_sheet_natures_are_never_changed_by_the_fill(stored):
    teams, raw = stored
    sheets = {t.number: t for t in bm.parse_sheets()}
    for t in raw["teams"]:
        want = [parse_set(b, scale="sp").nature for b in sheets[t["number"]].sets_text.strip().split("\n\n")]
        got = [parse_set(b, scale="sp").nature for b in t["showdown"].strip().split("\n\n")]
        assert got == want


# ---- the fill rules, on a tiny fake Smogon -------------------------------------------------------------

class FakeDex:
    def mega_forme(self, species, item):
        return {("Charizard", "Charizardite Y"): "Charizard-Mega-Y"}.get((species, item))


def _smogon(entries):
    species = {n: SpeciesUsage(n, 0.1, 1, 1.0, {}, {}, {}, spreads, {}, {}) for n, spreads in entries.items()}
    return UsageStats(SimpleNamespace(__str__=lambda s: "fake"), 1, species)


def test_fill_prefers_the_sheet_nature_then_the_forme_then_pikalytics():
    smogon = _smogon({
        "Charizard-Mega-Y": {Spread("Timid", (0, 0, 0, 32, 2, 32)): 0.3, Spread("Modest", (2, 0, 0, 32, 0, 32)): 0.2},
        "Rillaboom": {Spread("Adamant", (2, 32, 0, 0, 0, 32)): 0.4},
    })
    evs, prov = bm._spread_for("Charizard-Mega-Y", "Charizard", "Modest", smogon, None, "fake")
    assert evs == (2, 0, 0, 32, 0, 32) and prov["nature_matched"] and prov["status"] == "guessed"   # not the top spread
    evs, prov = bm._spread_for("Rillaboom", "Rillaboom", "Careful", smogon, None, "fake")
    assert evs == (2, 32, 0, 0, 0, 32) and prov["nature_matched"] is False and prov["source_nature"] == "Adamant"
    page = SimpleNamespace(top_spread=("Timid", (0, 0, 0, 32, 2, 32), 0.2))
    evs, prov = bm._spread_for("Heatran", "Heatran", "Timid", smogon, page, "fake")               # Smogon has none
    assert evs == (0, 0, 0, 32, 2, 32) and prov["source"].startswith("pikalytics")
    evs, prov = bm._spread_for("Heatran", "Heatran", "Timid", smogon, None, "fake")
    assert evs is None and prov["status"] == "guessed" and prov["source"] is None


# ---- comparison with the lab ---------------------------------------------------------------------------

def test_lab_reference_matches_the_users_numbers():
    ref = bm.lab_reference("Search/Top 1")
    assert ref["overall"] == 30.9
    assert sum(ref["by_opponent"].values()) / 12 == pytest.approx(30.9, abs=0.05)   # the lab overall is the mean
    assert bm.lab_reference("Fixtures/Sand") is None
    assert ref["by_opponent"]["Blastoise Salamence"] == 4 and ref["by_opponent"]["Volcarona Glimmora"] == 81


def test_lab_table_gap_and_rank_correlation():
    ref = bm.lab_reference("Search/Top 1")
    perfect = {n: v / 100 for n, v in ref["by_opponent"].items()}
    _, s = bm.lab_table("x", perfect, ref)
    assert s["gap"] == pytest.approx(0.0, abs=0.1) and s["spearman"] == pytest.approx(1.0) and s["mae"] < 0.1
    inflated = {n: min(1.0, v / 100 + 0.2) for n, v in ref["by_opponent"].items()}
    lines, s2 = bm.lab_table("x", inflated, ref)
    assert s2["gap"] > 10 and s2["spearman"] > 0.9                         # too optimistic, same ranking
    flipped = {n: 1 - v / 100 for n, v in ref["by_opponent"].items()}
    assert bm.lab_table("x", flipped, ref)[1]["spearman"] < -0.9
    assert any("OVERALL" in ln for ln in lines) and len(lines) >= 14


def test_pool_json_roundtrips_through_the_team_parser(stored, tmp_path):
    teams, raw = stored
    path = tmp_path / "pool.json"
    path.write_text(json.dumps(raw), encoding="utf-8")
    again, raw2 = bm.load_pool(path)
    assert [t.key() for t in again] == [t.key() for t in teams] and raw2 == raw


# ---- real practice games ------------------------------------------------------------------------------

def test_practice_file_has_the_blastoise_record():
    recs = bm.load_practice()
    mine = [r for r in recs if r["team"] == "Search/Top 1" and r["opponent"] == "Blastoise Salamence"]
    assert mine and (mine[0]["wins"], mine[0]["losses"]) == (0, 3)
    assert mine[0]["opponent"] in bm.LAB_NAMES


def test_practice_check_flags_an_optimistic_bot_and_scores_likelihood():
    rec = [{"team": "T", "opponent": "Sand", "wins": 0, "losses": 3}]
    hi = bm.practice_check("T", {"Sand": 0.80}, rec)[0]
    lo = bm.practice_check("T", {"Sand": 0.10}, rec)[0]
    assert hi["verdict"] == "bot too optimistic" and lo["verdict"] == "consistent"
    assert lo["loglik"] > hi["loglik"]                               # the likelier bot explains 0-3 better
    assert bm.practice_check("Other", {"Sand": 0.5}, rec) == []      # records belong to their team
    assert hi["p_this_bad"] == pytest.approx(0.2 ** 3)


def test_robust_score_is_mean_and_min_across_opponent_policies():
    cells = {("greedy", "greedy"): 60.0, ("greedy", "search-d1"): 40.0,
             ("search-d1", "greedy"): 70.0, ("search-d1", "search-d1"): 50.0}
    r = bm.robust_scores(cells)
    assert r["greedy"] == {"mean": 50.0, "min": 40.0, "worst_vs": "search-d1"}
    assert r["search-d1"]["min"] == 50.0 and r["all"] == {"mean": 55.0, "min": 40.0}
    assert "greedy" in "\n".join(bm.matrix_lines(["greedy", "search-d1"], ["greedy", "search-d1"], cells))


def test_sheets_change_flags_only_moves_beyond_noise():
    open_ = {n: 0.5 for n in bm.LAB_NAMES}
    closed = dict(open_)
    closed["Blastoise Salamence"] = 0.8               # +30 points at 100 games: far outside 2 standard errors
    closed["Sand"] = 0.55                             # +5: noise
    c = bm.sheets_change(open_, closed, games=100)
    assert [n for n, _ in c["moved"]] == ["Blastoise Salamence"]
    assert c["overall"] == pytest.approx(30.0 / 12 + 5.0 / 12)


def test_games_needed_for_a_five_point_interval():
    assert bm.games_for_halfwidth(0.5, 0.05) == 385
    assert bm.games_for_halfwidth(0.1, 0.05) < 140
    assert abs(bm.halfwidth(200, 400) - 0.048) < 0.002


def test_paired_difference_cancels_the_spread_between_opponents():
    a = {f"o{i}": (w, 400) for i, w in enumerate([40, 200, 360, 120, 300, 80])}
    b = {n: (w + 20, 400) for n, (w, _) in a.items()}      # B is 5 points better against every opponent
    r = bm.paired_by_opponent(b, a)
    assert abs(r["mean"] - 0.05) < 1e-9 and r["ci"][0] > 0.04 and r["ci"][1] < 0.06
    assert bm.paired_by_opponent(a, a)["mean"] == 0
