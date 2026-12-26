"""Room and light for thousands of strands: how thick the yarn can be drawn, how open the sky is, what lies in the shadow.

The same measures as in `stitches.look`, with a grid that finds the neighbours.  Every function takes the numbers of the
points it has to look at (`ids`) and changes only their entries, so that a film can keep what has not moved."""
from __future__ import annotations

import math

import numpy as np
from numba import njit

from ..stitches import look
from ..stitches.look import _smooth

ROUND = look.ROUND                                  # places round the yarn
CELL = 3.3                                          # size of a box of the grid
THINNER = 0.085                                     # how much thinner the yarn gets from one point to the next at most


@njit(cache=True)
def grid(P):
    """The points sorted into boxes: (corner, number of boxes, first entry of every box, points)."""
    lo = np.array([P[:, 0].min(), P[:, 1].min(), P[:, 2].min()]) - 0.01
    n = np.empty(3, np.int64)
    for k in range(3):
        n[k] = int((P[:, k].max() - lo[k]) / CELL) + 1
    box = np.empty(len(P), np.int64)
    for i in range(len(P)):
        a, b, c = int((P[i, 0] - lo[0]) / CELL), int((P[i, 1] - lo[1]) / CELL), int((P[i, 2] - lo[2]) / CELL)
        box[i] = (a * n[1] + b) * n[2] + c
    start = np.zeros(n[0] * n[1] * n[2] + 1, np.int64)
    for i in range(len(P)):
        start[box[i] + 1] += 1
    for i in range(len(start) - 1):
        start[i + 1] += start[i]
    fill, item = start.copy(), np.empty(len(P), np.int64)
    for i in range(len(P)):
        item[fill[box[i]]] = i
        fill[box[i]] += 1
    return lo, n, start, item


@njit(cache=True)
def room_at(ids, P, link, r, skip, G, out):
    """Radius the yarn has room for, r at most: it ends in the middle between two strands.  skip: neighbours along the yarn
    that do not count; link[j]: point j is joined to the next one."""
    lo, n, start, item = G
    m = int(math.ceil((2 * r + 0.4) / CELL))
    for i in ids:
        a, b, c = int((P[i, 0] - lo[0]) / CELL), int((P[i, 1] - lo[1]) / CELL), int((P[i, 2] - lo[2]) / CELL)
        best = r
        for x in range(max(0, a - m), min(n[0], a + m + 1)):
            for y in range(max(0, b - m), min(n[1], b + m + 1)):
                for z in range(max(0, c - m), min(n[2], c + m + 1)):
                    box = (x * n[1] + y) * n[2] + z
                    for q in range(start[box], start[box + 1]):
                        j = item[q]
                        if i - skip <= j <= i + skip or j + 1 >= len(P) or not link[j]:
                            continue
                        ax, ay, az = P[i, 0] - P[j, 0], P[i, 1] - P[j, 1], P[i, 2] - P[j, 2]
                        bx, by, bz = P[j + 1, 0] - P[j, 0], P[j + 1, 1] - P[j, 1], P[j + 1, 2] - P[j, 2]
                        t = min(1.0, max(0.0, (ax * bx + ay * by + az * bz) / (bx * bx + by * by + bz * bz + 1e-12)))
                        d = (ax - t * bx) ** 2 + (ay - t * by) ** 2 + (az - t * bz) ** 2
                        best = min(best, 0.5 * math.sqrt(d))
        out[i] = best


@njit(cache=True)
def by_hook(ids, P, Q, r, out):
    """Yarn is soft: it is never thicker than its way to the hook.  out: thickness as a share of r."""
    for i in ids:
        x, y, z = P[i, 0] - Q[9], P[i, 1] - Q[10], P[i, 2] - Q[11]
        X = x * Q[0] + y * Q[1] + z * Q[2]
        if -6 < X < 100:
            Y, Z = x * Q[3] + y * Q[4] + z * Q[5], x * Q[6] + y * Q[7] + z * Q[8]
            if Y * Y + Z * Z < 64.0:
                out[i] = min(out[i], max(0.05, look.sd_local(X, Y, Z)) / r)


@njit(cache=True)
def slope(a, link, k=THINNER):
    """No sudden change of the thickness along the yarn."""
    for i in range(1, len(a)):
        if link[i - 1] and a[i] > a[i - 1] + k:
            a[i] = a[i - 1] + k
    for i in range(len(a) - 2, -1, -1):
        if link[i] and a[i] > a[i + 1] + k:
            a[i] = a[i + 1] + k


@njit(cache=True, fastmath=True)
def sky_at(ids, P, M, N, rad, link, G, reach, out):
    """How open the sky is, for every point and place round the yarn."""
    lo, n, start, item = G
    m = int(math.ceil(reach / CELL))
    shut, nx, px = np.zeros(ROUND), np.empty((ROUND, 3)), np.empty((ROUND, 3))
    for i in ids:
        a, b, c = int((P[i, 0] - lo[0]) / CELL), int((P[i, 1] - lo[1]) / CELL), int((P[i, 2] - lo[2]) / CELL)
        shut[:] = 0
        for k in range(ROUND):
            g = 2 * math.pi * k / ROUND
            for e in range(3):
                nx[k, e] = math.cos(g) * M[i, e] + math.sin(g) * N[i, e]
                px[k, e] = P[i, e] + rad[i] * nx[k, e]
        for x in range(max(0, a - m), min(n[0], a + m + 1)):
            for y in range(max(0, b - m), min(n[1], b + m + 1)):
                for z in range(max(0, c - m), min(n[2], c + m + 1)):
                    box = (x * n[1] + y) * n[2] + z
                    for q in range(start[box], start[box + 1]):
                        j = item[q]
                        if abs(j - i) < 5 or j + 1 >= len(P) or not link[j]:
                            continue
                        bx, by, bz = 0.5 * (P[j, 0] + P[j + 1, 0]), 0.5 * (P[j, 1] + P[j + 1, 1]), 0.5 * (P[j, 2] + P[j + 1, 2])
                        if (bx - P[i, 0]) ** 2 + (by - P[i, 1]) ** 2 + (bz - P[i, 2]) ** 2 > (reach + rad[i]) ** 2:
                            continue
                        L = math.sqrt((P[j, 0] - P[j + 1, 0]) ** 2 + (P[j, 1] - P[j + 1, 1]) ** 2 + (P[j, 2] - P[j + 1, 2]) ** 2)
                        for k in range(ROUND):
                            ax, ay, az = bx - px[k, 0], by - px[k, 1], bz - px[k, 2]
                            d2 = ax * ax + ay * ay + az * az
                            if d2 > reach * reach:
                                continue
                            d = math.sqrt(d2) + 1e-9
                            c0 = (ax * nx[k, 0] + ay * nx[k, 1] + az * nx[k, 2]) / d
                            if c0 > -0.2:
                                shut[k] += ((c0 + 0.2) / 1.2 * 2.0 * rad[j] * L / (3.1416 * max(d2, rad[j] * rad[j]))
                                            * (1.0 - d / reach))
        for k in range(ROUND):
            out[i, k] = 1.0 / (1.0 + 1.5 * shut[k])


@njit(cache=True, fastmath=True)
def shadow_map(A, B, r, L, U, V, lo, px, n):
    """The yarn (capsules from A to B) seen from the light: for every place of the map the largest height along L."""
    top = np.full((n, n), np.float32(-1e9))
    for i in range(len(A)):
        if r[i] <= 0:
            continue
        for e in range(2):
            f = 0.5 * e
            cx, cy, cz = A[i, 0] + f * (B[i, 0] - A[i, 0]), A[i, 1] + f * (B[i, 1] - A[i, 1]), A[i, 2] + f * (B[i, 2] - A[i, 2])
            u = (cx * U[0] + cy * U[1] + cz * U[2] - lo[0]) / px
            v = (cx * V[0] + cy * V[1] + cz * V[2] - lo[1]) / px
            h = cx * L[0] + cy * L[1] + cz * L[2]
            w = r[i] / px
            m = int(w) + 1
            for y in range(max(0, int(v) - m), min(n, int(v) + m + 2)):
                for x in range(max(0, int(u) - m), min(n, int(u) + m + 2)):
                    d2 = (x + 0.5 - u) ** 2 + (y + 0.5 - v) ** 2
                    if d2 < w * w:
                        z = h + math.sqrt(w * w - d2) * px
                        if z > top[y, x]:
                            top[y, x] = z
    return top


@njit(cache=True, fastmath=True)
def key_at(ids, P, M, N, rad, L, U, V, lo, px, top, e, out):
    """The key light for every point and place round the yarn, from the shadow map, with a soft edge (e: one unit)."""
    n = len(top)
    for i in ids:
        for k in range(ROUND):
            g = 2 * math.pi * k / ROUND
            c, s = math.cos(g), math.sin(g)
            nx, ny, nz = c * M[i, 0] + s * N[i, 0], c * M[i, 1] + s * N[i, 1], c * M[i, 2] + s * N[i, 2]
            far, off = rad[i] + 0.12 * e, 0.15 * e
            x, y, z = P[i, 0] + far * nx + off * L[0], P[i, 1] + far * ny + off * L[1], P[i, 2] + far * nz + off * L[2]
            u = (x * U[0] + y * U[1] + z * U[2] - lo[0]) / px
            v = (x * V[0] + y * V[1] + z * V[2] - lo[1]) / px
            h = x * L[0] + y * L[1] + z * L[2]
            q, w = 0.0, 0.0
            for b in range(-2, 3):
                for a in range(-2, 3):
                    X, Y = int(u + a * 0.8), int(v + b * 0.8)
                    w += 1
                    if X < 0 or Y < 0 or X >= n or Y >= n:
                        q += 1
                        continue
                    q += 1.0 - _smooth((top[Y, X] - h) / (0.35 * e))
            out[i, k] = q / w


@njit(cache=True)
def near(P, D, reach):
    """Numbers of the points of P that are closer than reach to one of D (and some more)."""
    lo = np.array([min(P[:, k].min(), D[:, k].min()) for k in range(3)]) - 0.01
    hi = np.array([max(P[:, k].max(), D[:, k].max()) for k in range(3)])
    c = reach * 0.5
    n = np.empty(3, np.int64)
    for k in range(3):
        n[k] = int((hi[k] - lo[k]) / c) + 1
    hot = np.zeros((n[0], n[1], n[2]), np.bool_)
    for d in range(len(D)):
        a, b, e = int((D[d, 0] - lo[0]) / c), int((D[d, 1] - lo[1]) / c), int((D[d, 2] - lo[2]) / c)
        for x in range(max(0, a - 2), min(n[0], a + 3)):
            for y in range(max(0, b - 2), min(n[1], b + 3)):
                for z in range(max(0, e - 2), min(n[2], e + 3)):
                    hot[x, y, z] = True
    out = np.empty(len(P), np.int64)
    m = 0
    for i in range(len(P)):
        if hot[int((P[i, 0] - lo[0]) / c), int((P[i, 1] - lo[1]) / c), int((P[i, 2] - lo[2]) / c)]:
            out[m] = i
            m += 1
    return out[:m]


@njit(cache=True)
def yarn_gap(ids, P, link, G, skip=5):
    """The smallest distance between the middle lines of two strands, for the links that begin at `ids`: (distance, link,
    other link).  Measured between whole links, so that nothing slips through between two nodes."""
    lo, n, start, item = G
    low, at, other = 1e9, -1, -1
    for i in ids:
        if i + 1 >= len(P) or not link[i]:
            continue
        a, b, c = int((P[i, 0] - lo[0]) / CELL), int((P[i, 1] - lo[1]) / CELL), int((P[i, 2] - lo[2]) / CELL)
        for x in range(max(0, a - 1), min(n[0], a + 2)):
            for y in range(max(0, b - 1), min(n[1], b + 2)):
                for z in range(max(0, c - 1), min(n[2], c + 2)):
                    box = (x * n[1] + y) * n[2] + z
                    for q in range(start[box], start[box + 1]):
                        j = item[q]
                        if abs(i - j) < skip or j + 1 >= len(P) or not link[j]:
                            continue
                        r = P[i] - P[j]
                        u, v = P[i + 1] - P[i], P[j + 1] - P[j]
                        A, C = u @ u + 1e-12, v @ v + 1e-12
                        F, D, B = v @ r, u @ r, u @ v
                        den = A * C - B * B
                        s = min(1.0, max(0.0, (B * F - D * C) / den)) if den > 1e-9 * A * C else 0.0
                        t = (B * s + F) / C
                        if t < 0:
                            t, s = 0.0, min(1.0, max(0.0, -D / A))
                        elif t > 1:
                            t, s = 1.0, min(1.0, max(0.0, (B - D) / A))
                        w = r + s * u - t * v
                        d = math.sqrt(w @ w)
                        if d < low:
                            low, at, other = d, i, j
    return low, at, other
