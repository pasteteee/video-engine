"""Kinematic drivers: the hook's pose over time and the primitive moves every stitch is made of.
The yarn never gets a position from here; it only answers the hook, the fingers, grips and the feed."""
from __future__ import annotations

import numpy as np

from . import rope
from .sim import World, hook_pose


def unit(v):
    v = np.asarray(v, float)
    return v / max(np.linalg.norm(v), 1e-12)


def ease(s):
    return s * s * s * (s * (6 * s - 15) + 10)


class Hook:
    """Tip position, axis (tip -> handle) and throat direction."""
    def __init__(self, tip, axis, up):
        self.tip = np.asarray(tip, float); self.axis = unit(axis)
        self.up = unit(np.asarray(up, float) - self.axis * (np.asarray(up, float) @ self.axis))

    def copy(self):
        return Hook(self.tip.copy(), self.axis.copy(), self.up.copy())

    def H(self):
        return hook_pose(self.tip, self.axis, self.up)

    @property
    def side(self):
        return np.cross(self.axis, self.up)

    def world(self, local):
        return self.tip + self.axis * local[0] + self.up * local[1] + self.side * local[2]

    def local(self, p):
        q = np.asarray(p, float) - self.tip
        return np.array([q @ self.axis, q @ self.up, q @ self.side])

    def placed(self, local, at):
        """Copy of this hook moved (no turning) so its local point sits at world point `at`."""
        h = self.copy(); h.tip = h.tip + (np.asarray(at, float) - self.world(local))
        return h

    def turned(self, axis=None, up=None, pivot_local=None):
        """Copy with a new axis/up, keeping the local point `pivot_local` where it is."""
        piv = self.world(pivot_local) if pivot_local is not None else self.tip
        h = Hook(self.tip, axis if axis is not None else self.axis, up if up is not None else self.up)
        if pivot_local is not None:
            h.tip = h.tip + (piv - h.world(pivot_local))
        return h


def blend(h0: Hook, h1: Hook, s, pivot_local=None):
    ax = unit(h0.axis * (1 - s) + h1.axis * s)
    up = h0.up * (1 - s) + h1.up * s
    h = Hook(h0.tip * (1 - s) + h1.tip * s, ax, up)
    if pivot_local is not None:
        want = h0.world(pivot_local) * (1 - s) + h1.world(pivot_local) * s
        h.tip = h.tip + (want - h.world(pivot_local))
    return h


SLOT_B = np.array([rope.SLOT_BX, rope.SLOT_BY + 0.2, 0.0])          # where a caught yarn's centre sits
SLOT_M = np.array([rope.SLOT_MX + 1.0, rope.SLOT_MY + 1.3, 0.0])     # just outside the mouth


def wraps(world: World, hook: Hook, x0=1.0, x1=60.0, min_turn=100.0):
    """Runs of yarn that go around the hook: list of (first link, last link, degrees turned, mean local x).
    A loop on the hook is a run that turns more than `min_turn` degrees around the axis."""
    x = world.x[:world.n]
    q = x - hook.tip
    lx = q @ hook.axis; ly = q @ hook.up; lz = q @ hook.side
    rad = np.sqrt(ly * ly + lz * lz)
    near = (rad < rope.HOOK_R + 2.4 * world.r) & (lx > x0) & (lx < x1)
    ang = np.arctan2(lz, ly)
    out = []
    i = 0
    n = len(x)
    while i < n:
        if not near[i]:
            i += 1
            continue
        j = i
        tot = 0.0
        while j + 1 < n and near[j + 1]:
            da = ang[j + 1] - ang[j]
            da = (da + np.pi) % (2 * np.pi) - np.pi
            tot += da
            j += 1
        if abs(np.degrees(tot)) >= min_turn:
            out.append((i, j, float(np.degrees(tot)), float(lx[i:j + 1].mean())))
        i = j + 1
    return out


def loops_on_hook(world: World, hook: Hook, x0=1.0, x1=60.0):
    return len(wraps(world, hook, x0, x1))


def catch(stage, q, frames=(12, 6, 8, 8), pivot=None, side=None, clear=1.6, lift=4.0, hold=True):
    """Yarn over: bring the throat under the yarn at link q, lift so the yarn lies across the mouth, then draw back
    so it drops to the bottom of the throat. The hook only moves itself; the yarn ends up in the throat because the
    hook's shape carries it there.
    pivot: a world point the shaft keeps passing through (the hole the hook is in), so the reach is a tilt.
    side: rough direction the throat should open to (default: towards the yarn from where the hook is)."""
    w = stage.w
    h = stage.hook
    Q = w.x[q].copy()
    tau = unit(w.x[min(q + 3, w.n - 1)] - w.x[max(q - 3, 0)])
    a = h.axis.copy()
    ey = None
    for _ in range(6):
        zl = tau - a * (tau @ a)
        if np.linalg.norm(zl) < 0.2:
            raise ValueError("yarn runs along the hook: it cannot be caught from here")
        e = np.cross(unit(zl), a)
        if ey is None:
            ref = side if side is not None else Q - h.world((SLOT_M[0], 0, 0))
            if e @ ref < 0:
                e = -e
        elif e @ ey < 0:
            e = -e
        ey = e
        G = Q - ey * (SLOT_M[1] + clear)                 # where the axis point under the mouth must be
        if pivot is None:
            break
        a = unit(np.asarray(pivot, float) - G)
    under = Hook(G - a * SLOT_M[0], a, ey)
    lp = None
    if pivot is not None:
        lp = (float((np.asarray(pivot, float) - under.tip) @ a), 0.0, 0.0)
    # a) reach: throat under the yarn, opening towards it
    stage.go(frames[0], hook=under, pivot=lp)
    # b) lift: the yarn lies on the mouth
    Q = w.x[q].copy()
    stage.go(frames[1], hook=stage.hook.placed(SLOT_M + np.array([0.0, -0.8, 0.0]), Q))
    # c) draw back and up: the lip leads the yarn down to the bottom of the throat, and from here the throat
    #    holds it (as a pulley: the yarn can run through, it cannot jump out)
    Q = w.x[q].copy()
    tgt = stage.hook.placed(SLOT_B + np.array([0.3, -0.8, 0.0]), Q)
    if hold:
        lo = max(q - 10, 1); hi = min(q + 10, w.n - 2)
        mouth = stage.hook.world(SLOT_M + np.array([0.0, -0.8, 0.0]))
        link = int(lo + np.argmin(np.linalg.norm(w.x[lo:hi + 1] - mouth, axis=1)))
        while link in w.grips and link < hi:
            link += 1
        p0 = w.x[link].copy()

        def lead(s_):
            w.grips[link] = p0 * (1 - s_) + stage.hook.world(SLOT_B) * s_
        stage.release()
        stage.go(frames[2], hook=tgt, on_step=lead)
        stage.hold_in_throat(link)
    else:
        stage.go(frames[2], hook=tgt)
    hh = stage.hook
    stage.go(frames[3], hook=hh.placed((0, 0, 0), hh.tip + hh.up * lift + hh.axis * 1.5))


def in_throat(world, hook):
    """Links whose centre is inside the throat, and the nearest one's index (or -1)."""
    x = world.x[:world.n]
    q = x - hook.tip
    lx = q @ hook.axis; ly = q @ hook.up; lz = q @ hook.side
    dd = np.sqrt((lx - SLOT_B[0]) ** 2 + (ly - SLOT_B[1]) ** 2)
    ok = (dd < 1.6) & (np.abs(lz) < rope.HOOK_R + 0.5)
    if not ok.any():
        return -1
    i = np.where(ok)[0]
    return int(i[np.argmin(np.abs(lz[i]))])


def _unit_rows(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-300)


def linking(A, B):
    """Gauss linking number of two closed polylines (rows are vertices; the last joins the first)."""
    A = np.asarray(A, float); B = np.asarray(B, float)
    a0 = A[:, None, :]; a1 = np.roll(A, -1, axis=0)[:, None, :]
    b0 = B[None, :, :]; b1 = np.roll(B, -1, axis=0)[None, :, :]
    r13 = b0 - a0; r14 = b1 - a0; r23 = b0 - a1; r24 = b1 - a1
    n1 = _unit_rows(np.cross(r13, r14)); n2 = _unit_rows(np.cross(r14, r24))
    n3 = _unit_rows(np.cross(r24, r23)); n4 = _unit_rows(np.cross(r23, r13))
    def asin(u, v):
        return np.arcsin(np.clip(np.sum(u * v, axis=-1), -1, 1))
    om = asin(n1, n2) + asin(n2, n3) + asin(n3, n4) + asin(n4, n1)
    sg = np.sign(np.sum(np.cross(b1 - b0, a1 - a0) * r13, axis=-1))
    return float(np.sum(om * sg) / (4 * np.pi))


def passes(world: World, loop, a, b, dir_a=(0, 0, -1), dir_b=(0, 0, 1), far=4000.0):
    """Net number of times the yarn section a..b goes through the closed loop of links `loop`.
    The section is closed far away: from link a along dir_a, from link b along dir_b (the caller picks directions
    that lead away without going through the loop)."""
    x = world.x
    sec = x[a:b + 1]
    da = np.asarray(dir_a, float); db = np.asarray(dir_b, float)
    pa = sec[0] + da * far; pb = sec[-1] + db * far
    up = np.array([0.0, far * 3, 0.0])
    curve = np.concatenate([sec, [pb, pb + up, pa + up, pa]])
    return int(round(linking(x[np.asarray(loop)], curve)))
