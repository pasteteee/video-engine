"""The shape of the stitch: where a single crochet's yarn lies when it is finished, and how a loop sits in the
hook's throat and on its shaft. The yarn itself is still links with contacts (sim.py); these curves are what the
hook and the fingers lead it along.

Round 1 is worked over the ring. A point of the work is given by (w, u, o): w mm along the ring in the direction of
work (counter-clockwise seen from the front: right to left at the top), u mm outwards from the ring strand, o mm
towards the crocheter.

Every stitch is laid in the order the yarn runs, as four pieces:
    pre  - along the back from the junction of the previous stitch down to the place the hook went in (3 points)
    leg  - the loop that was pulled up: under the ring to the front, up the front, back over the ring
           strand round the base of the top loop, down the front, under the ring to the back         (9 points)
    post - up the back to the junction                                                               (3 points)
    top  - the loop that was pulled through the leg loop and the top loop of the stitch before: up
           through both, along the top edge, round the junction of the next stitch and back          (9 points)
"""
from __future__ import annotations

import numpy as np

from . import rope

NL = 9


def catmull(P, per=0.35):
    """Smooth dense polyline through the control points (centripetal-ish Catmull-Rom, sampled every `per` mm)."""
    P = np.asarray(P, float)
    if len(P) < 3:
        return P
    Q = np.vstack([2 * P[0] - P[1], P, 2 * P[-1] - P[-2]])
    out = [P[0]]
    for i in range(1, len(Q) - 2):
        p0, p1, p2, p3 = Q[i - 1], Q[i], Q[i + 1], Q[i + 2]
        m = max(2, int(np.ceil(np.linalg.norm(p2 - p1) / per)))
        t = (np.arange(1, m + 1) / m)[:, None]
        out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t
                          + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
    return np.vstack(out)


class Path:
    """A curve with its arc length, to put links on at equal spacing."""
    def __init__(self, ctrl):
        self.X = catmull(ctrl)
        self.s = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(self.X, axis=0), axis=1))])
        self.length = float(self.s[-1])

    def at(self, s):
        s = np.asarray(s, float)
        return np.stack([np.interp(s, self.s, self.X[:, k]) for k in range(3)], -1)


# One finished stitch, as (w - hole, u, o). Laid by hand for the way the loops go through each other, then relaxed
# until no two strands are closer than a squeezed yarn allows.
A0 = 8.6
PRE = [(-6.56, 1.94, -4.00), (-3.28, 0.18, -4.16), (-2.19, -1.92, -3.12)]
LEG = [(-1.81, -3.14, -0.16), (-1.87, -1.56, 2.84), (-1.71, 1.11, 3.34),
       (-2.49, 4.50, 0.39), (0.87, 5.74, -4.81), (3.33, 3.32, -0.20),
       (1.80, 1.34, 3.33), (1.87, -1.55, 2.83), (1.82, -3.13, -0.17)]
POST = [(1.86, -1.69, -3.00), (0.59, -0.22, -3.37), (-1.41, 2.01, -2.54)]
TOP = [(-0.21, 3.33, 1.20), (0.63, 5.13, 2.59), (2.63, 8.50, 3.28),
       (10.37, 5.84, 5.37), (11.59, 5.35, 1.64), (10.54, 7.72, -2.31),
       (2.75, 9.45, 0.23), (1.12, 5.69, -0.13), (0.63, 3.36, -2.50)]


class Ring:
    """The frame of round 1: the ring strand is a circle of radius R in the XY plane, centre at the origin.
    phi0 is the angle (radians) of w = 0; the fingers turn the work by changing it."""
    def __init__(self, R=20.0, a=8.6, r=1.5, phi0=np.pi / 2):
        self.R = float(R); self.a = float(a); self.r = float(r); self.phi0 = float(phi0)
        self.R0 = self.R       # the ring as it was laid; closing it makes R smaller
        self.wa = 0.0          # the place of the work that stays put while the ring closes
        self.Ht = 6.4          # height of the top edge (centre of the V) above the ring strand
        self.apex = (5.6, -3.4)  # (u, o) of the top of the leg loop: it hugs the base of the top loop from behind
        self.lean = 0.9        # the junction sits this many mm further on than the hole

    def W(self, w, u, o):
        if self.R == self.R0:
            ph = self.phi0 + w / self.R
            return np.array([(self.R + u) * np.cos(ph), (self.R + u) * np.sin(ph), o])
        return self._closing(w, u, o) - self._closing(self.wa, self.Ht, 0.0) + self._anchor()

    def _anchor(self):
        ph = self.phi0 + self.wa / self.R0
        return np.array([(self.R0 + self.Ht) * np.cos(ph), (self.R0 + self.Ht) * np.sin(ph), 0.0])

    def _closing(self, w, u, o):
        """The ring has been pulled smaller. A stitch keeps its size, its yarn has no more and no less length
        than before: so the stitches cannot stand as far out as they did. They lean back round the ring strand,
        the work cups, and what changes is the room between one stitch and the next."""
        R, R0 = self.R, self.R0
        ct = min(1.0, R / R0); st = np.sqrt(1.0 - ct * ct)
        u1 = u * ct + o * st
        o1 = -u * st + o * ct
        # a stitch that keeps its size, in the measure of the ring. On the inside of the ring there is no room
        # for that: there the yarn of a stitch and the room after it are squeezed alike.
        s0 = min(1.0, (R0 + u) / R0 * R / max(R + u1, 0.25 * R))
        j = np.floor((w - self.hole(0) + 2.4) / self.a)
        h = self.hole(0) + j * self.a
        q = w - h                                    # -2.4 .. 6.2: the stitch itself, then the room after it
        if q <= 2.4:
            we = h + q * s0
        else:
            f = (q - 2.4) / (self.a - 4.8)
            we = h + 2.4 * s0 + f * (self.a - 4.8 * s0)
        ph = self.phi0 + self.wa / R0 + (we - self.wa) / R
        return np.array([(R + u1) * np.cos(ph), (R + u1) * np.sin(ph), o1])

    def Wn(self, pts):
        return np.array([self.W(*p) for p in pts])

    # stitch g takes w from g*a to (g+1)*a
    def hole(self, g):
        return g * self.a + 0.35 * self.a

    def ptop(self, g):
        """The junction of stitch g: where its top loop comes up through the leg loop and the top loop of the
        stitch before."""
        return self.hole(g) + self.lean

    def hole_centre(self, g):
        """World point the hook's axis passes through when it goes under the ring for stitch g."""
        return self.W(self.hole(g), -(self.r + rope.HOOK_R + 0.5), 0.0)

    def _at(self, g, T, far=()):
        h = self.hole(g)
        da = self.a - A0               # points that belong to the neighbouring stitch move with the pitch
        return [(h + w + (da * far[k] if far else 0.0), u, o) for k, (w, u, o) in enumerate(T)]

    def pre(self, g):
        if g == 0:                     # the yarn comes from where the ring crosses itself
            h = self.hole(0)
            return [(h - 6.0, 1.2, -3.2), (h - 3.6, -0.6, -3.3), (h - 1.9, -1.7, -3.0)]
        return self._at(g, PRE, (-1, 0, 0))

    def leg(self, g):
        return self._at(g, LEG)

    def post(self, g):
        return self._at(g, POST)

    def top(self, g):
        return self._at(g, TOP, (0, 0, 0, 1, 1, 1, 0, 0, 0))

    def finished(self, g0, g1, last_top=True):
        """Control points (world) of stitches g0..g1-1 lying finished."""
        P = []
        for g in range(g0, g1):
            P += self.pre(g) + self.leg(g) + self.post(g)
            if g < g1 - 1 or last_top:
                P += self.top(g)
        return self.Wn(P)


# ---------------------------------------------------------------------------------------- loops held by the hook
def _frame(hook, flip, away=None):
    """World frame of a loop on the hook: along the hook, the side of the hook it lies over, and the side its
    first leg hangs on. A loop lies over the side of the hook that is away from its bases (`away`: the vector
    from the bases to the loop), or over the top when that is not given or does not say."""
    ax = hook.axis
    top = np.array([0.0, 1.0, 0.0]); top = top - ax * (top @ ax); top = top / np.linalg.norm(top)
    if away is not None:
        v = away - ax * (away @ ax)
        n = float(np.linalg.norm(v))
        if n > 1e-6:
            k = min(1.0, n / 3.0)
            t = v / n * k + top * (1 - k)
            if np.linalg.norm(t) > 1e-3:
                top = t / np.linalg.norm(t)
    s = np.cross(ax, top)
    return ax, top, (s if flip else -s)


def _stems(bi, a, b, bo, stems):
    """Where the two legs of a loop leave the work. A leg does not run straight from its base to the hook: it
    first comes out of the work the way it lies in the finished stitch (stems: the points after base_in and
    before base_out there, or None for a leg that is still plain strand)."""
    mi = bi + (a - bi) * 0.5 if stems is None or stems[0] is None else stems[0] * 0.75 + a * 0.25
    mo = bo + (b - bo) * 0.5 if stems is None or stems[1] is None else stems[1] * 0.75 + b * 0.25
    return mi, mo


def on_shaft(hook, x, base_in, base_out, r, slack=0.0, flip=False, stems=None):
    """A loop hanging on the shaft at x (mm from the tip): up from base_in, over the shaft, down to base_out.
    Its first leg hangs on the hook's right seen from the handle; flip puts it on the left."""
    bi, bo = np.asarray(base_in, float), np.asarray(base_out, float)
    ax, top, s = _frame(hook, flip, hook.tip + hook.axis * x - 0.5 * (bi + bo) if flip else None)
    rad = rope.HOOK_R                       # also over the head and past the tip: a loop stays open until it is off
    rho = rad + r + 0.12 + slack            # slack: the loop is opened for the head and its yarn to pass
    C = hook.tip + ax * x
    a, b = C + s * rho, C - s * rho
    k = 0.7071
    bi, bo = np.asarray(base_in, float), np.asarray(base_out, float)
    mi, mo = _stems(bi, a, b, bo, stems)
    return np.array([bi, mi, a - top * 0.25 * rho,
                     C + (k * s + k * top) * rho, C + top * rho, C + (-k * s + k * top) * rho,
                     b - top * 0.25 * rho, mo, bo])


def in_throat(hook, base_in, base_out, lift=0.0, flip=False, stems=None):
    """A loop held in the throat: the yarn lies across the bottom of the slot, the legs trail to the bases.
    lift 0..1 raises it out of the slot to just above the mouth (on its way to the shaft)."""
    ax, top, s = _frame(hook, flip)
    c0 = np.array([rope.SLOT_BX + 0.15, rope.SLOT_BY + 0.25, 0.0])
    c1 = np.array([rope.SLOT_MX + 0.9, rope.SLOT_MY + 1.7, 0.0])
    c = hook.world(c0 + (c1 - c0) * lift)
    zs = 2.7 + 1.1 * lift
    dy = -0.9 - 1.8 * lift
    L = lambda dx, dy_, dz: c + ax * dx + top * dy_ + s * dz
    bi, bo = np.asarray(base_in, float), np.asarray(base_out, float)
    a, b = L(-1.6 + 1.6 * lift, dy, zs), L(-1.6 + 1.6 * lift, dy, -zs)
    mi, mo = _stems(bi, a, b, bo, stems)
    return np.array([bi, mi, a, L(-0.3, -0.1, 1.5 + lift), L(0.0, 0.0, 0.0), L(-0.3, -0.1, -1.5 - lift), b, mo, bo])


def on_strand(p, q, lengths):
    """Points along the straight strand from p towards q at the given distances from p."""
    p = np.asarray(p, float); d = np.asarray(q, float) - p
    L = np.linalg.norm(d); d = d / max(L, 1e-9)
    return np.array([p + d * min(float(t), L) for t in lengths])
