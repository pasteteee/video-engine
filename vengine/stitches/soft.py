"""What the clock adds: yarn that hangs, swings and follows softly.

The solver knows no time: its yarn is exactly where the hook has put it.  That is right wherever yarn touches something,
but a strand in the open has weight and inertia.  Here every picture of the film gets both, set off only by the hook or by
the turning work, and gone a moment after they stop:

  * the tail of the ring hangs, swings when the work turns, and gives way to the hook (`_Tail`);
  * open strands lag a little behind their solved place and come back without a bounce (`_lag`).  Where yarn touches the
    hook or other yarn it stays exactly where the solver has it, and no strand uses more than the room it has.
"""
from __future__ import annotations

import math

import numpy as np
from numba import njit
from scipy.linalg import lapack

from .hook import blend
from .look import H, R, _along, _room, _tangents
from .yarn import PARAMS, energy

STEPS = 4                                   # steps per picture
DOWN = np.array((0.0, -1.0, 0.0))           # on the screen

TAIL_MM = 34.0                              # how much of the tail hangs free
G = 5200.0                                  # mm/s2; half the real one: the picture is a large close-up
AIR = 7.0                                   # 1/s, how fast the tail comes to rest

LOOP_SPEED, STRAND_SPEED = 170.0, 400.0     # mm/s, how fast a jolt runs along a loop and along the supply strand
CALM, CALM_FAST = 7.0, 0.032                # damping: of everything (1/s), and more of short waves (s)
HOLD, NEAR = 45.0, 0.25                     # a contact holds yarn with HOLD^2 (1/s2) when closer than about NEAR mm
MOST = 1.2                                  # mm a strand may lag behind at most
SKIP = int(math.ceil(3.25 * R / H))         # neighbours along the yarn do not count as other yarn


# ---------------------------------------------------------------- open strands lag behind
@njit(cache=True)
def _lag(X0, X1, Y, V, speed, hold, dt, steps):
    """The strand from X0 to X1 (its solved places at the last picture and now) in small steps; Y, V: where it really is
    and how fast it goes, changed in place.  A string with damping: implicit, so it cannot ring or blow up."""
    n = len(X1)
    a = np.empty(n)
    b = np.empty(n)
    d = np.empty((n, 3))
    q = np.empty((n, 3))
    k = np.empty(n + 1)
    for i in range(n + 1):
        c = 0.5 * (speed[max(0, i - 1)] + speed[min(n - 1, i)]) / H
        k[i] = c * c
    for step in range(1, steps + 1):
        f = (step - 1.0) / steps
        g = step / steps
        for i in range(n):
            for c in range(3):
                q[i, c] = Y[i, c] - (X0[i, c] * (1 - f) + X1[i, c] * f)
        w = CALM_FAST / dt
        for i in range(n):
            for c in range(3):                           # right side: where inertia alone would take it, and damping
                left = q[i - 1, c] if i > 0 else 0.0
                right = q[i + 1, c] if i < n - 1 else 0.0
                x = X0[i, c] * (1 - g) + X1[i, c] * g
                d[i, c] = ((Y[i, c] + dt * V[i, c] - x) / (dt * dt) + CALM / dt * q[i, c]
                           + w * (k[i] * (q[i, c] - left) + k[i + 1] * (q[i, c] - right)))
        for i in range(n):                               # a tridiagonal system, eliminated from the front
            low = -(1 + w) * k[i]
            a[i] = 1 / (dt * dt) + CALM / dt + hold[i] + (1 + w) * (k[i] + k[i + 1])
            if i > 0:
                m = low / a[i - 1]
                a[i] -= m * b[i - 1]
                for c in range(3):
                    d[i, c] -= m * d[i - 1, c]
            b[i] = -(1 + w) * k[i + 1]
        for i in range(n - 1, -1, -1):
            for c in range(3):
                right = d[i + 1, c] if i < n - 1 else 0.0
                d[i, c] = (d[i, c] - (b[i] * right if i < n - 1 else 0.0)) / a[i]
                y = X0[i, c] * (1 - g) + X1[i, c] * g + d[i, c]
                V[i, c] = (y - Y[i, c]) / dt
                Y[i, c] = y


def _held(d, X, Q, first, room):
    """The lag as it may be drawn: across the strand, and nowhere closer to the hook or to other yarn than the solved strand
    is (or than its own thickness).  X: all yarn, d: lag of the nodes from `first` on, room: `_room` of the solved yarn."""
    t = _tangents(X)[first:]
    d = d - (d * t).sum(1, keepdims=True) * t
    f = np.minimum(1.0, MOST / (np.linalg.norm(d, axis=1) + 1e-9))
    need = np.minimum(room, R) - 0.01
    i = np.arange(len(f)) * 0.2                          # the share changes by at most 0.2 from node to node
    for turn in range(6):
        P = X.copy()
        P[first:] += d * f[:, None]
        short = (_room(P, Q, R, SKIP, first) < need)[first:]
        if not short.any():
            break
        f[short] = f[short] * 0.5 if turn < 4 else 0.0
        f = np.minimum(np.minimum.accumulate(f - i) + i, (np.minimum.accumulate((f + i)[::-1]) - i[::-1])[::-1])
    return d * f[:, None]


# ---------------------------------------------------------------- the tail
class _Tail:
    """The free end of the yarn: a strand with weight, stiffness and inertia, clamped where it leaves the ring.  Contact and
    stiffness are those of the solver (`yarn.energy`); all other yarn and the hook are obstacles."""

    def __init__(self, root):
        """root: the two last nodes of the ring, on the screen."""
        u = root[1] - root[0]
        self.n = int(round(TAIL_MM / H))
        self.x = root[1] + u / np.linalg.norm(u) * H * np.arange(1, self.n + 1)[:, None]
        self.v = np.zeros_like(self.x)

    def go(self, rest, Q, dt):
        """One step of dt seconds.  rest: all other yarn, the last two nodes are the root."""
        p, i0, m = PARAMS, len(rest), 3 * self.n
        mass = p['weight'] / G * H / dt / dt
        aim = self.x + dt * self.v / (1 + AIR * dt)
        full = np.vstack([rest, self.x])
        N = len(full)
        zero, one = np.zeros((N, 3)), np.ones(N)
        args = (np.full(N - 1, H), i0, Q, True, full[-1] + 1.0, DOWN, full, np.zeros((N, 2)), zero, np.zeros(N), np.zeros(6),
                full, one, 0.0, p['r'], p['h'], p['tight'], 0.0, p['ks'], p['kb'], p['kc'], p['kh'], p['delta'], 0.0)

        def E(x, H_=np.zeros((1, 1)), g=np.zeros(1), want=0):
            d = x[i0:] - aim
            return energy(x, *args, H_, g, want) + 0.5 * mass * (d * d).sum() - p['weight'] * H * (x[i0:] @ DOWN).sum()
        for _ in range(12):
            A, g = np.zeros((m, m)), np.zeros(m)
            e = E(full, A, g, 1)
            if e > 1e29:
                return False
            g += (mass * (full[i0:] - aim) - p['weight'] * H * DOWN).ravel()
            A[np.arange(m), np.arange(m)] += mass
            _, d, info = lapack.dposv(A, -g, lower=1)
            if info:
                return False
            d = d.reshape(-1, 3)
            s = min(1.0, 0.5 / np.abs(d).max())
            while s > 1e-4:
                y = full.copy()
                y[i0:] += s * d
                if E(y) <= e + 1e-12:
                    break
                s *= 0.5
            full = y
            if s * np.abs(d).max() < 1e-3:
                break
        self.v = (full[i0:] - self.x) / dt
        self.x = full[i0:].copy()
        return True


def _root(records):
    """The outermost node of the ring that ever has yarn next to it; what lies further out is the tail, and hangs."""
    n = records[0].i0
    ring = np.asarray(records[0].x[:n])
    first = n // 2
    for r in records[::10]:
        x = np.asarray(r.x)
        d = np.linalg.norm(ring[:first, None] - x[None], axis=2)
        d[np.arange(len(x)) - np.arange(first)[:, None] < SKIP] = 99.0      # its own neighbours do not count
        close = np.nonzero(d.min(1) < 2 * R + 0.4)[0]
        if len(close):
            first = close[0]
    return max(first - 2, 0)


def _to_hand(x, S):
    """The strand from the last solved node to the hand: it hangs in a parabola, its nodes H apart."""
    D = np.linalg.norm(S - x)
    t = np.arange(1, int(round(D / H)) + 1)[:, None] * H / D
    return x + (S - x) * t + DOWN * 0.5 * PARAMS['weight'] / PARAMS['T'] * D * D * t * (1 - t)


def follow(film, fps):
    """The yarn of every picture as it is drawn: [(nodes from the end of the tail to the hand, frames, finished nodes)]."""
    out, root, tail, dt = [], _root(film.records), None, 1.0 / (fps * STEPS)
    for n, fr in enumerate(film.frames):
        x, m, Q, S, i0 = film.scene(fr['i'])
        still = n > 0 and fr['i'] == film.frames[n - 1]['i']
        X = np.vstack([x[root:], _to_hand(x[-1], S)])
        if tail is None:
            tail = _Tail(X[1::-1])
            for _ in range(150):
                tail.go(X[::-1], Q, 0.03)
            tail.v[:] = 0
            X0, Q0, Y, V = X, Q, X.copy(), np.zeros_like(X)
        elif not still or np.abs(tail.v).max() > 0.05:
            k = min(len(X), len(X0))
            for s in range(1, STEPS + 1):
                Z = X.copy()
                Z[:k] = X0[:k] + (X[:k] - X0[:k]) * s / STEPS
                if not tail.go(Z[::-1], blend(Q0, Q, s / STEPS), dt):
                    raise ValueError(f'the tail of the ring is in the way of the hook in picture {n}')
        k, live = min(len(X), len(X0)), i0 - root
        first = tail.n + live
        P = np.vstack([tail.x[::-1], X])
        room = _room(P, Q, R + 0.8, SKIP, first)[tail.n:]        # finished yarn stays where it is and needs no room
        free = np.maximum(room - R, 0)
        if not still or np.abs(V).max() > 0.05:
            last = len(X) - 1 - np.argmax(free[::-1] < 0.05)        # the last node that touches something
            speed = LOOP_SPEED + (STRAND_SPEED - LOOP_SPEED) * np.clip((np.arange(len(X)) - last) / 12.0, 0, 1)
            hold = HOLD ** 2 * np.exp(-(free / NEAR) ** 2)
            grow = np.vstack([X0[:k], X[k:]])                        # yarn that came in at the far end begins at its place
            Y, V = np.vstack([Y[:k], X[k:]]), np.vstack([V[:k], np.zeros((len(X) - k, 3))])
            _lag(grow[live:], X[live:], Y[live:], V[live:], speed[live:], hold[live:], dt, STEPS)
        P[first:] += _held((Y - X)[live:], P, Q, first, np.r_[np.full(first, 0.0), room[live:]])
        M = np.empty_like(P)
        a = tail.n + len(x) - root
        M[tail.n:a] = m[root:]
        t = _tangents(P)
        _along(t, M, a)
        back, B = -t[tail.n::-1], np.ascontiguousarray(M[tail.n::-1])
        _along(np.ascontiguousarray(back), B, 1)
        M[tail.n::-1] = B
        out.append((P.astype(np.float32), M.astype(np.float32), tail.n + live))
        X0, Q0 = X, Q
    return out
