"""Yarn that only moves when the hook moves it.

There is no time in here: no inertia, no springs that swing out (what the clock adds, `soft` adds to the film).  The shape
of the yarn is a function of how far the hook has travelled.  The hook moves in steps of about 0.1 mm, and after each step
the yarn settles where the following are in balance (energy minimum, found with Newton's method):

  * its own length, stiffness and weight (it hardly stretches, it does not like to bend, an open strand sags a little);
  * contact: yarn never enters yarn and never enters the hook.  Both are soft on the outside and hard further in;
  * dry friction, which holds every point of the yarn where it lies until something pulls harder;
  * the hand: a small constant pull on the supply strand, and a grip that keeps a caught strand in the throat.

So while the hook rests, nothing moves, and whatever moves is being pushed or pulled by something you can see.
Finished yarn (nodes before `i0`) stands still for good.  Lengths are in millimetres.
"""
from __future__ import annotations

import math

import numpy as np
from numba import njit
from scipy.linalg import lapack

from .hook import ROD, SEAT, SHAFT_R, blend, normal_local, sd_local, slope_local, travel

K1 = 6.0                            # contact stiffness: soft at first touch ...
K3 = 60.0                           # ... and quickly hard

PARAMS = dict(
    r=1.15,                         # radius of the yarn
    h=0.70,                         # distance between nodes
    ks=300.0, kb=4.0,               # stretch, bending
    tight=1.17,                     # radius of the tightest bend
    weight=0.0015,                  # weight per mm: open strands hang in a shallow curve instead of a straight line
    kc=1.0, kh=2.5,                 # contact with yarn, with the hook
    fc=0.045, delta=0.06,           # friction per mm of the working yarn, and the way it gives before it slips
    mu=0.30, mul=1.5,               # friction on finished yarn: along the strand, and sideways (the plies interlock)
    mul_turn=0.15,                  # sideways friction of the supply strand while the work turns: it glides round
    T=0.40,                         # pull of the hand on the supply strand
    vmax=2.5,                       # yarn runs at most this many times as fast as the hook
    supply=66.0,                    # the last so many mm to the hand are not solved, they hang free (soft._to_hand)
)


# ---------------------------------------------------------------- energy: value, gradient g, Hessian H (kept positive)
@njit(cache=True)
def _block(H, p, q, a, b, c, d, e, f, s):
    """H[p, q] += s * (a b c; b d e; c e f), p and q count nodes."""
    i = 3 * p
    j = 3 * q
    H[i, j] += s * a; H[i, j + 1] += s * b; H[i, j + 2] += s * c
    H[i + 1, j] += s * b; H[i + 1, j + 1] += s * d; H[i + 1, j + 2] += s * e
    H[i + 2, j] += s * c; H[i + 2, j + 1] += s * e; H[i + 2, j + 2] += s * f


@njit(cache=True)
def _along(H, g, idx, w, ux, uy, uz, f, k):
    """A force f and a stiffness k along the unit vector u, shared by the nodes idx with the weights w."""
    for a in range(len(idx)):
        p = idx[a]
        wa = w[a]
        if p < 0 or wa == 0.0:
            continue
        g[3 * p] += wa * f * ux; g[3 * p + 1] += wa * f * uy; g[3 * p + 2] += wa * f * uz
        for b in range(len(idx)):
            q = idx[b]
            if q < 0 or w[b] == 0.0:
                continue
            _block(H, p, q, ux * ux, ux * uy, ux * uz, uy * uy, uy * uz, uz * uz, wa * w[b] * k)


@njit(cache=True)
def _contact(d, stop, reach):
    """Energy of soft contact at the distance d, and its first two derivatives.  It begins at `reach`; `stop` is never passed."""
    if d >= reach:
        return 0.0, 0.0, 0.0
    if d <= stop:
        return 1e30, -1e30, 1e30
    q = reach - d
    q2 = q * q
    return K1 * q2 * 0.5 + K3 * q2 * q2 * 0.25, -(K1 * q + K3 * q2 * q), K1 + 3.0 * K3 * q2


@njit(cache=True)
def _stretch(x, rest, i0, ks, H, g, want):
    E = 0.0
    for i in range(max(0, i0 - 1), len(x) - 1):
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
        a = k2 + (k1 - k2) * ux * ux; b = (k1 - k2) * ux * uy; c = (k1 - k2) * ux * uz
        d = k2 + (k1 - k2) * uy * uy; e = (k1 - k2) * uy * uz; ff = k2 + (k1 - k2) * uz * uz
        p = i - i0
        q = p + 1
        if p >= 0:
            g[3 * p] -= f * ux; g[3 * p + 1] -= f * uy; g[3 * p + 2] -= f * uz
            _block(H, p, p, a, b, c, d, e, ff, 1.0)
            _block(H, p, q, a, b, c, d, e, ff, -1.0)
            _block(H, q, p, a, b, c, d, e, ff, -1.0)
        g[3 * q] += f * ux; g[3 * q + 1] += f * uy; g[3 * q + 2] += f * uz
        _block(H, q, q, a, b, c, d, e, ff, 1.0)
    return E


@njit(cache=True)
def _bend(x, i0, kb, h, H, g, want):
    E = 0.0
    k = kb / (h * h * h)
    w = (1.0, -2.0, 1.0)
    for i in range(max(1, i0 - 1), len(x) - 1):
        cx = x[i - 1, 0] - 2 * x[i, 0] + x[i + 1, 0]
        cy = x[i - 1, 1] - 2 * x[i, 1] + x[i + 1, 1]
        cz = x[i - 1, 2] - 2 * x[i, 2] + x[i + 1, 2]
        E += 0.5 * k * (cx * cx + cy * cy + cz * cz)
        if not want:
            continue
        for a in range(3):
            p = i - 1 + a - i0
            if p < 0:
                continue
            g[3 * p] += w[a] * k * cx; g[3 * p + 1] += w[a] * k * cy; g[3 * p + 2] += w[a] * k * cz
            for b in range(3):
                q = i - 1 + b - i0
                if q >= 0:
                    v = w[a] * k * w[b]
                    H[3 * p, 3 * q] += v; H[3 * p + 1, 3 * q + 1] += v; H[3 * p + 2, 3 * q + 2] += v
    return E


@njit(cache=True)
def _tight(x, i0, r, h, rho, kc, H, g, want):
    """The yarn does not bend tighter than the radius rho: two places 2 rho apart along it keep the chord of that bend."""
    E = 0.0
    m = int(round(2.0 * rho / h))
    reach = 2 * rho * math.sin(m * h / (2 * rho)) * 1.03
    for i in range(max(0, i0 - m + 1), len(x) - m):
        j = i + m
        dx = x[j, 0] - x[i, 0]; dy = x[j, 1] - x[i, 1]; dz = x[j, 2] - x[i, 2]
        d2 = dx * dx + dy * dy + dz * dz
        if d2 >= reach * reach:
            continue
        L = math.sqrt(d2)
        b0, b1, b2 = _contact(L, 0.2 * r, reach)
        if b0 > 1e29:
            return 1e30
        E += kc * b0
        if want:
            _along(H, g, (i - i0, j - i0), (-1.0, 1.0), dx / L, dy / L, dz / L, kc * b1, kc * b2)
    return E


@njit(cache=True)
def _yarn_yarn(x, i0, r, h, kc, H, g, want):
    """Every live node and every middle of a live link against every link further along the yarn or before it."""
    E = 0.0
    n = len(x)
    reach = 2.0 * r
    stop = 0.55 * reach
    ex = int(math.ceil(3.25 * r / h))                    # neighbours along the yarn: the bend limit takes care of them
    lim = reach + h
    ww = 0.5 * kc * h
    for i in range(i0, n):
        for half in range(2):
            if half == 1 and i == n - 1:
                break
            w1 = 0.5 * half
            w0 = 1.0 - w1
            k1 = min(i + 1, n - 1)
            px = w0 * x[i, 0] + w1 * x[k1, 0]; py = w0 * x[i, 1] + w1 * x[k1, 1]; pz = w0 * x[i, 2] + w1 * x[k1, 2]
            for j in range(n - 1):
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
                t = (ax * bx + ay * by + az * bz) / (bx * bx + by * by + bz * bz + 1e-15)
                t = min(1.0, max(0.0, t))
                dx = ax - t * bx; dy = ay - t * by; dz = az - t * bz
                d2 = dx * dx + dy * dy + dz * dz
                if d2 >= reach * reach:
                    continue
                L = math.sqrt(d2) + 1e-15
                b0, b1, b2 = _contact(L, stop, reach)
                if b0 > 1e29:
                    return 1e30
                E += ww * b0
                if want:
                    _along(H, g, (i - i0, i + 1 - i0, j - i0, j + 1 - i0), (w0, w1, -(1.0 - t), -t),
                           dx / L, dy / L, dz / L, ww * b1, ww * b2)
    return E


@njit(cache=True)
def _yarn_hook(x, i0, Q, fill, r, h, kh, H, g, want):
    E = 0.0
    n = len(x)
    lim = SHAFT_R + r
    ww = 0.5 * kh * h
    for i in range(i0, n):
        for half in range(2):
            if half == 1 and i == n - 1:
                break
            w1 = 0.5 * half
            w0 = 1.0 - w1
            k1 = min(i + 1, n - 1)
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
            b0, b1, b2 = _contact(d, 0.45 * r, r)
            if b0 > 1e29:
                return 1e30
            E += ww * b0
            if want:
                a, b, c = slope_local(X, Y, Z, fl)
                _along(H, g, (i - i0, i - i0 + 1), (w0, w1), Q[0] * a + Q[3] * b + Q[6] * c,
                       Q[1] * a + Q[4] * b + Q[7] * c, Q[2] * a + Q[5] * b + Q[8] * c, ww * b1, ww * b2)
    return E


@njit(cache=True)
def _seat(x, i0, Q, seat, H, g, want):
    """The hand keeps the caught strand in the throat: three rings across the throat that the strand runs through freely.
    seat: stiffness, first node that can be held, largest pull, place in the hook's frame (X, Y), half width."""
    E = 0.0
    k0 = seat[0]
    top = seat[2] / 3.0                                  # a spring first, then a constant pull
    for m in range(-1, 2):
        z = m * seat[5]
        px = Q[9] + seat[3] * Q[0] + seat[4] * Q[3] + z * Q[6]
        py = Q[10] + seat[3] * Q[1] + seat[4] * Q[4] + z * Q[7]
        pz = Q[11] + seat[3] * Q[2] + seat[4] * Q[5] + z * Q[8]
        best = 1e30
        jb = -1
        tb = 0.0
        for j in range(max(i0, int(seat[1])), len(x) - 1):
            bx = x[j + 1, 0] - x[j, 0]; by = x[j + 1, 1] - x[j, 1]; bz = x[j + 1, 2] - x[j, 2]
            t = ((px - x[j, 0]) * bx + (py - x[j, 1]) * by + (pz - x[j, 2]) * bz) / (bx * bx + by * by + bz * bz + 1e-15)
            t = min(1.0, max(0.0, t))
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
                p = jb + a - i0
                wa = 1.0 - tb if a == 0 else tb
                g[3 * p] += wa * f * dx; g[3 * p + 1] += wa * f * dy; g[3 * p + 2] += wa * f * dz
                for b in range(2):
                    wb = 1.0 - tb if b == 0 else tb
                    _block(H, p, jb + b - i0, f - k * dx * dx, -k * dx * dy, -k * dx * dz, f - k * dy * dy,
                           -k * dy * dz, f - k * dz * dz, wa * wb)
    return E


@njit(cache=True)
def _friction(x, i0, anchor, fc, tg, delta, H, g, want):
    """Dry friction: a short spring to the place where the yarn lay, which slips at the force fc[i, 0] along the strand and
    at fc[i, 1] sideways.  tg: direction of the strand, fixed during the step."""
    E = 0.0
    soft = 5e-4
    for i in range(i0, len(x)):
        p = i - i0
        dx = x[i, 0] - anchor[i, 0]; dy = x[i, 1] - anchor[i, 1]; dz = x[i, 2] - anchor[i, 2]
        tx = tg[i, 0]; ty = tg[i, 1]; tz = tg[i, 2]
        s = dx * tx + dy * ty + dz * tz
        F = fc[i, 0] + soft * delta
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
        F = fc[i, 1] + soft * delta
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
                _block(H, p, p, 1 - tx * tx - 0.95 * ux * ux, -tx * ty - 0.95 * ux * uy, -tx * tz - 0.95 * ux * uz,
                       1 - ty * ty - 0.95 * uy * uy, -ty * tz - 0.95 * uy * uz, 1 - tz * tz - 0.95 * uz * uz, F / L)
    return E


@njit(cache=True)
def _drag(x, i0, before, near, tg, drag, H, g, want):
    """Sideways drag against the shape before the step: only used where the yarn would run ahead of the hook."""
    E = 0.0
    for i in range(i0, len(x)):
        w = drag * near[i]
        if w <= 0.0:
            continue
        p = i - i0
        tx = tg[i, 0]; ty = tg[i, 1]; tz = tg[i, 2]
        dx = x[i, 0] - before[i, 0]; dy = x[i, 1] - before[i, 1]; dz = x[i, 2] - before[i, 2]
        s = dx * tx + dy * ty + dz * tz
        dx -= s * tx; dy -= s * ty; dz -= s * tz
        E += 0.5 * w * (dx * dx + dy * dy + dz * dz)
        if want:
            g[3 * p] += w * dx; g[3 * p + 1] += w * dy; g[3 * p + 2] += w * dz
            _block(H, p, p, 1 - tx * tx, -tx * ty, -tx * tz, 1 - ty * ty, -ty * tz, 1 - tz * tz, w)
    return E


@njit(cache=True)
def _weight(x, i0, S, w, h, down, g, want):
    """The yarn's own weight.  The strand between the last node and the supply point hangs as well: the last node carries
    half of it."""
    n = len(x)
    end = 0.5 * math.sqrt((x[n - 1, 0] - S[0]) ** 2 + (x[n - 1, 1] - S[1]) ** 2 + (x[n - 1, 2] - S[2]) ** 2)
    E = 0.0
    for i in range(i0, n):
        f = w * (h if i < n - 1 else end)
        for k in range(3):
            E -= f * x[i, k] * down[k]
            if want:
                g[3 * (i - i0) + k] -= f * down[k]
    return E


@njit(cache=True)
def _pull(x, i0, S, T, H, g, want):
    """The hand pulls the last node towards the supply point S with a constant force."""
    n = len(x)
    p = n - 1 - i0
    dx = x[n - 1, 0] - S[0]; dy = x[n - 1, 1] - S[1]; dz = x[n - 1, 2] - S[2]
    L = math.sqrt(dx * dx + dy * dy + dz * dz) + 1e-15
    if want:
        ux = dx / L; uy = dy / L; uz = dz / L
        g[3 * p] += T * ux; g[3 * p + 1] += T * uy; g[3 * p + 2] += T * uz
        _block(H, p, p, 1 - ux * ux, -ux * uy, -ux * uz, 1 - uy * uy, -uy * uz, 1 - uz * uz, T / L)
    return T * L


@njit(cache=True)
def energy(x, rest, i0, Q, hook_on, S, down, anchor, fc, tg, fill, seat, before, near, drag,
           r, h, tight, weight, ks, kb, kc, kh, delta, T, H, g, want):
    """Energy of the live nodes i0..n-1; with want also its gradient g and Hessian H.  1e30: something overlaps."""
    if want:
        H[:] = 0.0
        g[:] = 0.0
    E = _tight(x, i0, r, h, tight, kc, H, g, want)
    if E > 1e29:
        return 1e30
    a = _yarn_yarn(x, i0, r, h, kc, H, g, want)
    if a > 1e29:
        return 1e30
    E += a
    if hook_on:
        a = _yarn_hook(x, i0, Q, fill, r, h, kh, H, g, want)
        if a > 1e29:
            return 1e30
        E += a
        if seat[0] > 0.0:
            E += _seat(x, i0, Q, seat, H, g, want)
    E += _stretch(x, rest, i0, ks, H, g, want) + _bend(x, i0, kb, h, H, g, want)
    E += _friction(x, i0, anchor, fc, tg, delta, H, g, want) + _pull(x, i0, S, T, H, g, want)
    if weight > 0.0:
        E += _weight(x, i0, S, weight, h, down, g, want)
    if drag > 0.0:
        E += _drag(x, i0, before, near, tg, drag, H, g, want)
    return E


# ---------------------------------------------------------------- helpers of a step
@njit(cache=True)
def _carry(x, i0, Q0, Q1, r, fill):
    """First guess after a hook step: nodes that touch the hook go along with its surface (only the part square to it)."""
    y = x.copy()
    for i in range(i0, len(x)):
        qx = x[i, 0] - Q0[9]; qy = x[i, 1] - Q0[10]; qz = x[i, 2] - Q0[11]
        X = Q0[0] * qx + Q0[1] * qy + Q0[2] * qz
        Y = Q0[3] * qx + Q0[4] * qy + Q0[5] * qz
        Z = Q0[6] * qx + Q0[7] * qy + Q0[8] * qz
        if X < -r - 1 or abs(Y) > SHAFT_R + r + 0.5 or abs(Z) > SHAFT_R + r + 0.5:
            continue
        if sd_local(X, Y, Z, fill[i]) >= r * 1.04:
            continue
        a, b, c = normal_local(X, Y, Z, fill[i])
        nx = Q1[9] + Q1[0] * X + Q1[3] * Y + Q1[6] * Z         # where this place of the hook goes
        ny = Q1[10] + Q1[1] * X + Q1[4] * Y + Q1[7] * Z
        nz = Q1[11] + Q1[2] * X + Q1[5] * Y + Q1[8] * Z
        ux = Q1[0] * a + Q1[3] * b + Q1[6] * c
        uy = Q1[1] * a + Q1[4] * b + Q1[7] * c
        uz = Q1[2] * a + Q1[5] * b + Q1[8] * c
        v = (nx - x[i, 0]) * ux + (ny - x[i, 1]) * uy + (nz - x[i, 2]) * uz
        if v > 0.0:
            y[i, 0] += v * ux; y[i, 1] += v * uy; y[i, 2] += v * uz
    return y


@njit(cache=True)
def _slip(x, anchor, i0, tg, delta):
    """The places of friction follow once the yarn has slipped, along the strand and sideways on their own."""
    for i in range(i0, len(x)):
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
def tangents(x):
    n = len(x)
    t = np.zeros((n, 3))
    for i in range(n):
        a = max(0, i - 1)
        b = min(n - 1, i + 1)
        dx = x[b, 0] - x[a, 0]; dy = x[b, 1] - x[a, 1]; dz = x[b, 2] - x[a, 2]
        n_ = math.sqrt(dx * dx + dy * dy + dz * dz) + 1e-15
        t[i, 0] = dx / n_; t[i, 1] = dy / n_; t[i, 2] = dz / n_
    return t


@njit(cache=True)
def _last_contact(x, i0, Q, hook_on, r, h):
    """The last node that touches the hook or other yarn: from there on the supply strand hangs free."""
    n = len(x)
    ex = int(math.ceil(3.25 * r / h))
    for i in range(n - 1, i0, -1):
        if hook_on:
            qx = x[i, 0] - Q[9]; qy = x[i, 1] - Q[10]; qz = x[i, 2] - Q[11]
            X = Q[0] * qx + Q[1] * qy + Q[2] * qz
            if X > -r - 1 and sd_local(X, Q[3] * qx + Q[4] * qy + Q[5] * qz, Q[6] * qx + Q[7] * qy + Q[8] * qz) < 1.05 * r:
                return i
        for j in range(0, i - ex):
            dx = x[i, 0] - x[j, 0]
            if abs(dx) > 2.2 * r:
                continue
            d2 = dx * dx + (x[i, 1] - x[j, 1]) ** 2 + (x[i, 2] - x[j, 2]) ** 2
            if d2 < (2.08 * r) ** 2 + 0.25 * h * h:
                return i
    return i0


@njit(cache=True)
def _rest_force(x, i0, r, h, out):
    """How hard every live node is pressed against finished yarn, which stands still and can hold it by friction."""
    n = len(x)
    ex = int(math.ceil(3.25 * r / h))
    out[:] = 0.0
    for i in range(i0, n):
        for j in range(0, min(i0 - 1, i - ex)):
            ax = x[i, 0] - x[j, 0]; ay = x[i, 1] - x[j, 1]; az = x[i, 2] - x[j, 2]
            if abs(ax) > 4 or abs(ay) > 4 or abs(az) > 4:
                continue
            bx = x[j + 1, 0] - x[j, 0]; by = x[j + 1, 1] - x[j, 1]; bz = x[j + 1, 2] - x[j, 2]
            t = min(1.0, max(0.0, (ax * bx + ay * by + az * bz) / (bx * bx + by * by + bz * bz + 1e-15)))
            d = math.sqrt((ax - t * bx) ** 2 + (ay - t * by) ** 2 + (az - t * bz) ** 2)
            if d < 2.0 * r:
                q = 2.0 * r - d
                out[i] = max(out[i], h * (K1 * q + K3 * q * q * q))


@njit(cache=True)
def gaps(x, i0, Q, r, h):
    """Smallest distances of the live nodes: (to other yarn, middle to middle; to the hook, middle to surface)."""
    n = len(x)
    ex = int(math.ceil(3.25 * r / h))
    a = 1e9
    b = 1e9
    for i in range(i0, n):
        qx = x[i, 0] - Q[9]; qy = x[i, 1] - Q[10]; qz = x[i, 2] - Q[11]
        b = min(b, sd_local(Q[0] * qx + Q[1] * qy + Q[2] * qz, Q[3] * qx + Q[4] * qy + Q[5] * qz,
                            Q[6] * qx + Q[7] * qy + Q[8] * qz))
        for j in range(0, i - ex):
            dx = x[i, 0] - x[j, 0]
            if abs(dx) < a:
                a = min(a, math.sqrt(dx * dx + (x[i, 1] - x[j, 1]) ** 2 + (x[i, 2] - x[j, 2]) ** 2))
    return a, b


@njit(cache=True)
def finished_gap(x, i0, Q):
    """Smallest distance from the middle of the finished yarn to the hook's surface."""
    b = 1e9
    for i in range(0, i0):
        for m in range(2):
            j = min(i + m, len(x) - 1)
            qx = 0.5 * (x[i, 0] + x[j, 0]) - Q[9]; qy = 0.5 * (x[i, 1] + x[j, 1]) - Q[10]; qz = 0.5 * (x[i, 2] + x[j, 2]) - Q[11]
            b = min(b, sd_local(Q[0] * qx + Q[1] * qy + Q[2] * qz, Q[3] * qx + Q[4] * qy + Q[5] * qz,
                                Q[6] * qx + Q[7] * qy + Q[8] * qz))
    return b


# ---------------------------------------------------------------- the yarn
class Yarn:
    """x: nodes, the first i0 of them finished; S: the supply point, where the strand comes from (off the picture)."""

    def __init__(self, x, i0, S, **params):
        self.p = dict(PARAMS, **params)
        self.x = np.array(x, float)
        self.i0 = int(i0)
        self.S = np.array(S, float)
        self.down = np.array((0.0, -1.0, 0.0))           # where things fall, in the work frame
        n = len(self.x)
        self.rest = np.linalg.norm(np.diff(self.x, axis=0), axis=1)
        self.anchor = self.x.copy()
        self.Q = np.zeros(12)
        self.hook_on = False
        self.fc = np.full((n, 2), self.p['fc'] * self.p['h'])
        self.tg = tangents(self.x)
        self.fill = np.zeros(n)                          # per node: how far the throat is closed for it (hook.sd_local)
        self.seat = np.array([0.0, 0.0, 0.0, *SEAT, 2.0])
        self.before = self.x
        self.near = np.ones(n)
        self.drag = 0.0
        self.last_drag = 0.0
        self.turning = 0.0                               # mm a step may move the yarn while the work turns (0: it does not)
        self.loose = 0                                   # from this node on it is supply strand
        self.end = self.i0                               # last node that touches something
        self.settle_friction()
        self.solve()
        _slip(self.x, self.anchor, self.i0, self.tg, self.p['delta'])

    # ---- one step of the hook
    def step(self, Q1):
        """The hook goes to the pose Q1, a small step away; the yarn follows.  False: there is no way without an overlap."""
        Q0 = self.Q.copy()
        self._mark_near()
        done, share = 0.0, 1.0
        while done < 1.0 - 1e-9:
            f = min(1.0, done + share)
            Qa, Qb = self.Q, blend(Q0, Q1, f)
            if not self._settle(Qa, Qb):
                self.Q = Qa
                share *= 0.5
                if share < 1 / 512:
                    return False
                continue
            e = np.linalg.norm(np.diff(self.x[self.i0 - 1:], axis=0), axis=1) / self.rest[self.i0 - 1:]
            if e.max() > 1.06:
                return False                             # the yarn would have to stretch: the move is impossible
            _slip(self.x, self.anchor, self.i0, self.tg, self.p['delta'])
            done = f
            share = min(1.0, share * 1.6)
        self._feed()
        self.settle_friction()
        return True

    def _settle(self, Qa, Qb):
        """New balance for the hook at Qb.  Where the yarn would run ahead of the hook, drag slows it down."""
        x0 = self.x
        limit = max(self.p['vmax'] * travel(Qa, Qb), 0.02, self.turning)
        self.Q = Qb
        for guess in (_carry(x0, self.i0, Qa, Qb, self.p['r'], self.fill), x0):
            if self._energy(guess) > 1e29:
                continue
            self.x, self.before, self.drag = guess, x0, self.last_drag
            ok = self.solve()
            while ok and self._ran(x0) > limit and self.drag < 20.0:
                self.drag = max(0.01, 3.0 * self.drag)
                self.x = guess
                ok = self.solve()
            if ok:
                slow = self._ran(x0) > 0.6 * limit
                self.last_drag = self.drag if slow else (self.drag / 3.0 if self.drag > 0.004 else 0.0)
                self.drag = 0.0
                return True
            self.last_drag = self.drag = 0.0
            self.x = x0
        return False

    def _ran(self, x0):
        """The longest way sideways that yarn near the work went."""
        d = self.x - x0
        d = d - (d * self.tg).sum(1, keepdims=True) * self.tg
        return (np.linalg.norm(d, axis=1) * self.near).max()

    # ---- Newton
    def _energy(self, x, H=np.zeros((1, 1)), g=np.zeros(1), want=0):
        p = self.p
        return energy(x, self.rest, self.i0, self.Q, self.hook_on, self.S, self.down, self.anchor, self.fc, self.tg, self.fill,
                      self.seat, self.before, self.near, self.drag, p['r'], p['h'], p['tight'], p['weight'], p['ks'], p['kb'],
                      p['kc'], p['kh'], p['delta'], p['T'], H, g, want)

    def solve(self, tol=2e-3, itmax=60):
        """Go to the energy minimum.  False: the start already overlaps."""
        m = 3 * (len(self.x) - self.i0)
        H, g = np.zeros((m, m)), np.zeros(m)
        diag = np.arange(m)
        for _ in range(itmax):
            E = self._energy(self.x, H, g, 1)
            if E > 1e29:
                return False
            H[diag, diag] += 1e-6
            _, dx, info = lapack.dposv(H, -g, lower=1)
            if info != 0:                                # not positive after all: again, with some help
                H = np.zeros((m, m))
                self._energy(self.x, H, g, 1)
                H[diag, diag] += 1e-2
                dx = np.linalg.solve(H, -g)
            dx = dx.reshape(-1, 3)
            big = np.abs(dx).max()
            s = min(1.0, 0.35 / big)
            slope = float(g @ dx.ravel())
            for _ in range(24):
                y = self.x.copy()
                y[self.i0:] += s * dx
                if self._energy(y) <= E + 1e-4 * s * slope + 1e-10:
                    break
                s *= 0.5
            else:
                return True                              # no way down any more: this is the bottom
            self.x = y
            if s * big < tol:
                return True
        return True

    # ---- bookkeeping between steps
    def settle_friction(self):
        """How hard friction can hold every node: the working yarn a little, yarn pressed against finished yarn more."""
        p = self.p
        n = len(self.x)
        self.end = _last_contact(self.x, self.i0, self.Q, self.hook_on, p['r'], p['h'])
        base = p['fc'] * p['h'] * np.clip((self.end - np.arange(n)) * p['h'] / 4.0, 0, 1)
        N = np.zeros(n)
        _rest_force(self.x, self.i0, p['r'], p['h'], N)
        side = np.full(n, p['mul'])
        if self.turning > 0:
            side[self.loose:] = p['mul_turn']
        self.fc = np.stack([base + p['mu'] * N, base + side * N], -1)
        self.tg = tangents(self.x)
        self._mark_near()

    def _mark_near(self):
        """Where the speed limit holds: everywhere close to the work, and a little past the last contact."""
        past = (np.arange(len(self.x)) - self.end) * self.p['h']
        self.near = np.maximum(np.clip(1.0 - (past - 5.0) / 8.0, 0.0, 1.0),
                               np.clip((32.0 - np.linalg.norm(self.x, axis=1)) / 8.0, 0.0, 1.0))

    def _feed(self):
        """Yarn enters and leaves only at the far end of the supply strand, off the picture."""
        h, far = self.p['h'], self.p['supply']
        while np.linalg.norm(self.x[-1] - self.S) > far + h:
            u = self.S - self.x[-1]
            u /= np.linalg.norm(u)
            q = self.x[-1] + u * h
            self.x = np.vstack([self.x, q])
            self.anchor = np.vstack([self.anchor, q])
            self.rest = np.append(self.rest, h)
            self.fill = np.append(self.fill, 0.0)
        while np.linalg.norm(self.x[-1] - self.S) < far and len(self.x) > self.i0 + 20:
            self.x, self.anchor, self.rest, self.fill = self.x[:-1], self.anchor[:-1], self.rest[:-1], self.fill[:-1]

    def gaps(self):
        return gaps(self.x, self.i0, self.Q, self.p['r'], self.p['h'])

    def finished_gap(self):
        return finished_gap(self.x, self.i0, self.Q)


CLOSED = ROD                                             # value of `fill` for a loop that lies on the hook
