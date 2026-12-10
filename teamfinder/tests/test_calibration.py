from teamfinder import calibration as cal
from teamfinder.benchmark import LAB_NAMES


def flat(v):
    return {n: v for n in LAB_NAMES}


def test_known_off_min_teams():
    real = flat(50)
    a = flat(50) | {"Sand": 90}
    b = flat(50) | {"Sand": 85, "Snow": 90}
    d = {"A": cal.cell_diffs(a, real), "B": cal.cell_diffs(b, real)}
    assert cal.known_off(d, min_teams=2) == {"Sand": 1}                       # Snow is off for one team only
    c = flat(50) | {"Sand": 10}
    d["C"] = cal.cell_diffs(c, real)
    assert cal.known_off(d, min_teams=2) == {}                   # opposite directions are not a systematic error


def test_a_uniform_gap_is_not_a_cell_error():
    d = {"A": cal.cell_diffs(flat(80), flat(50)), "B": cal.cell_diffs(flat(75), flat(45))}
    assert cal.known_off(d) == {}


def test_noise_is_not_off():
    assert not cal.known_off({"A": cal.cell_diffs(flat(58), flat(50)), "B": cal.cell_diffs(flat(44), flat(50))})


def test_rank_flags():
    a = flat(60) | {"Sand": 100}
    b = flat(70) | {"Sand": 0}
    rows = cal.rank_flags({"A": a, "B": b, "C": flat(65)}, {"Sand"})
    by = {r["team"]: r for r in rows}
    assert (by["C"]["rank_all"], by["C"]["rank_kept"]) == (1, 2) and (by["B"]["rank_all"], by["B"]["rank_kept"]) == (2, 1)
    big = cal.rank_flags({"A": a, "B": b, "C": flat(65), "D": flat(61), "E": flat(62)}, {"Sand"}, shift=2)
    assert any(r["flag"] for r in big)
    assert cal.rank_flags({"A": a}, set()) == []
