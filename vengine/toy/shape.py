"""The finished toy as yarn: rounds of the pattern -> stitches on the surface of the stuffed piece -> every strand in balance.

The piece stands on its first round: the axis is y, later rounds are higher, the outside is away from the axis, and seen
from outside the work goes to the left.  `Ball` is what the other stages work with: the nodes of the yarn in the order of
work, the stitch that every node belongs to, and the hole of every stitch."""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from scipy.interpolate import CubicSpline, make_smoothing_spline

from . import cell
from .light import grid, room_at
from .web import Web

D = cell.D
STITCH_MM = 4.0                                     # a stitch of the toy is so wide
SCALE = cell.WIDTH / STITCH_MM                      # mm -> units of the cell
R_LAID = 0.70                                       # radius of the yarn where strands press on each other, units of the cell
R_YARN = 1.15                                       # the same in units of the solver
UP = R_YARN / R_LAID                                # units of the cell -> units of the solver
UNIT = SCALE * UP                                   # units of the solver in one mm of the toy
RING_IN = 2.5                                       # radius at which the first round starts
LENGTH = dict(sc=42.0, inc1=40.0, inc2=40.0, dec=56.0)      # yarn in one stitch
LENGTH_FIRST, LESS_AT_THE_END = 34.0, 4.0


class Surface:
    """The surface of the stuffed piece: t counts the rounds, th goes round the axis."""

    def __init__(self, rounds):
        from ..yarn.toy import _toy
        toy, _ = _toy(dict(name='ball', title='Ball', subject='ball',
                           yarn=dict(weight='DK', hook_mm=2.5, stitch_mm=STITCH_MM, round_mm=3.6, thickness_mm=1.9),
                           colours=dict(a='#f0b45a'), assembly=[dict(part='body', axis=[0, 1, 0])],
                           parts=[dict(id='body', name_ru='тело', name_en='body', rounds=list(rounds), colour='a',
                                       stuff='firm')]))
        piece = toy.inst['body'].p
        self.rounds, self.end = piece.rounds, piece.M
        t = np.linspace(0, self.end, 1201)[::25]
        self.r = CubicSpline(t, [float(piece.r_t(v)) * SCALE for v in t])
        self.y = CubicSpline(t, [float(piece.z_t(v)) * SCALE for v in t])

    def __call__(self, t, th):
        """Points of the surface and the directions out of it."""
        r, y, dr, dy = self.r(t), self.y(t), self.r(t, 1), self.y(t, 1)
        k = np.hypot(dr, dy)
        out = np.stack([-dy / k * np.sin(th), -dr / k, dy / k * np.cos(th)], -1)
        return np.stack([-r * np.sin(th), y, r * np.cos(th)], -1), out


@dataclass
class Spot:
    """Where a stitch sits: kind (sc, inc1, inc2, dec), round, place in the round, and the stitches it is worked into.
    top, foot: how many rounds up its top and its hole are; at, at_foot: their angles; w, w_foot: how wide they are;
    rise, rise_foot: how much they climb over that width, because the work is a spiral; squeeze: both halves of an increase
    share one hole."""
    kind: str
    round: int
    k: int
    n: int
    into: tuple = ()
    top: float = 0.0
    foot: float = 0.0
    at: float = 0.0
    at_foot: float = 0.0
    w: float = 0.0
    w_foot: float = 0.0
    rise: float = 0.0
    rise_foot: float = 0.0
    squeeze: float = 1.0


def spots(rounds, start):
    """All stitches in the order of work.  start: where the first round comes out of the ring."""
    out, first = [], {}
    for i, rd in enumerate(rounds, 1):
        first[i], j, k = len(out), 0, 0
        for op in rd.ops:
            for half in range(2 if op == 'inc' else 1):
                a = Spot('sc' if op == 'sc' or i == 1 else f'inc{half + 1}' if op == 'inc' else op, i, k, rd.n)
                a.w = 2 * math.pi / rd.n
                a.at, a.top, a.rise = a.w * (k + 0.5), i - 0.5 + (k + 0.5) / rd.n, 1.0 / rd.n
                if i == 1:
                    a.at_foot, a.w_foot, a.foot = a.at, a.w, start
                    a.top, a.rise = 1.0 + 0.55 * ((k + 0.5) / rd.n - 0.5), 0.55 / rd.n
                else:
                    a.into = tuple(first[i - 1] + j + v for v in range(2 if op == 'dec' else 1))
                    below = [out[v] for v in a.into]
                    a.at_foot, a.foot = np.mean([v.at for v in below]), np.mean([v.top for v in below])
                    a.w_foot, a.rise_foot = below[0].w, below[0].rise
                    if op == 'inc':
                        a.at_foot += (-0.21, 0.07)[half] * a.w_foot
                        a.squeeze = 0.5
                out.append(a)
                k += 1
            j += 2 if op == 'dec' else 1
    return out


def _step(v):
    v = np.clip(v, 0, 1)
    return v * v * (3 - 2 * v)


class Layout:
    """The cell of the endless fabric, laid on the surface stitch by stitch."""

    def __init__(self, rounds):
        self.surface = Surface(rounds)
        t = np.linspace(0, 1, 400)
        self.start = float(np.interp(RING_IN, self.surface.r(t), t))
        self.spots = spots(self.surface.rounds, self.start)

    def place(self, a, X):
        """Points X of the cell (n x 3) as points of the stitch a."""
        u, y = (X[:, 0] - cell.WIDTH / 2) / cell.WIDTH, X[:, 1] / cell.HEIGHT
        w = np.clip(y, 0, 1)
        th = (1 - w) * (a.at_foot - u * a.squeeze * a.w_foot) + w * (a.at - u * a.w)
        t = (1 - y) * (a.foot - u * a.squeeze * a.rise_foot) + y * (a.top - u * a.rise)
        P, out = self.surface(np.clip(t, 0.02, self.surface.end - 0.02), th)
        return P + X[:, 2:3] * out

    def yarn(self):
        """Nodes of the whole yarn and the stitch each belongs to (-1: the tail and the ring)."""
        out, own = [], []
        for s, a in enumerate(self.spots):
            X = cell.decrease() if a.kind == 'dec' else cell.single()
            early = np.arange(len(X)) < 23                              # the part inside the top of the stitch before
            if s == 0:                                                  # the first loop comes out of a chain behind the ring
                X = X.copy()
                e = np.clip((X[:, 0] / D - 1.4) / 0.7, 0, 1) * early
                X[:, 0] -= 0.25 * D * e
                X[:, 2] -= 0.9 * D * e
            P = self.place(a, X)
            if s > 0:                                                   # there it lies as the stitch before does
                f = (_step((X[:, 0] / cell.WIDTH - 0.6) / 0.3) * _step(X[:, 1] / (0.6 * D)) * early)[:, None]
                P = (1 - f) * P + f * self.place(self.spots[s - 1], X - (cell.WIDTH, 0, 0))
            out.append(P)
            own.append(np.full(len(P), s))
        x = np.vstack(out)
        ring = self._ring(x[:2])
        return np.vstack([ring, x]), np.r_[np.full(len(ring), -1), np.concatenate(own)]

    def _ring(self, on, h=0.875):
        """The tail, once round the ring, and up behind it to the first stitch."""
        g = np.linspace(0.0, 1.0, 60)
        t = self.start + 0.42 * D / cell.HEIGHT * (1.0 - self.start)
        P, N = self.surface(np.full(60, t), 2 * math.pi * (0.02 + 0.94 * g))
        deep = np.clip((g - 0.9) / 0.1, 0, 1) + np.clip((0.08 - g) / 0.08, 0, 1)
        P = P + N * (0.06 * D - 0.9 * D * deep)[:, None]
        P0, N0 = self.surface(np.array([t]), np.array([0.0]))
        tail = np.array([P0[0] - 9 * N0[0] + (1.0, 0, 0), P0[0] - 5 * N0[0] + (0.5, 0, 0)])
        C = np.vstack([tail, P[::4], on])
        s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(C, axis=0), axis=1) ** 0.5)]
        e = CubicSpline(s, C)(np.linspace(0, s[-2], 2000))
        way = np.r_[0, np.cumsum(np.linalg.norm(np.diff(e, axis=0), axis=1))]
        k = np.linspace(0, way[-1], int(round(way[-1] / h)) + 1)[:-1]
        return np.stack([np.interp(k, way, e[:, c]) for c in range(3)], -1)


# ---------------------------------------------------------------- every strand in balance
def relax(x, h, r1=R_LAID, turns=150, grow=1.18, log=None):
    """The laid yarn grows from a thread to its thickness; strands push each other aside and never pass each other.  With fewer
    turns or bigger steps they would not have the time to get out of each other's way."""
    n, k = len(x), 0
    link = np.r_[np.ones(n - 1, bool), False]
    laid = np.r_[np.linalg.norm(np.diff(x, axis=0), axis=1), 0.8]
    r = 0.02
    w = Web(x, link, laid, r=r, kb=0.5, tight=0.0, stop=0.5, ka=0.02)
    while True:
        f = r / r1
        g = min(1, f * 1.1)
        w.r, w.kb, w.tight = r, 0.5 + 3.5 * f, 0.95 * r1 / 0.75 * f if f > 0.4 else 0.0
        w.h, w.kc, w.ks, w.stop = laid * (1 - g) + h * g, (r1 / r) ** 1.3, 30 + 270 * g, 0.35 + 0.05 * f
        w.layout()
        w.solve(turns if r < r1 else 700, most=0.06)
        k += 1
        if log:
            log(f'{k:3d} radius {r:.3f} of {r1}, closest strands {w.low:.3f}, {w.turns} turns')
        if r >= r1 or k > 90:
            return w.x
        room = 0.97 * w.low / (2 * (0.35 + 0.05 * min(1, f * grow)))
        r = min(r1, r * grow, max(1.02 * r, room))


def refine(x, own, spacing=1 / UP):
    """Evenly spaced nodes in every stitch, about `spacing` apart."""
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(x, axis=0), axis=1))]
    f, out, owner = CubicSpline(s, x), [], []
    for q in np.unique(own):
        k = np.nonzero(own == q)[0]
        a, b = s[k[0]], s[min(k[-1] + 1, len(s) - 1)]
        n = max(4, int(round((b - a) / spacing)))
        out.append(f(np.linspace(a, b, n + 1)[:-1]))
        owner.append(np.full(n, q))
    return np.vstack(out), np.concatenate(owner)


def _fine(x, h=None, **more):
    h = np.r_[np.linalg.norm(np.diff(x, axis=0), axis=1), 0.6] if h is None else h
    return Web(x, np.r_[np.ones(len(x) - 1, bool), False], h, r=R_LAID, tight=0.80, stop=0.36, **more)


def make(rounds, log=None):
    """The yarn of the finished piece in units of the solver: nodes, the stitch of every node, the radius it has room for."""
    lay = Layout(rounds)
    x, own = lay.yarn()
    last = lay.spots[-1].round
    count = np.bincount(own[own >= 0])
    h = np.array([(LENGTH_FIRST if a.round == 1 else LENGTH[a.kind] - LESS_AT_THE_END * (a.round == last)) / count[s]
                  for s, a in enumerate(lay.spots)])
    x = relax(x, np.where(own < 0, 0.72, h[np.maximum(own, 0)]), log=log)
    x, own = refine(x, own)
    x = _fine(x, ka=0.01).solve(400, most=0.05).x
    link, room = np.r_[np.ones(len(x) - 1, bool), False], np.empty(len(x))
    room_at(np.arange(len(x)), x, link, 1.2, 5, grid(x), room)
    return dict(x=x * UP, own=own, rad=np.minimum(room * UP, R_YARN))


def close(ball, loose=37, log=None):
    """The last round is drawn together: the end of the yarn goes through its loops and is pulled tight.  Only the last
    `loose` stitches move.  Returns the nodes of the closed piece."""
    x0, own = ball.x / UP, ball.own
    x, n, tops = x0.copy(), len(ball.x), []
    hold = np.full(n, 0.10)
    last = ball.spots[-1].round
    for s, a in enumerate(ball.spots):
        if a.round == last:
            k = np.nonzero(own == s)[0]
            m = int(len(k) * (0.86 if a.kind == 'dec' else 0.73))
            tops.append(k[max(0, m - 6):m + 7])
            hold[tops[-1]] = 1.0
    axis, high = np.array((x[:, 0].mean(), 0, x[:, 2].mean())), x[:, 1].max()
    frozen, h = np.arange(n) < ball.first[len(ball.spots) - loose], np.r_[np.linalg.norm(np.diff(x, axis=0), axis=1), 0.6]
    for q in np.linspace(0.2, 1, 6):
        anchor = x0.copy()
        for t in tops:
            p = x[t].mean(0)
            d = (p - axis) * (1, 0, 1)
            far = np.linalg.norm(d)
            aim = axis + d / far * max(2.4, far * (1 - q) + 2.4 * q)
            aim[1] = (1 - q) * p[1] + q * (high - 5.0)
            anchor[t] = x[t] + (aim - p)
        x = _fine(x, h, ka=3.0, anchor=anchor, hold=hold, frozen=frozen).solve(160, most=0.10).x
        if log:
            log(f'closed by {q:.0%}')
    return x * UP


def tighten(ball, x, wide=1.4, loose=18, log=None):
    """The tail is pulled: the first ring closes and its stitches come together in the middle.  x: the nodes of the piece, of
    which only the first `loose` stitches move; wide: radius of the ring in the end."""
    x0, ring = x / UP, np.arange(3, ball.first[0] - 1)                  # before that is the tail, which hangs inside
    x, n = x0.copy(), len(x)
    middle, axis = x0[ring].mean(0) * (1, 0, 1), x0.mean(0) * (1, 0, 1)
    was = np.linalg.norm((x0[ring] - middle) * (1, 0, 1), axis=1).mean()
    frozen, hold, h0 = np.arange(n) >= ball.first[loose], np.full(n, 0.05), np.r_[np.linalg.norm(np.diff(x0, axis=0), axis=1), 0.6]
    hold[ring] = 1.0
    for q in np.linspace(0.2, 1, 6):
        r, h, anchor = was * (1 - q) + wide * q, h0.copy(), x0.copy()
        h[ring] *= r / was                                              # the rest has gone into the tail
        d = (x[ring] - x[ring].mean(0)) * (1, 0, 1)
        anchor[ring] = middle * (1 - q) + axis * q + d / np.linalg.norm(d, axis=1)[:, None] * r + x0[ring] * (0, 1, 0)
        x = _fine(x, h, ka=3.0, anchor=anchor, hold=hold, frozen=frozen).solve(160, most=0.10).x
        if log:
            log(f'the ring is tightened by {q:.0%}')
    return x * UP


# ---------------------------------------------------------------- the piece the other stages work with
# where the yarn of a stitch goes through its hole (or its two holes): to the front and back again, as shares of its nodes
THROUGH = dict(dec=(0.34, 0.56, 0.66, 0.88), inc1=(0.49, 0.86), inc2=(0.49, 0.84), sc=(0.50, 0.83))


@dataclass
class Hole:
    """O: its middle; F: its axes as columns (to the right, up to the next rounds, out of the work); centres: the middles of
    all holes of the stitch in this frame (a decrease has two); at: the nodes of the stitch where its yarn passes them."""
    O: np.ndarray
    F: np.ndarray
    centres: np.ndarray
    at: np.ndarray


class Ball:
    """x: nodes of the finished yarn in the order of work, own: their stitches, rad: how thick the yarn is there."""

    def __init__(self, rounds, x, own, rad):
        self.x, self.own, self.rad, self.spots = x, own, rad, Layout(rounds).spots
        self.first = np.searchsorted(own, np.arange(len(self.spots) + 1))           # first node of every stitch
        self.arc = np.r_[0, np.cumsum(np.linalg.norm(np.diff(x, axis=0), axis=1))]
        self.at, self._holes = CubicSpline(self.arc, x), {}
        self.round = np.array([a.round for a in self.spots])
        self._meridian()

    def _meridian(self):
        """The surface as it came out: radius and height of the holes along the spiral, smooth."""
        t, r, y = [], [], []
        for s, a in enumerate(self.spots):
            if a.round > 1:
                n = self.first[s + 1] - self.first[s]
                q = self.x[self.first[s] + np.round(np.array(THROUGH[a.kind]) * n).astype(int)].mean(0)
                t.append(a.foot + 1e-6 * s)
                r.append(np.hypot(q[0], q[2]))
                y.append(q[1])
        o = np.argsort(t)
        t, i = np.unique(np.array(t)[o].round(6), return_index=True)
        self._r = make_smoothing_spline(t, np.array(r)[o][i], lam=2.0)
        self._y = make_smoothing_spline(t, np.array(y)[o][i], lam=2.0)

    def hole(self, s) -> Hole:
        if s not in self._holes:
            self._holes[s] = self._find_hole(s)
        return self._holes[s]

    def _find_hole(self, s):
        a, k = self.spots[s], np.arange(self.first[s], self.first[s + 1])
        n, wish, Y = len(k), THROUGH[a.kind], np.array((0, 1.0, 0))
        dr, dy = float(self._r(a.foot, 1)), float(self._y(a.foot, 1))
        steep = np.hypot(dr, dy)
        mid = self.x[k[np.round(np.array(wish) * n).astype(int)]].mean(0)
        away = np.array((mid[0], 0, mid[2]))
        away /= np.linalg.norm(away)
        up, out = (dr * away + dy * Y) / steep, (dy * away - dr * Y) / steep
        F = np.stack([np.cross(up, out), up, out], -1)
        q = (self.x[k] - mid) @ F
        z, best = q[:, 2], None
        for level in np.arange(-3.0, 3.01, 0.5):                        # the wall is not exactly where the surface is
            at, pt = [], []
            for j, w in enumerate(wish):
                i = np.nonzero((z[:-1] - level) * (z[1:] - level) <= 0)[0]
                i = i[(z[i + 1] > z[i]) == (j % 2 == 0)]
                i = i[np.abs(i - w * n) < 0.12 * n]
                if not len(i):
                    break
                i = i[np.argmin(np.abs(i - w * n))]
                t = (z[i] - level) / (z[i] - z[i + 1] + 1e-15)
                at.append(i + t)
                pt.append(q[i] + t * (q[i + 1] - q[i]))
            if len(at) < len(wish) or any(v >= w for v, w in zip(at[:-1], at[1:])):
                continue
            wide = max(np.linalg.norm(pt[j] - pt[j + 1]) for j in range(0, len(pt), 2))
            score = abs(level) + 0.3 * sum(abs(v - w * n) for v, w in zip(at, wish)) + 0.5 * wide
            if best is None or score < best[0]:
                best = (score, at, pt)
        if best is None:
            raise ValueError(f'stitch {s} ({a.kind}): its yarn does not pass a hole')
        _, at, pt = best
        g = [0.5 * (pt[j] + pt[j + 1]) for j in range(0, len(pt), 2)]
        return Hole(mid + F @ g[0], F, np.array([v - g[0] for v in g]), np.array(at))

    def neck(self, s, cut):
        """Nodes of stitch s: its first one, where its loop comes back into the stitch before, and where it is out at the
        back; cut: how far the loop is counted (of the 48 nodes of the cell)."""
        a, n = self.first[s], 2 * self.hole(s).at[0]                    # as if the loop were half of a plain stitch
        return a, a + int(round(min(17.0, cut - 1.5) / 48 * n)), a + int(round(cut / 48 * n))
