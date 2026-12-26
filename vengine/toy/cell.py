"""One stitch of an endless fabric: x to the right, y up (the next rounds), z to the viewer; the work goes to the left.

The way of the yarn is set by hand once (`way`), wide and loose, and drawn together until it lies as tight as in a real
fabric (`relaxed`).  The result is kept in data/cell.npy: the yarn of one single crochet, from the top of the stitch before
to its own top.  `decrease` puts two such stitches together."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import numpy as np
from scipy.interpolate import CubicSpline

from .web import Web

D = 2.3                                 # two strands side by side
WIDTH, HEIGHT = 2.1 * D, 1.9 * D        # one stitch
R, LENGTH, NODES = 0.75, 42.0, 48       # radius of the yarn, its length in one stitch, nodes
DATA = Path(__file__).parent / 'data' / 'cell.npy'


def way(p, q):
    """Places of one period, p wide and q high: from inside the top of the stitch before (at x = p) to inside the own top.
    The hole of the stitch is under the top of the round below, at x = p / 2, y = 0."""
    h, t = p / 2, D
    return np.array([
        (p - 0.15 * t, q - 1.25 * t, -0.55 * t),        # inside the neck of the stitch before, rising
        (p + 0.12 * t, q - 0.35 * t, -0.24 * t),        # up through its loop
        (p + 0.08 * t, q + 0.55 * t, -0.30 * t),
        (p - 0.55 * t, q + 0.95 * t, -0.45 * t),        # over the end of that loop, to the left: back strand of the V
        (h, q + 0.65 * t, -0.70 * t),
        (0.25 * t, q + 0.15 * t, -0.70 * t),
        (-0.62 * t, q, 0.0),                            # left end, round the strands of the next stitch
        (0.25 * t, q + 0.15 * t, 0.70 * t),
        (h, q + 0.65 * t, 0.70 * t),                    # front strand of the V
        (p - 0.55 * t, q + 0.95 * t, 0.45 * t),
        (p + 0.08 * t, q + 0.55 * t, 0.30 * t),
        (p + 0.12 * t, q - 0.35 * t, 0.24 * t),         # down through the loop again
        (p - 0.45 * t, q - 1.10 * t, 0.10 * t),         # and through the neck
        (p - 0.98 * t, q - 1.25 * t, -0.70 * t),        # out at the back
        (h + 0.45 * t, 0.25 * t, -1.20 * t),            # down the back to the hole
        (h + 0.40 * t, -0.45 * t, -0.60 * t),
        (h + 0.45 * t, -0.45 * t, 0.55 * t),            # under the V to the front
        (h + 0.60 * t, 0.25 * t, 1.25 * t),             # right leg
        (1.00 * t, q - 0.95 * t, 0.85 * t),
        (0.75 * t, q - 0.72 * t, -0.35 * t),            # round behind the strands of the next stitch
        (-0.10 * t, q - 0.62 * t, -1.05 * t),
        (-0.90 * t, q - 0.70 * t, -0.20 * t),
        (-0.60 * t, q - 0.95 * t, 0.80 * t),            # left leg, down the front
        (h - 0.55 * t, 0.25 * t, 1.25 * t),
        (h - 0.45 * t, -0.45 * t, 0.55 * t),            # under the V to the back
        (h - 0.45 * t, -0.45 * t, -0.60 * t),
        (h - 0.55 * t, 0.25 * t, -1.20 * t),            # up the back to the own top
    ])


def _even(P, n, step):
    """n nodes, evenly spaced, on the smooth curve through P that goes on with P + step; and the length of the curve."""
    k = 4
    Q = np.vstack([P[-k:] - step, P, P[:k] + step])
    t = np.r_[0, np.cumsum(np.linalg.norm(np.diff(Q, axis=0), axis=1) ** 0.5)]
    q = CubicSpline(t, Q)(np.linspace(t[k], t[k + len(P)], 3001))
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))]
    g = np.linspace(0, s[-1], n + 1)[:-1]
    return np.stack([np.interp(g, s, q[:, j]) for j in range(3)], -1), s[-1]


def relaxed(p=WIDTH, q=HEIGHT, length=LENGTH, r=R, n=NODES, wide=2.0, kb=4.0, steps=24):
    """The cell from its hand-made way: from twice the size down to the size and the length wanted."""
    step = np.array((-p * wide, 0, 0.0))
    x, _ = _even(way(p * wide, q * wide), n, step)
    x[:, 2] *= wide
    x, long = _even(x, n, step)
    w = Web(x, np.ones(n, bool), long / n, (step, np.array((0, q * wide, 0.0))), r=0.30, kb=0.4, tight=0, stop=0.4)
    w.solve(300)
    for k in range(1, steps + 1):
        f = k / steps
        size = wide + (1 - wide) * f
        T = np.array((-p * size, 0, 0.0)), np.array((0, q * size, 0.0))
        w.x = w.x * (T[0][0] / w.shifts[0][0], T[1][1] / w.shifts[1][1], 1.0)
        w.shifts, w.h, w.r = T, (long + (length - long) * f) / n, min(r, 0.30 + (r - 0.30) * min(1, f * 1.15))
        w.kb, w.tight = 0.4 + (kb - 0.4) * f, 0.95 * f
        w.layout()
        w.solve(250 if k < steps else 3000)
    return w.x


@lru_cache(maxsize=None)
def single():
    return np.load(DATA)


@lru_cache(maxsize=None)
def decrease(h=0.875):
    """Two stitches worked together: one top, and a loop out of each of two holes, the first loop over the second."""
    c, half = single() / D, WIDTH / D / 2

    def leg(k, side, low):
        X = c[k].copy()
        w = np.clip(X[:, 1] / 0.9, 0, 1)
        X[:, 0] += side * half * (1 - w * w * (3 - 2 * w))
        X[:, 1] = np.where(X[:, 1] > 0, X[:, 1] * low, X[:, 1])
        return X
    first, second = leg(slice(22, 42), 1, 1.04), leg(slice(23, 42), -1, 0.68)
    first[13:18, 2] += np.array((0.15, 0.4, 0.55, 0.45, 0.15))
    over = np.array([(1.72, 0.10, -0.90), (1.05, 0.18, -1.15), (0.50, 0.08, -0.80)])
    P = np.vstack([c[:22], first, over, second, leg(slice(42, 48), -1, 1.0), c[:2] - (2 * half, 0, 0)]) * D
    t = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1) ** 0.5)]
    e = CubicSpline(t, P)(np.linspace(0, t[-2], 4000))
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(e, axis=0), axis=1))]
    g = np.linspace(0, s[-1], int(round(s[-1] / h)) + 1)[:-1]
    return np.stack([np.interp(g, s, e[:, k]) for k in range(3)], -1)
