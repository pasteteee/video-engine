"""Every stitch for itself.

A stitch begins with its loop on the shaft and the hook in front of its hole (`Single`, always made in the same way), and it
ends, when it has gone home into the fabric and the hook has gone on to the next hole, with the yarn exactly where the next
stitch begins.  So stitches that are solved apart from each other, on as many processors as there are, are one unbroken
movement, and no error grows from stitch to stitch.  Where no such beginning can be made (a strand is in the way) two stitches
are solved in one go.  About one minute per stitch."""
from __future__ import annotations

import os
import pickle
import traceback

import numpy as np
from scipy.interpolate import CubicSpline

from ..stitches.yarn import PARAMS
from .fabric import YARN
from .forces import hook_gaps
from .hook import ROD, SEAT, SIZE, blend, pose, unit
from .light import grid, yarn_gap
from .stitch import IN, STRAND, Stitch, Stuck, smooth

D_IN, FRONT = unit(IN), 5.0             # the hook waits so far in front of the hole
BACK = 170                              # so many stitches of the finished work are carried along
HOME = 5.0                              # a stitch that is farther from its place in the end is made once more, with other steps
CUTS, HIGH, OFF = (19.5, 18.7, 20.2, 21.0, 22.0), (5, 6.5, 8, 9.5), ((0, 0, -2.0), (0, 0, 0), (0, 1.5, -2.0))


def waits(toy, s):
    """The hook in front of the hole of stitch s, in the frame of the hole."""
    return pose(-FRONT * D_IN, -D_IN, unit(np.cross(D_IN, unit(toy.supply(s)))))


def begin(ball, s, hand, cut, up, off):
    """Everything before stitch s is finished, its loop lies in the throat of the hook, `up` over the hole.  hand: direction to
    the hand; cut: node of the cell where the loop is out at the back; off: where the strand goes there."""
    hole, x = ball.hole(s), ball.x
    O, F, (a, e, o) = hole.O, hole.F, ball.neck(s, cut)
    d, w = F @ unit((-0.62, -0.45, -0.64)), F @ unit((-0.3, 0.9, -0.2))
    Q = pose((0, 0, 0), -d, unit(w - (w @ d) * d))

    def on_hook(X, Y, Z):
        return X * Q[:3] + Y * Q[3:6] + Z * Q[6:9]
    Q[9:12] = 0.5 * (x[a] + x[e]) + up * F[:, 1] - F[:, 0] + 3.0 * F[:, 2] - on_hook(*SEAT, 0.0)
    round_it = [(-2.6, -3.0), (-0.9, -3.75), (0.35, -2.7), (0.3, -1.3), (0.3, 0.0), (0.3, 1.3), (0.35, 2.7), (-0.9, 3.75), (-2.6, 3.0)]
    P = np.vstack([x[a - 2:a + 1], x[a] + F @ np.array((0.7, 2.0, -0.4)),
                   [Q[9:12] + on_hook(SEAT[0], SIZE * Y, SIZE * Z) for Y, Z in round_it],
                   x[e] + F @ np.array((-0.5, 2.2, 1.3)), x[e:o + 1], x[o] + F @ np.asarray(off, float) + 4.0 * (F @ hand)])
    t = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1) ** 0.5)]
    g = CubicSpline(t, P)(np.linspace(t[2], t[-1], 4000))
    way = np.r_[0, np.cumsum(np.linalg.norm(np.diff(g, axis=0), axis=1))]
    k = np.linspace(0, way[-1], int(round(way[-1])) + 1)                # nodes 1.0 apart
    loop = np.stack([np.interp(k, way, g[:, c]) for c in range(3)], -1)
    S = O + F @ STRAND + 95.0 * (F @ hand)
    v = S - loop[-1]
    n = np.linalg.norm(v)
    strand = loop[-1] + v / n * np.arange(1.0, n - PARAMS['supply'], 1.0)[:, None]
    lo, more = max(0, a - BACK * 26), len(loop) + len(strand)
    return dict(x=np.vstack([x[lo:a], loop, strand]), w=np.r_[np.ones(a - lo), np.zeros(more)],
                rad=np.r_[ball.rad[lo:a], np.full(more, YARN['r'])], i0=a - lo, S=S, Q=Q, O=O, F=F)


def passages(p, centres, reach=4.5, low=3.4):
    """Where a strand goes through the holes: for every hole the place of the first way out to the front and of the last way
    back, counted in nodes; None if it does not go through them."""
    out = []
    for g in centres:
        q = p - g
        z, up, down = q[:, 2], [], []
        for i in np.nonzero(z[:-1] * z[1:] <= 0)[0]:
            t = z[i] / (z[i] - z[i + 1] + 1e-15)
            v = q[i] + t * (q[i + 1] - q[i])
            if np.hypot(v[0], v[1]) < reach and v[1] < low:
                (up if z[i + 1] > z[i] else down).append(i + t)
        down = [v for v in down if up and v > up[0] + 8]
        if not up or not down:
            return None
        out += [up[0], down[-1]]
    return out if all(a < b for a, b in zip(out[:-1], out[1:])) else None


class Single(Stitch):
    EARLY, FIRM = 0.30, 6.0             # from which share of the way home the yarn is led to its goal, and how firmly
    NEED, TRIES = 1.75, 14              # a start is good if strands are nowhere closer; else the best of so many is taken

    def __init__(self, toy, ball, s, step=0.4, log=None):
        """The start is made with the same steps whatever the steps of the stitch are: the stitch before ends exactly there."""
        self.toy, best, seen = toy, None, 0
        for cut, up, off in ((c, u, o) for c in CUTS for u in HIGH for o in OFF):
            if best is not None and (best[0] >= self.NEED or seen >= self.TRIES):
                break
            try:
                super().__init__(ball, s, begin(ball, s, toy.hand(s), cut, up, off))
                self.arc, self.S = ball.arc[ball.first[s]], self.local(self.f.S)
                self._ready()
            except Stuck:
                continue
            seen += 1
            near = self._tight()
            if best is None or near > best[0]:
                best = near, dict(self.__dict__)
        if best is None:
            raise Stuck('no start')
        self.__dict__ = best[1]
        self.near, self.step, self.log, self.lo = best[0], step, log, max(0, ball.first[s] - BACK * 26)

    def _ready(self):
        """The loop rides onto the shaft and the hook goes to the front of the hole."""
        self.shift('start')
        q, F = waits(self.toy, self.s), self.F
        self.go('start near', [pose(self.O + F @ q[9:12], F @ q[:3], F @ q[3:6])], self.finger)
        self.ends_now()
        self.around('the start')

    def _tight(self):
        x = self.f.x
        link = np.ones(len(x), bool)
        link[-1] = False
        return float(yarn_gap(np.nonzero(np.linalg.norm(x - self.O, axis=1) < 26)[0], x, link, grid(x))[0])

    def goal(self):
        """How the yarn lies now, from the first node of the loop to the hand: there the stitch before has to end."""
        f = self.f
        x = f.x[f.i0:]
        v = f.S - x[-1]
        n = max(1, int(round(np.linalg.norm(v))))
        d = hook_gaps(f.x, f.i0, len(f.x), f.Q, np.zeros(len(f.x)))
        on = np.nonzero((d < 1.6) & ((x - f.Q[9:12]) @ f.Q[:3] > 3))[0]
        return dict(x=np.vstack([x, x[-1] + v * np.arange(1, n + 1)[:, None] / n]), Q=f.Q.copy(), O=self.O.copy(), F=self.F.copy(),
                    last=int(on.max()) if len(on) else 40)

    def on(self, goal=None):
        """The stitch goes home; if the yarn gets stuck on the way, once more with a lighter hand.  Without a goal the next stitch
        begins wherever the loop and the strand come to lie."""
        snap, S, why = self.snap(), self.S.copy(), None
        for pull, step, firm in ((2.0, 0.4, 2.5), (2.0, 0.4, 1.2), (2.0, 0.3, 0.6), (0.8, 0.3, 0.3)):
            self.f.most = 0.28
            try:
                self._home(goal, pull, step, firm)
                return
            except Stuck as x:
                why = x
                self.say(f'   ... going home, pull {pull}, firm {firm}: {x}')
                self.restore(snap)
                self.S = S.copy()
        raise why

    def _home(self, goal, pull, step, firm, n=16, late=0.6):
        """The yarn of the stitch goes to its place in the fabric, the hook with the new loop goes to the front of the next hole,
        and the loop and the strand go where the next stitch begins (goal).  pull: of the hand, for a moment, so that the loop
        closes on the shaft; firm: how firmly the stitch is brought to its place."""
        f, B, s, i0, a0 = self.f, self.ball, self.s, self.f.i0, self.arc
        k = int(round(B.arc[B.first[s + 1]] - a0))                      # nodes of the stitch
        # Which place of the finished stitch every node has: the yarn between two passages through the hole is spread evenly,
        # and what is too much slides on into the new loop.
        hole = B.hole(s)
        there = list(hole.at + B.arc[B.first[s]] - a0)
        now = passages(self.local(f.x[i0:i0 + k + 60]), hole.centres)
        m = c = np.array([0.0, 1.0])
        if now is not None:
            m, c = np.r_[0.0, now, now[-1] + (k - there[-1])], np.r_[0.0, there, k]

        def place(i):
            return np.interp(i, m, c) + np.maximum(0, i - m[-1])
        I = np.arange(int(max(k, np.ceil(m[-1]))) + 3)
        N, g0 = i0 + I, place(I)
        r0, r1 = f.rest[N].copy(), np.linalg.norm(B.at(a0 + I + 1) - B.at(a0 + I), axis=1)
        # the frame, the hook and the hand go to the next hole; the hook as it is seen from the hole
        F0, S0, S1, following = self.F, self.S.copy(), self.toy.supply(s + 1), B.hole(s + 1)
        fr0, fr1 = self.frame(), np.r_[following.F[:, 0], following.F[:, 1], following.F[:, 2], following.O]
        q0 = np.r_[f.Q[:3] @ F0, f.Q[3:6] @ F0, f.Q[6:9] @ F0, self.local(f.Q[9:12])]
        q1 = waits(self.toy, s + 1)

        def show(fr):
            self.F, self.O = np.stack([fr[:3], fr[3:6], fr[6:9]], -1), fr[9:12].copy()

        def hook(q):
            e = q * q * (3 - 2 * q)
            fr, p = blend(fr0, fr1, e), blend(q0, q1, e)
            F = np.stack([fr[:3], fr[3:6], fr[6:9]], -1)
            p[9:12] += np.array((0, 0, 3.0)) * np.sin(np.pi * e)
            return pose(fr[9:12] + F @ p[9:12], F @ p[:3], F @ p[3:6])
        # the places of the next start, carried along with the hook (the loop) and with the hole (the strand)
        if goal:
            Q, strand = goal['Q'], (goal['x'] - goal['O']) @ goal['F']
            loop = np.stack([(goal['x'] - Q[9:12]) @ Q[v:v + 3] for v in (0, 3, 6)], -1)
            mix = smooth((np.arange(len(strand)) - goal['last'] - 2) / 12.0)[:, None]

        def during(f, q):
            e = q * q * (3 - 2 * q)
            show(blend(fr0, fr1, e))
            self.S = S0 + (S1 - S0) * e
            f.S, f.down, f.center = self.point(self.S), self.dir((0, -1.0, 0)), self.O
            f.p['T'] = YARN['T'] + (pull - YARN['T']) * np.sin(np.pi * min(1, q / 0.85)) ** 2
            self.finger()
            z = smooth((q - 0.08) / 0.72)                               # the yarn slides along its way to its place
            g = g0 * (1 - z) + I * z
            f.home[N], f.rad_home[N] = B.at(a0 + g), np.interp(a0 + g, B.arc, B.rad)
            v = np.clip((q - 0.1) / late - 0.35 * np.clip(g / k, 0, 1), 0, 0.65) / 0.65
            v = v * v * (3 - 2 * v) * np.clip(k + 0.5 - g, 0, 1)        # it becomes fabric, from its beginning on
            f.w[N], f.rest[N] = v, r0 * (1 - v) + r1 * v
            f.shares()
            f.ka[N] = f.ka0 * v * (1 + 4 * (1 - q))
            r = np.clip((q - self.EARLY) / (0.97 - self.EARLY), 0, 1)
            if goal and r > 0:
                J = np.arange(i0, len(f.x))
                u = place(J - i0) * (1 - z) + (J - i0) * z - k
                c = (u >= 0) & (u < len(strand) - 1)
                J, u = J[c], u[c]
                a, w = u.astype(int), (u - u.astype(int))[:, None]
                G = (f.Q[9:12] + loop[:, :1] * f.Q[:3] + loop[:, 1:2] * f.Q[3:6] + loop[:, 2:] * f.Q[6:9]) * (1 - mix)
                G = G + (self.O + strand @ self.F.T) * mix
                G = G[a] * (1 - w) + G[a + 1] * w
                far = np.minimum(3.0, 0.5 * np.linalg.norm(G - f.x[J], axis=1))
                f.home[J] = G + np.outer(far * np.sin(np.pi * r) * mix[a, 0], self.F[:, 1])
                f.ka[J] = self.FIRM * r**3
                f.ka[N[:k]] = np.maximum(f.ka[N[:k]], firm * r**3)
        try:
            self.go('on', [hook(j / n) for j in range(1, n + 1)], during, step)
        finally:
            f.p['T'] = YARN['T']
        show(fr1)
        M, self.left = N[:k], (0.0, 0.0)
        if goal:
            J, last = np.arange(i0 + k, min(len(f.x), i0 + k + len(strand))), goal['last'] + 4
            off = np.linalg.norm(f.x[J] - goal['x'][:len(J)], axis=1)
            self.left = float(off[:last].max()), float(off[last:].max()) if len(off) > last else 0.0
        self.off = float(np.linalg.norm(f.x[M] - f.home[M], axis=1).max())
        f.w[N], f.rest[N] = 0.0, YARN['h']
        f.w[M], f.rest[M], f.fill[M] = 1.0, r1[:k], ROD
        f.i0, f.most = i0 + k, YARN.get('most', 0.15)
        f.shares()
        f.select()
        f.settle_friction()
        self.arc, self.s, self.nodes = self.arc + k, s + 1, (i0, k)
        self.ends_now()


# ---------------------------------------------------------------- all stitches of a toy
def name(s):
    return f's{s:03d}.pkl'


def solve(toy, ball, s, log=None, last=None):
    """The record of stitch s, from the hook in front of its hole to the hook in front of the next one; if there is no beginning
    for the next stitch, that one as well, and so on: a list.  It is empty if s itself has no beginning (then the stitch before
    makes it), and None if no way was found.  last: all stitches up to this one in one go."""
    goals, last = [], s if last is None else last
    while len(goals) <= last - s or goals[-1] is None:
        if len(goals) > last - s + 5:
            raise Stuck(f'no beginning for stitch {s + len(goals)} and the ones before')
        try:
            goals.append(Single(toy, ball, s + len(goals) + 1).goal())
        except Stuck:
            goals.append(None)
    best = None
    for step in (0.4, 0.25, 0.32):
        try:
            m = Single(toy, ball, s, step, log)
        except Stuck:
            return []
        try:
            out = [_one(m, s + j, goal) for j, goal in enumerate(goals)]
        except (Stuck, np.linalg.LinAlgError, ValueError, IndexError) as x:
            if log:
                log(f'stitch {m.s} with steps of {step}: {x}' + ('' if isinstance(x, Stuck) else '\n' + traceback.format_exc()))
            continue
        off = max(one['off'] for one in out)
        if best is None or off < max(one['off'] for one in best):
            best = out
        if off < HOME:
            break                                                       # else a part of it is caught somewhere on its way home
    return best


def _one(m, s, goal):
    m.work()
    m.on(goal)
    (i0, k), x = m.nodes, m.f.x
    got = dict(stitch=s, kind=m.ball.spots[s].kind, record=m.record, i0=i0, nodes=k, lo=m.lo, x=x.astype(np.float32),
               home=m.f.home[i0:i0 + k].astype(np.float32), start=m.near, off=m.off, left=m.left)
    m.record = []
    m.note('start', 0.0)
    return got


def unfold(got):
    """The yarn (from node lo of the ball on) after every step of a stitch."""
    record, x = got['record'], got['x']
    n = max(len(x), max(p.n for p in record))
    x, seen = np.vstack([x, np.repeat(x[-1:], n - len(x), 0)]).astype(float), np.zeros(n, bool)
    for p in record:                    # nodes that a step does not tell are where an earlier one has left them, or as in the end
        k = p.live[~seen[p.live]]
        x[k] = p.x[np.searchsorted(p.live, k)]
        seen[k] = True
    for p in record:
        x[p.live] = p.x
        yield x[:p.n].astype(np.float32)


def save(got, folder):
    """One file per stitch: s008.pkl, ..."""
    for one in got:
        part = folder / f'new_{one["stitch"]:03d}'
        with open(part, 'wb') as out:
            pickle.dump(one, out)
        os.replace(part, folder / name(one['stitch']))
