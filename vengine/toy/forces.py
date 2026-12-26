"""Forces on a yarn that is part of a fabric: the energy of `stitches.yarn` with its first and second derivatives.

It is the same yarn as in the lesson.  New is that every node has a share w (0: working yarn, 1: finished fabric, which its
neighbours hold at its `home`), its own radius, and that only the `live` nodes are solved, thousands of others stand still.
at[i] is the number of node i among the unknowns, or -1.  The matrix H of the second derivatives is symmetric and narrow:
H[i, k] is its entry in the row i and the column i + k."""
from __future__ import annotations

import math

import numpy as np
from numba import njit
from scipy.linalg import lapack

from ..stitches.yarn import _contact
from .hook import SHAFT_R, normal_local, sd_local, slope_local


@njit(cache=True)
def _block(H, p, q, a, b, c, d, e, f, s):
    """H[p, q] += s * (a b c; b d e; c e f), p and q count nodes; the half below the diagonal is not stored."""
    if q < p:
        return
    i = 3 * p
    k = 3 * (q - p)
    H[i, k] += s * a; H[i, k + 1] += s * b; H[i, k + 2] += s * c
    H[i + 1, k] += s * d; H[i + 1, k + 1] += s * e; H[i + 2, k] += s * f
    if k:
        H[i + 1, k - 1] += s * b; H[i + 2, k - 2] += s * c; H[i + 2, k - 1] += s * e


@njit(cache=True)
def _along(H, g, idx, w, ux, uy, uz, f, k):
    """A force f and a stiffness k along the unit vector u, shared by the nodes idx with the weights w."""
    for a in range(len(idx)):
        p = idx[a]; wa = w[a]
        if p < 0 or wa == 0.0:
            continue
        g[3 * p] += wa * f * ux; g[3 * p + 1] += wa * f * uy; g[3 * p + 2] += wa * f * uz
        for b in range(len(idx)):
            q = idx[b]
            if q < p or w[b] == 0.0:
                continue
            _block(H, p, q, ux * ux, ux * uy, ux * uz, uy * uy, uy * uz, uz * uz, wa * w[b] * k)


def solve_band(H, g, wide):
    """Newton's step.  wide: distance of the last entry of a row from the diagonal."""
    _, x, info = lapack.spbsv(
        H[:, : wide + 1].T.astype(np.float32, order='F'), -g.astype(np.float32), lower=1, overwrite_ab=1, overwrite_b=1
    )
    return x.astype(float), info


@njit(cache=True)
def neighbours(x, at, live, J, rad, ex, h, m, skin):
    """For every live node the segments that can come into its reach, and how wide the matrix can get."""
    n = len(x)
    big = 0.0
    for i in range(n):
        big = max(big, rad[i])
    cell = 2 * big + 1.5 * h + skin + 0.1
    lo = np.array((1e30, 1e30, 1e30))
    hi = -lo
    for e in range(len(live)):
        for c in range(3):
            lo[c] = min(lo[c], x[live[e], c])
            hi[c] = max(hi[c], x[live[e], c])
    lo -= cell
    d0, d1, d2 = (int((hi[0] - lo[0]) / cell) + 3, int((hi[1] - lo[1]) / cell) + 3, int((hi[2] - lo[2]) / cell) + 3)
    head = np.full(d0 * d1 * d2, -1, np.int32)
    link = np.full(len(J), -1, np.int32)  # the segments, sorted into boxes
    for jj in range(len(J) - 1, -1, -1):
        j = J[jj]
        a, b, c = (
            int(np.floor((x[j, 0] - lo[0]) / cell)),
            int(np.floor((x[j, 1] - lo[1]) / cell)),
            int(np.floor((x[j, 2] - lo[2]) / cell)),
        )
        if 0 <= a < d0 and 0 <= b < d1 and 0 <= c < d2:
            v = (a * d1 + b) * d2 + c
            link[jj] = head[v]
            head[v] = jj
    ptr = np.zeros(len(live) + 1, np.int64)
    out = np.empty(len(live) * 48, np.int32)
    c = 0
    wide = 1
    for e in range(len(live)):
        i = live[e]
        lim = rad[i] + big + 1.5 * h + skin + 0.1
        a = at[i]
        for d in range(1, max(3, m + 1)):
            if i + d < n and at[i + d] >= 0:
                wide = max(wide, abs(at[i + d] - a))
        q0, q1, q2 = int((x[i, 0] - lo[0]) / cell), int((x[i, 1] - lo[1]) / cell), int((x[i, 2] - lo[2]) / cell)
        for b0 in range(max(0, q0 - 1), min(d0, q0 + 2)):
            for b1 in range(max(0, q1 - 1), min(d1, q1 + 2)):
                for b2 in range(max(0, q2 - 1), min(d2, q2 + 2)):
                    jj = head[(b0 * d1 + b1) * d2 + b2]
                    while jj >= 0:
                        j = J[jj]
                        jj = link[jj]
                        if i - ex <= j <= i + ex - 1:
                            continue
                        dx = x[i, 0] - x[j, 0]; dy = x[i, 1] - x[j, 1]; dz = x[i, 2] - x[j, 2]
                        if dx * dx + dy * dy + dz * dz > lim * lim:
                            continue
                        if c == len(out):
                            out = np.concatenate((out, np.empty(len(out), np.int32)))
                        out[c] = j
                        c += 1
                        for p in (i, min(i + 1, n - 1)):
                            for q in (j, j + 1):
                                if at[p] >= 0 and at[q] >= 0:
                                    wide = max(wide, abs(at[q] - at[p]))
        ptr[e + 1] = c
    return ptr, out[:c].copy(), 3 * wide + 3


@njit(cache=True)
def farthest(x, y, live):
    """The longest way of a live node from y to x."""
    d = 0.0
    for e in range(len(live)):
        i = live[e]
        d = max(d, (x[i, 0] - y[i, 0]) ** 2 + (x[i, 1] - y[i, 1]) ** 2 + (x[i, 2] - y[i, 2]) ** 2)
    return math.sqrt(d)


@njit(cache=True)
def _elastic(x, rest, bend0, w, home, ka, at, Lk, Ct, Tg, m, reach, r, ks0, ksf, kb, kc, h, live, H, g, want):
    E = 0.0
    for e in range(len(Lk)):
        i = Lk[e]
        q0 = 0.5 * (w[i] + w[i + 1])
        ks = ks0 * (1 - q0) + ksf * q0
        dx = x[i + 1, 0] - x[i, 0]; dy = x[i + 1, 1] - x[i, 1]; dz = x[i + 1, 2] - x[i, 2]
        L = math.sqrt(dx * dx + dy * dy + dz * dz) + 1e-15
        st = L / rest[i] - 1.0
        E += 0.5 * ks * st * st * rest[i]
        if not want:
            continue
        ux = dx / L; uy = dy / L; uz = dz / L
        f = ks * st
        k1 = ks / rest[i]
        k2 = max(0.0, f / L)
        a = k2 + (k1 - k2) * ux * ux
        b = (k1 - k2) * ux * uy; c = (k1 - k2) * ux * uz
        d = k2 + (k1 - k2) * uy * uy
        ee = (k1 - k2) * uy * uz
        ff = k2 + (k1 - k2) * uz * uz
        p = at[i]; q = at[i + 1]
        if p >= 0:
            g[3 * p] -= f * ux; g[3 * p + 1] -= f * uy; g[3 * p + 2] -= f * uz
            _block(H, p, p, a, b, c, d, ee, ff, 1.0)
        if q >= 0:
            g[3 * q] += f * ux; g[3 * q + 1] += f * uy; g[3 * q + 2] += f * uz
            _block(H, q, q, a, b, c, d, ee, ff, 1.0)
        if p >= 0 and q >= 0:
            _block(H, p, q, a, b, c, d, ee, ff, -1.0)
            _block(H, q, p, a, b, c, d, ee, ff, -1.0)
    k = kb / (h * h * h)
    ww = (1.0, -2.0, 1.0)
    for e in range(len(Ct)):
        i = Ct[e]
        cx = x[i - 1, 0] - 2 * x[i, 0] + x[i + 1, 0] - bend0[i, 0]
        cy = x[i - 1, 1] - 2 * x[i, 1] + x[i + 1, 1] - bend0[i, 1]
        cz = x[i - 1, 2] - 2 * x[i, 2] + x[i + 1, 2] - bend0[i, 2]
        E += 0.5 * k * (cx * cx + cy * cy + cz * cz)
        if not want:
            continue
        for a in range(3):
            p = at[i - 1 + a]
            if p < 0:
                continue
            g[3 * p] += ww[a] * k * cx; g[3 * p + 1] += ww[a] * k * cy; g[3 * p + 2] += ww[a] * k * cz
            for b in range(3):
                q = at[i - 1 + b]
                if q >= p:
                    v = ww[a] * k * ww[b]
                    H[3 * p, 3 * (q - p)] += v
                    H[3 * p + 1, 3 * (q - p)] += v
                    H[3 * p + 2, 3 * (q - p)] += v
    for e in range(len(Tg)):  # the tightest bend, working yarn only
        i = Tg[e]
        j = i + m
        dx = x[j, 0] - x[i, 0]; dy = x[j, 1] - x[i, 1]; dz = x[j, 2] - x[i, 2]
        d2 = dx * dx + dy * dy + dz * dz
        if d2 >= reach * reach:
            continue
        L = math.sqrt(d2)
        b0, b1, b2 = _contact(L, 0.2 * r, reach)
        if b0 > 1e29:
            return 1e30
        f = kc * (1.0 - max(w[i], w[j]))
        E += f * b0
        if want:
            _along(H, g, (at[i], at[j]), (-1.0, 1.0), dx / L, dy / L, dz / L, f * b1, f * b2)
    for e in range(len(live)):  # fabric is held at its home
        i = live[e]
        if ka[i] <= 0:
            continue
        p = at[i]
        for c in range(3):
            q = x[i, c] - home[i, c]
            E += 0.5 * ka[i] * q * q
            if want:
                g[3 * p + c] += ka[i] * q
                H[3 * p + c, 0] += ka[i]
    return E


@njit(cache=True)
def _yarn_yarn(x, at, live, ptr, near, rad, ex, h, kc, H, g, want):
    E = 0.0
    ww = 0.5 * kc * h
    n = len(x)
    big = 0.0
    wide = 0
    for i in range(n):
        big = max(big, rad[i])
    for e in range(len(live)):
        i = live[e]
        for half in range(2):
            if half == 1 and i == n - 1:
                break
            w1 = 0.5 * half
            w0 = 1.0 - w1
            k1 = min(i + 1, n - 1)
            px = w0 * x[i, 0] + w1 * x[k1, 0]; py = w0 * x[i, 1] + w1 * x[k1, 1]; pz = w0 * x[i, 2] + w1 * x[k1, 2]
            ri = w0 * rad[i] + w1 * rad[k1]
            lim = ri + big + 1.6 * h
            for jj in range(ptr[e], ptr[e + 1]):
                j = near[jj]
                if i - ex <= j <= i + ex - 1 + half:
                    continue
                ax = px - x[j, 0]
                if ax > lim or ax < -lim:
                    continue
                ay = py - x[j, 1]
                if ay > lim or ay < -lim:
                    continue
                az = pz - x[j, 2]
                if az > lim or az < -lim:
                    continue
                bx = x[j + 1, 0] - x[j, 0]; by = x[j + 1, 1] - x[j, 1]; bz = x[j + 1, 2] - x[j, 2]
                t = min(1.0, max(0.0, (ax * bx + ay * by + az * bz) / (bx * bx + by * by + bz * bz + 1e-15)))
                dx = ax - t * bx; dy = ay - t * by; dz = az - t * bz
                d2 = dx * dx + dy * dy + dz * dz
                reach = ri + (1 - t) * rad[j] + t * rad[j + 1]
                if d2 >= reach * reach:
                    continue
                L = math.sqrt(d2) + 1e-15
                b0, b1, b2 = _contact(L, 0.45 * reach, reach)
                if b0 > 1e29:
                    return 1e30, 0
                E += ww * b0
                if want:
                    for a in (at[i], at[k1]):
                        for b in (at[j], at[j + 1]):
                            if a >= 0 and b >= 0:
                                wide = max(wide, abs(a - b))
                    _along(
                        H,
                        g,
                        (at[i], at[k1] if half else -1, at[j], at[j + 1]),
                        (w0, w1, -(1.0 - t), -t),
                        dx / L,
                        dy / L,
                        dz / L,
                        ww * b1,
                        ww * b2,
                    )
    return E, wide


@njit(cache=True)
def _yarn_hook(x, at, live, Q, fill, rad, h, kh, H, g, want):
    E = 0.0
    n = len(x)
    ww = 0.5 * kh * h
    for e in range(len(live)):
        i = live[e]
        for half in range(2):
            if half == 1 and i == n - 1:
                break
            w1 = 0.5 * half
            w0 = 1.0 - w1
            k1 = min(i + 1, n - 1)
            r = w0 * rad[i] + w1 * rad[k1]
            lim = SHAFT_R + r
            qx = w0 * x[i, 0] + w1 * x[k1, 0] - Q[9]
            qy = w0 * x[i, 1] + w1 * x[k1, 1] - Q[10]
            qz = w0 * x[i, 2] + w1 * x[k1, 2] - Q[11]
            fl = w0 * fill[i] + w1 * fill[k1]
            X = Q[0] * qx + Q[1] * qy + Q[2] * qz
            if X < -r:
                continue
            Y = Q[3] * qx + Q[4] * qy + Q[5] * qz
            if Y > lim or Y < -lim:
                continue
            Z = Q[6] * qx + Q[7] * qy + Q[8] * qz
            if Z > lim or Z < -lim:
                continue
            d = sd_local(X, Y, Z, fl)
            if d >= r:
                continue
            b0, b1, b2 = _contact(d, 0.35 * r, r)
            if b0 > 1e29:
                return 1e30
            E += ww * b0
            if want:
                a, b, c = slope_local(X, Y, Z, fl)
                _along(
                    H,
                    g,
                    (at[i], at[k1] if half else -1),
                    (w0, w1),
                    Q[0] * a + Q[3] * b + Q[6] * c,
                    Q[1] * a + Q[4] * b + Q[7] * c,
                    Q[2] * a + Q[5] * b + Q[8] * c,
                    ww * b1,
                    ww * b2,
                )
    return E


@njit(cache=True)
def _seat(x, at, Q, seat, H, g, want):
    E = 0.0
    k0 = seat[0]
    top = seat[2] / 3.0
    for m in range(-1, 2):
        z = m * seat[5]
        px = Q[9] + seat[3] * Q[0] + seat[4] * Q[3] + z * Q[6]
        py = Q[10] + seat[3] * Q[1] + seat[4] * Q[4] + z * Q[7]
        pz = Q[11] + seat[3] * Q[2] + seat[4] * Q[5] + z * Q[8]
        best = 1e30
        jb = -1
        tb = 0.0
        for j in range(int(seat[1]), len(x) - 1):
            if at[j] < 0:
                continue
            bx = x[j + 1, 0] - x[j, 0]; by = x[j + 1, 1] - x[j, 1]; bz = x[j + 1, 2] - x[j, 2]
            t = min(
                1.0,
                max(
                    0.0,
                    ((px - x[j, 0]) * bx + (py - x[j, 1]) * by + (pz - x[j, 2]) * bz) / (bx * bx + by * by + bz * bz + 1e-15),
                ),
            )
            d2 = (px - x[j, 0] - t * bx) ** 2 + (py - x[j, 1] - t * by) ** 2 + (pz - x[j, 2] - t * bz) ** 2
            if d2 < best:
                best = d2
                jb = j
                tb = t
        L = math.sqrt(best) + 1e-12
        dx = x[jb, 0] + tb * (x[jb + 1, 0] - x[jb, 0]) - px
        dy = x[jb, 1] + tb * (x[jb + 1, 1] - x[jb, 1]) - py
        dz = x[jb, 2] + tb * (x[jb + 1, 2] - x[jb, 2]) - pz
        if k0 * L <= top:
            E += 0.5 * k0 * L * L
            f = k0
            k = 0.0
        else:
            E += top * L - 0.5 * top * top / k0
            f = top / L
            k = 0.9 * top / (L * L * L)
        if want:
            for a in range(2):
                p = at[jb + a]
                wa = 1.0 - tb if a == 0 else tb
                if p < 0:
                    continue
                g[3 * p] += wa * f * dx; g[3 * p + 1] += wa * f * dy; g[3 * p + 2] += wa * f * dz
                for b in range(2):
                    q = at[jb + b]
                    if q < 0:
                        continue
                    wb = 1.0 - tb if b == 0 else tb
                    _block(
                        H,
                        p,
                        q,
                        f - k * dx * dx,
                        -k * dx * dy,
                        -k * dx * dz,
                        f - k * dy * dy,
                        -k * dy * dz,
                        f - k * dz * dz,
                        wa * wb,
                    )
    return E


@njit(cache=True)
def _finger(x, at, Q, finger, H, g, want):
    """The finger on the shaft: loops that lie on the hook (nodes finger[1] to finger[2]) do not slide past X = finger[0]."""
    E = 0.0
    k = finger[3]
    for i in range(int(finger[1]), min(int(finger[2]), len(x))):
        p = at[i]
        if p < 0:
            continue
        qx = x[i, 0] - Q[9]; qy = x[i, 1] - Q[10]; qz = x[i, 2] - Q[11]
        X = Q[0] * qx + Q[1] * qy + Q[2] * qz
        d = finger[0] - X
        if d <= 0:
            continue
        Y = Q[3] * qx + Q[4] * qy + Q[5] * qz; Z = Q[6] * qx + Q[7] * qy + Q[8] * qz
        rho = math.sqrt(Y * Y + Z * Z)
        w = min(1.0, max(0.0, (SHAFT_R + 2.7 - rho) / 1.2))
        if w <= 0:
            continue
        if d < 1.0:
            E += 0.5 * k * w * d * d
            f = k * w * d
            kk = k * w
        else:
            E += k * w * (d - 0.5)
            f = k * w
            kk = 0.0
        if want:
            _along(H, g, (p,), (1.0,), Q[0], Q[1], Q[2], -f, kk)
    return E


@njit(cache=True)
def _friction(x, at, live, anchor, fc, tg, delta, before, near, drag, H, g, want):
    E = 0.0
    for e in range(len(live)):
        i = live[e]
        p = at[i]
        tx = tg[i, 0]; ty = tg[i, 1]; tz = tg[i, 2]
        if fc[i, 0] > 0 or fc[i, 1] > 0:
            dx = x[i, 0] - anchor[i, 0]; dy = x[i, 1] - anchor[i, 1]; dz = x[i, 2] - anchor[i, 2]
            s = dx * tx + dy * ty + dz * tz
            F = fc[i, 0] + 5e-4 * delta
            if abs(s) <= delta:
                k = F / delta
                E += 0.5 * k * s * s
                f = k * s
            else:
                E += F * (abs(s) - 0.5 * delta)
                f = F if s > 0 else -F
                k = 0.05 * F / abs(s)
            if want:
                g[3 * p] += f * tx; g[3 * p + 1] += f * ty; g[3 * p + 2] += f * tz
                _block(H, p, p, tx * tx, tx * ty, tx * tz, ty * ty, ty * tz, tz * tz, k)
            dx -= s * tx; dy -= s * ty; dz -= s * tz
            L = math.sqrt(dx * dx + dy * dy + dz * dz)
            F = fc[i, 1] + 5e-4 * delta
            if L <= delta:
                k = F / delta
                E += 0.5 * k * L * L
                if want:
                    g[3 * p] += k * dx; g[3 * p + 1] += k * dy; g[3 * p + 2] += k * dz
                    _block(H, p, p, 1 - tx * tx, -tx * ty, -tx * tz, 1 - ty * ty, -ty * tz, 1 - tz * tz, k)
            else:
                E += F * (L - 0.5 * delta)
                if want:
                    ux = dx / L; uy = dy / L; uz = dz / L
                    g[3 * p] += F * ux; g[3 * p + 1] += F * uy; g[3 * p + 2] += F * uz
                    _block(
                        H,
                        p,
                        p,
                        1 - tx * tx - 0.95 * ux * ux,
                        -tx * ty - 0.95 * ux * uy,
                        -tx * tz - 0.95 * ux * uz,
                        1 - ty * ty - 0.95 * uy * uy,
                        -ty * tz - 0.95 * uy * uz,
                        1 - tz * tz - 0.95 * uz * uz,
                        F / L,
                    )
        v = drag * near[i]
        if v > 0.0:
            dx = x[i, 0] - before[i, 0]; dy = x[i, 1] - before[i, 1]; dz = x[i, 2] - before[i, 2]
            s = dx * tx + dy * ty + dz * tz
            dx -= s * tx; dy -= s * ty; dz -= s * tz
            E += 0.5 * v * (dx * dx + dy * dy + dz * dz)
            if want:
                g[3 * p] += v * dx; g[3 * p + 1] += v * dy; g[3 * p + 2] += v * dz
                _block(H, p, p, 1 - tx * tx, -tx * ty, -tx * tz, 1 - ty * ty, -ty * tz, 1 - tz * tz, v)
    return E


@njit(cache=True)
def _hand(x, at, i0, S, T, weight, h, down, H, g, want):
    """Weight of the free strand and the pull of the hand at its last node."""
    n = len(x)
    p = n - 1
    q = at[p]
    dx = x[p, 0] - S[0]; dy = x[p, 1] - S[1]; dz = x[p, 2] - S[2]
    L = math.sqrt(dx * dx + dy * dy + dz * dz) + 1e-15
    E = T * L
    if want:
        ux = dx / L; uy = dy / L; uz = dz / L
        g[3 * q] += T * ux; g[3 * q + 1] += T * uy; g[3 * q + 2] += T * uz
        _block(H, q, q, 1 - ux * ux, -ux * uy, -ux * uz, 1 - uy * uy, -uy * uz, 1 - uz * uz, T / L)
    for i in range(i0, n):
        a = at[i]
        if a < 0:
            continue
        f = weight * (h if i < n - 1 else 0.5 * L)
        for k in range(3):
            E -= f * x[i, k] * down[k]
            if want:
                g[3 * a + k] -= f * down[k]
    return E


@njit(cache=True)
def energy(x, rest, bend0, w, home, ka, at, live, Lk, Ct, Tg, ptr, near, m, reach, ex, Q, S, down, i0, anchor, fc, tg, fill,
           rad, seat, finger, before, close, drag, clear, r, h, weight, ks, ksf, kb, kc, kh, delta, T, H, g, want):
    """The energy of the live nodes; with `want` also its gradient g and its second derivatives H.  Returns it (1e30: something
    overlaps) and the number of the last used entry of a row of H."""
    if want:
        H[:, :clear] = 0.0
        g[:] = 0.0
    E = _elastic(x, rest, bend0, w, home, ka, at, Lk, Ct, Tg, m, reach, r, ks, ksf, kb, kc, h, live, H, g, want)
    if E > 1e29:
        return 1e30, 0
    a, wide = _yarn_yarn(x, at, live, ptr, near, rad, ex, h, kc, H, g, want)
    if a > 1e29:
        return 1e30, 0
    E += a
    a = _yarn_hook(x, at, live, Q, fill, rad, h, kh, H, g, want)
    if a > 1e29:
        return 1e30, 0
    E += a
    if seat[0] > 0.0:
        E += _seat(x, at, Q, seat, H, g, want)
    if finger[3] > 0.0:
        E += _finger(x, at, Q, finger, H, g, want)
    E += _friction(x, at, live, anchor, fc, tg, delta, before, close, drag, H, g, want)
    if want:  # the yarn's own links
        for e in range(len(live)):
            i = live[e]
            for d in range(1, max(3, m + 1)):
                if i + d < len(x) and at[i + d] >= 0:
                    wide = max(wide, abs(at[i + d] - at[i]))
    return E + _hand(x, at, i0, S, T, weight, h, down, H, g, want), 3 * wide + 2


@njit(cache=True)
def carry(x, live, Q0, Q1, rad, fill):
    """First guess for a step of the hook from Q0 to Q1: it takes along what it touches."""
    y = x.copy()
    for e in range(len(live)):
        i = live[e]
        r = rad[i]
        qx = x[i, 0] - Q0[9]; qy = x[i, 1] - Q0[10]; qz = x[i, 2] - Q0[11]
        X = Q0[0] * qx + Q0[1] * qy + Q0[2] * qz
        Y = Q0[3] * qx + Q0[4] * qy + Q0[5] * qz
        Z = Q0[6] * qx + Q0[7] * qy + Q0[8] * qz
        if X < -r - 1 or abs(Y) > SHAFT_R + r + 0.5 or abs(Z) > SHAFT_R + r + 0.5:
            continue
        if sd_local(X, Y, Z, fill[i]) >= r * 1.04:
            continue
        a, b, c = normal_local(X, Y, Z, fill[i])
        nx = Q1[9] + Q1[0] * X + Q1[3] * Y + Q1[6] * Z
        ny = Q1[10] + Q1[1] * X + Q1[4] * Y + Q1[7] * Z
        nz = Q1[11] + Q1[2] * X + Q1[5] * Y + Q1[8] * Z
        ux = Q1[0] * a + Q1[3] * b + Q1[6] * c; uy = Q1[1] * a + Q1[4] * b + Q1[7] * c; uz = Q1[2] * a + Q1[5] * b + Q1[8] * c
        v = (nx - x[i, 0]) * ux + (ny - x[i, 1]) * uy + (nz - x[i, 2]) * uz
        if v > 0.0:
            y[i, 0] += v * ux; y[i, 1] += v * uy; y[i, 2] += v * uz
    return y


@njit(cache=True)
def slip(x, anchor, live, tg, delta):
    """The points where friction holds the yarn follow it when it has slipped."""
    for e in range(len(live)):
        i = live[e]
        dx = x[i, 0] - anchor[i, 0]; dy = x[i, 1] - anchor[i, 1]; dz = x[i, 2] - anchor[i, 2]
        tx = tg[i, 0]; ty = tg[i, 1]; tz = tg[i, 2]
        s = dx * tx + dy * ty + dz * tz
        lx = dx - s * tx; ly = dy - s * ty; lz = dz - s * tz
        k = min(1.0, delta / (math.sqrt(lx * lx + ly * ly + lz * lz) + 1e-15))
        s = min(delta, max(-delta, s))
        anchor[i, 0] = x[i, 0] - s * tx - k * lx
        anchor[i, 1] = x[i, 1] - s * ty - k * ly
        anchor[i, 2] = x[i, 2] - s * tz - k * lz


@njit(cache=True)
def hook_gaps(x, lo, hi, Q, fill):
    """Way from the nodes lo..hi to the hook."""
    out = np.empty(hi - lo)
    for i in range(lo, hi):
        qx = x[i, 0] - Q[9]; qy = x[i, 1] - Q[10]; qz = x[i, 2] - Q[11]
        out[i - lo] = sd_local(
            Q[0] * qx + Q[1] * qy + Q[2] * qz, Q[3] * qx + Q[4] * qy + Q[5] * qz, Q[6] * qx + Q[7] * qy + Q[8] * qz, fill[i]
        )
    return out


@njit(cache=True)
def yarn_gaps(x, I, J, rad, ex, out, force, h):
    """For every node of I: the smallest distance to other yarn (the links J), and how hard it is pressed there."""
    for e in range(len(I)):
        i = I[e]
        best = 1e9
        N = 0.0
        for jj in range(len(J)):
            j = J[jj]
            if i - ex <= j <= i + ex - 1:
                continue
            ax = x[i, 0] - x[j, 0]; ay = x[i, 1] - x[j, 1]; az = x[i, 2] - x[j, 2]
            if abs(ax) > 5 or abs(ay) > 5 or abs(az) > 5:
                continue
            bx = x[j + 1, 0] - x[j, 0]; by = x[j + 1, 1] - x[j, 1]; bz = x[j + 1, 2] - x[j, 2]
            t = min(1.0, max(0.0, (ax * bx + ay * by + az * bz) / (bx * bx + by * by + bz * bz + 1e-15)))
            d = math.sqrt((ax - t * bx) ** 2 + (ay - t * by) ** 2 + (az - t * bz) ** 2)
            best = min(best, d)
            q = rad[i] + (1 - t) * rad[j] + t * rad[j + 1] - d
            if q > 0:
                N = max(N, h * (6.0 * q + 60.0 * q * q * q))
        out[e] = best
        force[e] = N
