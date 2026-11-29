"""A single crochet as it is really made: one continuous yarn, loops on the hook, loops drawn through loops.

The growth shot (grow.py) lays a finished toy's yarn on its surface from a template and uncovers it node by node: fine
from a distance, but a stitch then appears out of thin air and nothing is ever formed on the hook.  A lesson has to
show the stitch being made, so this module models the yarn itself.

Anatomy (class Anatomy).  Every single crochet is laid in the order the yarn really runs:

    behind the top of the previous post -> down the back -> under both loops of the stitch below, to the front ->
    up the front as the left leg of the V -> over, as a short bar hidden in the top -> down the right leg ->
    under both loops again, to the back -> up the back (the bump seen on the wrong side) -> up through the two
    loops that were on the hook -> along the top edge as the front loop -> round the next post -> back as the back
    loop -> behind the top of this post, where the next stitch starts.

So the two legs seen on the front are the loop that was pulled up, the chain of V's along the top edge are the loops
that were pulled through, and the next round is worked under both strands of such a V.

The live stitch (class StitchRig).  The stitch being worked is the same list of control points; each one moves
between where it lies when the stitch is finished and where the hook holds it:

* a loop on the hook is wrapped round the shaft at the place where the shaft passes its root in the fabric, so it
  slides along the shaft as the hook goes in and slips off the head when the hook is drawn back through it;
* a yarn over lays the working strand in the notch under the lip; drawing the hook back pulls that bight through the
  fabric (pull up a loop) or through the loops on the hook (pull through);
* the yarn does not stretch: what a loop needs comes from the working strand, which slides over the yarn hand's
  index finger, and the yarn's surface texture is fixed to the yarn from the fabric end, so it is seen sliding.

The contact solve (sim_step).  The choreography only says where the yarn should be; the yarn itself is simulated
frame after frame, with memory: each frame is cut into small steps, the nodes are drawn towards the choreography and
then put back out of the hook and the hands (capsules), off the fabric and off each other, on the side they came from.
So yarn slides round the hook and round other yarn but never passes through.  The fabric near the stitch is part of
the same solve: it opens round the hook and round the legs drawn through it and closes again.  A loop round the
shaft is free to turn on it.  The finished fabric itself is laid free of itself once (pack).  Lesson.simulate() runs
the film in order and keeps the result, so frames still render in any order.  check.py audits every frame.

All lengths are millimetres.
"""
from __future__ import annotations

import math

import numpy as np
from numba import njit

from .hook import GRIP_R, _smoothstep, _unit, stitch_move

H_NODE = 0.5            # node spacing of the yarn chain (toy.py resamples to the same)
NL = 9                  # control points of one loop (on the hook or lying finished)


def _lerp(a, b, w):
    return np.asarray(a, float) * (1.0 - w) + np.asarray(b, float) * w


def _catmull(P, per=0.3, tags=None):
    from .toy import _catmull as cm
    return cm(P, per, tags)


def _resample(X, h=H_NODE, tag=None):
    from .toy import _resample as rs
    return rs(X, h, tag)


def _poly_sample(P, n):
    """n points evenly spread (by arc length) along the polyline P."""
    P = np.asarray(P, float)
    s = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))])
    q = np.linspace(0.0, s[-1], n)
    return np.stack([np.interp(q, s, P[:, c]) for c in range(3)], 1)


# ------------------------------------------------------------------------------------------------- anatomy
class Anatomy:
    """The single crochets of one piece, as control points in material order (see the module text).

    inst: an amikit piece instance (surface `base(t, th)`, `base_normal`, `p.rounds`, `p.counts`).  d: the yarn's
    width.  lean: how far a round's stitches sit round from the ones below (stitches).  The rounds climb as a spiral
    (one round per turn), as they do when worked without joining."""

    def __init__(self, inst, d, lean=0.35, mirror=False):
        self.inst, self.d, self.r = inst, float(d), 0.5 * float(d)
        self.lean, self.mirror = float(lean), bool(mirror)
        p = inst.p
        self.counts = list(p.counts)
        self.M = float(p.M)
        # outward: away from the axis of the piece (as toy.piece_yarn decides it)
        T = np.repeat(np.linspace(0.5, self.M - 0.5, 7), 8)
        TH = np.tile(np.linspace(0, 2 * np.pi, 8, endpoint=False), 7)
        B, Nm = inst.base(T, TH), inst.base_normal(T, TH)
        self.nsign = -1.0 if np.mean(np.sum((B - B.mean(0)) * Nm, 1)) < 0 else 1.0
        self.cx = float(B[:, 0].mean())
        st = []
        prev_n = None
        for i, rd in enumerate(p.rounds, 1):
            n_i = self.counts[i - 1]
            k = j = 0
            for op in [o for o in rd.ops if o in ('sc', 'inc', 'dec')]:
                for q in range(2 if op == 'inc' else 1):
                    if prev_n is None:
                        hole = None
                    else:
                        x = j + (0.5 if op == 'dec' else (0.0 if op == 'sc' else (-0.22 if q == 0 else 0.22)))
                        hole = self.th(i - 1, x)
                    st.append(dict(i=i, k=k, n=n_i, op=op, q=q, hole=hole))
                    k += 1
                j += 2 if op == 'dec' else 1
            prev_n = n_i
        self.st = st
        self._fr = {}
        self.round_h = float(np.linalg.norm(self.W(0.0, 2.5, 0.0, i=1) - self.W(0.0, 1.5, 0.0, i=1)))

    # angle of the stitch coordinate x (k: the middle of stitch k's top V; k + 0.5: the top of its post) in round i
    def th(self, i, x):
        return 2 * math.pi * (x + 0.5 - self.lean * (i - 0.5)) / self.counts[i - 1]

    def W(self, th, y, z, i):
        """World point at angle th, y rounds above the base of round i, z mm out of the surface (front)."""
        n_i = self.counts[i - 1]
        xs = th * n_i / (2 * math.pi) - 0.5 + self.lean * (i - 0.5)
        t = float(np.clip((i - 1) + y + xs / n_i, 0.03, self.M - 0.03))
        P = self.inst.base(np.array([t]), np.array([th]))[0]
        N = self.inst.base_normal(np.array([t]), np.array([th]))[0] * self.nsign
        P = P + N * z
        if self.mirror:
            P = P.copy()
            P[0] = 2 * self.cx - P[0]
        return P

    def keys(self, g):
        """Stitch g of the piece: the angles and points the stitch is built on."""
        s = self.st[g]
        i, k = s['i'], s['k']
        a = 2 * math.pi / s['n']
        pK, pP = self.th(i, k + 0.5), self.th(i, k - 0.5)
        if s['hole'] is None:                       # round 1: into the ring
            hH, y0 = self.th(i, k), -0.05
        else:
            hH, y0 = s['hole'], -0.30
        return dict(i=i, k=k, a=a, pK=pK, pP=pP, hH=hH, y0=y0)

    def body(self, g):
        """Control points of stitch g from behind the previous post to behind its own top (13 + the leg loop as NL
        points): returns (pts before the legs [3], the leg loop [NL], pts after [3])."""
        q = self.keys(g)
        i, a, pK, pP, hH, y0 = q['i'], q['a'], q['pK'], q['pP'], q['hH'], q['y0']
        r = self.r
        W = lambda th, y, z: self.W(th, y, z * r, i)
        m = lambda u: pP * (1 - u) + hH * u
        pre = [W(pP + 0.06 * a, 0.78, -1.5), W(m(0.55), 0.28, -2.0), W(hH - 0.10 * a, y0, -1.3)]
        leg = [W(hH - 0.12 * a, y0 + 0.02, 1.2),
               W(_l(hH, pK, 0.25) - 0.16 * a, 0.12, 2.9),
               W(_l(hH, pK, 0.6) - 0.24 * a, 0.45, 2.1),
               W(pK - 0.27 * a, 0.76, 1.2),
               W(pK, 0.90, 0.0),
               W(pK + 0.27 * a, 0.76, 1.2),
               W(_l(hH, pK, 0.6) + 0.24 * a, 0.45, 2.1),
               W(_l(hH, pK, 0.25) + 0.16 * a, 0.12, 2.9),
               W(hH + 0.12 * a, y0 + 0.02, 1.2)]
        post = [W(hH + 0.10 * a, y0, -1.3), W(_l(hH, pK, 0.6) + 0.05 * a, 0.30, -2.5), W(pK - 0.08 * a, 0.76, -1.7)]
        return pre, leg, post

    def top(self, g):
        """The top loop of stitch g lying finished (NL points): the V the next round is worked under."""
        q = self.keys(g)
        i, a, pK = q['i'], q['a'], q['pK']
        r = self.r
        W = lambda th, y, z: self.W(th, y, z * r, i)
        pN = pK + a
        return [W(pK - 0.04 * a, 0.98, -0.2), W(pK + 0.14 * a, 1.04, 1.0), W(pK + 0.50 * a, 1.06, 1.15),
                W(pN - 0.12 * a, 1.03, 1.1), W(pN + 0.13 * a, 1.00, 0.0), W(pN - 0.12 * a, 1.01, -1.1),
                W(pK + 0.50 * a, 1.04, -1.15), W(pK + 0.16 * a, 0.97, -1.3), W(pK + 0.07 * a, 0.86, -1.6)]

    def frame_at(self, s):
        """The working frame at stitch position s (a float), moving on to the next stitch as the hook does."""
        G = len(self.st)
        m = int(np.clip(math.floor(s + 1e-9), 1, G - 1))
        w = _smoothstep(((s - m) - 0.86) / 0.14)
        a = self.frame(m)
        if w <= 0 or m + 1 >= G:
            return a
        b = self.frame(m + 1)
        out = {k: _lerp(a[k], b[k], w) for k in a}
        for k in ('eo', 'ew', 'eu'):
            out[k] = _unit(out[k])
        return out

    def frame_glide(self, s):
        """The frame at stitch position s moving on steadily from stitch to stitch (the hand that holds the work
        does not hop: it slides along the edge as the work is turned)."""
        G = len(self.st)
        m = int(np.clip(math.floor(s + 1e-9), 1, G - 2))
        w = float(np.clip(s - m, 0.0, 1.0))
        a, b = self.frame(m), self.frame(m + 1)
        out = {k: _lerp(a[k], b[k], w) for k in a}
        for k in ('eo', 'ew', 'eu'):
            out[k] = _unit(out[k])
        return out

    def frame(self, g):
        if g not in self._fr:
            self._fr[g] = self._frame(g)
        return self._fr[g]

    def _frame(self, g):
        """The working frame of stitch g: where the hook goes in (hole), the tops of the previous and of this post,
        and the directions of work (ew), up the fabric (eu) and out of it to the crocheter (eo)."""
        q = self.keys(g)
        i, a, pK, pP, hH, y0 = q['i'], q['a'], q['pK'], q['pP'], q['hH'], q['y0']
        hole = self.W(hH, y0 - 0.02, 0.0, i)
        Pp, Pm = self.W(pP, 1.0, 0.0, i), self.W(pK, 1.0, 0.0, i)
        eo = _unit(self.W(hH, 0.5, 2.0, i) - self.W(hH, 0.5, 0.0, i))
        ew = self.W(hH + 0.3 * a, 0.5, 0.0, i) - self.W(hH - 0.3 * a, 0.5, 0.0, i)
        ew = _unit(ew - eo * float(ew @ eo))
        eu = np.cross(eo, ew)
        if eu @ (self.W(hH, 0.9, 0.0, i) - self.W(hH, 0.1, 0.0, i)) < 0:
            eu = -eu
        return dict(hole=hole, Pp=Pp, Pm=Pm, eo=eo, ew=ew, eu=eu, hf=self.W(hH, y0 + 0.02, 1.2 * self.r, i),
                    hb=self.W(hH, y0, -1.3 * self.r, i), a_mm=float(np.linalg.norm(Pm - Pp)))

    def chain(self):
        """The whole piece as yarn nodes.  Returns X (N, 3), sid per node (round * 100000 + stitch, as toy.py) and
        marks: per stitch the node index where its body starts and where its top loop starts."""
        P, tag = [], []
        for g in range(len(self.st)):
            pre, leg, post = self.body(g)
            for p in pre + leg + post + self.top(g):
                tag.append(len(P)); P.append(p)
        X, tg = _catmull(np.array(P), 0.3, np.array(tag))
        X, tg = _resample(X, H_NODE, tg)
        tg = np.maximum.accumulate(tg)
        G = len(self.st)
        cp = np.searchsorted(tg, np.arange(len(P)), side='left')
        body0, top0 = cp[CP * np.arange(G)], cp[CP * np.arange(G) + 15]
        gi = tg // CP
        sid = np.array([self.st[int(v)]['i'] * 100000 + self.st[int(v)]['k'] for v in gi], np.int64)
        # the yarn has a thickness: where the drawn path puts two strands in one place the fabric makes room
        X = pack(X, self.r)
        return X, sid, dict(body=body0, top=top0, cp=cp)


CP = 24                 # control points of one stitch: 3 before the legs, the leg loop (NL), 3 after, the top loop (NL)


def pack(X, ry, iters=60, squash=0.85):
    """A finished fabric's yarn path made free of itself: strands lying in one place are moved apart until their
    centres are `squash` yarn widths apart (packed yarn flattens a little), the path kept smooth and near where it
    was drawn.  The same every time: the fabric is the same in every frame."""
    from scipy.spatial import cKDTree
    X0 = np.array(X, float)
    X = X0.copy()
    n = len(X)
    dmin = 2.0 * ry * squash
    skip = int(math.ceil(3.2 * ry / H_NODE))
    for it in range(iters):
        pairs = cKDTree(X).query_pairs(dmin, output_type='ndarray')
        if len(pairs):
            pairs = pairs[np.abs(pairs[:, 0] - pairs[:, 1]) > skip]
        if len(pairs) == 0:
            break
        a, b = pairs[:, 0], pairs[:, 1]
        dv = X[b] - X[a]
        dist = np.linalg.norm(dv, axis=1) + 1e-9
        mv = 0.5 * (dmin - dist)[:, None] * dv / dist[:, None]
        acc = np.zeros_like(X)
        cnt = np.zeros(n)
        np.add.at(acc, a, -mv); np.add.at(acc, b, mv)
        np.add.at(cnt, a, 1.0); np.add.at(cnt, b, 1.0)
        X += acc / np.maximum(cnt, 1.0)[:, None] ** 0.5 * 0.7
        L = np.zeros_like(X)
        L[1:-1] = 0.5 * (X[:-2] + X[2:]) - X[1:-1]
        X += 0.25 * L
        X += 0.02 * (X0 - X)
    return X


def _l(a, b, u):
    return a * (1 - u) + b * u


# ------------------------------------------------------------------------------------------------- contacts
def push_out(X, caps, margin=0.0, soft=0.0):
    """Move points out of capsules.  caps: rows ax, ay, az, bx, by, bz, radius.  A point nearer than radius + margin to
    a capsule's axis is moved straight out to that distance (soft > 0: only that fraction of the way)."""
    X = np.array(X, float)
    if caps is None or len(caps) == 0 or len(X) == 0:
        return X
    for c in np.asarray(caps, float):
        a, b, rr = c[0:3], c[3:6], c[6] + margin
        ba = b - a
        bb = float(ba @ ba) + 1e-12
        lo, hi = np.minimum(a, b) - rr, np.maximum(a, b) + rr
        m = np.all((X >= lo) & (X <= hi), axis=1)
        if not m.any():
            continue
        Xm = X[m]
        u = np.clip(((Xm - a) @ ba) / bb, 0.0, 1.0)
        dv = Xm - (a + u[:, None] * ba)
        dist = np.linalg.norm(dv, axis=1)
        inside = dist < rr
        if not inside.any():
            continue
        nrm = dv[inside] / (dist[inside, None] + 1e-9)
        move = (rr - dist[inside])[:, None] * nrm
        idx = np.nonzero(m)[0][inside]
        X[idx] += move * (1.0 - soft)
    return X


def relax(X, caps=None, fabric=None, ry=1.5, pin=None, iters=14, skip=None, fab_d=1.5, smooth=0.35):
    """Quasi-static contact solve of a live yarn path X (dense nodes).

    Each pass: out of the capsules (hook, fingers), apart from itself (nodes further than `skip` along the yarn kept
    at least 1.8 ry apart), off the fabric nodes (`fabric`, kept fab_d * ry away: the soft yarn squashes), then a
    bending-smooth step.  pin: boolean mask of nodes that stay where they are."""
    from scipy.spatial import cKDTree
    X = np.array(X, float)
    n = len(X)
    if n < 4:
        return X
    pin = np.zeros(n, bool) if pin is None else np.asarray(pin, bool)
    free = ~pin
    skip = int(skip or math.ceil(3.2 * ry / H_NODE))
    ftree = cKDTree(fabric) if fabric is not None and len(fabric) else None
    dmin = 1.8 * ry
    for it in range(iters):
        if caps is not None and len(caps):
            Y = push_out(X, caps, margin=0.92 * ry)
            X[free] = Y[free]
        pairs = cKDTree(X).query_pairs(dmin, output_type='ndarray')
        if len(pairs):
            pairs = pairs[np.abs(pairs[:, 0] - pairs[:, 1]) > skip]
        if len(pairs):
            i, j = pairs[:, 0], pairs[:, 1]
            dv = X[j] - X[i]
            dist = np.linalg.norm(dv, axis=1) + 1e-9
            mv = 0.5 * (dmin - dist)[:, None] * dv / dist[:, None]
            acc = np.zeros_like(X)
            cnt = np.zeros(n)
            np.add.at(acc, i, -mv); np.add.at(acc, j, mv)
            np.add.at(cnt, i, 1.0); np.add.at(cnt, j, 1.0)
            X[free] += (acc / np.maximum(cnt, 1.0)[:, None])[free]
        if ftree is not None:
            dd, jj = ftree.query(X, k=1, distance_upper_bound=fab_d * ry)
            hit = np.isfinite(dd) & free
            if hit.any():
                dv = X[hit] - fabric[jj[hit]]
                X[hit] += dv / (dd[hit, None] + 1e-9) * (fab_d * ry - dd[hit])[:, None] * 0.6
        if smooth > 0:
            L = np.zeros_like(X)
            L[1:-1] = 0.5 * (X[:-2] + X[2:]) - X[1:-1]
            X[free] += smooth * L[free]
    if caps is not None and len(caps):
        Y = push_out(X, caps, margin=0.9 * ry)
        X[free] = Y[free]
    return X


@njit(cache=True)
def _cap_depth(X, caps, margin):
    n, m = X.shape[0], caps.shape[0]
    dep = np.full(n, -1e9)
    nrm = np.zeros((n, 3))
    who = np.zeros(n, np.int64)
    for i in range(n):
        x, y, z = X[i, 0], X[i, 1], X[i, 2]
        for c in range(m):
            ax, ay, az = caps[c, 0], caps[c, 1], caps[c, 2]
            bx, by, bz = caps[c, 3] - ax, caps[c, 4] - ay, caps[c, 5] - az
            rr = caps[c, 6] + margin
            px, py, pz = x - ax, y - ay, z - az
            u = (px * bx + py * by + pz * bz) / (bx * bx + by * by + bz * bz + 1e-12)
            u = 0.0 if u < 0.0 else (1.0 if u > 1.0 else u)
            dx, dy, dz = px - u * bx, py - u * by, pz - u * bz
            d2 = dx * dx + dy * dy + dz * dz
            if d2 >= (rr - dep[i]) ** 2 and rr - dep[i] > 0:
                continue
            d = math.sqrt(d2)
            if rr - d > dep[i]:
                dep[i] = rr - d
                who[i] = c
                inv = 1.0 / (d + 1e-9)
                nrm[i, 0], nrm[i, 1], nrm[i, 2] = dx * inv, dy * inv, dz * inv
    return dep, nrm, who


def cap_depth(X, caps, margin=0.0):
    """For every point: the deepest it sits inside any capsule grown by `margin` (mm, <= 0 outside), the unit
    direction straight out of that capsule, and which capsule."""
    return _cap_depth(np.ascontiguousarray(X, np.float64), np.ascontiguousarray(np.asarray(caps, float)[:, :7]),
                      float(margin))


def cap_push(X, caps, margin=0.0, iters=3, free=None):
    """Points moved out of the union of the capsules: each pass, out of the capsule it is deepest in."""
    X = np.array(X, float)
    if caps is None or len(caps) == 0 or len(X) == 0:
        return X
    for _ in range(iters):
        d, n, _ = cap_depth(X, caps, margin)
        m = d > 0
        if free is not None:
            m &= free
        if not m.any():
            break
        X[m] += n[m] * d[m, None]
    return X


def _lerp_caps(c0, c1, u):
    return c0 + (c1 - c0) * u if (c0 is not None and c0.shape == c1.shape) else c1


def sim_step(prev, cur, Xt, ry, n_pin_tail, w=0.5, sub_mm=0.5, max_sub=80, reach=22.0):
    """One frame of the yarn in work and of the fabric round it, with memory.

    prev, cur: the last frame's state and this frame's choreography, dicts with
        n0     the fabric node the live yarn continues from
        G      where the choreography wants the live nodes (node i is the yarn i * H_NODE on from n0: yarn does not
               stretch, so a node keeps its number)
        capsL  the capsules the live yarn stays out of (hook as the yarn feels it, hands)
        capsF  the capsules the finished fabric gives way to (hook, the pinching finger pads)
        hole   where the hook goes in
      and, in prev, the result of the last step: X (live nodes), fi, fd (fabric nodes that are moved, and how far).
    Xt: the fabric as it lies when nothing touches it (the piece's whole chain).

    The frame is cut into steps so small that nothing moves more than `sub_mm` in one.  In each, the tools move and
    take the yarn with them, the live nodes are drawn towards the choreography and the moved fabric back to where
    it lies, and then everything is put back out of the tools and off each other.  A node only moves a little at a
    time and is put back on the side it came from: yarn slides round the hook and round other yarn, it cannot pass
    through, whatever the choreography asks for.  Returns (X, fi, fd)."""
    from scipy.spatial import cKDTree
    n0 = int(cur['n0'])
    G1 = cur['G']
    n = len(G1)
    X = np.array(prev['X'][:n], float)
    if len(X) < n:
        X = np.concatenate([X, G1[len(X):]])
    G0 = np.array(prev['G'][:n], float)
    if len(G0) < n:
        G0 = np.concatenate([G0, G1[len(G0):]])
    free = np.ones(n, bool)
    free[:2] = False
    free[max(2, n - n_pin_tail):] = False
    cL0, cL1, cF0, cF1 = prev.get('capsL'), cur['capsL'], prev.get('capsF'), cur['capsF']
    # the fabric in play: near the stitch, near a tool, or still out of place from the last frame
    disp = np.zeros((n0, 3))
    if len(prev['fi']):
        ok = prev['fi'] < n0
        disp[prev['fi'][ok]] = prev['fd'][ok]
    Xt0 = Xt[:n0]
    near = np.linalg.norm(Xt0 - cur['hole'], axis=1) < reach
    lo, hi = cF1[:, :6].reshape(-1, 3).min(0) - 6.0, cF1[:, :6].reshape(-1, 3).max(0) + 6.0
    box = np.nonzero(np.all((Xt0 >= lo) & (Xt0 <= hi), axis=1))[0]
    if len(box):
        d, _, _ = cap_depth(Xt0[box], cF1, 0.85 * ry + 2.0)
        near[box[d > 0]] = True
    near |= (np.abs(disp).max(1) > 0.02)
    fi = np.nonzero(near)[0]
    P0, D = Xt0[fi], disp[fi]
    nf = len(fi)
    gidx = np.concatenate([fi, n0 + np.arange(n)])           # place along the one yarn
    isf = np.concatenate([np.ones(nf, bool), np.zeros(n, bool)])
    mv = float(np.abs(G1 - G0).max()) if n else 0.0
    for c0, c1 in ((cL0, cL1), (cF0, cF1)):
        if c0 is not None and c0.shape == c1.shape:
            mv = max(mv, float(np.abs(c1[:, :6] - c0[:, :6]).max()))
    # ... and a yarn that is far from where it should be gets the steps to slide there
    ft = np.zeros(n, bool)
    if cur.get('free_turn') is not None:
        ft[:min(n, len(cur['free_turn']))] = cur['free_turn'][:n]
    lag = np.linalg.norm(X - G1, axis=1)[free & ~ft]
    if len(lag):
        mv = max(mv, 0.5 * float(np.percentile(lag, 98)))
    nsub = int(np.clip(math.ceil(mv * 1.8 / sub_mm), 2, max_sub))
    skip = int(math.ceil(3.2 * ry / H_NODE))
    dmin = 1.8 * ry
    mF, mL = 0.85 * ry, 0.92 * ry
    ax0, ax1 = prev.get('axis') or cur['axis'], cur['axis']
    for j in range(1, nsub + 1):
        u = j / nsub
        T = G0 + (G1 - G0) * u
        cL, cF = _lerp_caps(cL0, cL1, u), _lerp_caps(cF0, cF1, u)
        tip_, U_ = _lerp(ax0[0], ax1[0], u), _unit(_lerp(ax0[1], ax1[1], u))
        # the tools move first and take the yarn with them
        X = cap_push(X, cL, mL, iters=2, free=free)
        F = cap_push(P0 + D, cF, mF, iters=2)
        # drawn to the choreography (a target inside a tool is not a place to go to), the fabric back to its place
        td, _, _ = cap_depth(T, cL, 0.5 * ry)
        dx = (T - X) * np.where(td > 0, 0.12, w)[:, None]
        if ft.any():
            # a loop round the shaft is free to turn on it: it is only told how far along the hook it is
            rr = X[ft] - tip_
            tg_ = np.cross(U_, rr)
            tg_ /= np.linalg.norm(tg_, axis=1, keepdims=True) + 1e-9
            dxf = dx[ft]
            dx[ft] = dxf - (dxf * tg_).sum(1, keepdims=True) * tg_
        ln = np.linalg.norm(dx, axis=1)
        dx *= np.minimum(1.0, 0.6 / (ln + 1e-9))[:, None]
        X[free] += dx[free]
        X[~free] = T[~free]
        F = F + (P0 - F) * 0.35
        L = np.zeros_like(X)
        L[1:-1] = 0.5 * (X[:-2] + X[2:]) - X[1:-1]
        X[free] += 0.3 * L[free]
        for it in range(4):
            A = np.concatenate([F, X])
            pairs = cKDTree(A).query_pairs(dmin, output_type='ndarray')
            if len(pairs):
                a, b = pairs[:, 0], pairs[:, 1]
                arc = np.concatenate([fi * H_NODE, n0 * H_NODE + np.concatenate(
                    [[0.0], np.cumsum(np.linalg.norm(np.diff(X, axis=0), axis=1))])])
                keep = np.abs(arc[a] - arc[b]) > 3.2 * ry        # further apart along the yarn than a tight bend
                a, b = a[keep], b[keep]
            if len(pairs) and len(a):
                dv = A[b] - A[a]
                dist = np.linalg.norm(dv, axis=1) + 1e-9
                want = np.full(len(a), dmin)
                ff = isf[a] & isf[b]                         # fabric on fabric: no closer than it lies at rest
                if ff.any():
                    want[ff] = np.minimum(dmin, np.linalg.norm(P0[b[ff]] - P0[a[ff]], axis=1))
                gap = want - dist
                ok = gap > 0
                a, b, dv, dist, gap = a[ok], b[ok], dv[ok], dist[ok], gap[ok]
                mvv = 0.5 * gap[:, None] * dv / dist[:, None]
                acc = np.zeros_like(A)
                cnt = np.zeros(len(A))
                np.add.at(acc, a, -mvv); np.add.at(acc, b, mvv)
                np.add.at(cnt, a, 1.0); np.add.at(cnt, b, 1.0)
                A += acc / np.maximum(cnt, 1.0)[:, None] ** 0.5
                F = A[:nf]
                X[free] = A[nf:][free]
            for _ in range(4):                               # the yarn keeps its length: nodes stay evenly apart
                e = X[1:] - X[:-1]
                ln = np.linalg.norm(e, axis=1) + 1e-9
                c = (0.25 * (ln - H_NODE) / ln)[:, None] * e
                dxs = np.zeros_like(X)
                dxs[:-1] += c
                dxs[1:] -= c
                X[free] += dxs[free]
            X = cap_push(X, cL, mL, iters=2, free=free)
            F = cap_push(F, cF, mF, iters=2)
        D = F - P0
    return X, fi, D


# ------------------------------------------------------------------------------------------------- the hook
NECK, NLIP = 12, 8
GRIP_AT = 40.0          # mm from the tip to where the handle starts (the thumb rest of a real hook is about here)
LIP = tuple(range(NECK, NECK + NLIP))         # the rows of hook_rows that are the lip over the throat


def hook_rows(tip, U, N, sc, pal0):
    """Capsule rows of a crochet hook: tip at `tip`, shaft along U (tip to handle), the notch opening towards N.

    Drawn for a 5 mm hook (sc = hook_mm / 5): a rounded nose, a notch cut into the N side with a lip over it (the
    yarn is caught there), a neck widening into the round shaft, then the grip.  Colours pal0 (metal), pal0 + 1."""
    rows = []

    def cap(s0, o0, s1, o1, r, c=0, ident=5, f=sc):
        a = tip + U * s0 * f + N * o0 * f
        b = tip + U * s1 * f + N * o1 * f
        rows.append([*a, *b, r * f, pal0 + c, ident])

    # the head as smooth profiles (station along the shaft, offset to the notch side, radius), each drawn as a run
    # of short overlapping capsules: the nose running down into the neck under the throat (cut deep, the yarn lies
    # in it), and the lip over the throat, a wedge growing out of the nose
    def run(prof, n):
        prof = np.asarray(prof, float)
        q = np.linspace(0.0, len(prof) - 1.0, n + 1)
        P = np.stack([np.interp(q, np.arange(len(prof)), prof[:, c]) for c in range(3)], 1)
        for p0, p1 in zip(P[:-1], P[1:]):
            cap(p0[0], p0[1], p1[0], p1[1], 0.5 * (p0[2] + p1[2]))

    run([(2.0, 0.0, 2.0), (3.1, 0.0, 2.3), (3.9, -0.5, 1.85), (4.6, -1.15, 1.25), (5.4, -1.6, 0.9),
         (8.6, -1.5, 0.95)], NECK)
    # the lip: its top carries on the line of the shaft, the throat is a slanting cut under it
    run([(2.9, 0.9, 1.4), (3.7, 1.5, 0.95), (4.8, 1.85, 0.62), (6.0, 1.95, 0.5)], NLIP)
    for j in range(4):                                  # the notch runs out into the shaft
        u0, u1 = j / 4.0, (j + 1) / 4.0
        cap(8.6 + 3.2 * u0, -1.5 * (1 - u0), 8.6 + 3.2 * u1, -1.5 * (1 - u1), 0.95 + 1.55 * u1)
    cap(11.8, 0.0, GRIP_AT / sc, 0.0, 2.5)
    for j, rr in enumerate(np.linspace(2.5 * sc + 0.3, GRIP_R - 0.2, 5)):
        cap(GRIP_AT + 2.0 * j, 0.0, GRIP_AT + 2.0 + 2.0 * j, 0.0, rr, 0, 5, 1.0)
    cap(GRIP_AT + 10.0, 0.0, 150.0, 0.0, GRIP_R, 1, 6, 1.0)
    return rows


def _bezier(a, c, b, u):
    return a * (1 - u) ** 2 + c * 2 * u * (1 - u) + b * u * u


def _clampnorm(v, m):
    n = float(np.linalg.norm(v))
    return v if n <= m else v * (m / n)


def _closest_on_seg(a, b, p):
    ab = b - a
    u = float(np.clip((p - a) @ ab / (ab @ ab + 1e-12), 0.0, 1.0))
    return a + ab * u, u


class StitchRig:
    """The hook and the live yarn of a lesson worked in single crochet (see the module text).

    g: the Lesson (its clock: stitch_at(t), and `hook_away(t)`, mm the hook is drawn back along its shaft when it is
    out of the work).  an, marks: the piece's Anatomy and node marks.  `finger`: set by the hands, a function
    (t, frame) -> points the working strand runs over after it leaves the work (the first is where it meets the
    index finger).  `skin`: a function t -> capsule rows of the hands, for the contact solve."""

    def __init__(self, g, an, marks, pal0, hook_mm=5.0):
        self.g, self.an, self.marks, self.pal0 = g, an, marks, int(pal0)
        self.sc = float(hook_mm) / 5.0
        self.R = 2.5 * self.sc
        self.ry = an.r
        self.finger = None
        self.skin = None
        self.pads = None
        self._keys, self._frames, self._settled = {}, {}, {}
        self.G = len(an.st)
        self.pose = None
        self._st = (None, None)
        self.pinch_ahead = 4.0

    # ---------------------------------------------------------------------------------------- per stitch
    def frame(self, m):
        m = int(np.clip(m, 1, self.G - 1))
        if m not in self._frames:
            self._frames[m] = self.an.frame(m)
        return self._frames[m]

    def frame_at(self, s):
        return self.an.frame_at(s)

    def settled(self, m):
        """Control points of stitch m as it lies finished in the fabric (read off the packed chain)."""
        m = int(np.clip(m, 0, self.G - 1))
        if m not in self._settled:
            cp = self.marks['cp'][CP * m:CP * (m + 1)]
            Q = np.array(self.g.X[cp], float)
            self._settled[m] = dict(pre=Q[0:3], leg=Q[3:12], post=Q[12:15], top=Q[15:24])
        return self._settled[m]

    def default_finger(self, fr):
        F = fr['Pp'] + fr['eu'] * 24.0 + fr['ew'] * 24.0 - fr['eo'] * 14.0
        return [F, F + fr['ew'] * 70.0 + fr['eu'] * 40.0 - fr['eo'] * 30.0]

    def seat(self, tip, U, N):
        return tip + U * 5.3 * self.sc + N * (-0.62 * self.sc + 0.95 * self.ry)

    def keys(self, m):
        """Hook keyframes of stitch m: tip, shaft U and roll (degrees, the notch from up) for rest, in, yarn over,
        up, yarn over, through."""
        m = int(np.clip(m, 1, self.G - 1))
        if m in self._keys:
            return self._keys[m]
        fr = self.frame(m)
        sc, rho = self.sc, self.R + self.ry
        eo, ew, eu = fr['eo'], fr['ew'], fr['eu']
        U0 = _unit(0.55 * eo - 0.72 * ew + 0.38 * eu)
        Ui = _unit(0.64 * eo - 0.76 * ew - 0.06 * eu)
        hfr = dict(fr)
        hfr['pinch'] = self.frame(min(m + int(self.pinch_ahead), self.G - 1))
        F = (self.finger(None, hfr) if self.finger else self.default_finger(fr))[0]
        st = self.settled(m)
        k = {}
        k['rest'] = (fr['Pp'] + eu * (rho + 0.4) - U0 * 12.5 * sc, U0, -50.0)
        tin = fr['hole'] - Ui * 10.0 * sc
        k['in'] = (tin, Ui, -60.0)
        # yarn over: the hook stays in the stitch and turns its notch up; the finger lays the strand into it
        k['yo1'] = (tin + eu * 0.8, Ui, 15.0)
        # pulled up: the notch with the new loop stands over the stitch, in front of the edge, a stitch high
        tup = fr['hf'] + eu * (1.3 * self.an.round_h + 3.0) + eo * 1.5 - U0 * 5.6 * sc
        k['up'] = (tup, U0, -40.0)
        t2 = tup - U0 * 4.5 * sc
        N2 = self._N(U0, 15.0, eu)
        tg, _ = _closest_on_seg(st['post'][0], F, self.seat(t2, U0, N2))
        t2 = t2 + _clampnorm(tg - self.seat(t2, U0, N2), 4.0)
        k['yo2'] = (t2, U0, 15.0)
        k['thru'] = (t2 + U0 * 16.0 * sc + eu * 1.5, U0, -75.0)
        self._keys[m] = k
        return k

    @staticmethod
    def _N(U, roll, eu):
        V0 = _unit(eu - U * float(eu @ U))
        W0 = np.cross(U, V0)
        a = math.radians(roll)
        return V0 * math.cos(a) + W0 * math.sin(a)

    def hook_pose(self, m, u, away=0.0):
        """tip, U, N (notch direction), phase index and progress in it, at phase u of stitch m."""
        k = self.keys(m)
        ph, e = stitch_move(u)
        s = _smoothstep(e)
        mix = lambda a, b, w: (_lerp(a[0], b[0], w), _unit(_lerp(a[1], b[1], w)), a[2] * (1 - w) + b[2] * w)
        sc = self.sc
        fr = self.frame(m)
        if ph == 0:
            # to the stitch: the head comes round in front of the edge to the hole (the shaft kept in front of the
            # stitches already made), then the hook is pushed in along its own shaft
            (t0, U0, r0), (t1, U1, r1) = k['rest'], k['in']
            Q = t1 + U1 * 11.5 * sc
            roll = r0 + (r1 - r0) * s
            if e < 0.55:
                w = _smoothstep(e / 0.55)
                tip = _bezier(t0, fr['hole'] + fr['eo'] * 5.0 + fr['eu'] * 7.0, Q, w)
                A = _lerp(t0 + U0 * 12.5 * sc, Q + U1 * 12.5 * sc, w) + fr['eo'] * 2.0 * math.sin(math.pi * w)
                U = _unit(A - tip)
            else:
                tip, U = _lerp(Q, t1, _smoothstep((e - 0.55) / 0.45)), U1
        elif ph == 1:
            tip, U, roll = mix(k['in'], k['yo1'], _smoothstep(e / 0.6))
        elif ph == 2:
            # out of the stitch the way it went in, the loop in the notch, then up over the stitch
            (t0, U0, r0), (t1, U1, r1) = k['yo1'], k['up']
            Q = t0 + U0 * 12.0 * sc
            roll = r0 + (r1 - r0) * s
            if e < 0.5:
                tip, U = _lerp(t0, Q, _smoothstep(e / 0.5)), U0
            else:
                w = _smoothstep((e - 0.5) / 0.5)
                tip, U = _lerp(Q, t1, w), _unit(_lerp(U0, U1, w))
        elif ph == 3:
            tip, U, roll = mix(k['up'], k['yo2'], _smoothstep(e / 0.6))
        elif ph == 4:
            tip, U, roll = mix(k['yo2'], k['thru'], s)
        else:
            tip, U, roll = mix(k['thru'], self.keys(m + 1)['rest'] if m + 1 < self.G else k['rest'], s)
        N = self._N(U, roll, fr['eu'])
        return dict(tip=tip + U * away, U=U, N=N, ph=ph, e=e, roll=math.radians(roll), fr=fr)

    # ---------------------------------------------------------------------------------------- loop shapes
    def _wrap(self, ra, rb, tip, U, s, side, rho=None, back=None):
        """A loop round the shaft at s mm from the tip, its legs to the roots ra (first) and rb: NL points."""
        rho = (0.96 * self.R + self.ry) if rho is None else rho
        C = tip + U * s
        root = 0.5 * (ra + rb)
        v = root - C
        v = v - U * float(v @ U)
        if back is not None:
            # the shaft passing right over the root: the loop does not spin round, its root stays behind the hook
            bk = back - U * float(back @ U)
            v = v + _unit(bk) * max(0.0, 1.3 * rho - float(np.linalg.norm(v)))
        D = float(np.linalg.norm(v))
        er = v / (D + 1e-9)
        et = np.cross(U, er)
        if et @ side < 0:
            et = -et
        beta = math.acos(min(0.97, rho / max(D, 1e-6)))
        pt = lambda a: C + rho * (math.cos(a) * er + math.sin(a) * et)
        t1, t2 = pt(beta), pt(2 * math.pi - beta)
        q = 0.5 * (math.pi - beta)
        return np.array([_lerp(ra, t1, 0.12), _lerp(ra, t1, 0.56), t1, pt(beta + q), pt(math.pi),
                         pt(2 * math.pi - beta - q), t2, _lerp(rb, t2, 0.56), _lerp(rb, t2, 0.12)])

    def _bight(self, ra, rb, tip, U, N, side):
        """The yarn caught in the notch, its two ends leaving to ra (first) and rb: NL points.

        Where an end trails past the tip (the hook is drawing the yarn after it) it runs along the side of the head;
        where it leaves to the far side of the hook (a loop hanging from the notch) it comes round the neck; where it
        leaves sideways (the strand just laid in the notch) it goes straight."""
        seat = self.seat(tip, U, N)
        Wn = np.cross(U, N)
        if Wn @ side < 0:
            Wn = -Wn
        hw = 1.5 * self.sc + 0.9 * self.ry
        fl = []
        for root, sg in ((ra, 1.0), (rb, -1.0)):
            dr = _unit(root - seat)
            trail = max(0.0, -float(dr @ U))
            down = max(0.0, -float(dr @ N))
            g = max(trail, down)
            fl.append(seat + Wn * (sg * hw * g) - U * (1.7 * trail) - N * (1.3 * self.sc * down)
                      + dr * (2.2 * (1.0 - g)))
        s1, s2 = fl
        return np.array([_lerp(ra, s1, 0.35), _lerp(ra, s1, 0.7), s1, _lerp(seat, s1, 0.55) + U * 0.3, seat,
                         _lerp(seat, s2, 0.55) + U * 0.3, s2, _lerp(rb, s2, 0.7), _lerp(rb, s2, 0.35)])

    def _strand(self, A, F, P, eu):
        """The working strand from A to the finger at F as control points: straight, but lifted over the hook where
        the straight line would run through it (the yarn lies across the top of the hook, ready for a yarn over)."""
        tip, U = P['tip'], P['U']
        d = F - A
        w0 = A - tip
        a, b, c = float(d @ d), float(d @ U), 1.0
        dd, e = float(d @ w0), float(U @ w0)
        den = a * c - b * b
        sc_ = float(np.clip((b * e - c * dd) / den, 0.0, 1.0)) if den > 1e-9 else 0.0
        tc = float(np.clip(e + b * sc_, 1.0 * self.sc, 70.0))
        sc_ = float(np.clip((tc * b - dd) / (a + 1e-12), 0.0, 1.0))
        q, ax = A + d * sc_, tip + U * tc
        clear = self.R + self.ry + 0.8
        if float(np.linalg.norm(q - ax)) >= clear or sc_ <= 0.02 or sc_ >= 0.98:
            return [A, F]
        up = _unit(eu - U * float(eu @ U))
        return [A, ax + up * clear * 1.1, F]

    @staticmethod
    def _line(poly, seat):
        """NL points of the strand `poly` round the place where it passes nearest the notch (they become the bight)."""
        Q = _poly_sample(np.array(poly), 101)
        j = int(np.argmin(np.linalg.norm(Q - seat, axis=1)))
        return Q[np.clip(j + (np.arange(NL) - 4) * 2, 2, 98)]

    def _s(self, ra, rb, P):
        return float(P['U'] @ (0.5 * (ra + rb) - P['tip']))

    def _on_hook(self, ra, rb, P, side, smin=None, s=None):
        """A loop on the hook wherever its roots put it: in the notch near the head, round the shaft further up."""
        sc = self.sc
        s = self._s(ra, rb, P) if s is None else s
        if smin is not None:
            s = max(s, smin)
        w = _smoothstep((s - 5.8 * sc) / (3.5 * sc))
        sh = self._wrap(ra, rb, P['tip'], P['U'], max(s, 2.0 * sc), side, back=-P['fr']['eo'])
        # which of the points the yarn is held at (0) and which only say "round the hook about here" (1): a loop
        # round the shaft is free to turn on it, the yarn in the notch is held by the lip
        self._kind = [0, 1, 1, 1, 1, 1, 1, 1, 0] if w >= 0.5 else [0, 1, 1, 0, 0, 0, 1, 1, 0]
        if w >= 1.0:
            return sh, s
        return _lerp(self._bight(ra, rb, P['tip'], P['U'], P['N'], side), sh, w), s

    # ---------------------------------------------------------------------------------------- the live yarn
    def state(self, t):
        """Everything about the stitch in work at film time t: the hook pose, the live yarn's control points and
        which loops are on the hook (for labels)."""
        if self._st[0] == t:
            return self._st[1]
        g = self.g
        s = float(g.stitch_at(t))
        m = int(np.clip(math.floor(s + 1e-9), 1, self.G - 1))
        u = float(np.clip(s - m, 0.0, 0.999999))
        P = self.hook_pose(m, u, float(g.hook_away(t)))
        fr = P['fr']
        ph, e = P['ph'], P['e']
        eo, ew = fr['eo'], fr['ew']
        hfr = dict(self.frame_at(s))
        hfr['pinch'] = self.an.frame_glide(min(s + self.pinch_ahead, self.G - 1.001))   # where the yarn hand holds
        fin = self.finger(t, hfr) if self.finger else self.default_finger(hfr)
        F = np.asarray(fin[0], float)
        prev, cur = self.settled(m - 1), self.settled(m)
        nxt = self.settled(m + 1) if m + 1 < self.G else None
        sc = self.sc
        side_top = _unit(eo + 0.3 * ew)
        loops = []
        # L1: the loop on the hook, the top of the stitch made last
        s1 = self._s(prev['top'][0], prev['top'][-1], P)
        if ph < 4 and float(g.hook_away(t)) < 1.0:
            # the loop is on the hook and stays on it: it slides up the shaft freely, but the hand never lets it
            # past the head, and it stays on the crocheter's side of the fabric the hook is pushed through
            s1 = max(s1, 12.2 * sc, float(P['U'] @ (fr['hf'] - P['tip'])) + 2.0 * self.ry)
        if 2 <= ph <= 4:
            # two loops on the hook lie side by side, they cannot share a place on the shaft
            s2e = 5.3 * sc if ph == 2 else max(5.3 * sc if ph == 3 else -1e9, self._s(cur['leg'][0], cur['leg'][-1], P))
            s1 = max(s1, s2e + 2.2 * self.ry)
        hk, s1 = self._on_hook(prev['top'][0], prev['top'][-1], P, side_top, s=s1)
        h1 = 0.0 if ph == 5 else _smoothstep((s1 - 0.5 * sc) / (4.0 * sc))
        L1 = _lerp(prev['top'], hk, h1)
        loops.append(dict(name='L1', w=h1, at=L1[4]))
        pts = [prev['post'][1], prev['post'][2]] + list(L1)
        rings = [(2, self._kind, h1)]
        b1 = cur['pre'][0]
        pts.append(b1)
        c1 = 0.0 if ph < 1 else (_smoothstep(e / 0.6) if ph == 1 else 1.0)
        c2 = 0.0 if ph < 3 else (_smoothstep(e / 0.6) if ph == 3 else 1.0)
        if c1 > 0:
            seat = self.seat(P['tip'], P['U'], P['N'])
            zf = float((seat - fr['hole']) @ eo)
            g1 = 0.0 if ph < 2 else (_smoothstep((zf + 1.0) / 4.0) if ph == 2 else 1.0)
            ra = _lerp(b1, cur['leg'][0], g1)
            rb = _lerp(seat + _unit(F - seat) * 8.0, cur['leg'][-1], g1)
            side2 = -ew
            if ph <= 2:
                hk2, s2 = self._on_hook(ra, rb, P, side2, s=5.3 * sc)
            else:
                hk2, s2 = self._on_hook(ra, rb, P, side2, smin=5.3 * sc if ph == 3 else None)
            k2 = self._kind
            h2 = 1.0 if ph < 4 else (0.0 if ph == 5 else _smoothstep((s2 - 0.5 * sc) / (4.0 * sc)))
            if ph == 1:
                # the strand is still a straight line from the fabric to the finger: it bends into the notch
                ln = self._line(self._strand(b1, F, P, fr['eu']), seat)
                L2 = _lerp(ln, hk2, c1)
            else:
                L2 = _lerp(cur['leg'], hk2, h2)
            pre = [_lerp(_lerp(b1, L2[0], f), cur['pre'][j], g1) for j, f in ((1, 0.4), (2, 0.8))]
            rings.append((len(pts) + 2, k2, h2 if ph >= 2 else c1))
            pts += pre + list(L2)
            loops.append(dict(name='L2', w=(h2 if ph >= 2 else 0.0), at=L2[4]))
            end2 = L2[-1]
            post0 = _lerp(_lerp(end2, F, 0.06), cur['post'][0], g1)
            pts.append(post0)
            if c2 > 0:
                g3 = 0.0 if ph < 4 else (_smoothstep(e * 1.7) if ph == 4 else 1.0)
                ra3 = _lerp(post0, cur['top'][0], g3)
                rb3 = _lerp(seat + _unit(F - seat) * 8.0, cur['top'][-1], g3)
                if ph <= 4:
                    hk3, _ = self._on_hook(ra3, rb3, P, side_top, s=5.3 * sc)
                else:
                    hk3, _ = self._on_hook(ra3, rb3, P, side_top, smin=5.3 * sc)
                if ph == 3:
                    ln = self._line(self._strand(post0, F, P, fr['eu']), seat)
                    L3 = _lerp(ln, hk3, c2)
                else:
                    L3 = hk3
                pts += [_lerp(_lerp(post0, L3[0], f), cur['post'][j], g3) for j, f in ((1, 0.4), (2, 0.8))]
                rings.append((len(pts), self._kind, c2))
                pts += list(L3)
                loops.append(dict(name='L3', w=(1.0 if ph >= 4 else 0.0), at=L3[4]))
                if nxt is not None:
                    pts.append(_lerp(_lerp(L3[-1], F, 0.08), nxt['pre'][0], g3))
        n_fab = len(pts)
        via = self._strand(np.asarray(pts[-1], float), F, P, fr['eu'])
        pts += via[1:-1]
        pts += [np.asarray(p, float) for p in fin]
        kind = np.zeros(len(pts))
        for i0, kv, hh in rings:
            if hh > 0.5:
                kind[i0:i0 + NL] = kv
        self.pose = P
        self._st = (t, dict(m=m, u=u, P=P, fr=fr, hfr=hfr, pts=np.array(pts), kind=kind, n_work=n_fab, loops=loops,
                            F=F, s=s))
        return self._st[1]

    def hook_caps(self, P, contact=False):
        """The hook's capsule rows.  contact: as the yarn feels them (7 columns): soft yarn squashes flat under the
        thin lip, so the lip only stops the yarn's core."""
        rows = np.asarray(hook_rows(P['tip'], P['U'], P['N'], self.sc, self.pal0), float)
        if contact:
            rows = rows[:, :7].copy()
            rows[list(LIP), 6] += 0.4 * self.sc - 0.92 * self.ry
        return rows

    def yarn(self, t, fabric=None):
        """The live yarn at film time t: (n0, nodes).  n0: the fabric's nodes before it stay as they lie; the nodes
        returned continue the chain from there to the yarn hand and off the frame."""
        S = dict(self.state(t))
        m = S['m']
        mk = self.marks
        X = self.g.X
        lo, hi = int(mk['body'][m - 1]), int(mk['top'][m - 1])
        n0 = lo + int(np.argmin(np.linalg.norm(X[lo:hi] - S['pts'][0], axis=1)))
        Y = _resample(_catmull(S['pts'], 0.3), H_NODE)
        caps = self.hook_caps(S['P'])[:, :7]
        nfree = len(Y)
        if self.skin is not None:
            sk = self.skin(t)
            if sk is not None and len(sk):
                caps = np.concatenate([caps, np.asarray(sk, float)[:, :7]])
        pin = np.zeros(len(Y), bool)
        pin[:3] = True
        pin[-max(2, int(60.0 / H_NODE)):] = True          # the far end, running off to the ball
        fab = None
        if fabric is not None:
            near = np.linalg.norm(fabric - S['fr']['hole'], axis=1) < 30.0
            fab = fabric[near]
        Y = relax(Y, caps, fab, ry=self.ry, pin=pin)
        Y = _resample(Y, H_NODE)
        S.update(n0=n0, X=Y)
        return S

    def guide(self, t):
        """The choreography at film time t, before any contact: state(t) plus n0 (the fabric node the live yarn
        continues from), G (its nodes, H_NODE apart) and caps (hook and hands, the rows the yarn stays out of)."""
        S = dict(self.state(t))
        m = S['m']
        mk = self.marks
        X = self.g.X
        lo, hi = int(mk['body'][m - 1]), int(mk['top'][m - 1])
        n0 = lo + int(np.argmin(np.linalg.norm(X[lo:hi] - S['pts'][0], axis=1)))
        capsL = self.hook_caps(S['P'], contact=True)
        capsF = self.hook_caps(S['P'])[:, :7]
        if self.skin is not None:
            sk = self.skin(t)
            if sk is not None and len(sk):
                capsL = np.concatenate([capsL, np.asarray(sk, float)[:, :7]])
        if self.pads is not None:
            capsF = np.concatenate([capsF, np.asarray(self.pads(t), float)[:, :7]])
        Gc, kc = _catmull(S['pts'], 0.3, S['kind'])
        G, kn = _resample(Gc, H_NODE, kc)
        S.update(n0=n0, G=G, free_turn=kn > 0.5, axis=(S['P']['tip'], S['P']['U']), capsL=capsL, capsF=capsF,
                 hole=S['fr']['hole'])
        return S

    def capsules(self, t):
        if float(self.g.hook_away(t)) >= 219.0:
            return np.zeros((0, 9))
        return self.hook_caps(self.state(t)['P'])
