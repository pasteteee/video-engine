"""The hook as a kinematic actor: its pose and how one pose turns into the next. It has no physics; the yarn answers it."""
from __future__ import annotations

import numpy as np

from .sim import hook_pose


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
