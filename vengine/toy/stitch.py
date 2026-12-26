"""One stitch as moves of the hook.  All places and directions are in the frame of its hole: right, up (the next rounds), out.

The program of a single crochet: under both strands of the V, yarn over, a loop comes out; up over the edge, yarn over, through
both loops; the new loop rides onto the shaft.  A decrease first draws a loop out of each of two holes.  Where the hook goes is
found from how the yarn lies at that moment: where the strand to the hand passes behind the hole, how it crosses the hook."""
from __future__ import annotations

from typing import NamedTuple

import numpy as np
from scipy.spatial import cKDTree

from .fabric import Fabric
from .forces import hook_gaps, yarn_gaps
from .hook import BOTTOM, LIP, MOUTH, ON_SHAFT, ROD, SEAT, SHAFT_R, SIZE, blend, moved, pose, unit

IN = (-0.1, -0.35, -0.93)               # how the hook goes in
PAST = 13.44 * SIZE                     # the tip goes so far past the strand before the hook is lifted
# directions through the hole, if none can be found from the strand
WAYS_IN = ((0.35, 0.3, -0.89), (0.2, 0.1, -0.97), (0.1, 0.45, -0.89), (0.5, 0.1, -0.86), (0.3, 0.0, -0.95))
# where the throat waits over the edge for the second yarn over
OVER_EDGE = ((0.5, 10.5, 3.0), (0.5, 12.0, 3.0), (-0.5, 11.5, 4.0), (0.5, 9.5, 2.5))
STRAND = np.array((3.5, 4.0, -2.5))     # where the strand to the hand leaves the hole


class Stuck(RuntimeError):
    """The hook cannot make this move."""


class Picture(NamedTuple):
    """The state after one step: name of the move, the nodes that may be out of their place and where they are, number of nodes,
    pose of the hook, the hand, first node of the working yarn, frame of the hole (axes, middle), way of the hook."""
    name: str
    live: np.ndarray
    x: np.ndarray
    n: int
    Q: np.ndarray
    S: np.ndarray
    i0: int
    frame: np.ndarray
    way: float


def smooth(v):
    v = np.clip(v, 0, 1)
    return v * v * (3 - 2 * v)


def seen_from(q, Q):
    """Points in the frame of the hook."""
    q = q - Q[9:12]
    return q @ Q[:3], q @ Q[3:6], q @ Q[6:9]


class Stitch:
    PULL, GRIP, WIDTH = 8.0, 12.0, 1.7  # the finger on the yarn in the throat: how strong, how stiff, how wide

    def __init__(self, ball, s, begin, step=0.4, log=None):
        """begin: see `single.begin`; step: how far the hook goes from one solved state to the next; log: called with a line."""
        self.ball, self.s, self.step, self.log, self.record = ball, s, step, log, []
        self.O, self.F = begin['O'], begin['F']
        self.held = begin['i0'] + 4                                     # first node that the finger may hold
        seat = np.array([self.GRIP, float(self.held), self.PULL, *BOTTOM, self.WIDTH])
        self.f = f = Fabric(begin['x'], begin['w'], begin['i0'], begin['rad'], begin['S'], begin['Q'], self.O, self.dir((0, -1.0, 0)),
                            seat)
        if not (f.solve() or self.swell()):
            raise Stuck('the start overlaps')
        self.loop_end, self.held, self.first_on = f.end, 0, 0           # the last loop on the hook ends here, the first begins here
        self.top, self.want = f.i0 + 15, 1                              # top of the last loop; so many loops are on the shaft

    def say(self, *text):
        if self.log:
            self.log(' '.join(map(str, text)))

    def swell(self):
        """A start where strands overlap: the yarn round the loop begins as thin as it has room for and grows, and gives way."""
        f = self.f
        full, I = f.rad.copy(), np.nonzero(f.w < 0.5)[0]
        near = (f.w < 0.5) | (cKDTree(f.x[I[:60]]).query(f.x)[0] < 6.0)
        d, N = np.empty(len(I)), np.empty(len(I))
        yarn_gaps(f.x, I, f.J, full, f.ex, d, N, 1.0)
        hook = hook_gaps(f.x, I[0], I[-1] + 1, f.Q, f.fill)[I - I[0]]
        q = min(1.0, d.min() / (0.5 * 2.3), hook.min() / (0.4 * 1.15))
        while q >= 0.12:
            f.rad = np.where(near, full * q, full)
            f.select()
            f.settle_friction()
            if not f.solve():
                f.rad = full
                return False
            f.anchor = f.x.copy()
            if q >= 1.0:
                return True
            q = min(1.0, 1.22 * q)
        return False                                                    # the strands really cross

    # ---------------------------------------------------------------- places, directions, poses
    def point(self, v):
        return self.O + self.F @ np.asarray(v, float)

    def dir(self, v):
        return self.F @ np.asarray(v, float)

    def local(self, p):
        return (np.asarray(p) - self.O) @ self.F

    def tip(self):
        return self.local(self.f.Q[9:12])

    def aim(self):
        """Where the hook points."""
        return -(self.f.Q[:3] @ self.F)

    def pose_at(self, tip, d, w):
        """The hook with its tip at a place, pointing along d, the throat to w."""
        return pose(self.point(tip), -self.dir(unit(d)), self.dir(w))

    def seat_at(self, place, d, w):
        """The same with the throat at the place."""
        d, w = unit(d), np.asarray(w, float)
        w = unit(w - (w @ d) * d)
        return self.pose_at(np.asarray(place, float) + SEAT[0] * d - SEAT[1] * w, d, w)

    def frame(self):
        return np.r_[self.F[:, 0], self.F[:, 1], self.F[:, 2], self.O]

    # ---------------------------------------------------------------- moving
    def go(self, name, poses, during=None, step=None):
        """The hook goes through the poses.  during(fabric, share of the way) is called before every step."""
        f, way, ok, first = self.f, [self.f.Q.copy()] + list(poses), True, len(self.record)
        lens = [max(np.linalg.norm(b[9:12] - a[9:12]), np.linalg.norm(b[9:12] + 30 * b[:3] - a[9:12] - 30 * a[:3]),
                    3.5 * np.linalg.norm(b[3:6] - a[3:6]), 1e-6) for a, b in zip(way[:-1], way[1:])]
        total, done = sum(lens), 0.0
        for a, b, L in zip(way[:-1], way[1:], lens):
            n = max(1, int(np.ceil(L / (step or self.step))))
            for q in range(1, n + 1):
                if during is not None:
                    during(f, (done + L * q / n) / total)
                ok = f.step(blend(a, b, q / n))
                self.note(name, L / n)
                if not ok:
                    break
            done += L
            if not ok:
                break
        if self.log:
            self.say(f'{name:<12} {total:5.1f} long, {len(self.record) - first:3d} steps, yarn {f.gaps()[0]:.2f} hook '
                     f'{min(f.gaps()[1:]):.2f}, tip at {np.round(self.tip(), 1)}')
        if not ok:
            raise Stuck(f'{name}: {f.why}, tip at {np.round(self.tip(), 1)}')

    def note(self, name, way):
        f, L = self.f, self.f.live.astype(np.int32)
        self.record.append(Picture(name, L, f.x[L].astype(np.float32), len(f.x), f.Q.copy(), f.S.copy(), f.i0, self.frame(), float(way)))

    KEPT = ('O', 'F', 'held', 'loop_end', 'first_on', 'top', 'want')

    def snap(self):
        return self.f.state(), {k: getattr(self, k) for k in self.KEPT}, len(self.record)

    def restore(self, snap):
        for k, v in snap[1].items():
            setattr(self, k, v)
        self.f.restore(snap[0])
        del self.record[snap[2]:]

    def attempt(self, name, options, run):
        """The first of the options that works."""
        snap, why = self.snap(), None
        for i, option in enumerate(options):
            try:
                return run(option)
            except Stuck as x:
                why = x
                self.say(f'   ... {name}, try {i}: {x}')
                self.restore(snap)
        raise Stuck(f'{name}: no way ({why})')

    # ---------------------------------------------------------------- how the hand holds the loops
    def hold(self, pull0=None, pull1=None, way0=1.0, way1=1.0):
        """The yarn is held in the throat; way: from the lip (0) down to the bottom of the throat (1)."""
        pull0, pull1 = (self.PULL if v is None else v for v in (pull0, pull1))

        def during(f, q):
            if way0 >= 1.0:                                             # the yarn slides through the throat, to both sides
                a = max(f.i0, int(self.held) - 6)
                P = f.Q[9:12] + SEAT[0] * f.Q[:3] + SEAT[1] * f.Q[3:6]
                j = a + int(np.argmin(np.linalg.norm(f.x[a:max(int(self.held), f.i0) + 40] - P, axis=1)))
                self.held = max(f.i0, j - 7)
            place = LIP + (BOTTOM - LIP) * (way0 + (way1 - way0) * q)
            f.seat = np.array([self.GRIP, float(self.held), pull0 + (pull1 - pull0) * min(1, 3 * q), *place, self.WIDTH])
        return during

    def finger(self, f=None, q=None):
        """The loops lie on the shaft, a finger keeps them from sliding to the tip."""
        self.f.seat[0] = 0
        self.f.finger = np.array([7.6 * SIZE, float(max(self.f.i0, self.first_on)), float(self.loop_end + 3), 1.5])

    def ride(self, a, b, first):
        """The loop comes out of the throat (until the share a of the way) and lies on the shaft, which has no throat for it (b)."""
        held = float(self.held)

        def during(f, q):
            if q < a:
                v = 2 * q / a
                place = BOTTOM + (MOUTH - BOTTOM) * v if v < 1 else MOUTH + (ON_SHAFT - MOUTH) * (v - 1)
                f.seat = np.array([self.GRIP, held, self.PULL, *place, self.WIDTH * max(0.0, 1 - v)])
            else:
                self.finger()
                k = slice(first, self.loop_end + 3)
                f.fill[k] = np.maximum(f.fill[k], ROD * min(1, (q - a) / (b - a)))
        return during

    # ---------------------------------------------------------------- how the yarn lies
    def in_throat(self):
        """The node in the throat."""
        x, Q = self.f.x, self.f.Q
        k = max(int(self.held), self.f.i0)
        k = k if k < len(x) - 30 else self.f.i0
        return k + int(np.argmin(np.linalg.norm(x[k:] - (Q[9:12] + SEAT[0] * Q[:3] + SEAT[1] * Q[3:6]), axis=1)))

    def goes_back(self, j, z=-2.6):
        """The first node after j that is behind the work and down at its edge again: there a loop ends."""
        q, neck = self.local(self.f.x[j:]), self.local(self.ball.x[self.ball.first[self.s]])[1]
        b = np.nonzero((q[:, 2] < z) & (q[:, 1] < max(5.0, neck + 2.5)))[0]
        return j + int(b[0]) if len(b) else self.f.end

    def loop_ends(self):
        return self.goes_back(self.in_throat())

    def ends_now(self):
        """End of the last loop on the shaft, found again: its yarn slides.  (The hook must not touch the free strand.)"""
        f = self.f
        a = max(f.i0, int(self.first_on))
        d = hook_gaps(f.x, a, len(f.x), f.Q, np.zeros(len(f.x)))
        J = np.nonzero((d < 1.12 * 1.15) & ((f.x[a:] - f.Q[9:12]) @ f.Q[:3] > 3.0))[0]
        if len(J):
            self.loop_end = self.goes_back(a + int(J.max()))

    def around(self, what):
        """Makes sure that the loops lie round the shaft: their yarn, closed between its ends, goes so many times round it."""
        f = self.f
        X, Y, Z = seen_from(f.x[max(f.i0, int(self.first_on)):min(len(f.x), int(self.loop_end) + 1)], f.Q)
        w = np.unwrap(np.arctan2(Z, Y))
        c, on = (w[0] - w[-1] + np.pi) % (2 * np.pi) - np.pi, np.hypot(Y, Z) < SHAFT_R + 1.15 + 1.2
        turns = abs(w[-1] - w[0]) / (2 * np.pi)                         # the ends may lie on both sides of the hook
        n = max(int(round(abs(w[-1] - w[0] + c) / (2 * np.pi))), int(turns + 0.72))
        at = float(np.median(X[on])) if on.any() else -99.0
        self.say(f'           {what}: {n} round the shaft (wanted {self.want}), at {at:.1f}')
        if n < self.want or at < 1.0:
            raise Stuck(f'{what}: not on the hook ({n} of {self.want}, at {at:.1f})')

    def free(self):
        """The yarn from the end of the loop to the hand, and the way along it."""
        f = self.f
        k = self.loop_ends() if f.seat[0] > 0 else self.loop_end
        x = self.local(f.x[min(k, len(f.x) - 12):])
        return x, np.r_[0, np.cumsum(np.linalg.norm(np.diff(x, axis=0), axis=1))]

    def crossing(self, G, e, yarn=None, ahead=1.0):
        """Where a hook that goes through G along e passes the yarn to the hand: (way behind G, way along the yarn, how far the
        yarn is over the hook, angle, side of the throat, direction of the yarn)."""
        x, way = self.free() if yarn is None else yarn
        v = x - G
        t = v @ e
        d = (v * v).sum(1) - t * t
        d[t < ahead] = 1e9
        j = int(np.argmin(d[1:-1])) + 1
        if d[j] > 1e8:
            raise Stuck('the hook does not reach the strand')
        t, q, over = float(t[j]), 0.0, 0.0                              # as good as parallel: only the place counts
        for _ in range(3):
            u = unit(x[min(j + 1, len(x) - 1)] - x[max(j - 1, 0)])
            c = np.cross(e, u)
            l = np.linalg.norm(c)
            if l < 0.15:
                break
            t, q, over = np.linalg.solve(np.stack([e, -u, c / l], -1), x[j] - G)
            m = int(np.clip(round(j + q), 0, len(x) - 1))
            if abs(m - j) < 1:
                break
            j = m
        c = np.cross(e, u)
        l = max(np.linalg.norm(c), 1e-9)
        q, over = (float(np.clip(q, -30, 30)), over) if l >= 0.15 else (0.0, 0.0)
        return t, way[j] + q, over, np.degrees(np.arcsin(min(1, l))), c / l, u

    def over(self, first=None):
        """Where the free strand passes the hook: place, direction (both in space), X and Y of the place in the frame of the
        hook, node."""
        f, Q = self.f, self.f.Q
        k = max(self.loop_end + 1, f.i0) if first is None else first
        X, Y, Z = seen_from(f.x[k:], Q)
        best = None
        for i in np.nonzero(Z[:-1] * Z[1:] <= 0)[0]:
            t = Z[i] / (Z[i] - Z[i + 1] + 1e-12)
            x, y = X[i] + t * (X[i + 1] - X[i]), Y[i] + t * (Y[i + 1] - Y[i])
            if -1 < x < 25 * SIZE and (best is None or abs(y) < best[1]):
                best = (i + t, abs(y), x, y)
        if best is None:
            raise Stuck('no strand over the hook')
        j = int(best[0])
        t = best[0] - j
        P = f.x[k + j] * (1 - t) + f.x[k + j + 1] * t
        return P, unit(f.x[min(len(f.x) - 1, k + j + 2)] - f.x[max(k, k + j - 1)]), best[2], best[3], k + j

    def seated(self):
        """How far the strand is from its place in the throat, its node there, and how far it is on the lip's side of the slot at
        both edges of the hook."""
        f, side = self.f, []
        _, _, x, y, j = self.over(first=int(self.held))
        X, Y, Z = (v / SIZE for v in seen_from(f.x[max(int(self.held) - 4, j - 9):j + 10], f.Q))
        for s in (-1.6, 1.6):
            v = [0.0]
            for i in np.nonzero((Z[:-1] - s) * (Z[1:] - s) <= 0)[0]:
                t = (Z[i] - s) / (Z[i] - Z[i + 1] + 1e-12)
                xx, yy = X[i] + t * (X[i + 1] - X[i]), Y[i] + t * (Y[i + 1] - Y[i])
                if xx < 9:
                    v.append(-0.63 * (xx - 5.2) + 0.78 * (yy - 0.4))
            side.append(max(v))
        return np.hypot(x - SEAT[0], y - SEAT[1]), j, side

    def inside(self, tag, off=1.5):
        _, _, x, y, _ = self.over(first=int(self.held))
        if np.hypot(x - SEAT[0], y - SEAT[1]) > off * SIZE:
            raise Stuck(f'{tag}: the loop left the throat')

    def behind(self, G):
        """The strand passes the hook behind the work.  If it does so before the place where the loop was thought to end, the
        loop ends there."""
        try:
            self.over()
            return
        except Stuck:
            pass
        f = self.f
        a = max(f.i0, int(self.first_on))
        X, Y, Z = seen_from(f.x[a:min(len(f.x) - 1, int(self.loop_end) + 2) + 1], f.Q)
        hole = (self.point(G) - f.Q[9:12]) @ f.Q[:3]
        for i in np.nonzero(Z[:-1] * Z[1:] <= 0)[0][::-1]:
            if X[i] < hole - 1.0 and 0 < Y[i] < 10.0 and self.local(f.x[a + i])[2] < 0:
                self.loop_end = a + int(i) - 2
                return

    # ---------------------------------------------------------------- the moves of a stitch
    def shift(self, tag, d=(-0.95, -0.05, -0.30), w=(0.0, 1.0, 0.0), high=7.5, way=11.0):
        """The loop in the throat rides onto the shaft: the hook stands over it, throat up, and goes forward through it."""
        f, t = self.f, self.in_throat()
        neck = 0.5 * (self.local(f.x[max(f.i0, t - 11)]) + self.local(f.x[t + 11]))
        self.go(tag + ' over', [self.seat_at(neck + np.array((0.0, high, 0.5)), d, w)], self.hold(), 0.35)
        self.top = self.in_throat()
        self.loop_end = self.loop_ends()
        self.go(tag + ' ride', [moved(f.Q.copy(), way * self.dir(unit(d)))], self.ride(5.0 / way, 9.0 / way, self.top - 14))
        self.ends_now()
        self.around(tag)

    def ways(self, G, n=6):
        """Directions of the hook through G for the first yarn over, the best first; `score` is how good that is (0: perfect)."""
        yarn, f, out = self.free(), self.f, []
        w = self.local(f.x[:f.i0])
        w = w[np.linalg.norm(w - G, axis=1) < 32]
        for a in np.arange(-0.75, 0.61, 0.15):
            for b in np.arange(-0.2, 1.01, 0.15):
                e = unit((a, b, -1.0))
                try:
                    t, q, over, angle, _, _ = self.crossing(G, e, yarn)
                except Stuck:
                    continue
                if not (2.5 < t < 18 and q > 0.8 and -2.5 < over < 5.0 and angle > 30):
                    continue
                s = (w - G) @ e
                r = np.linalg.norm(w - G - np.outer(s, e), axis=1)[(s > 5.5) & (s < t + 8.0)]
                room = r.min() - SHAFT_R - 1.15 if len(r) else 9.0      # to the other side of the work
                bad = (0.3 * max(0, 2.5 - q) + 0.12 * max(0, 4.5 - t) + 0.06 * max(0, t - 8) + 0.25 * max(0, over - 2.0)
                       + 0.25 * max(0, 0.0 - over) + max(0, 60 - angle) / 40 + 0.35 * np.hypot(a - 0.25, b - 0.25)
                       + 0.5 * max(0, 0.3 - room))
                out.append((bad, e))
        out.sort(key=lambda v: v[0])
        pick = []
        for v in out:
            if len(pick) < n and all(np.linalg.norm(v[1] - p[1]) > 0.2 for p in pick):
                pick.append(v)
        self.score = pick[0][0] if pick else 9.0
        if not pick:
            raise Stuck('the hook does not reach the strand')
        return [e for _, e in pick]

    def through(self, tag, G, e, front=5.0, turn=(5.0, 15.0), n=14):
        """The tip goes to the front of the hole G and through it, then the hook tilts about the hole to the direction e.  The
        strand is then over the throat."""
        e = unit(e)
        t, _, over, angle, _, u = self.crossing(G, e)
        depth, d_in = t + PAST, unit(IN)
        self.say(f'           the strand is {over:.1f} over the hook, {t:.1f} behind the hole, crossing at {angle:.0f} degrees')

        def at(t):
            q = smooth((t - turn[0]) / (turn[1] - turn[0]))
            d = unit(d_in * (1 - q) + e * q)
            return self.pose_at(G + t * d, d, unit(np.cross(d, u)))
        self.go(tag + ' near', [at(-front)], self.finger, 0.4)
        self.ends_now()
        self.go(tag + ' under', [at(-front + (depth + front) * k / n) for k in range(1, n + 1)], self.finger)
        self.around('the loop, behind the hole')
        self.behind(G)

    def take(self, tag, more=4, off=0.8):
        """The hook is under the strand: lift it, draw it into the throat."""
        f, (_, u, _, _, _) = self.f, self.over()
        # a slanted strand is clear of the lip on both sides only further back on the hook
        slant = min(1.6, abs(u @ f.Q[:3]) / max(1e-6, np.hypot(u @ f.Q[3:6], u @ f.Q[6:9])))
        X0 = max(8.4, 6.2 + 3.9 * slant)
        Y0 = 0.4 + (X0 - 5.2) * 0.80 - 1.25 * (1.3 + 0.143 * (X0 - 5.2) - 1.4) - 1.2
        for name, X, Y, how in ((' lift', X0, Y0, (0.0, self.PULL, 0.0, 0.35)), (' catch', 4.6, 0.25, (self.PULL, self.PULL, 0.35, 1.0))):
            P, u, _, _, j = self.over()
            Q = f.Q
            self.held = max(self.loop_end + 1, j - 5)
            w = np.cross(-Q[:3], u)                                     # the throat turns square to the strand
            w = unit(w - (w @ Q[:3]) * Q[:3])
            w = Q[3:6] if w @ Q[3:6] < 0 else w
            self.go(tag + name, [pose(P - SIZE * (X * Q[:3] + Y * w), Q[:3], w)], self.hold(*how))
        for n in range(more + 1):
            d, _, side = self.seated()
            if d < off * SIZE and max(side) < 1.2:
                return
            if n < more:
                self.go(tag + ' draw', [moved(f.Q.copy(), 1.2 * f.Q[:3])], self.hold())
        raise Stuck(tag + ': the yarn is not in the throat')

    def first(self, G, e, out=5.5, low=0.75):
        """Through the hole and under the strand, yarn over, and back out with a new loop."""
        f = self.f
        if f.seat[0] == 0:
            self.ends_now()
        self.through('yo1', G, e)
        self.take('yo1')
        d, q = self.aim(), self.tip() - G
        far = q @ d
        high = q - far * d                                              # back to the middle of the hole, so that the loop
        self.go('lower', [moved(f.Q.copy(), -low * self.dir(high))], self.hold())       # does not drag the stitch along
        self.inside('lower')
        try:
            self.go('pull a', [moved(f.Q.copy(), -(far + out) * self.dir(d))], self.hold())
        except Stuck:
            if self.tip()[2] < 3.8:                                     # else the loop is out far enough
                raise
        self.inside('pull a')

    def lead(self, start, k, n=40, way=0.3, high=2.5, count=26):
        """The hand leads the strand over the edge to the back of the work, while the hook waits in front of the hole."""
        f, first = self.f, len(self.record)
        J = np.arange(self.loop_end + 3, min(self.loop_end + 3 + count, len(f.x) - 1))
        x0, to = self.local(f.x[J]), np.asarray(start, float) + np.arange(len(J))[:, None] * unit(self.S - STRAND)

        def during(f, q):
            e, c = smooth(q / 0.8), J < len(f.x)
            f.home[J[c]] = (self.O + (x0 + (to - x0) * e + np.array((0, high, 0)) * np.sin(np.pi * e)) @ self.F.T)[c]
            f.ka[J[c]] = k * min(1, q / 0.15) * min(1, (1 - q) / 0.15)
            self.finger()
        try:
            self.go('hand', [f.Q.copy()], during, 1e-6 / n)
        finally:
            f.ka[J[J < len(f.x)]] = 0.0
        self.record[first:] = [p._replace(way=way) for p in self.record[first:]]
        self.ends_now()

    def loop_out(self, G):
        """The first half: a loop out of the hole G."""
        if self.f.seat[0] == 0:
            self.ends_now()
            if self.want == 1:                                          # the strand may lie over the front edge
                for start in ((3.0, 3.5, -4.0), (3.0, 3.0, -5.0)):
                    try:
                        self.ways(G)
                    except Stuck:
                        pass
                    if self.score < 0.7:
                        break
                    self.lead(start, 3.0 if start[2] > -4.5 else 8.0)
                self.ends_now()
        try:
            ways = self.ways(G)
        except Stuck:
            ways = [unit(e) for e in WAYS_IN]
        self.attempt('first', ways, lambda e: self.first(G, e))

    def over_edge(self, P, want=2.5, edge=6.4):
        """Direction for the second yarn over: from P, over the edge of the work, under the strand behind it."""
        yarn, top = self.free(), None
        for a in np.arange(-1.6, 0.31, 0.1):
            for b in np.arange(-1.4, 0.21, 0.1):
                e = unit((a, b, -1.0))
                G = P + SEAT[0] * e
                try:
                    t, q, over, angle, _, _ = self.crossing(G, e, yarn)
                except Stuck:
                    continue
                low = any(0 < (z - G[2]) / e[2] < t + 9 and G[1] + (z - G[2]) / e[2] * e[1] < edge for z in (1.0, -1.5, -3.5))
                if t < 3 or q < 3 or angle < 25 or low:
                    continue
                good = min(angle / 60, q / 9) - 0.25 * max(0, abs(over - want) - 0.3) - 0.01 * max(0, t - 10)
                if top is None or good > top[0]:
                    top = (good, e)
        if top is None:
            raise Stuck('the hook does not reach the strand behind the edge')
        return top[1]

    def second(self, P, n=12):
        """Up over the edge, yarn over again; the loop in the throat rides onto the shaft on the way.  Then through all loops."""
        f = self.f
        e = self.over_edge(P)
        self.go('raise', [self.seat_at(P, e, (0.1, 0.8, -0.4))], self.hold(), 0.35)
        self.inside('raise')
        Q0, G = f.Q.copy(), self.tip()
        t, _, _, _, throat, _ = self.crossing(G, e)
        depth, way = t + PAST, []
        Q1 = self.pose_at(G + depth * e, e, throat)
        self.loop_end = self.loop_ends()
        for k in range(1, n + 1):
            q = blend(Q0, Q1, smooth(k / n / 0.6))
            way.append(pose(self.point(G + depth * k / n * e), q[:3], q[3:6]))
        self.top = self.in_throat()
        self.go('yo2 under', way, self.ride(5.0 / depth, 10.0 / depth, f.i0 - 1))
        self.around('second loop')
        self.take('yo2')
        self.both()

    def both(self, out=2.5, n=6):
        """Through all loops, until the tip is on the near side of the edge."""
        f, d = self.f, self.aim()
        f.finger[3] = 0.0
        X, Y, Z = seen_from(f.x[f.i0:self.loop_end], f.Q)
        back = max(8.0, float(X[np.hypot(Y, Z) < 5.5].max()) + out)
        for _ in range(n):
            self.go('through both', [moved(f.Q.copy(), -back / n * self.dir(d))], self.hold())
            self.inside('through both')

    def work(self):
        """The whole stitch.  At the end its new loop is on the shaft, but the stitch is still as loose as the hook left it."""
        holes = self.ball.hole(self.s).centres
        self.loop_out(holes[0])
        if len(holes) > 1:                                              # a decrease
            self.want = 2
            self.shift('first of two')
            self.loop_out(holes[1])
        self.want = 1 + len(holes)
        self.attempt('second', [np.add(p, holes.mean(0)) for p in OVER_EDGE], self.second)
        self.want, B = 1, self.ball
        self.first_on = self.f.i0 + int(round(B.arc[B.first[self.s + 1]] - self.arc)) - 4
        self.shift('new loop')
