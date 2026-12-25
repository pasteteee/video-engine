"""Shape of the crochet hook, and its poses.

The hook's own frame: X runs from the tip to the handle, Y points to the side the throat opens to, Z = X x Y.  The tip is
the origin.  A pose `Q` is 12 numbers: the axes X, Y, Z of that frame (3 + 3 + 3) and the place of the tip (3).

One function gives the signed distance to the surface (millimetres, negative inside).  The yarn, the picture and the
checks all call this same function, so the hook you see is exactly the hook that pushes the yarn.
"""
from __future__ import annotations

import math

import numpy as np
from numba import njit

SHAFT_R = 2.5                       # a 5 mm hook
TIP_R = 1.0
TAPER = 6.2                         # X where the head has reached the thickness of the shaft
LENGTH = 130.0
THROAT_NEAR = (5.2, 0.40, 1.30)     # the slot of the throat is a cone between two circles (X, Y, radius)
THROAT_FAR = (10.8, 4.90, 2.10)
SADDLE = 0.16                       # the bottom of the throat is a saddle: lower towards the sides
EDGE = 0.22                         # rounding of its edges
FLAT = (1.20, 0.13)                 # the head is flattened on the throat side: Y < FLAT[0] + FLAT[1] * X
FLAT_END = 15.0                     # by this X the flat has left the shaft
GRIP = (52.0, 125.0, 4.2, 0.6)      # soft grip: from X, to X, radius, rounding
SEAT = (5.2, 0.25)                  # where a caught strand lies in the throat (X, Y)
ROD = 4.0                           # `fill` that closes the throat completely


@njit(cache=True)
def cone2(px, py, ax, ay, bx, by, ra, rb):
    """Signed distance in the plane to a cone with round ends (circle a: centre and radius, circle b)."""
    dx = bx - ax
    dy = by - ay
    h = math.sqrt(dx * dx + dy * dy)
    dx /= h
    dy /= h
    qx = px - ax
    qy = py - ay
    y = qx * dx + qy * dy
    x = abs(-qx * dy + qy * dx)
    b = (ra - rb) / h
    a = math.sqrt(1.0 - b * b)
    k = -x * b + y * a
    if k < 0.0:
        return math.sqrt(x * x + y * y) - ra
    if k > a * h:
        return math.sqrt(x * x + (y - h) ** 2) - rb
    return x * a + y * b - ra


@njit(cache=True)
def sd_local(X, Y, Z, fill=0.0):
    """Signed distance to the hook in its own frame.

    fill: how far the throat is closed for this strand (0: open, ROD: a smooth rod).  A loop that already lies on the
    hook glides over the strand in the throat, as it does under a crocheter's finger; for that loop the throat is closed."""
    rho = math.sqrt(Y * Y + Z * Z)
    if X > TAPER:
        body = rho - SHAFT_R
        e = X - LENGTH
        if e > 0.0:
            body = math.sqrt(max(0.0, body) ** 2 + e * e) + min(body, 0.0)
    else:
        body = cone2(X, rho, TIP_R, 0.0, TAPER, 0.0, TIP_R, SHAFT_R)
    if fill >= ROD:
        return body
    if X < FLAT_END and fill <= 0.0:
        f = (Y - FLAT[0] - FLAT[1] * X) / math.sqrt(1.0 + FLAT[1] * FLAT[1])
        h = max(0.5 - abs(body - f), 0.0) / 0.5
        body = max(body, f) + h * h * 0.5 * 0.25
    zz = min(Z * Z, 9.0)
    slot = cone2(X, Y + SADDLE * zz, THROAT_NEAR[0], THROAT_NEAR[1], THROAT_FAR[0], THROAT_FAR[1],
                 THROAT_NEAR[2], THROAT_FAR[2]) / math.sqrt(1.0 + 4 * SADDLE * SADDLE * zz)
    s = -slot - fill
    h = max(EDGE - abs(body - s), 0.0) / EDGE
    return max(body, s) + h * h * EDGE * 0.25


@njit(cache=True)
def slope_local(X, Y, Z, fill=0.0):
    """Gradient of the distance.  About 1 long, a little less where two surfaces are blended into a rounded edge."""
    e = 1e-3
    return ((sd_local(X + e, Y, Z, fill) - sd_local(X - e, Y, Z, fill)) / (2 * e),
            (sd_local(X, Y + e, Z, fill) - sd_local(X, Y - e, Z, fill)) / (2 * e),
            (sd_local(X, Y, Z + e, fill) - sd_local(X, Y, Z - e, fill)) / (2 * e))


@njit(cache=True)
def normal_local(X, Y, Z, fill=0.0):
    """Unit normal of the surface."""
    a, b, c = slope_local(X, Y, Z, fill)
    n = math.sqrt(a * a + b * b + c * c) + 1e-12
    return a / n, b / n, c / n


@njit(cache=True, fastmath=True)
def sd_world(px, py, pz, Q):
    """(signed distance to hook and grip, X of the point in the hook's frame) for a point of the scene."""
    qx = px - Q[9]
    qy = py - Q[10]
    qz = pz - Q[11]
    X = Q[0] * qx + Q[1] * qy + Q[2] * qz
    Y = Q[3] * qx + Q[4] * qy + Q[5] * qz
    Z = Q[6] * qx + Q[7] * qy + Q[8] * qz
    d = sd_local(X, Y, Z)
    ends = max(GRIP[0] - X, X - GRIP[1])
    side = math.sqrt(Y * Y + Z * Z) - GRIP[2]
    grip = math.sqrt(max(side, 0.0) ** 2 + max(ends, 0.0) ** 2) + min(max(side, ends), 0.0) - GRIP[3]
    return min(d, grip), X


# ---------------------------------------------------------------- poses
def unit(v):
    v = np.asarray(v, float)
    return v / np.linalg.norm(v)


def pose(tip, axis, throat):
    """axis: tip -> handle; throat: the side the throat opens to (made square to the axis)."""
    a = np.asarray(axis, float)
    a = a / np.linalg.norm(a)
    t = np.asarray(throat, float)
    t = t - (t @ a) * a
    t = t / np.linalg.norm(t)
    return np.concatenate([a, t, np.cross(a, t), np.asarray(tip, float)])


def blend(Q0, Q1, f):
    """Pose at the share f of the way from Q0 to Q1."""
    if f >= 1.0:
        return Q1.copy()
    Q = Q0 + (Q1 - Q0) * f
    return pose(Q[9:12], Q[0:3], Q[3:6])


def pointing(tip, tipdir, throat):
    """Pose from the tip and the direction the tip points to."""
    return pose(tip, -np.asarray(tipdir, float), throat)


def moved(Q, v=(0, 0, 0), tipdir=None, throat=None):
    """The same pose moved by v (and turned, if a new direction or throat side is given)."""
    return pose(Q[9:12] + np.asarray(v, float), Q[:3] if tipdir is None else -np.asarray(tipdir, float),
                Q[3:6] if throat is None else throat)


def travel(Q0, Q1, at=(0, 5, 15, 30)):
    """How far the hook goes between two poses: the longest way of a few places along it."""
    return max(np.linalg.norm(Q1[9:12] + s * Q1[:3] - Q0[9:12] - s * Q0[:3]) for s in at)
