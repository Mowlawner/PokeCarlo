"""Tests: the sampling temperature (net2_runtime.tempered) and the teacher's target (dbl_teacher_b.targets). Run from the repo root with the pikapro venv: python -X utf8 teamfinder/scripts/pikapro/test_tempered_b.py"""
import sys, os
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent)); os.environ.setdefault("PIKAPRO_USAGE", str(Path(__file__).resolve().parents[3] / "vendor/pikapro/work/usage/doubles_md_usage.txt"))
import torch, net2_runtime as R, dbl_teacher_b as TB


def test_tempered():
    lg = torch.tensor([[2., 1., 0., -1.]]); m = torch.tensor([[True, True, True, False]]); d = torch.distributions.Categorical(logits=lg.masked_fill(~m, -1e9))
    assert R.tempered(d, m, 1.0) is d
    t = R.tempered(d, m, 0.5); p = d.probs[0, :3] ** 2; p = p / p.sum()
    assert torch.allclose(t.probs[0, :3], p, atol=1e-6) and float(t.probs[0, 3]) == 0.0          # probabilities go as p**(1/T) over the legal moves; illegal stays 0
    assert float(t.entropy()) < float(d.entropy())
    a = torch.tensor([0]); assert torch.allclose(t.log_prob(a), torch.log(t.probs[0, :1]), atol=1e-6)         # the loss's log-probability is of the tempered policy


def test_targets():
    rp = torch.softmax(torch.randn(3, 2569), 1); c = torch.tensor([[0, 5, 7, -1, -1, -1, -1, -1], [3, 2, -1, -1, -1, -1, -1, -1], [0, 1, 2, 3, 4, 5, 6, 7]]); v = torch.tensor([[.1, .5, .2] + [0] * 5, [0., .2] + [0] * 6, [0.] * 8])
    t = TB.targets(rp, c, v, 0.1); assert torch.allclose(t.sum(1), torch.ones(3), atol=1e-5)
    assert torch.allclose(t[0, [0, 5, 7]].sum(), rp[0, [0, 5, 7]].sum(), atol=1e-6)                           # the candidates keep their total mass
    assert t[0, 5] > t[0, 7] > t[0, 0]                                                                       # and are re-ordered by the search score
    mask = torch.ones(2569, dtype=torch.bool); mask[[0, 5, 7]] = False; assert torch.allclose(t[0][mask], rp[0][mask])      # everything else is the winner's own


if __name__ == "__main__":
    test_tempered(); test_targets(); print("ok")
