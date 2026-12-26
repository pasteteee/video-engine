"""vengine.stitches: a stitch step by step, with yarn that only the hook can move.  Needs numba + scipy.

The whole lesson takes about five minutes to solve and check: STITCHES_FULL=1 python -m pytest tests/test_stitches.py"""
import os

import numpy as np
import pytest

pytest.importorskip("numba")
pytest.importorskip("scipy")

from vengine.stitches import check, film, hook, lesson, look, moves, yarn  # noqa: E402

FIRST_LOOP = tuple(s for s in lesson.STEPS[:4])


@pytest.fixture(scope="module")
def hand():
    """The first four steps of the lesson: into the ring, yarn over, pull up a loop, onto the shaft."""
    return lesson._first_loop(lesson.ring(), None)


@pytest.fixture(scope="module")
def reel(hand):
    return film.Film(hand.records, FIRST_LOOP)


# ---------------------------------------------------------------- the hook
def test_hook_distance_has_no_steps_and_never_overstates():
    """Along any line the distance changes by no more than the way gone: rays and yarn cannot jump into the hook."""
    rng = np.random.default_rng(3)
    for _ in range(200):
        p = np.array((rng.uniform(-2, 25), *rng.uniform(-5, 5, 2)))
        u = hook.unit(rng.normal(size=3))
        d = np.array([hook.sd_local(*(p + u * s)) for s in np.linspace(0, 4, 401)])
        assert np.abs(np.diff(d)).max() <= 0.01 * 1.35


def test_closed_throat_is_a_smooth_rod():
    for X in (6.5, 9.0, 14.0, 40.0):
        for a in np.linspace(0, 2 * np.pi, 12):
            d = hook.sd_local(X, 4 * np.cos(a), 4 * np.sin(a), hook.ROD)
            assert d == pytest.approx(4 - hook.SHAFT_R, abs=1e-9)


# ---------------------------------------------------------------- the yarn
def test_energy_gradient_matches_differences(hand):
    """All terms at once: a strand in the throat, a loop round the hook, friction, drag, the pull of the hand."""
    rec = next(r for r in hand.records if r.move == 'raise1')
    y = lesson.ring()
    n, rng = len(rec.x), np.random.default_rng(1)
    x = rec.x.astype(float)
    x[rec.i0:] += rng.normal(0, 0.01, (n - rec.i0, 3))
    p = dict(y.p, weight=0.004)
    args = dict(rest=np.full(n - 1, p['h']), i0=rec.i0, Q=rec.Q, hook_on=True, S=rec.S, down=y.down,
                anchor=x + rng.normal(0, 0.05, (n, 3)),
                fc=np.full((n, 2), 0.05), tg=yarn.tangents(x), fill=np.zeros(n),
                seat=np.array([12.0, rec.i0 + 6.0, 2.0, *hook.SEAT, 2.0]), before=x + rng.normal(0, 0.05, (n, 3)),
                near=np.ones(n), drag=0.3,
                **{k: p[k] for k in ('r', 'h', 'tight', 'weight', 'ks', 'kb', 'kc', 'kh', 'delta', 'T')})
    m = 3 * (n - rec.i0)
    H, g = np.zeros((m, m)), np.zeros(m)

    def E(z, want=0):
        return yarn.energy(z, H=H, g=g, want=want, **args)
    assert E(x, 1) < 1e29
    slope = g.copy()
    assert np.linalg.eigvalsh(H + H.T).min() > -1e-6                  # Newton always goes down
    for k in rng.choice(m, 60, replace=False):
        e = np.zeros((n, 3))
        e[rec.i0 + k // 3, k % 3] = 1e-5
        assert (E(x + e) - E(x - e)) / 2e-5 == pytest.approx(slope[k], abs=2e-3 + 2e-3 * abs(slope[k]))


def test_yarn_stands_still_while_the_hook_rests(hand):
    import copy
    y = copy.deepcopy(hand.yarn)
    before = y.x.copy()
    for _ in range(20):
        assert y.step(y.Q.copy())
    near = np.linalg.norm(before, axis=1) < 26
    assert np.linalg.norm(y.x[:len(before)] - before, axis=1)[near].max() < 0.05


def test_finished_yarn_never_moves(hand):
    first = hand.records[0]
    for r in hand.records:
        assert np.array_equal(r.x[:r.i0], first.x[:first.i0])


def test_an_impossible_move_is_refused(hand):
    """The caught strand is held fast behind the hook: there is no way on without stretching it or going through it."""
    import copy
    h = copy.deepcopy(hand)
    y = h.yarn
    y.p['T'] = 80.0
    y._feed = lambda: None
    h.hold(40.0, 40.0)
    with pytest.raises(moves.Stuck):
        h.go('pull', [hook.moved(y.Q, 80 * y.Q[:3])])


# ---------------------------------------------------------------- the picture and the film
def test_nothing_passes_through_anything(reel):
    worst = check.measure(reel, range(0, len(reel), 2))
    assert check.problems(worst) == []


def test_check_sees_a_hook_inside_the_yarn(hand):
    """The check is worth something only if it finds the mistake: the same run with the hook pushed 0.5 mm sideways."""
    bad = film.Film([r._replace(Q=hook.moved(r.Q, 0.5 * r.Q[6:9])) for r in hand.records], FIRST_LOOP)
    found = check.problems(check.measure(bad, range(len(bad) // 3, len(bad), 3)))
    assert any(p.startswith(('hook', 'thin')) for p in found)


def test_scene_only_changes_while_the_hook_moves(reel):
    for a, b in zip(reel.frames[:-1], reel.frames[1:]):
        assert a['i'] <= b['i']
        if b['kind'] != 'move':
            assert a['i'] == b['i'], b['kind']
    kinds = {fr['kind'] for fr in reel.frames}
    assert kinds == {'rest', 'camera', 'arrow', 'move', 'hold', 'end'}


def test_the_tail_hangs_and_open_yarn_comes_to_rest(reel):
    """The clock adds weight and inertia, but nothing swings on by itself: a moment after the hook all is still again."""
    first, last = (np.asarray(reel.drawn(n)[0], float) for n in (0, len(reel) - 1))
    root = int(np.argmax(np.linalg.norm(first, axis=1) < lesson.RING_R + 2))
    assert first[0, 1] < first[root, 1] - 15                           # its end is far below the place where it leaves the ring
    lag = [np.linalg.norm(np.asarray(reel.drawn(n)[0], float) - reel.drawn(n + 1)[0][:len(reel.drawn(n)[0])], axis=1).max()
           for n in range(len(reel) - 20, len(reel) - 1)]
    assert max(lag) < 0.01
    assert np.abs(last[:20] - first[:20]).max() < 1e-3                 # the work was never turned: the tail never swung


def test_steps_name_moves_that_exist_and_count_loops():
    loops = [s.loops for s in lesson.STEPS]
    assert all(a[1] == b[0] for a, b in zip(loops[:-1], loops[1:]))
    assert loops[-1][1] == 1
    with pytest.raises(ValueError):
        film.Film([moves.Record('yo1 near', np.eye(3), np.zeros(12), np.zeros(3), 1, 0.0, np.eye(3, 4))] * 2)


def test_picture_shows_the_yarn_over_the_hook(reel):
    n = next(i for i, fr in enumerate(reel.frames) if fr['kind'] == 'hold' and fr['step'] == 3 and fr['part'] == 1)
    im = np.asarray(reel.picture(n, (216, 384), 2), float)
    assert im.shape == (384, 216, 3)
    red = (im[..., 0] > 150) & (im[..., 1] < 110)
    blue = (im[..., 2] > im[..., 0] + 25) & (im[..., 2] > 120)
    assert red.mean() > 0.01 and blue.mean() > 0.01
    assert np.array_equal(im, np.asarray(reel.picture(n, (216, 384), 2), float))


def test_yarn_is_drawn_no_thicker_than_there_is_room(hand):
    r = hand.records[-1]
    P = np.asarray(r.x, float)
    a = look.squeeze(P, r.Q)
    assert 0.4 < a.min() <= a.max() <= 1.0 + 1e-9


@pytest.mark.parametrize('packed', (False, True))
def test_run_is_saved_and_read_back(hand, tmp_path, packed):
    moves.save_run(tmp_path / 'run.npz', hand.records[::50], packed)
    back = moves.load_run(tmp_path / 'run.npz')
    assert len(back) == len(hand.records[::50])
    for a, b in zip(hand.records[::50], back):
        assert a.move == b.move and a.i0 == b.i0 and a.path == b.path
        assert np.array_equal(a.x, b.x) and np.array_equal(a.Q, b.Q) and np.array_equal(a.W, b.W)


@pytest.mark.skipif(not os.environ.get('STITCHES_FULL'), reason='five minutes; set STITCHES_FULL=1')
def test_the_whole_lesson():
    hand = lesson.single_crochet()
    assert check.problems(check.measure(film.Film(hand.records))) == []
