"""Search islands: checkpoints survive a kill, mismatching configs are not resumed."""

from __future__ import annotations

from teamfinder import search as S


def test_checkpoint_roundtrip_and_key_mismatch(tmp_path):
    p = tmp_path / "checkpoint.pkl"
    assert S.load_checkpoint(p, "k") is None                         # no file yet
    S.save_checkpoint(p, {"key": "k", "generation": 2})
    assert S.load_checkpoint(p, "k")["generation"] == 2
    assert S.load_checkpoint(p, "other") is None                     # another config never resumes
    assert not list(tmp_path.glob("*.tmp"))


def test_a_truncated_checkpoint_is_ignored(tmp_path):
    p = tmp_path / "checkpoint.pkl"
    S.save_checkpoint(p, {"key": "k", "generation": 1})
    p.write_bytes(p.read_bytes()[:5])
    assert S.load_checkpoint(p, "k") is None


def test_key_depends_on_config():
    from teamfinder.config import RunConfig
    cfg = RunConfig(format="doubles-md")
    a, b = S.SearchConfig(seed=1), S.SearchConfig(seed=2)
    assert S.checkpoint_key(cfg, a, []) == S.checkpoint_key(cfg, S.SearchConfig(seed=1), [])
    assert S.checkpoint_key(cfg, a, []) != S.checkpoint_key(cfg, b, [])
