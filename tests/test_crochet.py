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
    assert m[:, 0].max() < 0.5 * r


def test_links_keep_their_length(work):
    st, m, ends = work
    assert np.median(m[:, 2]) < 0.08 * st.w.d           # one link by the pinned end of a stitch stays that taut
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


# ------------------------------------------------------------------------------------------- closing the ring
@pytest.fixture(scope="module")
def closed():
    st = RingWork()
    measured = []
    snap = st.snap

    def snap_and_measure():
        snap()
        measured.append(st.w.measure())

    st.snap = snap_and_measure
    for _ in range(7):                             # the lesson's ring: the starting loop and six single crochets
        st.stitch()
    a = len(st.frames)
    st.close()
    b = len(st.frames)
    st.rest(15)
    return st, np.array(measured), a, b


def _work(st, i):
    return st.frames[i]["x"][:st.E + 1]


def test_closing_starts_from_the_work_as_it_lies(closed):
    st, m, a, b = closed
    assert np.abs(_work(st, a) - _work(st, a - 1)).max() < 1e-6


def test_the_tail_pulls_the_ring_closed(closed):
    st, m, a, b = closed
    assert st.frames[a - 1]["R"] == st.R0
    R = [st.frames[i]["ring_R"] for i in range(a, b)]
    assert all(r1 <= r0 + 1e-9 for r0, r1 in zip(R, R[1:]))        # the ring only ever gets smaller
    assert R[-1] < 0.6 * st.R0


def test_closing_does_not_stretch_or_cross_the_yarn(closed):
    st, m, a, b = closed
    length = lambda i: np.linalg.norm(np.diff(_work(st, i), axis=0), axis=1)
    before, after = length(a - 1), length(len(st.frames) - 1)
    # what the ring loses the tail gains; the yarn squeezed on the inside of the ring bunches up a little
    assert abs(after.sum() - before.sum()) < 0.02 * before.sum()
    assert after.min() > 0.6 * st.w.d and after.max() < 1.3 * st.w.d
    assert m[a:, 0].max() < 0.6 * st.w.r
    assert m[a:, 1].max() < 0.5 * st.w.r


def test_closed_ring_lies_still(closed):
    st, m, a, b = closed
    for i in range(b + 1, len(st.frames)):
        assert np.abs(st.frames[i]["x"] - st.frames[i - 1]["x"]).max() < 1e-9


@pytest.mark.parametrize("stitches", [2, 4])
def test_a_ring_of_few_stitches_closes_only_as_far_as_it_can(stitches):
    st = RingWork()
    for _ in range(stitches):
        st.stitch()
    st.close()
    yy, yb, stretch = st.w.measure()
    assert st.rg.R < 0.6 * st.R0
    assert yy < 0.6 * st.w.r


# ------------------------------------------------------------------------------------------ the edited film
def test_the_cut_waits_for_the_voice_and_never_runs_backwards():
    from vengine.crochet import show
    st = RingWork()
    for _ in range(3):
        st.stitch()
    st.close(); st.rest(5)
    dur = {k: 0.07 * len(v) for k, v in show.LINES.items()}          # about how long the lines take to say
    film, voice, cuts = show.plan(st.frames, dur, stitches=2)
    starts = sorted(voice.items(), key=lambda kv: kv[1])
    for (k, at), (_, nxt) in zip(starts, starts[1:]):
        assert nxt - at >= dur[k] + 0.3, k                           # a line is never talked over by the next
    assert len(film) / show.FPS - starts[-1][1] >= dur[starts[-1][0]]
    i = [o["i"] for o in film]
    assert all(b >= a for a, b in zip(i, i[1:])) and i[-1] == len(st.frames) - 1
    assert film[-1]["done"] == 2 and film[0]["done"] == 0
