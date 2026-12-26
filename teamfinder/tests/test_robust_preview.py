"""Robust preview: deterministic, weights sum to one, prefers a bring that holds against every plausible line."""

from teamfinder.bot.greedy import GreedyPolicy


def policy(dex_md):
    return GreedyPolicy.__new__(GreedyPolicy)        # _robust_preview only needs the matrices


def test_weights_and_determinism(dex_md):
    p = policy(dex_md)
    n = m = 6
    off = [[0.5 if (i + j) % 3 == 0 else 0.1 for j in range(m)] for i in range(n)]
    dfn = [[0.4 if (i * j) % 2 else 0.2 for j in range(m)] for i in range(n)]
    matchup = [[off[i][j] - 0.7 * dfn[i][j] for j in range(m)] for i in range(n)]
    a, w = p._robust_preview(matchup, off, dfn, n, m, 4)
    b, w2 = p._robust_preview(matchup, off, dfn, n, m, 4)
    assert a == b and w == w2
    assert abs(sum(w) - 1.0) < 1e-9 and len(a) == 15


def test_worst_case_matters(dex_md):
    p = policy(dex_md)
    n = m = 6
    # our 0 and 1 beat everything of theirs except foe 5 (who is brought rarely); 2 and 3 are even and never lose badly
    off = [[0.9] * 5 + [0.0] for _ in range(2)] + [[0.4] * 6 for _ in range(4)]
    dfn = [[0.2] * 6 for _ in range(6)]
    matchup = [[off[i][j] - 0.7 * dfn[i][j] for j in range(m)] for i in range(n)]
    scores, _ = p._robust_preview(matchup, off, dfn, n, m, 4)
    best = max(scores, key=scores.get)
    assert 0 in best and 1 in best             # strong where it matters; a weaker mean would pick others
