"""vengine.crochet: the yarn is links with contacts, the hook and the hands lead it. Needs numba."""
import numpy as np
import pytest

pytest.importorskip("numba")

from vengine.crochet import rope  # noqa: E402
from vengine.crochet.ringwork import RingWork  # noqa: E402

STITCHES = 3            # the starting loop and two single crochets: every kind of move is in there


@pytest.fixture(scope="module")
def work():
    st = RingWork()
    measured = []
    snap = st.snap

    def snap_and_measure():
        snap()
        measured.append(st.w.measure())          # deepest yarn-yarn overlap, yarn-hook overlap, link stretch (mm)

    st.snap = snap_and_measure
    ends = []
    for _ in range(STITCHES):
        st.stitch()
        ends.append(len(st.frames) - 1)
    st.rest(20)
    return st, np.array(measured), ends


def _turned_back(fr):
    """The links as they lie on the work, with the turn the fingers give the work taken out."""
    a = -fr["phi0"]; c, s = np.cos(a), np.sin(a); x = fr["x"]
    return np.c_[c * x[:, 0] - s * x[:, 1], s * x[:, 0] + c * x[:, 1], x[:, 2]]


def test_yarn_at_rest_does_not_move(work):
    st, _, _ = work
    last = st.frames[-20:]
    for a, b in zip(last, last[1:]):
        assert np.abs(a["x"] - b["x"]).max() < 1e-6


def test_finished_stitches_never_move_by_themselves(work):
    """Whatever the fingers already hold only turns with the work: no creep, no jitter, in any frame."""
    st, _, _ = work
    for a, b in zip(st.frames, st.frames[1:]):
        k = min(a["E"], b["E"])
        assert np.abs(_turned_back(a)[:k] - _turned_back(b)[:k]).max() < 1e-6


def test_yarn_does_not_go_through_yarn_or_hook(work):
    st, m, ends = work
    r = st.w.r
    # between the moves the yarn only touches (a squeezed yarn gives a little: a fifth of its radius)
    for e in ends + [len(m) - 1]:
        assert m[e, 0] < 0.2 * r and m[e, 1] < 0.2 * r, (e, m[e])
    # under the hook it is pressed harder, but its middle never gets into the hook or into another yarn
    assert m[:, 1].max() < 0.5 * r
    assert m[:, 0].max() < 2 * r - 1.0
    assert (m[:, 0] > 0.5 * r).mean() < 0.03       # and such moments are a few frames


def test_links_keep_their_length(work):
    st, m, ends = work
    assert np.median(m[:, 2]) < 0.05 * st.w.d
    for e in ends + [len(m) - 1]:
        assert m[e, 2] < 0.1 * st.w.d
    assert (m[:, 2] > 0.5 * st.w.d).mean() < 0.03


def test_yarn_comes_only_from_the_hand(work):
    """Links are added and taken back at the far end of the strand, out of the picture; no link ever appears,
    disappears or jumps in the work."""
    st, _, _ = work
    far = np.asarray(st.F, float)
    for a, b in zip(st.frames, st.frames[1:]):
        n = min(len(a["x"]), len(b["x"]))
        assert np.linalg.norm(a["x"][-1] - far) < 3.0
        step = np.linalg.norm(b["x"][:n] - a["x"][:n], axis=1)
        assert step.max() < 14.0                   # mm per frame: the fastest the hook pulls a strand


def test_the_hook_never_passes_through_finished_work(work):
    st, _, _ = work
    r = st.w.r
    for fr in st.frames:
        x = fr["x"][:fr["E"]]
        sd = np.array([rope.sd_hook(p[0], p[1], p[2], fr["H"]) for p in x])
        assert r - sd.min() < 0.5 * r


def test_every_stitch_takes_the_same_yarn(work):
    st, _, ends = work
    E = [st.frames[e]["E"] for e in ends]
    assert E[0] < E[1] < E[2]
    assert abs((E[2] - E[1]) * st.w.d - 115) < 15      # one single crochet of this size: about 11.5 cm of yarn
