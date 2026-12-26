"""The picture: yarn of four twisted plies with loose fibres, a metal hook, soft studio light on warm paper.

The yarn is drawn exactly as thick as there is room for: where strands press on each other or on the hook it gets
narrower, as real yarn does, so nothing on the picture ever overlaps (`squeeze`).  All texture sits on the yarn itself
(place along it, angle round it), so yarn that does not move does not flicker.  Shadow and occlusion are worked out on
the surfaces of the yarn and of the hook, not per pixel: smooth, and quick.
"""
from __future__ import annotations

import math

import numpy as np
from numba import njit

from . import raster
from .hook import LENGTH, normal_local, sd_local, sd_world
from .yarn import PARAMS

R, H = PARAMS['r'], PARAMS['h']
PLIES, PITCH = 4, 11.0                      # mm of yarn for one turn of the plies
PLY_R, PLY_OFF = 0.485, 0.515               # radius of a ply, and its distance from the middle of the yarn (share of R)
SLOPE = 0.085                               # the yarn gets thinner by at most this many mm per half link
ROUND = 12                                  # places round the yarn in its light map
HOOK_N, HOOK_ROUND, HOOK_DX, HOOK_X0 = 170, 40, 0.42, -3.2      # light map of the hook: along, round, spacing, first X
FIBRES, FIBRE_W = 26, 0.026                 # loose fibres per half link, and their width in mm
LIGHT = np.array((-0.42, 0.74, 0.53)) / np.linalg.norm((-0.42, 0.74, 0.53))


def linear(c):
    c = np.asarray(c, float)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def linear_hex(s):
    s = s.lstrip('#')
    return linear([int(s[i:i + 2], 16) / 255 for i in (0, 2, 4)])


# ---------------------------------------------------------------- how thick the yarn can be
@njit(cache=True)
def _room(P, Q, r, skip, first=0):
    """Radius the yarn has room for at every point from `first` on: never into the hook, never past the middle to another
    strand."""
    n = len(P)
    out = np.full(n, r)
    for i in range(first, n):
        qx = P[i, 0] - Q[9]; qy = P[i, 1] - Q[10]; qz = P[i, 2] - Q[11]
        X = Q[0] * qx + Q[1] * qy + Q[2] * qz
        if -4.0 < X < LENGTH + 10:
            out[i] = min(out[i], sd_local(X, Q[3] * qx + Q[4] * qy + Q[5] * qz, Q[6] * qx + Q[7] * qy + Q[8] * qz))
        for j in range(n - 1):
            if i - skip <= j <= i + skip:
                continue
            ax = P[i, 0] - P[j, 0]; ay = P[i, 1] - P[j, 1]; az = P[i, 2] - P[j, 2]
            if ax * ax + ay * ay + az * az > 16:
                continue
            bx = P[j + 1, 0] - P[j, 0]; by = P[j + 1, 1] - P[j, 1]; bz = P[j + 1, 2] - P[j, 2]
            t = min(1.0, max(0.0, (ax * bx + ay * by + az * bz) / (bx * bx + by * by + bz * bz + 1e-12)))
            d2 = (ax - t * bx) ** 2 + (ay - t * by) ** 2 + (az - t * bz) ** 2
            out[i] = min(out[i], 0.5 * math.sqrt(d2))
    return out


def squeeze(P, Q):
    """Thickness of the yarn at every point as a share of its free thickness."""
    a = _room(P, Q, R, int(np.ceil(6.0 * R / H)))
    for i in range(1, len(a)):
        a[i] = min(a[i], a[i - 1] + SLOPE)
    for i in range(len(a) - 2, -1, -1):
        a[i] = min(a[i], a[i + 1] + SLOPE)
    return a / R


# ---------------------------------------------------------------- frames that stay with the yarn
@njit(cache=True)
def _turn_to(m, a, b, out):
    """m, turned by the smallest rotation that takes the unit vector a to the unit vector b."""
    cx = a[1] * b[2] - a[2] * b[1]; cy = a[2] * b[0] - a[0] * b[2]; cz = a[0] * b[1] - a[1] * b[0]
    c = a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
    d = (cx * m[0] + cy * m[1] + cz * m[2]) / (1.0 + max(c, -0.999))
    x = m[0] * c + cy * m[2] - cz * m[1] + cx * d
    y = m[1] * c + cz * m[0] - cx * m[2] + cy * d
    z = m[2] * c + cx * m[1] - cy * m[0] + cz * d
    e = x * b[0] + y * b[1] + z * b[2]
    x -= e * b[0]; y -= e * b[1]; z -= e * b[2]
    n = math.sqrt(x * x + y * y + z * z) + 1e-15
    out[0] = x / n; out[1] = y / n; out[2] = z / n


def _tangents(x):
    t = np.empty_like(x)
    t[1:-1] = x[2:] - x[:-2]
    t[0] = x[1] - x[0]
    t[-1] = x[-1] - x[-2]
    return t / (np.linalg.norm(t, axis=1, keepdims=True) + 1e-15)


@njit(cache=True)
def _along(t, m, first):
    for i in range(first, len(t)):
        _turn_to(m[i - 1], t[i - 1], t[i], m[i])


@njit(cache=True)
def _next(t0, m0, t1, W, free, m1):
    """Frames at the next moment.  W: turn of the work on the screen in between; free: share with which a node belongs to
    the supply strand, which does not spin on the screen, instead of to the work, which does not spin in the hand."""
    a = np.empty(3)
    b = np.empty(3)
    q = np.empty(3)
    for i in range(min(len(t0), len(t1))):
        _turn_to(m0[i], t0[i], t1[i], m1[i])
        if free[i] <= 0.0:
            continue
        for k in range(3):                               # the old frame as it stood on the screen, seen from the turned work
            a[k] = W[k, 0] * t0[i, 0] + W[k, 1] * t0[i, 1] + W[k, 2] * t0[i, 2]
            b[k] = W[k, 0] * m0[i, 0] + W[k, 1] * m0[i, 1] + W[k, 2] * m0[i, 2]
        _turn_to(b, a, t1[i], q)
        nx = t1[i, 1] * m1[i, 2] - t1[i, 2] * m1[i, 1]
        ny = t1[i, 2] * m1[i, 0] - t1[i, 0] * m1[i, 2]
        nz = t1[i, 0] * m1[i, 1] - t1[i, 1] * m1[i, 0]
        g = math.atan2(nx * q[0] + ny * q[1] + nz * q[2], m1[i, 0] * q[0] + m1[i, 1] * q[1] + m1[i, 2] * q[2]) * free[i]
        c = math.cos(g)
        s = math.sin(g)
        m1[i, 0] = m1[i, 0] * c + nx * s; m1[i, 1] = m1[i, 1] * c + ny * s; m1[i, 2] = m1[i, 2] * c + nz * s


def frames(records):
    """One unit vector across the yarn per node and record: it goes along with the yarn and never spins by itself."""
    out = []
    for rec in records:
        x = np.asarray(rec.x, float)
        t = _tangents(x)
        m = np.empty_like(x)
        if not out:
            a = np.cross(t[0], (0, 0, 1.0))
            m[0] = a / np.linalg.norm(a)
            _along(t, m, 1)
        else:
            close = np.nonzero(np.linalg.norm(x, axis=1) < 15)[0]
            free = np.clip((np.arange(len(x)) - (close.max() if len(close) else 0)) / 60.0, 0, 1)
            _next(t0, m0, t, np.ascontiguousarray(rec.W[:, :3].T @ W0), free, m)
            _along(t, m, min(len(x), len(m0)))
        out.append(m.astype(np.float32))
        t0, m0, W0 = t, m, rec.W[:, :3]
    return out


def plies(x, m, Q):
    """Everything the picture needs of the yarn: middle line P with its frames, thickness, and the plies as capsules."""
    m = np.asarray(m, float)
    P = raster.smooth_curve(x)
    M = np.empty_like(P)
    M[::2] = m
    M[1::2] = 0.5 * (m[:-1] + m[1:])
    t = _tangents(P)
    M -= (M * t).sum(1, keepdims=True) * t
    M /= np.linalg.norm(M, axis=1, keepdims=True) + 1e-12
    N = np.cross(t, M)
    a = squeeze(P, Q)
    s = np.arange(len(P)) * H / 2
    C = []
    for q in range(PLIES):
        g = 2 * np.pi * (s / PITCH + q / PLIES)
        C.append(P + (PLY_OFF * R * a)[:, None] * (np.cos(g)[:, None] * M + np.sin(g)[:, None] * N))
    return dict(P=P, M=M, N=N, s=s, a=a, links=len(P) - 1, C=np.vstack(C), CT=np.vstack([_tangents(c) for c in C]),
                A=np.vstack([c[:-1] for c in C]), B=np.vstack([c[1:] for c in C]),
                r=np.tile(PLY_R * R * 0.5 * (a[:-1] + a[1:]), PLIES))


# ---------------------------------------------------------------- light on the surfaces
@njit(cache=True, fastmath=True)
def _smooth(v):
    v = min(1.0, max(0.0, v))
    return v * v * (3.0 - 2.0 * v)


@njit(cache=True, fastmath=True)
def _past_yarn(px, py, pz, nx, ny, nz, L, P, rad, me, skip):
    """What the yarn leaves of the light at a surface point: (share of the key light, how much of the sky is covered)."""
    vis = 1.0
    occ = 0.0
    for j in range(len(P) - 1):
        if me >= 0 and abs(j - me) < skip:
            continue
        ax = P[j, 0] - px; ay = P[j, 1] - py; az = P[j, 2] - pz
        bx = P[j + 1, 0] - P[j, 0]; by = P[j + 1, 1] - P[j, 1]; bz = P[j + 1, 2] - P[j, 2]
        r = rad[j]
        mx = ax + 0.5 * bx; my = ay + 0.5 * by; mz = az + 0.5 * bz           # sky: links nearby
        d2 = mx * mx + my * my + mz * mz
        if d2 < 49.0:
            d = math.sqrt(d2) + 1e-9
            c = (mx * nx + my * ny + mz * nz) / d
            if c > -0.2:
                occ += (c + 0.2) / 1.2 * 2.0 * r * H / (3.1416 * max(d2, r * r)) * (1.0 - d / 7.0)
        al = ax * L[0] + ay * L[1] + az * L[2]                               # key light: how close its ray passes the link
        if al < -2.0 or al > 45.0:
            continue
        bl = bx * L[0] + by * L[1] + bz * L[2]
        den = bx * bx + by * by + bz * bz - bl * bl
        s = min(1.0, max(0.0, (al * bl - ax * bx - ay * by - az * bz) / den)) if den > 1e-9 else 0.0
        t = al + s * bl
        if t <= 0.05:
            continue
        qx = ax + s * bx - t * L[0]; qy = ay + s * by - t * L[1]; qz = az + s * bz - t * L[2]
        w = 0.16 + 0.17 * t                                                  # the further away, the softer the shadow
        vis = min(vis, _smooth((math.sqrt(qx * qx + qy * qy + qz * qz) - r + w) / (2 * w)))
    return vis, occ


@njit(cache=True, fastmath=True)
def _past_hook(px, py, pz, nx, ny, nz, L, Q):
    """The same for the hook."""
    vis = 1.0
    t = 0.12
    for _ in range(24):
        d, X = sd_world(px + L[0] * t, py + L[1] * t, pz + L[2] * t, Q)
        w = 0.16 + 0.17 * t
        vis = min(vis, _smooth((d + w) / (2 * w)))
        if vis < 0.01 or t > 40.0:
            break
        t += max(0.12, d * 0.9)
    d1, X = sd_world(px + nx * 0.9, py + ny * 0.9, pz + nz * 0.9, Q)
    d2, X = sd_world(px + nx * 2.7, py + ny * 2.7, pz + nz * 2.7, Q)
    occ = 0.55 * max(0.0, 1.0 - max(d1, 0.0) / 0.9) + 0.30 * max(0.0, 1.0 - max(d2, 0.0) / 2.7)
    return vis, occ


@njit(cache=True, fastmath=True)
def _light_yarn(P, M, N, rad, L, Q):
    """Light map of the yarn: key light and open sky per node and place round the yarn."""
    out = np.empty((len(P), ROUND, 2))
    for i in range(len(P)):
        for k in range(ROUND):
            g = 2 * math.pi * k / ROUND
            c = math.cos(g)
            s = math.sin(g)
            nx = c * M[i, 0] + s * N[i, 0]; ny = c * M[i, 1] + s * N[i, 1]; nz = c * M[i, 2] + s * N[i, 2]
            px = P[i, 0] + rad[i] * nx; py = P[i, 1] + rad[i] * ny; pz = P[i, 2] + rad[i] * nz
            v, o = _past_yarn(px, py, pz, nx, ny, nz, L, P, rad, i, 5)
            v2, o2 = _past_hook(px, py, pz, nx, ny, nz, L, Q)
            out[i, k, 0] = min(v, v2)
            out[i, k, 1] = 1.0 / (1.0 + 1.5 * (o + o2))
    return out


@njit(cache=True, fastmath=True)
def _light_hook(Q, P, rad, col, L, eye):
    """Light map of the hook: key light, open sky, and the yarn that is mirrored in it (share and colour)."""
    out = np.empty((HOOK_N, HOOK_ROUND, 6))
    for i in range(HOOK_N):
        X = max(HOOK_X0 + HOOK_DX * i, -0.2)
        for k in range(HOOK_ROUND):
            g = 2 * math.pi * k / HOOK_ROUND
            cy = math.cos(g)
            cz = math.sin(g)
            r = 4.6
            for _ in range(40):                          # from outside towards the axis, until the surface
                d = sd_local(X, r * cy, r * cz)
                if d < 0.01 or r < 0.02:
                    break
                r -= d * 0.9
            Y = r * cy
            Z = r * cz
            a, b, c = normal_local(X, Y, Z, 0.0)
            px = Q[9] + Q[0] * X + Q[3] * Y + Q[6] * Z
            py = Q[10] + Q[1] * X + Q[4] * Y + Q[7] * Z
            pz = Q[11] + Q[2] * X + Q[5] * Y + Q[8] * Z
            nx = Q[0] * a + Q[3] * b + Q[6] * c; ny = Q[1] * a + Q[4] * b + Q[7] * c; nz = Q[2] * a + Q[5] * b + Q[8] * c
            v, o = _past_yarn(px, py, pz, nx, ny, nz, L, P, rad, -1, 0)
            out[i, k, 0] = v
            out[i, k, 1] = 1.0 / (1.0 + 1.5 * o)
            dx = px - eye[0]; dy = py - eye[1]; dz = pz - eye[2]
            n = math.sqrt(dx * dx + dy * dy + dz * dz)
            dx /= n; dy /= n; dz /= n
            c = dx * nx + dy * ny + dz * nz
            rx = dx - 2 * c * nx; ry = dy - 2 * c * ny; rz = dz - 2 * c * nz
            best = 0.0
            near = 0
            for j in range(len(P) - 1):                  # the strand nearest to the mirrored ray
                ax = P[j, 0] - px; ay = P[j, 1] - py; az = P[j, 2] - pz
                t = ax * rx + ay * ry + az * rz
                if t < 0.0 or t > 30.0:
                    continue
                e = math.sqrt(max(0.0, ax * ax + ay * ay + az * az - t * t)) - rad[j]
                w = 0.12 + 0.16 * t
                cover = _smooth((w - e) / (2 * w)) * (1.0 - t / 30.0)
                if cover > best:
                    best = cover
                    near = j
            out[i, k, 2] = best
            for q in range(3):
                out[i, k, 3 + q] = col[near, q]
    return out


@njit(cache=True, fastmath=True)
def _studio(x, y, z, L):
    """What polished metal sees in the direction (x, y, z): one big softbox, a strip on each side, a dark card below."""
    g = _smooth(0.5 + 0.62 * y)
    box = _smooth((x * L[0] + y * L[1] + z * L[2] - 0.865) / 0.055) * 1.9
    strip = _smooth((0.10 - abs(x - 0.70)) / 0.07) * _smooth((z + 0.35) / 0.4) * 0.75
    strip += _smooth((0.10 - abs(x + 0.86)) / 0.08) * 0.35
    card = 1.0 - _smooth((0.16 - abs(y + 0.10)) / 0.10) * 0.60
    return ((0.16 + 0.50 * g) * card + box + strip, (0.155 + 0.52 * g) * card + box + strip,
            (0.16 + 0.55 * g) * card + box + strip)


# ---------------------------------------------------------------- noise on the yarn
@njit(cache=True, fastmath=True)
def _hash(i, j):
    n = (i * 374761393 + j * 668265263) & 0xffffffff
    n = ((n ^ (n >> 13)) * 1274126177) & 0xffffffff
    return ((n ^ (n >> 16)) & 0xffff) / 65535.0


@njit(cache=True, fastmath=True)
def _noise(x, y, period):
    """Smooth noise, periodic in x."""
    i = int(math.floor(x))
    j = int(math.floor(y))
    f = _smooth(x - i)
    g = _smooth(y - j)
    a = _hash(i % period, j); b = _hash((i + 1) % period, j)
    c = _hash(i % period, j + 1); d = _hash((i + 1) % period, j + 1)
    return a + (b - a) * f + (c - a) * g + (a - b - c + d) * f * g


# ---------------------------------------------------------------- pixels
@njit(cache=True, fastmath=True)
def _shade_hook(px, py, pz, dx, dy, dz, Q, light, L):
    e = 0.012
    nx = sd_world(px + e, py, pz, Q)[0] - sd_world(px - e, py, pz, Q)[0]
    ny = sd_world(px, py + e, pz, Q)[0] - sd_world(px, py - e, pz, Q)[0]
    nz = sd_world(px, py, pz + e, Q)[0] - sd_world(px, py, pz - e, Q)[0]
    n = math.sqrt(nx * nx + ny * ny + nz * nz) + 1e-12
    nx /= n; ny /= n; nz /= n
    qx = px - Q[9]; qy = py - Q[10]; qz = pz - Q[11]
    a = (Q[0] * qx + Q[1] * qy + Q[2] * qz - HOOK_X0) / HOOK_DX
    a = min(HOOK_N - 1.001, max(0.0, a))
    b = math.atan2(Q[6] * qx + Q[7] * qy + Q[8] * qz, Q[3] * qx + Q[4] * qy + Q[5] * qz) / (2 * math.pi) * HOOK_ROUND
    b = b + HOOK_ROUND if b < 0 else b
    ia = int(a); fa = a - ia
    ib = int(b); fb = b - ib
    ib %= HOOK_ROUND
    jb = (ib + 1) % HOOK_ROUND
    v0 = 0.0; v1 = 0.0; v2 = 0.0; y0 = 0.0; y1 = 0.0; y2 = 0.0
    for g in range(4):
        w = (fa if g & 1 else 1 - fa) * (fb if g >= 2 else 1 - fb)
        A = light[ia + (g & 1), jb if g >= 2 else ib]
        v0 += w * A[0]; v1 += w * A[1]; v2 += w * A[2]; y0 += w * A[3]; y1 += w * A[4]; y2 += w * A[5]
    c = dx * nx + dy * ny + dz * nz
    env = _studio(dx - 2 * c * nx, dy - 2 * c * ny, dz - 2 * c * nz, L)
    edge = 0.45 + 0.55 * math.sqrt(max(0.0, min(1.0, -c)))
    direct = max(0.0, nx * L[0] + ny * L[1] + nz * L[2]) * v0
    yarn = (y0, y1, y2)
    tint = (0.80, 0.82, 0.86)
    e0 = 0.0; e1 = 0.0; e2 = 0.0
    for q in range(3):
        mirror = env[q] * v1 * (0.12 + 0.88 * v0 if env[q] > 0.9 else 1.0)
        mirror = mirror * (1 - 0.85 * v2) + yarn[q] * 0.62 * 0.85 * v2
        value = tint[q] * (0.86 * mirror * edge + 0.07 * v1 + 0.13 * direct)
        if q == 0:
            e0 = value
        elif q == 1:
            e1 = value
        else:
            e2 = value
    return e0, e1, e2


@njit(cache=True, fastmath=True)
def _mix(A, i0, i1, f):
    return A[i0, 0] + (A[i1, 0] - A[i0, 0]) * f, A[i0, 1] + (A[i1, 1] - A[i0, 1]) * f, A[i0, 2] + (A[i1, 2] - A[i0, 2]) * f


@njit(cache=True, fastmath=True)
def _across(x, y, z, tx, ty, tz):
    """The part of a vector square to the unit vector t, as a unit vector."""
    g = x * tx + y * ty + z * tz
    x -= g * tx; y -= g * ty; z -= g * tz
    n = math.sqrt(x * x + y * y + z * z) + 1e-12
    return x / n, y / n, z / n


@njit(cache=True, fastmath=True)
def shade(img, depth, idx, par, links, C, CT, P, M, N, s, col, light_yarn, light_hook, Q, cam, L, every=2, box=raster.EVERYWHERE):
    """Colour of every pixel (in the box) that shows yarn or hook, in linear light.  The light map has a row for every second
    point of P, or for every one."""
    Hh, W = depth.shape
    k = Hh / 2 / cam[12]
    for y in range(box[2], min(Hh, box[3])):
        for x in range(box[0], min(W, box[1])):
            i = idx[y, x]
            if i == raster.NOTHING:
                continue
            dx, dy, dz = raster.ray(cam, W, Hh, x, y)
            t = depth[y, x]
            px = cam[0] + dx * t; py = cam[1] + dy * t; pz = cam[2] + dz * t
            if i == raster.HOOK:
                img[y, x, 0], img[y, x, 1], img[y, x, 2] = _shade_hook(px, py, pz, dx, dy, dz, Q, light_hook, L)
                continue
            ply = i // links                             # which ply, and where on it
            j = i - ply * links
            f = par[y, x]
            i0 = ply * (links + 1) + j
            cx, cy, cz = _mix(C, i0, i0 + 1, f)
            tx, ty, tz = _mix(CT, i0, i0 + 1, f)
            n = math.sqrt(tx * tx + ty * ty + tz * tz)
            tx /= n; ty /= n; tz /= n
            nx, ny, nz = _across(px - cx, py - cy, pz - cz, tx, ty, tz)
            qx, qy, qz = _mix(P, j, j + 1, f)            # the yarn as a whole: angle round it, place along it
            mx, my, mz = _mix(M, j, j + 1, f)
            ox, oy, oz = _mix(N, j, j + 1, f)
            wx = px - qx; wy = py - qy; wz = pz - qz
            phi = math.atan2(wx * ox + wy * oy + wz * oz, wx * mx + wy * my + wz * mz)
            along = s[j] + (s[j + 1] - s[j]) * f
            ex, ey, ez = _across(cx - qx, cy - qy, cz - qz, tx, ty, tz)
            bx = ty * ez - tz * ey; by = tz * ex - tx * ez; bz = tx * ey - ty * ex
            psi = math.atan2(nx * bx + ny * by + nz * bz, nx * ex + ny * ey + nz * ez)   # round the ply, 0: outside
            # fibres: fine streaks that run nearly along the yarn; they fade out when they get smaller than a pixel
            seen = min(1.0, max(0.0, 1.6 - t / k / 0.045))
            u = (psi / (2 * math.pi) - along * 0.105 + 7.0) * 26.0
            v = along * 0.85 + 31.0 * ply
            streak = 0.60 * _noise(u, v, 26) + 0.40 * _noise(u * 2.0 + 0.5, along * 1.7 + 57.0 * ply, 52) - 0.5
            bump = -0.42 * (_noise(u + 0.35, v, 26) - _noise(u - 0.35 + 26, v, 26)) * seen
            hx = nx + (ty * nz - tz * ny) * bump; hy = ny + (tz * nx - tx * nz) * bump; hz = nz + (tx * ny - ty * nx) * bump
            n = math.sqrt(hx * hx + hy * hy + hz * hz)
            hx /= n; hy /= n; hz /= n
            # light from the map
            b = phi / (2 * math.pi) * ROUND
            b = b + ROUND if b < 0 else b
            ib = int(b); fb = b - ib
            ib %= ROUND
            jb = (ib + 1) % ROUND
            a = (j + f) / every
            ia = min(light_yarn.shape[0] - 2, int(a)); fa = a - ia
            w00 = (1 - fa) * (1 - fb); w01 = (1 - fa) * fb; w10 = fa * (1 - fb); w11 = fa * fb
            key = (light_yarn[ia, ib, 0] * w00 + light_yarn[ia, jb, 0] * w01
                   + light_yarn[ia + 1, ib, 0] * w10 + light_yarn[ia + 1, jb, 0] * w11)
            sky = (light_yarn[ia, ib, 1] * w00 + light_yarn[ia, jb, 1] * w01
                   + light_yarn[ia + 1, ib, 1] * w10 + light_yarn[ia + 1, jb, 1] * w11)
            groove = 1.0 - _smooth((abs(psi) - 0.85) / 1.25)                 # dark between two plies
            sky *= 0.22 + 0.78 * groove
            key *= 0.30 + 0.70 * groove
            dif = max(0.0, (hx * L[0] + hy * L[1] + hz * L[2] + 0.30) / 1.30)
            dif *= dif * 0.35 + 0.65
            fill = max(0.0, -(hx * dx + hy * dy + hz * dz))
            sheen = (1.0 - max(0.0, -(nx * dx + ny * dy + nz * dz))) ** 3 * 0.22
            up = 0.5 + 0.5 * hy
            for q in range(3):
                own = (col[j, q] + (col[j + 1, q] - col[j, q]) * f) * (0.93 + 0.26 * streak * seen)
                amb = sky / (1.0 - 0.80 * own * (1.0 - sky))                 # light bounced between fibres is coloured
                heaven = ((0.40, 0.42, 0.46)[q] * up + (0.27, 0.25, 0.23)[q] * (1 - up)) * amb
                img[y, x, q] = (own * (heaven + (1.12, 1.07, 0.99)[q] * dif * key + 0.13 * fill * amb)
                                + (0.60 * own + 0.06) * sheen * (0.35 * amb + 0.65 * key))


@njit(cache=True, fastmath=True)
def _hair(img, depth, cam, a, b, wa, wb, c):
    """A thin fibre as a soft line: as opaque as it covers the pixel, hidden behind what is nearer."""
    Hh, W = depth.shape
    k = Hh / 2 / cam[12]
    p = np.empty((2, 3))
    for e in range(2):
        q = a if e == 0 else b
        x = q[0] - cam[0]; y = q[1] - cam[1]; z = q[2] - cam[2]
        d = x * cam[3] + y * cam[4] + z * cam[5]
        if d < 5.0:
            return
        p[e, 0] = W / 2 + (x * cam[6] + y * cam[7] + z * cam[8]) / d * k
        p[e, 1] = Hh / 2 - (x * cam[9] + y * cam[10] + z * cam[11]) / d * k
        p[e, 2] = math.sqrt(x * x + y * y + z * z)
    dx = p[1, 0] - p[0, 0]; dy = p[1, 1] - p[0, 1]
    n2 = dx * dx + dy * dy + 1e-9
    x0 = max(0, int(min(p[0, 0], p[1, 0]) - 1.5)); x1 = min(W - 1, int(max(p[0, 0], p[1, 0]) + 1.5))
    y0 = max(0, int(min(p[0, 1], p[1, 1]) - 1.5)); y1 = min(Hh - 1, int(max(p[0, 1], p[1, 1]) + 1.5))
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            t = ((x + 0.5 - p[0, 0]) * dx + (y + 0.5 - p[0, 1]) * dy) / n2
            if t < 0.0 or t >= 1.0:
                continue
            ex = x + 0.5 - p[0, 0] - t * dx; ey = y + 0.5 - p[0, 1] - t * dy
            e = math.sqrt(ex * ex + ey * ey)
            if e > 1.0 or p[0, 2] + t * (p[1, 2] - p[0, 2]) > depth[y, x] + 0.03:
                continue
            al = (1.0 - e) * (wa + (wb - wa) * t)
            for q in range(3):
                img[y, x, q] += (c[q] - img[y, x, q]) * al


@njit(cache=True, fastmath=True)
def fuzz(img, depth, cam, P, M, N, a, col, light_yarn, L):
    """Loose fibres: each one belongs to a place on the yarn and keeps its shape."""
    Hh, W = depth.shape
    k = Hh / 2 / cam[12]
    c = np.empty(3); p0 = np.empty(3); p1 = np.empty(3); n = np.empty(3); b = np.empty(3); t = np.empty(3)
    for j in range(len(P) - 1):
        dx = P[j, 0] - cam[0]; dy = P[j, 1] - cam[1]; dz = P[j, 2] - cam[2]
        d = dx * cam[3] + dy * cam[4] + dz * cam[5]
        sx = W / 2 + (dx * cam[6] + dy * cam[7] + dz * cam[8]) / d * k
        sy = Hh / 2 - (dx * cam[9] + dy * cam[10] + dz * cam[11]) / d * k
        if sx < -60 or sx > W + 60 or sy < -60 or sy > Hh + 60:
            continue
        link = 0.0
        for e in range(3):
            t[e] = P[j + 1, e] - P[j, e]
            link += t[e] * t[e]
        link = math.sqrt(link)
        for q in range(FIBRES):
            h = j * FIBRES + q
            around = _hash(h, 1); size = _hash(h, 2); place = _hash(h, 6)
            g = 2 * math.pi * around
            cg = math.cos(g); sg = math.sin(g)
            facing = 0.0
            for e in range(3):
                n[e] = cg * M[j, e] + sg * N[j, e]
                b[e] = -sg * M[j, e] + cg * N[j, e]
                facing += n[e] * L[e]
            r = a[j] * R * (0.80 + 0.12 * _hash(h, 7))
            length = 0.30 + 1.45 * size * size * size
            lean = (_hash(h, 3) - 0.5) * 2.2; bow = (_hash(h, 4) - 0.5) * 1.6; rise = 0.35 + 0.65 * _hash(h, 5)
            ia = min(light_yarn.shape[0] - 1, j // 2)
            ib = int(around * ROUND) % ROUND
            lit = 0.55 * light_yarn[ia, ib, 1] + 0.75 * light_yarn[ia, ib, 0] * max(0.0, 0.35 + 0.65 * facing)
            for e in range(3):
                c[e] = min(1.0, (col[j, e] * 0.92 + 0.05) * lit)
                p0[e] = P[j, e] + t[e] * place + r * n[e]
            w = min(1.0, FIBRE_W * k / d) * (0.55 + 0.45 * place)
            for step in range(1, 5):
                f = step / 4.0
                for e in range(3):
                    p1[e] = (P[j, e] + t[e] * place + (r + length * (rise * f - 0.62 * rise * f * f)) * n[e]
                             + length * lean * f * t[e] / link + length * bow * f * f * b[e])
                _hair(img, depth, cam, p0, p1, w * (1.0 - 0.8 * (f - 0.25)), w * (1.0 - 0.8 * f), c)
                p0[:] = p1


# ---------------------------------------------------------------- the whole picture
def paper(W, Hh, middle, corners):
    """The ground (linear colours): lighter where the work is, a little darker towards the corners."""
    y, x = np.mgrid[0:Hh, 0:W]
    x = (x + 0.5) / W - 0.46
    y = (y + 0.5) / Hh - 0.42
    d = np.clip(np.sqrt((x * 0.95) ** 2 + (y * 1.02) ** 2) / 0.78, 0, 1)[..., None]
    d = d * d * (3 - 2 * d)
    return middle * (1 - d) + corners * d


def _shadow_on_paper(img, idx, dx=0.020, dy=0.022, amount=0.20, blur=0.030):
    """A soft shadow of the work on the paper far behind it."""
    from scipy.ndimage import gaussian_filter, map_coordinates
    h, w = idx.shape
    n = 8
    m = (idx[:h // n * n, :w // n * n] != raster.NOTHING).reshape(h // n, n, w // n, n).mean((1, 3))
    m = gaussian_filter(np.pad(m, 24, mode='edge'), w / n * blur)[24:-24, 24:-24]
    y, x = (np.arange(h) + 0.5) / n - 0.5 - w / n * dy, (np.arange(w) + 0.5) / n - 0.5 - w / n * dx
    m = map_coordinates(m, np.meshgrid(y, x, indexing='ij'), order=1, mode='nearest')[..., None]
    img *= 1 - amount * m * np.array((0.85, 0.95, 1.05))


def picture(x, m, Q, cam, W, Hh, colour, ground):
    """Linear picture (Hh, W, 3), depth map, index map.  x, m, Q in the screen frame; colour: node numbers -> linear rgb;
    ground: the paper without anything on it."""
    y = plies(x, m, Q)
    cam = np.asarray(cam, float)
    col = colour(np.arange(len(y['P'])) / 2.0)
    depth, idx, par = raster.capsules(y['A'], y['B'], y['r'], cam, W, Hh)
    raster.hook(Q, cam, W, Hh, depth, idx)
    P, rad = y['P'][::2].copy(), y['a'][::2] * R
    light_yarn = _light_yarn(P, y['M'][::2].copy(), y['N'][::2].copy(), rad, LIGHT, Q)
    light_hook = _light_hook(Q, P, rad, col[::2].copy(), LIGHT, cam[:3])
    img = ground.copy()
    _shadow_on_paper(img, idx)
    shade(img, depth, idx, par, y['links'], y['C'], y['CT'], y['P'], y['M'], y['N'], y['s'], col, light_yarn, light_hook,
          Q, cam, LIGHT)
    fuzz(img, depth, cam, y['P'], y['M'], y['N'], y['a'], col, light_yarn, LIGHT)
    return img, depth, idx


def tone(img):
    """Linear light -> sRGB 0..1 with a soft shoulder; colours below it stay true."""
    x = np.maximum(img, 0)
    x = np.where(x < 0.72, x, 0.72 + (1 - np.exp(-(x - 0.72) / 0.28)) * 0.28)
    return np.clip(np.where(x <= 0.0031308, 12.92 * x, 1.055 * np.maximum(x, 1e-9) ** (1 / 2.4) - 0.055), 0, 1)
