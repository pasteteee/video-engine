"""vengine.toy: a whole toy, every stitch made by the hook.  Needs numba + scipy, for the shape of a toy also amikit.

A whole stitch takes about a minute: TOY_FULL=1 python -m pytest tests/test_toy.py"""
import json
import os
import pickle
import wave

import numpy as np
import pytest

pytest.importorskip("numba")
pytest.importorskip("scipy")

from vengine.toy import cell, check, hook, lesson, light, scenes, shape, single, sound, spec  # noqa: E402

TINY = dict(title='Button', rounds=['mr 6', 'inc 6 to 18'], colours={'a': '#f2b632', 'b': '#43332b'}, stripes='aba', stitches=[8, 11],
            hand=[[0, -0.8, 0.42, -0.45], [99, -0.8, 0.42, -0.45]], seconds=[[0, 0.6], [99, 0.4]], slow={'8': 2.0}, decrease=1.5,
            camera=[[0, [-0.5, 0.2, 0.8], 0.3, 40], [99, [-0.4, 0.4, 0.8], 0.5, 60]], opening={'seconds': 2.0, 'ring': 0.5},
            ending={'seconds': 3.0, 'face': 'down'})


@pytest.fixture(scope='module')
def tiny(tmp_path_factory):
    file = tmp_path_factory.mktemp('toy') / 'button.json'
    file.write_text(json.dumps(TINY))
    return spec.Toy(file)


@pytest.fixture(scope='module')
def ball(tiny):
    """The finished yarn of three rounds: 6, 12 and 18 stitches."""
    try:
        from vengine.yarn.toy import _toy  # noqa: F401
    except (ImportError, RuntimeError):
        pytest.skip('amikit is not here')
    d = shape.make(tiny.rounds)
    return shape.Ball(tiny.rounds, d['x'], d['own'], d['rad'])


def closest(P, link, skip=5):
    return light.yarn_gap(np.arange(len(P)), P, link, light.grid(P), skip)


def way_between(a, b, c, d, n=400):
    """Smallest way between two pieces of a line, measured point by point."""
    t = np.linspace(0, 1, n)[:, None]
    p, q = a + (b - a) * t, c + (d - c) * t
    return np.sqrt(((p[:, None] - q[None]) ** 2).sum(-1).min())


# ---------------------------------------------------------------- what a toy is
def test_bee_is_the_pattern_it_says():
    bee = spec.Toy('bee')
    assert bee.title == 'Little bee' and len(bee.data['stripes']) == 13
    assert bee.wool(1) == '#f2b632' and bee.wool(5) == '#43332b'
    assert np.linalg.norm(bee.hand(100)) == pytest.approx(1)
    assert np.linalg.norm(bee.supply(100) - spec.STRAND) == pytest.approx(spec.REACH)


def test_time_and_camera_are_mixed_between_the_rows(tiny):
    assert tiny.seconds(8) == 2.0                                       # an exception
    assert tiny.seconds(49.5) == pytest.approx(0.5) and tiny.seconds(49.5, 'dec') == pytest.approx(0.75)
    view, share, wide = tiny.camera(49.5)
    assert share == pytest.approx(0.4) and wide == pytest.approx(50) and np.linalg.norm(view) == pytest.approx(1)


# ---------------------------------------------------------------- measures
def test_yarn_gap_is_the_smallest_way_between_two_strands():
    rng, along = np.random.default_rng(2), np.arange(-20.0, 20.0)[:, None]
    for _ in range(8):
        a, b = (along * hook.unit(rng.normal(size=3)) + rng.normal(0, 0.1, (40, 3)) + rng.normal(0, 1.5, 3) for _ in range(2))
        P, link = np.vstack([a, b]), np.ones(80, bool)
        link[39] = link[79] = False
        d, i, j = closest(P, link)
        assert d == pytest.approx(min(way_between(*a[m:m + 2], *b[n:n + 2], 60) for m in range(39) for n in range(39)), abs=0.03)
        assert min(i, j) < 40 <= max(i, j)


def test_hook_is_the_lessons_hook_only_smaller():
    Q = hook.pose((1.0, 2.0, 3.0), (0, 0, 1.0), (0, 1.0, 0))
    P = np.array([(1.0, 2.0, 3.0 + 40), (1.0, 2.0 + 9, 3.0 + 40), (1.0, 2.0, -200.0)])
    d = hook.gaps(P, Q)
    assert d[0] < 0 < d[1] and d[2] == 99.0
    assert d[1] == pytest.approx(9 - hook.SHAFT_R, abs=0.02)


def test_check_reports_what_is_too_close():
    rows = [(5, 1.2, 0.9), (6, check.YARN / 2, 0.9), (7, 1.2, -0.3)]
    assert [p.split(':')[0] for p in check.problems(rows)] == ['picture 6', 'picture 7']


def test_the_strand_to_the_hand_lies_over_the_work():
    """Where it would go through yarn it is lifted, straight up, and its ends stay where they are."""
    x = np.c_[np.arange(80.0), np.zeros((80, 2))]
    across = np.linspace(-15, 15, 61)
    fabric = np.vstack([np.c_[np.full(61, 24 + 2.3 * k), np.full(61, 0.8), across] for k in range(4)])
    hook = np.r_[-1, 0, 0, 0, 1, 0, 0, 0, -1, -60, 0, 0.0]
    y = scenes.drape(x, 6, fabric, np.array((0, 1.0, 0)), hook)
    assert np.linalg.norm(x[:, None] - fabric, axis=2).min() < 0.9
    assert np.linalg.norm(y[:, None] - fabric, axis=2).min() > 2.2
    assert np.allclose(y[[0, -1]], x[[0, -1]]) and np.allclose(y[:, [0, 2]], x[:, [0, 2]])
    assert np.abs(np.diff(y[:, 1], 2)).max() < 0.5                                  # no sharp bend


def test_every_stitch_is_heard_and_the_drop_is_on_a_bar(tiny, tmp_path):
    row = [(None, 'begin', j, 'Magic ring', '') for j in range(60)]
    row += [(None, f's{s:03d}.pkl', j, f'Round {2 + s // 10}', '') for s in range(20) for j in range(50 if s < 2 else 6)]
    cuts = 60, len(row)
    row += [(None, 'end', j, 'Button' if j > 90 else '', '') for j in range(150)]
    E, skip = sound.events(row, cuts, 30, 0.8)
    assert len(E['ticks']) == 20 and [t[2] for t in E['ticks'][:3]] == [0, 0, 1]
    assert 0 <= skip < 1.6 and E['T_DONE'] / 1.6 == pytest.approx(round(E['T_DONE'] / 1.6))
    assert E['button'] - skip == pytest.approx((cuts[1] + 91) / 30)
    with wave.open(str(sound.make(tiny, row, cuts, 30, tmp_path / 'a.wav'))) as w:
        assert w.getnframes() / w.getframerate() == pytest.approx(len(row) / 30, abs=1e-3)


# ---------------------------------------------------------------- the finished yarn
def test_the_cell_is_one_strand_that_never_touches_itself():
    x = np.vstack([cell.single() + (-k * cell.WIDTH, 0, 0) for k in range(4)])
    step = np.linalg.norm(np.diff(x, axis=0), axis=1)
    assert step.max() < 1.6 * np.median(step)                           # one stitch goes on into the next
    link = np.ones(len(x), bool)
    link[-1] = False
    assert closest(x, link)[0] > 1.2 * shape.R_LAID


def test_the_shape_is_the_pattern(ball):
    assert len(ball.spots) == 36 and [a.kind for a in ball.spots[6:10]] == ['inc1', 'inc2', 'inc1', 'inc2']
    assert ball.spots[8].into == ball.spots[9].into == (1,)
    link = np.ones(len(ball.x), bool)
    link[-1] = False
    assert closest(ball.x, link)[0] > 1.0                               # nothing passes through anything
    far, r = np.hypot(ball.x[:, 0], ball.x[:, 2]), ball.round[np.maximum(ball.own, 0)]
    wide = [float(far[r == k].mean()) for k in (1, 2)]
    assert wide[1] > 1.1 * wide[0]


def test_every_hole_is_where_the_yarn_goes_through(ball):
    for s in range(6, 35):                                             # nothing holds the last stitch of all
        h = ball.hole(s)
        assert np.allclose(h.F.T @ h.F, np.eye(3), atol=1e-9) and np.linalg.det(h.F) > 0
        assert 0 < h.at[0] < h.at[1] < ball.first[s + 1] - ball.first[s]
        z = (ball.x[ball.first[s]:ball.first[s + 1]] - h.O) @ h.F[:, 2]
        a, b = (int(v) for v in h.at[:2])
        assert z[a - 1] < z[a + 2] and z[b - 1] > z[b + 2]              # out to the front, and back through it


def test_the_ring_is_pulled_tight(ball):
    x, ring, link = shape.tighten(ball, ball.x), slice(3, ball.first[0] - 1), np.ones(len(ball.x), bool)
    link[-1] = False

    def wide(x):
        return np.linalg.norm((x[ring] - x[ring].mean(0)) * (1, 0, 1), axis=1).mean()
    assert wide(x) < 0.75 * wide(ball.x)
    assert closest(x, link)[0] > 1.0
    assert np.abs(x - ball.x)[ball.first[18]:].max() < 1e-9             # the rest of the piece stays where it is


# ---------------------------------------------------------------- the hook at work
@pytest.fixture(scope='module')
def start(tiny, ball):
    return single.Single(tiny, ball, 9)


def test_a_stitch_begins_with_its_loop_on_the_hook(start):
    start.around('the start')                                           # raises Stuck if there is no loop round the shaft
    assert start.near > 1.0
    assert hook.gaps(start.f.x, start.f.Q).min() > 0.6                  # yarn is soft, but the hook is outside
    goal = start.goal()
    assert goal['last'] > 5 and np.linalg.norm(goal['x'][-1] - start.f.S) < 1e-9


def test_starts_do_not_depend_on_the_steps(tiny, ball, start):
    other = single.Single(tiny, ball, 9, step=0.25)
    assert np.array_equal(other.f.x, start.f.x) and np.array_equal(other.f.Q, start.f.Q)


@pytest.fixture(scope='module')
def solved(tiny, ball):
    if not os.environ.get('TOY_FULL'):
        pytest.skip('minutes; set TOY_FULL=1')
    lines = []
    got = single.solve(tiny, ball, 8, lines.append, last=9)
    assert got, '\n'.join(lines[-20:])
    return got


def test_only_the_yarn_near_the_hook_moves(ball, solved):
    first, near = solved[0], ball.hole(8).O
    x = np.stack([x[:first['i0']] for x in single.unfold(first)])
    far = np.linalg.norm(x[0] - near, axis=1) > 20
    assert far.any() and np.abs(x[:, far] - x[0, far]).max() < 1e-6
    assert max(one['off'] for one in solved) < single.HOME              # and the stitch goes home


def test_an_increase_as_a_lesson(ball, solved, tmp_path):
    from vengine.stitches import moves
    from vengine.stitches.film import Film
    run = lesson.records(ball, solved)
    moves.save_run(tmp_path / 'inc.npz', run, packed=True)
    told = lesson.steps(run)
    reel = Film(moves.load_run(tmp_path / 'inc.npz'), told)
    assert told[0].title == 'Insert the hook' and told[-1].parts[0].hint == 'increase: 2 single crochet in 1 stitch'
    for a, b in zip(told[:-1], told[1:]):
        assert a.loops[1] == b.loops[0]
    im = np.asarray(reel.picture(reel.key_pictures()[3], size=(180, 320), ss=1))
    assert im.std() > 10


def test_pictures_of_stitches_that_follow_each_other(tiny, ball, solved, tmp_path):
    from vengine.toy.picture import Light, picture
    from vengine.toy.picture import Path as Way
    wool, before, number, rows = scenes.Wool(tiny, ball), None, 0, []
    for got in solved:
        part = scenes.Part(wool, got, before)
        pictures = part.pictures()
        assert len(pictures) == round(tiny.seconds(got['stitch'], got['kind']) * scenes.FPS)
        z = dict(stitch=got['stitch'], number=number, pictures=pictures, lo=part.lo, old_m=part.old_m.astype(np.float32),
                 colour=np.vstack([wool.colour[:part.lo], part.colour]))
        file = tmp_path / f's{got["stitch"]:03d}.pkl'
        file.write_bytes(pickle.dumps(z))
        rows += check.measure(ball, file)
        before, number = part.after, number + len(pictures)
    assert not check.problems(rows)
    im = np.asarray(picture(ball, z, z['pictures'][3], Way(tiny, ball), Light(), 180, 320, 1))
    assert im.shape == (320, 180, 3) and im.std() > 10
