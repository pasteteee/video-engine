"""The hook of the lesson in the size of a toy: SIZE times as big, for yarn that is as thick as the lesson's."""
from __future__ import annotations

import numpy as np
from numba import njit

from ..stitches import hook as _hook
from ..stitches import moves as _moves
from ..stitches.hook import ROD, blend, moved, pose, travel, unit                        # noqa: F401 (part of this module)

SIZE = 0.82
SHAFT_R = SIZE * _hook.SHAFT_R
SEAT = tuple(SIZE * v for v in _hook.SEAT)
LIP, MOUTH, ON_SHAFT, BOTTOM = (SIZE * np.asarray(v, float) for v in (_moves.LIP, _moves.MOUTH, _moves.ON_SHAFT,
                                                                     _hook.SEAT))
_sd, _slope, _normal = _hook.sd_local, _hook.slope_local, _hook.normal_local


@njit(cache=True)
def sd_local(X, Y, Z, fill=0.0):
    """Signed distance to the hook, in its own frame."""
    return SIZE * _sd(X / SIZE, Y / SIZE, Z / SIZE, fill)


@njit(cache=True)
def slope_local(X, Y, Z, fill=0.0):
    return _slope(X / SIZE, Y / SIZE, Z / SIZE, fill)


@njit(cache=True)
def normal_local(X, Y, Z, fill=0.0):
    return _normal(X / SIZE, Y / SIZE, Z / SIZE, fill)


@njit(cache=True)
def gaps(P, Q):
    """Way from every point to the hook with the pose Q (99: far from it)."""
    out = np.empty(len(P))
    for i in range(len(P)):
        v = P[i] - Q[9:12]
        X = v[0] * Q[0] + v[1] * Q[1] + v[2] * Q[2]
        out[i] = 99.0
        if -6 < X < 110:
            out[i] = sd_local(X, v[0] * Q[3] + v[1] * Q[4] + v[2] * Q[5], v[0] * Q[6] + v[1] * Q[7] + v[2] * Q[8])
    return out
