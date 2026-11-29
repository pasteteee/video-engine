"""The live stitch: the fabric is free of itself, contacts push yarn out of the hook, and the lesson's self-check
(vengine.yarn.check) finds no yarn inside the hook, a hand or the fabric on the frames of the slow stitch."""
import os

import numpy as np
import pytest

from vengine.yarn import stitch as S

needs_amikit = pytest.mark.skipif(
    not os.path.isdir(os.path.join(os.environ.get('AMIKIT', '/home/user'), 'amikit')), reason='needs amikit')


def test_cap_push_moves_points_out_of_capsules():
    caps = np.array([[0.0, 0, 0, 10.0, 0, 0, 2.0]])
    X = np.array([[5.0, 0.5, 0.0], [5.0, 5.0, 0.0], [-1.0, 0.2, 0.0]])
    Y = S.cap_push(X, caps, margin=1.0)
    d, _, _ = S.cap_depth(Y, caps, 1.0)
    assert (d <= 1e-6).all() and np.allclose(Y[1], X[1])           # out of it, the far point left alone


def test_pack_parts_strands_that_share_a_place():
    t = np.linspace(-10, 10, 41)
    a = np.stack([t, np.zeros_like(t), np.zeros_like(t)], 1)
    b = np.stack([np.zeros_like(t), t, np.full_like(t, 0.4)], 1)   # crosses a, 0.4 mm over it
    X = S.pack(np.concatenate([a, a[::-1] + [0, 30, 0], b + [0, 30, 0], b]), 1.5)
    from scipy.spatial import cKDTree
    pr = cKDTree(X).query_pairs(2.0, output_type='ndarray')
    pr = pr[np.abs(pr[:, 0] - pr[:, 1]) > 12]
    assert len(pr) == 0                                            # no two strands nearer than 2 mm any more


@needs_amikit
def test_lesson_self_check_slow_stitch_start():
    from vengine.yarn.check import check
    from vengine.yarn.tutorial import Lesson
    g = Lesson('first-sc', (90, 160), ss=1, mblur=1)
    sg = next(s for s in g.segs if s.get('moves') and not s['fast'])
    rep = check(g, every=6, t0=sg['t0'] - 0.5, t1=sg['t0'] + 2.5)
    bad = rep.bad()
    for k in ('yarn-in-hand', 'fabric-in-hook', 'hook-in-hand', 'joint-range', 'bone-length', 'joint-jump'):
        assert k not in bad, rep.text()
