"""What a crocheter does with the hook: go somewhere, catch the yarn, slide a loop onto the shaft, turn the work.

Frames.  The *work* frame: the ring lies in the plane z = 0 around the origin, x right, y up, z towards the viewer.  The
yarn is solved in it.  The *place* frame is the work frame turned by `place` degrees, so that the place where the stitch
is made is on top; the moves are written in it.  The *screen* frame is what the camera sees: the work can be turned in
it (`rot`) and tilted (`tilt`), while the supply point, where the hand holds the yarn, stays where it is on the screen.
"""
from __future__ import annotations

import time
from typing import NamedTuple

import numpy as np

from .hook import SEAT, blend, moved, pose, unit
from .yarn import CLOSED, Yarn, finished_gap

UP = np.array((0.0, 1.0, 0.0))
TOP = np.array((0.0, 12.0, 0.0))            # the work tilts about the horizontal line through this point
# places in the throat, in the hook's frame (X, Y): a strand comes in over the lip and lies at SEAT;
# a loop leaves through the mouth onto the shaft
LIP, MOUTH, ON_SHAFT, BOTTOM = (np.array(v) for v in ((8.6, 3.5), (9.0, 3.9), (12.4, 3.75), SEAT))


def turn_z(deg):
    a = np.radians(deg)
    return np.array([(np.cos(a), -np.sin(a), 0), (np.sin(a), np.cos(a), 0), (0, 0, 1.0)])


def turn_x(deg):
    a = np.radians(deg)
    return np.array([(1.0, 0, 0), (0, np.cos(a), -np.sin(a)), (0, np.sin(a), np.cos(a))])


class Record(NamedTuple):
    """The scene after one step of the hook."""
    move: str
    x: np.ndarray                           # yarn nodes, work frame
    Q: np.ndarray                           # hook pose, work frame
    S: np.ndarray                           # supply point, work frame
    i0: int                                 # nodes before this one are the finished ring
    path: float                             # how far the hook has travelled (or the work has turned) so far
    W: np.ndarray                           # work frame -> screen frame, 3 x 4


def save_run(path, records, packed=False):
    """All records in one .npz (nodes as float32: a tenth of a micrometre is enough).  packed: sorted by nodes and not by steps,
    so that yarn that stands still takes next to no room."""
    n = np.array([len(r.x) for r in records])
    if packed:
        track = np.full((n.max(), 3, len(n)), np.nan, np.float32)
        for k, r in enumerate(records):
            track[:n[k], :, k] = r.x
        nodes = dict(track=track)
    else:
        nodes = dict(x=np.vstack([r.x for r in records]).astype(np.float32))
    np.savez_compressed(path, move=np.array([r.move for r in records]), n=n, **nodes, Q=np.stack([r.Q for r in records]),
                        S=np.stack([r.S for r in records]), W=np.stack([r.W for r in records]),
                        i0=np.array([r.i0 for r in records]), path=np.array([r.path for r in records]))


def load_run(path) -> list[Record]:
    with np.load(path, allow_pickle=False) as d:
        if 'track' in d:
            track = d['track']
            x = [np.ascontiguousarray(track[:m, :, k]) for k, m in enumerate(d['n'])]
        else:
            x = np.split(d['x'], np.cumsum(d['n'])[:-1])
        return [Record(str(m), *rest)
                for m, *rest in zip(d['move'], x, d['Q'], d['S'], d['i0'].tolist(), d['path'].tolist(), d['W'])]


class Stuck(RuntimeError):
    """A move cannot be done without pulling the yarn through something or stretching it."""


def strand_at(yarn: Yarn, s: float):
    """Place on the free supply strand, s mm after it leaves the work, and its direction there (towards the hand)."""
    x, k, way = yarn.x, yarn.end, 0.0
    while way < s and k < len(x) - 2:
        way += np.linalg.norm(x[k + 1] - x[k])
        k += 1
    return x[k].copy(), unit(x[k + 1] - x[k - 1])


def under_strand(C, u, tipdir, X, Y, throat=None):
    """Pose with the place C of a strand (direction u) at (X, Y, 0) in the hook's frame, the throat towards the strand."""
    d = unit(tipdir)
    n = unit(np.cross(d, u)) if throat is None else throat
    return pose(np.asarray(C) + X * d - Y * n, -d, n)


class Hand:
    """Moves the hook and the work in small steps and records the scene after each of them."""

    PULL, WIDTH, GRIP = 2.0, 2.0, 12.0      # how the hand holds a strand in the throat: pull, half width, stiffness
    TURN_SLIP = 0.5                         # mm the yarn may slip per step while the work turns
    CLEAR = 1.45                            # mm from the hook to the middle of finished yarn while it reaches for a strand

    def __init__(self, yarn: Yarn, place=0.0, step=0.12, log=None):
        self.yarn, self.place, self.ds, self.log = yarn, float(place), step, log
        self.records: list[Record] = []
        self.path = 0.0
        self.rot = self.tilt = 0.0
        self.held = 0                       # first node that can lie in the throat
        self.caught = False                 # there is yarn on the hook
        self.loop_end = yarn.i0             # last node of the loop that lies on the hook
        self.supply = yarn.S.copy()         # the supply point on the screen
        self.t0 = time.time()

    # ---- frames
    @property
    def R(self):
        """place frame -> work frame"""
        return turn_z(self.place)

    def at(self, tip, tipdir, throat):
        """Pose given in the place frame."""
        R = self.R
        return pose(R @ np.asarray(tip, float), -(R @ np.asarray(tipdir, float)), R @ np.asarray(throat, float))

    def seat_at(self, P, tipdir, throat):
        """Pose with the seat of the throat at P (place frame)."""
        d, w = unit(tipdir), np.asarray(throat, float)
        w = unit(w - (w @ d) * d)
        return self.at(np.asarray(P, float) + SEAT[0] * d - SEAT[1] * w, d, w)

    def screen(self):
        A = turn_x(self.tilt) @ turn_z(-self.rot)
        return np.hstack([A, (TOP - turn_x(self.tilt) @ TOP)[:, None]])

    # ---- the basic move
    def _record(self, name, way):
        y = self.yarn
        self.path += way
        self.records.append(Record(name, y.x.astype(np.float32), y.Q.copy(), y.S.copy(), y.i0, self.path, self.screen()))

    def _check(self, name, ok, note):
        a, b = self.yarn.gaps()
        if self.log:
            self.log('%-12s %-22s yarn %.2f  hook %.2f  ring %.2f  %5.1f s' % (
                name, note, a, b, self.yarn.finished_gap(), time.time() - self.t0))
        if not ok:
            raise Stuck(f'{name}: the hook cannot go on from {np.round(self.yarn.Q[9:12], 2)}')
        if self.caught and b > self.yarn.p['r'] + 1.2:       # a loose loop round the shaft may well hang clear of it
            raise Stuck(f'{name}: the yarn has slipped off the hook')

    def go(self, name, poses, during=None):
        """Through all the poses; `during(yarn, share)` can change how the hand holds the yarn on the way."""
        way = [self.yarn.Q.copy()] + list(poses)
        lens = [max(np.linalg.norm(b[9:12] - a[9:12]), np.linalg.norm(b[9:12] + 30 * b[:3] - a[9:12] - 30 * a[:3]),
                    3.5 * np.linalg.norm(b[3:6] - a[3:6]), 1e-6) for a, b in zip(way[:-1], way[1:])]
        total, done, ok = sum(lens), 0.0, True
        for a, b, L in zip(way[:-1], way[1:], lens):
            n = max(1, int(np.ceil(L / self.ds)))
            for q in range(1, n + 1):
                if during is not None:
                    during(self.yarn, (done + L * q / n) / total)
                ok = self.yarn.step(blend(a, b, q / n))
                self._record(name, L / n)
                if not ok:
                    break
            done += L
            if not ok:
                break
        self._check(name, ok, '%.1f mm' % total)

    # ---- the hand on the yarn
    def hold(self, pull0=PULL, pull1=PULL, way0=1.0, way1=1.0):
        """The caught strand is held in the throat; way: from the lip (0) to the bottom (1)."""
        def during(y, q):
            place = LIP + (BOTTOM - LIP) * (way0 + (way1 - way0) * q)
            y.seat = np.array([self.GRIP, float(self.held), pull0 + (pull1 - pull0) * min(1, 3 * q), *place, self.WIDTH])
        return during

    def _steer(self, d, plan):
        """The direction nearest to d in which the hook passes the finished yarn without touching it."""
        a = unit(np.cross(d, UP))
        b = np.cross(a, d)
        best = None
        for k in range(0, 13):                           # rings of directions, 2.5 degrees apart
            for g in np.linspace(0, 2 * np.pi, max(1, 6 * k), endpoint=False):
                t = np.radians(2.5 * k)
                e = np.cos(t) * d + np.sin(t) * (np.cos(g) * a + np.sin(g) * b)
                near, under, up, end, _ = plan(e)
                way = [near, under, blend(under, up, 0.5), up, end]
                gap = min(finished_gap(self.yarn.x, self.yarn.i0, Q) for Q in way)
                if best is None or gap > best[0]:
                    best = (gap, e, k)
            if best[0] >= self.CLEAR:
                break
        if self.log and best[2]:
            self.log('%-12s turned the hook by %.1f degrees to clear the ring by %.2f' % ('', 2.5 * best[2], best[0]))
        return best[1]

    def catch(self, tag, C, u, tipdir=None, gate=None, side=1, lift=(4.4, 0.6), X=10.0, start=14.0, back=5.5, roll=(0, 0)):
        """Yarn over: go under the strand at its place C, lift it, draw it into the throat.

        The hook points along `tipdir` (place frame), or passes through the point `gate`.  side: 1 or -1, on which side of
        the strand it goes past; start: how far before the strand it begins; roll: degrees the throat turns away from the
        supply strand.  Returns the direction."""
        R = self.R

        def plan(d):
            """Poses for the direction d (None: through the gate): under the strand, the strand lifted, caught."""
            aim = []
            for Y in lift:
                e = unit(C - R @ np.asarray(gate, float)) if d is None else d
                for _ in range(60 if d is None else 1):
                    n = side * unit(np.cross(e, u))
                    if d is None:
                        e = unit(C - Y * n - R @ np.asarray(gate, float))
                aim.append((e, n))
            (d0, n0), (d1, n1) = aim
            w = unit(u - (u @ d1) * d1)
            up, end = (under_strand(C, u, d1, X - way, lift[1], np.cos(np.radians(a)) * n1 - np.sin(np.radians(a)) * w)
                       for way, a in ((0.0, roll[0]), (back, roll[1])))
            under = under_strand(C, u, d0, X, lift[0], n0)
            return moved(under, -start * d0), under, up, end, d1
        near, under, up, end, d1 = plan(None if tipdir is None else self._steer(R @ unit(tipdir), plan))
        self.go(tag + ' near', [near])
        self.go(tag + ' under', [under])
        self.held = max(self.loop_end, self.yarn.i0) + 6
        self.go(tag + ' lift', [up], during=self.hold(0.0, self.PULL, 0.0, 0.35))
        self.go(tag + ' catch', [end], during=self.hold(self.PULL, self.PULL, 0.35, 1.0))
        self.caught = True
        return d1

    def slide(self, tag, way=(7.0, 6.0), drop=(1.0, 1.0)):
        """The hook goes forward through the loop in its throat: the loop comes up the ramp and lies on the shaft."""
        y, q = self.yarn, self.yarn.Q.copy()
        self.loop_end = y.end
        a, down, first = q[:3], self.R @ UP, float(self.held)

        def ride(y, f):
            w = 2 * f
            place = BOTTOM + (MOUTH - BOTTOM) * w if w < 1 else MOUTH + (ON_SHAFT - MOUTH) * (w - 1)
            y.seat = np.array([self.GRIP, first, self.PULL, *place, self.WIDTH * max(0.0, 1 - w)])

        def close(y, f):                    # from now on this loop glides over whatever lies in the throat
            y.fill[y.i0 - 1:self.loop_end + 3] = CLOSED * min(1, f / 0.6)
            y.seat[0] = 0
        self.go(tag + ' a', [moved(q, -way[0] * a - drop[0] * down)], during=ride)
        self.go(tag + ' b', [moved(q, -sum(way) * a - sum(drop) * down)], during=close)
        y.seat[0] = 0

    # ---- the hand on the work
    def turn(self, name, rot, tilt=0.0):
        """The work turns in the hand; the hook goes with it, and the supply point stays where it is on the screen."""
        y, r0, t0, ok = self.yarn, self.rot, self.tilt, True
        n = max(2, int(max(abs(rot - r0), abs(tilt - t0)) / 0.7))
        y.loose = 8 + (int(self.held) if y.seat[0] > 0 else self.loop_end)
        y.turning = self.TURN_SLIP
        y.settle_friction()
        for k in range(1, n + 1):
            self.rot = r0 + (rot - r0) * k / n
            self.tilt = t0 + (tilt - t0) * k / n
            y.S = turn_z(self.rot) @ (turn_x(-self.tilt) @ (self.supply - TOP) + TOP)
            y.down = turn_z(self.rot) @ (turn_x(-self.tilt) @ -UP)
            ok = y.step(y.Q.copy())
            self._record(name, 0.4)
            if not ok:
                break
        y.turning = 0.0
        y.settle_friction()
        self._check(name, ok, 'turned %.0f, tilted %.0f' % (self.rot, self.tilt))
