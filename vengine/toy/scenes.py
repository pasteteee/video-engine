"""The solved stitches as one row of pictures.

A picture holds one or more scenes: moments while the shutter is open, as many as the way of the hook needs.  A scene is the
yarn, the frames in which its texture sits, and the hook, all seen from the hole that is worked.

Every stitch begins where the one before has ended (see `single`), except for what is left between the two: that melts away in
the first pictures, or, if it would pass other yarn on the way, the hook waits a moment and one state takes the place of the
other.  As in the lesson the open strands lag a little behind the solved ones (`stitches.soft`)."""
from __future__ import annotations

import pickle
from itertools import islice

import numpy as np

from ..stitches import look, soft
from ..stitches.yarn import PARAMS
from .hook import blend, gaps
from .light import grid, room_at
from .shape import R_YARN
from .single import unfold
from .stitch import smooth

FPS = 30
SHUTTER = (0.6, 0.8)                    # share of a picture's time it is open: in slow stitches, and in fast ones
STEP_PX, MOST = 5.0, 18                 # pixels between two scenes (540 wide), and how many there are at most
SAG = 0.5 * PARAMS['weight'] / PARAMS['T']
SLOW = 1.6                              # the yarn of the toy lags so much more than that of the lesson
FREE = R_YARN + 1.2                     # room that a strand may use when it swings


def melting(count):
    """In so many pictures of a stitch the rest of the one before melts away."""
    return int(np.clip(round(0.12 * count), 1, 4))


def lerp(A, t):
    i = np.clip(np.floor(t).astype(int), 0, len(A) - 2)
    g = t - i
    g = g[:, None] if A.ndim > 1 else g
    return A[i] * (1 - g) + A[i + 1] * g


class Wool:
    """What the stitches share: colour and texture frame of every node of the finished yarn."""

    def __init__(self, toy, ball):
        self.toy, self.ball = toy, ball
        rounds = np.r_[ball.round, ball.round[-1]]
        wool = np.array([look.linear_hex(toy.wool(r)) for r in range(1, rounds.max() + 1)])
        self.colour = wool[np.maximum(rounds[np.clip(ball.own, 0, len(ball.spots) - 1)], 1) - 1]
        self.M = np.full((len(ball.x), 3), np.nan)


def start_frames(M0, t):
    """Frames along a yarn with the tangents t: given ones are kept (made square to it), the others follow their neighbour."""
    m = np.empty_like(t)
    a = np.cross(t[0], (0.3, 0.2, 1.0))
    last = a / np.linalg.norm(a)
    for i in range(len(t)):
        v = M0[i] if np.isfinite(M0[i, 0]) else last
        v = v - (v @ t[i]) * t[i]
        n = np.linalg.norm(v)
        if n < 1e-6:
            v = np.cross(t[i], (0.3, 0.2, 1.0))
            n = np.linalg.norm(v)
        m[i] = last = v / n
    return m


# ---------------------------------------------------------------- open strands lag behind
def room(P, Q, r, first=0):
    """Radius that is free round every node (from node `first` on): to the middle of the way to other yarn, and to the hook."""
    link, out = np.ones(len(P), bool), np.full(len(P), r, float)
    link[-1] = False
    room_at(np.arange(first, len(P)), P, link, r, 4, grid(P), out)
    out[first:] = np.minimum(out[first:], gaps(P[first:], Q))
    return out


def held(d, x, Q, first, free, most):
    """The lag d, made smaller where it would press a strand into another one or into the hook."""
    t = look._tangents(x)[first:]
    d = d - (d * t).sum(1, keepdims=True) * t
    f = np.minimum(1.0, most / (np.linalg.norm(d, axis=1) + 1e-9))
    need, i = np.minimum(free, R_YARN) - 0.01, np.arange(len(f)) * 0.14
    for turn in range(6):
        P = x.copy()
        P[first:] += d * f[:, None]
        short = (room(P, Q, R_YARN, first) < np.r_[np.zeros(first), need])[first:]
        if not short.any():
            break
        f[short] = f[short] * 0.5 if turn < 4 else 0.0
        f = np.minimum(np.minimum.accumulate(f - i) + i, (np.minimum.accumulate((f + i)[::-1]) - i[::-1])[::-1])
    return d * f[:, None]


def lag(part, places, begin=None):
    """How far the open strands are behind the solved ones, for every picture (places in the record).  begin: how far they are
    already, and how fast.  Returns it, and what the next stitch begins with."""
    out, dt = [], 1 / (FPS * soft.STEPS)
    for n, i in enumerate(places):
        x, _, Q, i0, _, _ = part.yarn(i)
        a = max(0, i0 - 6)                                              # the finished yarn stands still
        if n == 0:
            d, V = np.zeros_like(x), np.zeros_like(x)
            if begin is not None:
                e = min(len(x), len(begin[0]))
                d[:e], V[:e] = begin[0][:e], begin[1][:e]
                d[:a] = V[:a] = 0
                d[a:] = held(d[a:], x, Q, a, room(x, Q, FREE, a)[a:], soft.MOST * SLOW)
            before, Y = x, x + d
            out.append(d)
            continue
        c = min(len(x), len(before))
        free = room(x, Q, FREE, a)[a:]
        swing = np.maximum(free - R_YARN, 0)
        last = len(free) - 1 - np.argmax(swing[::-1] < 0.08)
        loop, strand = soft.LOOP_SPEED, soft.STRAND_SPEED
        speed = (loop + (strand - loop) * np.clip((np.arange(len(free)) - last) / 12.0, 0, 1)) * SLOW * look.H
        hold = soft.HOLD**2 * np.exp(-((swing / (soft.NEAR * SLOW)) ** 2))
        grown = np.vstack([before[:c], x[c:]])
        Y, V = np.vstack([Y[:c], x[c:]]), np.vstack([V[:c], np.zeros((len(x) - c, 3))])
        Y[:a], V[:a] = x[:a], 0
        y, v = Y[a:].copy(), V[a:].copy()
        soft._lag(grown[a:], x[a:], y, v, speed, hold, dt, soft.STEPS)
        Y[a:], V[a:] = y, v
        d = np.zeros_like(x)
        d[a:] = held(Y[a:] - x[a:], x, Q, a, free, soft.MOST * SLOW)
        out.append(d.astype(np.float32))
        before = x
    return out, (out[-1].astype(float), V.copy())


def drape(x, a, fabric, up, Q, c=2.35):
    """The strand to the hand (nodes from a on) lies over the rim of the work: where it would go through yarn it is lifted along
    `up`, like a string that is held at both ends."""
    g = np.nonzero(gaps(x[a:], Q) < 3.0)[0]
    a = min(a + (int(g.max()) + 2 if len(g) else 0), len(x) - 30)
    p = x[a:]
    line = (p[-1] - p[0]) - ((p[-1] - p[0]) @ up) * up
    line /= np.linalg.norm(line)
    side, q = np.cross(up, line), fabric - p[0]
    k = np.abs(q @ side) < 14
    if not k.any():
        return x
    u, w, h = (q[k] @ v for v in (line, side, up))
    ps = (p - p[0]) @ np.stack([line, side, up], -1)
    way = np.r_[0, np.cumsum(np.linalg.norm(np.diff(ps[:, :2], axis=0), axis=1))]
    L, lift, far = way[-1], np.zeros(len(p)), (np.linalg.norm(p, axis=1) > 14.0) & (way > 1.5)
    for turn in range(4):
        r2 = (ps[:, 0:1] - u[None]) ** 2 + (ps[:, 1:2] - w[None]) ** 2
        top = np.where(r2 < c * c, h[None] + np.sqrt(np.maximum(c * c - r2, 0)), -1e9).max(1)
        more = np.where(far & (top > ps[:, 2] + lift + 0.02) & (top < ps[:, 2] + 16.0), top - ps[:, 2] - lift, 0.0)
        if more.max() <= 0:
            break
        i = np.nonzero(more)[0]
        tent = np.minimum(way[None] / way[i, None], (L - way[None]) / np.maximum(L - way[i, None], 1e-6))
        lift = lift + (more[i, None] * tent).max(0)
        if turn < 2:
            z = np.exp(-0.5 * (np.arange(-9, 10) / 3.0) ** 2)
            lift = np.convolve(np.pad(lift, 9, 'edge'), z / z.sum(), 'valid') * np.minimum(1, np.minimum(way, L - way) / 3.0)
    x = x.copy()
    x[a:] += lift[:, None] * up
    return x


def on_hook(x, first, Q):
    """First and last node of the loop (nodes from `first` on) that lies on the hook."""
    j, e = np.nonzero(gaps(x[first:first + 220], Q) < 2.0)[0], 0
    while e + 1 < len(j) and j[e + 1] - j[e] <= 12:
        e += 1
    return first + int(j[0]), first + int(j[e])


# ---------------------------------------------------------------- one stitch
class Part:
    """The record of one stitch, unfolded: the yarn X, the frame F, O of the hole, the hook Q and the hand S at every step.
    before: how the stitch before was seen last (`after` of its Part)."""

    def __init__(self, wool, got, before=None):
        self.wool, self.s, self.kind, record = wool, got['stitch'], got['kind'], got['record']
        ball, self.lo, self.open, self.nodes = wool.ball, int(got['lo']), got['i0'], got['nodes']
        self.old = ball.x[:self.lo]
        # the way of the hook into its first loop was the end of the stitch before
        ready = next(i for i, p in enumerate(record) if not p.name.startswith('start'))
        self.first = 0 if before is None else ready - 1
        self.X = list(islice(unfold(got), self.first, None))
        n = max(len(got['x']), max(p.n for p in record))
        record = record[self.first:]
        fr = np.array([p.frame for p in record])
        self.F, self.O = np.swapaxes(fr[:, :9].reshape(-1, 3, 3), 1, 2), fr[:, 9:12]
        self.Q, self.S = np.array([p.Q for p in record]), np.array([p.S for p in record])
        self.i0, self.name = np.array([p.i0 for p in record]), [p.name for p in record]
        # place of every node in the finished yarn: there its colour and its texture are.  Up to node `made` they are the nodes of
        # the finished yarn; then comes what the hook has made, 1.0 from node to node: this stitch, and those solved with it
        made, t = self.open, self.s
        while self.lo + made != ball.first[t] and t > 0:
            t -= 1
            made -= int(round(ball.arc[ball.first[t + 1]] - ball.arc[ball.first[t]]))
        i = np.arange(n + 400)
        way = ball.arc[ball.first[t]] + (i - made)
        self.place = np.where(i < made, self.lo + i,
                              np.interp(way, ball.arc, np.arange(len(ball.arc))) + np.maximum(0, way - ball.arc[-1]))
        self.colour = wool.colour[self._node(n + 120)]
        self._way([p.way for p in record])
        self.D = self.begin = None
        if before is not None:
            self._join(before)
        self._frames(before)

    def _node(self, n):
        return np.clip(np.round(self.place[:n]).astype(int), 0, len(self.wool.colour) - 1)

    def _way(self, step):
        """The way of the hook, and what stands for it while the hand leads the strand (0.25 s, at most a fifth of the stitch)."""
        step, q = np.array(step), np.array([v == 'hand' for v in self.name])
        if q.any():
            share = min(0.2, 0.25 / self.wool.toy.seconds(self.s, self.kind))
            step[q] = share / (1 - share) * step[~q].sum() / q.sum()
        self.way = np.cumsum(step)

    def _join(self, before):
        """D: how far the yarn is from where it was seen last, node by node; along: the same for its texture."""
        x, Q, F = self._to_hand(self.X[0].astype(float), self.S[0], -self.F[0][:, 1]), self.Q[0], self.F[0]
        n, i, o = len(x), np.arange(len(x)), self.open
        s, q, last = self.place[:n].astype(float), before['along'][:before['open'] + 1], len(before['x']) - 1

        def far(to):
            return np.linalg.norm(lerp(before['x'], to) - x, axis=1)[o:o + 90].mean()
        # which node of before each one is: node by node, or where the loop lies on the hook at the same place
        ways = [np.minimum(before['open'] + i - o, last).astype(float),
                np.interp(i, [o, *on_hook(x, o, Q), n - 1], [before['open'], *before['turn'], last])]
        self.to = to = min(ways, key=far)
        to[:o] = np.interp(s[:o], q, np.arange(len(q)))
        self.D, self.along = lerp(before['x'], to) - x, lerp(before['along'], to) - s
        self.along[:o] = 0
        self.begin = lerp(before['swing'][0], to) @ F, lerp(before['swing'][1], to) @ F
        left = before['Q']
        self.Q_left = np.r_[left[:3] @ F, left[3:6] @ F, left[6:9] @ F, (left[9:12] - self.O[0]) @ F]
        self.hook_off = float(max(np.linalg.norm(Q[9:12] - before['Q'][9:12] + v * (Q[:3] - before['Q'][:3])) for v in (0, 25, 50)))

    def _frames(self, before):
        """Texture frames (a unit vector across the yarn) for every step.  They go along with the yarn and never spin by
        themselves; finished yarn keeps those it has."""
        wool, lo, i0 = self.wool, self.lo, self.open
        M0 = np.full((len(self.X[0]), 3), np.nan)
        M0[:i0] = wool.M[self._node(i0)]
        if before is not None:
            j = np.arange(i0, len(M0))
            M0[j] = before['m'][np.clip(np.round(self.to[j]).astype(int), 0, len(before['m']) - 1)]
        x = np.vstack([self.old, self.X[0].astype(float)])
        m = start_frames(np.vstack([wool.M[:lo], M0]), look._tangents(x))
        self.old_m = wool.M[:lo] = m[:lo]
        self.M, m0, t0 = [], m[lo:], None
        for j, x in enumerate(self.X):
            t = look._tangents(x.astype(float))
            m1 = m0
            if j:
                m1, free = np.empty_like(t), np.clip((np.arange(len(x)) - (self.i0[j] + 110)) / 60.0, 0, 1)
                look._next(t0, m0, t, np.ascontiguousarray(self.F[j] @ self.F[j - 1].T), free, m1)
                look._along(t, m1, min(len(x), len(m0)))
            self.M.append(m1.astype(np.float32))
            t0, m0 = t, m1
        done = i0 + self.nodes
        wool.M[self._node(done)] = m0[:done]

    @staticmethod
    def _to_hand(x, S, down):
        """The yarn, and the strand that hangs from its last solved node to the hand."""
        far = np.linalg.norm(S - x[-1])
        k = int(round(far))
        t = np.arange(1, k + 1)[:, None] / k
        return np.vstack([x, x[-1] + (S - x[-1]) * t + down * SAG * far * far * t * (1 - t)])

    def yarn(self, i):
        """The scene at the place i of the record (a real number), seen from the hole: yarn with the strand to the hand, its frames
        (zero where there are none), hook, first node of the stitch, and the frame F, O of the hole."""
        a = int(np.floor(i))
        b, g = min(a + 1, len(self.X) - 1), i - a
        n = min(len(self.X[a]), len(self.X[b]))
        x = self.X[a][:n] * (1 - g) + self.X[b][:n] * g
        m = self.M[a][:n] * (1 - g) + self.M[b][:n] * g
        m = m / np.linalg.norm(m, axis=1, keepdims=True)
        fr = blend(np.r_[self.F[a].T.ravel(), self.O[a]], np.r_[self.F[b].T.ravel(), self.O[b]], g)
        F, O, Q, S = fr[:9].reshape(3, 3).T, fr[9:12], blend(self.Q[a], self.Q[b], g), self.S[a] * (1 - g) + self.S[b] * g
        q = np.r_[Q[:3] @ F, Q[3:6] @ F, Q[6:9] @ F, (Q[9:12] - O) @ F]
        x = self._to_hand((x.astype(float) - O) @ F, (S - O) @ F, np.array((0, -1.0, 0)))
        return x, np.vstack([m.astype(float) @ F, np.zeros((len(x) - n, 3))]), q, self.i0[a], F, O

    def pace(self, a, b, seconds, jolt=260.0, near=0.7):
        """The hook goes from step a to step b in so many seconds, slower round corners: share of the time -> place."""
        way = self.way[a:b + 1] - self.way[a]
        F, O, Q = self.F[a:b + 1], self.O[a:b + 1], self.Q[a:b + 1]
        tip, axis = np.einsum('nj,njk->nk', Q[:, 9:12] - O, F), np.einsum('nj,njk->nk', Q[:, :3], F)
        pts = tip[:, None] + np.array((0.0, 15.0, 30.0))[None, :, None] * axis[:, None]
        back = np.searchsorted(way, way - near).clip(0, len(way) - 1)
        on = np.searchsorted(way, way + near).clip(0, len(way) - 1)
        bend = np.zeros(len(way))
        for i in range(1, len(way) - 1):
            j, k = min(back[i], i - 1), max(on[i], i + 1)
            u = (pts[i] - pts[j]) / (way[i] - way[j] + 1e-9) - (pts[k] - pts[i]) / (way[k] - way[i] + 1e-9)
            bend[i] = np.linalg.norm(u, axis=1).max() / near
        L = way[-1]
        slow = np.minimum((1 + (1.5 * L / seconds) ** 4 * (bend / jolt) ** 2) ** 0.25, 2.5)
        s, m = np.linspace(0, L, 4000), max(2, int(4000 / (seconds * FPS) * 1.5))
        w = np.exp(-0.5 * (np.arange(-m, m + 1) / m * 2) ** 2)
        v = np.convolve(np.pad(np.interp(s, way, slow), m, 'edge'), w / w.sum(), 'valid')
        t = np.r_[0, np.cumsum(0.5 * (v[1:] + v[:-1]))]
        t /= t[-1]
        return lambda q: np.interp(np.interp(q, t, s), way, np.arange(a, b + 1))

    def _scenes_in(self, p, a, b, wide):
        """How many scenes a picture needs so that the hook (tip, shaft, handle) does not jump between two of them."""
        i = p(np.linspace(max(a, 0), b, 13))
        j = np.clip(i.astype(int), 0, len(self.Q) - 2)
        q = self.Q[j] * (1 - (i - j)[:, None]) + self.Q[j + 1] * (i - j)[:, None]
        px = max(np.linalg.norm(np.diff(q[:, 9:12] + v * q[:, :3], axis=0), axis=1).sum() for v in (0, 25, 50)) * 540 / wide
        return 1 if px < 9 else int(np.clip(np.ceil(px / STEP_PX), 4, MOST))

    def _times(self, n, seconds, jump):
        """When the scenes of every picture are: (place in the record, share of the stitch's time, is it still as it was left).
        jump: the stitch before has left yarn that cannot go over slowly without passing other yarn.  Then the hook waits for a
        few pictures (in fast stitches for half a picture) in which one state takes the place of the other."""
        p, wide = self.pace(0, len(self.X) - 1, seconds), self.wool.toy.camera(self.s)[2]
        shutter, melt, out = float(np.interp(seconds, (0.35, 0.8), SHUTTER[::-1])), melting(n) if jump else 0, []
        wait = melt if melt > 1 else 0

        def place(t):
            return p(np.clip((np.asarray(t) * n - wait) / (n - wait), 0, 1))
        for q in range(1, n + 1):
            if q <= wait:
                k = melt + 1
                out.append([(0.0, (q - 1 + (u + 0.5) / k) / n, u < k - q) for u in range(k)])
                continue
            half = melt == q == 1
            open_ = 1.0 if half else shutter
            m = self._scenes_in(place, (q - open_) / n, q / n, wide)
            t = [(q - open_ * (1 - (u + 0.5) / m)) / n for u in range(m)] if m > 1 else [q / n]
            out.append([(0.0, 0.0, True)] * (m * half) + [(float(place(v)), v, False) for v in t])
        return out

    def pictures(self):
        """All pictures of the stitch, each one a list of scenes."""
        seconds = self.wool.toy.seconds(self.s, self.kind)
        n = max(3, int(round(seconds * FPS)))
        jump = self.D is not None and np.linalg.norm(self.D[:self.open], axis=1).max() > 1.2
        fade, times = float(np.clip(0.4 * n, 3, 12)), self._times(n, seconds, jump)
        behind, swing = lag(self, [t[-1][0] for t in times], self.begin)
        behind = [d * float(np.clip((seconds - 0.75) / 0.3, 0, 1)) for d in behind]             # in fast stitches nobody sees it
        out, last = [], None
        for places, d1 in zip(times, behind):
            one = []
            for u, (i, q, left) in enumerate(places):
                x, m, Q, i0, F, O = self.yarn(i)
                w, d = (u + 1) / len(places), d1
                if last is not None:
                    c = min(len(last), len(d1))
                    d = np.vstack([last[:c] * (1 - w) + d1[:c] * w, d1[c:]])
                d = d[:len(x)] if len(d) >= len(x) else np.vstack([d, np.repeat(d[-1:], len(x) - len(d), 0)])
                y, along = x + d, self.place[:len(x)].astype(float)
                g = 0.0 if self.D is None else float(left) if jump else float(1 - smooth(q * n / fade))
                if g > 0:                                               # what the stitch before has left
                    k = min(len(y), len(self.D))
                    v = np.full(k, g)
                    if left:                                            # all of it, and the hook too
                        Q = self.Q_left
                    else:                                               # what the hook touches is where the hook has it
                        e = min(k, self.open)
                        v[:e] *= np.clip((gaps(x[:e], Q) - 1.0) / 2.5, 0, 1)
                    y[:k] += v[:, None] * (self.D[:k] @ F)
                    y[k:] += g * (self.D[-1] @ F)
                    along[:k] += v * self.along[:k]
                    along[k:] += g * self.along[-1]
                if self.s >= 100:                                       # the work is so big that the strand meets its rim
                    k = len(m) - int((m == 0).all(1).sum())
                    y = drape(y, max(int(i0) + 6, k - 25), np.vstack([(self.old - O) @ F, x[:int(i0)]]), F[1], Q)
                one.append(dict(x=y.astype(np.float32), m=m.astype(np.float32), Q=Q, F=F, O=O, done=self.s + q,
                                along=along.astype(np.float32)))
            out.append(one)
            last = d1
        self._after(y, d, m, Q, F, O, along, swing)
        return out

    def _after(self, y, d, m, Q, F, O, along, swing):
        """How the stitch is seen last, in space: there the next one begins."""
        still, V = np.zeros_like(self.old), np.vstack([swing[1], np.zeros((max(0, len(y) - len(swing[1])), 3))])[:len(y)]
        m = np.vstack([self.old_m, m @ F.T])
        m[(m == 0).all(1)] = np.nan                                     # the strand to the hand has no texture frames
        self.after = dict(x=np.vstack([self.old, O + (y - d) @ F.T]), m=m, along=np.r_[np.arange(self.lo), along].astype(float),
                          swing=[np.vstack([still, d @ F.T]), np.vstack([still, V @ F.T])], open=self.lo + self.open + self.nodes,
                          turn=[self.lo + v for v in on_hook(y, self.open + self.nodes, Q)],
                          Q=np.r_[F @ Q[:3], F @ Q[3:6], F @ Q[6:9], O + F @ Q[9:12]])


def build(toy, ball, solved, folder, say=print):
    """All pictures of the film between opening and ending, one file per stitch: s008.pkl, ..."""
    wool, before, number = Wool(toy, ball), None, 0
    folder.mkdir(parents=True, exist_ok=True)
    for s in range(toy.first, toy.last + 1):
        with open(solved / f's{s:03d}.pkl', 'rb') as f:
            part = Part(wool, pickle.load(f), before)
        pictures = part.pictures()
        with open(folder / f's{s:03d}.pkl', 'wb') as f:
            pickle.dump(dict(stitch=s, number=number, pictures=pictures, lo=part.lo, old_m=part.old_m.astype(np.float32),
                             colour=np.vstack([wool.colour[:part.lo], part.colour])), f)
        left = '' if part.D is None else f', hook {part.hook_off:.2f} and yarn {np.linalg.norm(part.D, axis=1).max():.1f} from before'
        say(f'stitch {s}: pictures {number} to {number + len(pictures) - 1}{left}')
        before, number = part.after, number + len(pictures)
    return number
