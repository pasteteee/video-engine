"""The scripted crochet lesson: nothing in it moves unless the hook, the finger or the turning ring moves it."""
import numpy as np

from vengine.crochet import scripted as S


def _lesson():
    return S.Lesson(stitches=3)


def _ring_frame(L, t):
    P, M, st = L.yarn(t)
    return S.rz(-(1 - st["kc"]) * S.DPHI) @ P.T, st          # undo the turn of the work


def test_finished_stitches_never_move():
    L = _lesson()
    ts = np.arange(0, L.close_at, 1 / L.fps)          # until the tail is pulled to close the ring
    n_ring = len(L.ring)
    first = {}
    for t in ts:
        Q, st = _ring_frame(L, t)
        n_fixed = n_ring + (st["k"] - 1) * len(S.OWN)
        for i in range(n_fixed):
            if i in first:
                assert np.allclose(Q[:, i], first[i], atol=1e-9), (t, i)
            else:
                first[i] = Q[:, i].copy()


def test_still_while_nothing_moves():
    L = _lesson()
    sg = L.segs[0]
    keys, times = sg["keys"], sg["times"]
    j = next(i for i in range(1, len(keys)) if keys[i].pose is keys[i - 1].pose and keys[i].hold is keys[i - 1].hold)
    a, b = times[j - 1], times[j]
    P0, _, _ = L.yarn(a + 0.01)
    P1, _, _ = L.yarn(b - 0.01)
    assert np.allclose(P0, P1)


def _gap(a, b):
    """Largest distance from a point of curve a to curve b, both ways."""
    d = np.linalg.norm(a[:, None, :] - b[None, :, :], axis=2)
    return max(d.min(1).max(), d.min(0).max())


def test_no_jumps():
    """No point of the yarn moves faster than a hand would move it (6.5 mm a frame at 30 fps), and where one stitch
    hands over to the next the yarn is the same yarn."""
    L = _lesson()
    prev = None
    worst = 0.0
    for t in np.arange(0, L.duration, 1 / L.fps):
        P, M, _ = L.yarn(t)
        if prev is not None and len(prev[0]) == len(P):
            worst = max(worst, np.linalg.norm(P[:-2] - prev[0][:-2], axis=1).max())   # the last two run off screen
        elif prev is not None:
            a = S.curve(*prev)[0]; b = S.curve(P, M)[0]
            assert _gap(a, b) < 1.0, t
        prev = (P, M)
    assert worst < 6.5, worst


def test_closing_pulls_the_ring_in():
    L = _lesson()
    P0, _, _ = L.yarn(L.close_at - 0.01)
    P1, _, _ = L.yarn(L.duration - 0.01)
    n = len(L.ring)
    r0 = np.linalg.norm(P0[2:n, :2], axis=1).mean(); r1 = np.linalg.norm(P1[2:n, :2], axis=1).mean()
    assert r1 < r0 - 5.0


def test_same_input_same_film():
    a, b = _lesson(), _lesson()
    for t in (0.5, 3.3, 7.7, 12.1):
        assert np.array_equal(a.yarn(t)[0], b.yarn(t)[0])


def test_yarn_curve_is_even():
    L = _lesson()
    P, M, _ = L.yarn(6.0)
    p, s, mix = S.curve(P, M)
    seg = np.linalg.norm(np.diff(p, axis=0), axis=1)
    assert seg.max() < S.D * 1.05 and len(p) > 100
