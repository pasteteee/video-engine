"""Which yarn or hook surface is nearest in every pixel (numba, z-buffer).

Yarn is a set of capsules, each one ray-traced exactly inside its box on the screen; the hook is sphere-traced with the
same distance function the yarn is solved with.  A camera is 13 numbers: eye, forward, right, up, tan(half the field of
view, vertical).
"""
from __future__ import annotations

import math

import numpy as np
from numba import njit, prange

from .hook import LENGTH, sd_world

NOTHING, HOOK = -1, -2                      # values of the index map besides the number of a capsule
FAR = 1e9


def camera(eye, target, up=(0, 1, 0), fov=30.0):
    eye, target = np.asarray(eye, float), np.asarray(target, float)
    f = target - eye
    f /= np.linalg.norm(f)
    r = np.cross(f, up)
    r /= np.linalg.norm(r)
    return np.concatenate([eye, f, r, np.cross(r, f), [math.tan(math.radians(fov) / 2)]])


def project(cam, p, W, H):
    """Points of the scene -> (x, y in pixels, depth along the view)."""
    d = np.asarray(p, float) - cam[:3]
    z = d @ cam[3:6]
    k = H / 2 / cam[12]
    return np.stack([W / 2 + d @ cam[6:9] / z * k, H / 2 - d @ cam[9:12] / z * k, z], -1)


@njit(cache=True, fastmath=True)
def ray(cam, W, H, x, y):
    """Unit vector from the eye through the middle of a pixel."""
    k = H / 2 / cam[12]
    u = ((x + 0.5) - W / 2) / k
    v = (H / 2 - (y + 0.5)) / k
    dx = cam[3] + u * cam[6] + v * cam[9]
    dy = cam[4] + u * cam[7] + v * cam[10]
    dz = cam[5] + u * cam[8] + v * cam[11]
    n = math.sqrt(dx * dx + dy * dy + dz * dz)
    return dx / n, dy / n, dz / n


@njit(cache=True, fastmath=True)
def _box(a, b, r, cam, W, H):
    """Pixels a capsule can cover (a little generous)."""
    k = H / 2 / cam[12]
    x0 = y0 = 1e9
    x1 = y1 = -1e9
    for e in range(2):
        p = a if e == 0 else b
        px = p[0] - cam[0]; py = p[1] - cam[1]; pz = p[2] - cam[2]
        z = max(1.0, px * cam[3] + py * cam[4] + pz * cam[5])
        sx = W / 2 + (px * cam[6] + py * cam[7] + pz * cam[8]) / z * k
        sy = H / 2 - (px * cam[9] + py * cam[10] + pz * cam[11]) / z * k
        s = r * k / z * 1.15 + 1.0
        x0 = min(x0, sx - s); x1 = max(x1, sx + s)
        y0 = min(y0, sy - s); y1 = max(y1, sy + s)
    return max(0, int(x0)), min(W - 1, int(x1) + 1), max(0, int(y0)), min(H - 1, int(y1) + 1)


@njit(cache=True, fastmath=True, parallel=True)
def capsules(A, B, R, cam, W, H, bands=48):
    """Capsules A-B with the radii R -> (distance along the ray, capsule number, place along the capsule 0..1)."""
    n = len(A)
    depth = np.full((H, W), np.float32(FAR))
    idx = np.full((H, W), np.int32(NOTHING))
    par = np.zeros((H, W), np.float32)
    box = np.empty((n, 4), np.int32)
    for i in prange(n):
        box[i, 0], box[i, 1], box[i, 2], box[i, 3] = _box(A[i], B[i], R[i], cam, W, H)
    for band in prange(bands):                           # every band of rows belongs to one thread
        r0 = H * band // bands
        r1 = H * (band + 1) // bands
        for i in range(n):
            y0 = max(r0, box[i, 2]); y1 = min(r1 - 1, box[i, 3])
            if y0 > y1 or box[i, 0] > box[i, 1]:
                continue
            bx = B[i, 0] - A[i, 0]; by = B[i, 1] - A[i, 1]; bz = B[i, 2] - A[i, 2]
            ox = cam[0] - A[i, 0]; oy = cam[1] - A[i, 1]; oz = cam[2] - A[i, 2]
            bb = bx * bx + by * by + bz * bz
            bo = bx * ox + by * oy + bz * oz
            oo = ox * ox + oy * oy + oz * oz
            r = R[i]
            cc = bb * oo - bo * bo - r * r * bb
            for y in range(y0, y1 + 1):
                for x in range(box[i, 0], box[i, 1] + 1):
                    dx, dy, dz = ray(cam, W, H, x, y)
                    bd = bx * dx + by * dy + bz * dz
                    od = ox * dx + oy * dy + oz * dz
                    a = bb - bd * bd
                    q = bb * od - bo * bd
                    h = q * q - a * cc
                    if h < 0.0 or a < 1e-12:
                        continue
                    t = (-q - math.sqrt(h)) / a
                    s = bo + t * bd
                    if s < 0.0:                          # the round end at A
                        h = od * od - (oo - r * r)
                        if h < 0.0:
                            continue
                        t = -od - math.sqrt(h)
                        s = 0.0
                    elif s > bb:                         # the round end at B
                        px = ox - bx; py = oy - by; pz = oz - bz
                        q = px * dx + py * dy + pz * dz
                        h = q * q - (px * px + py * py + pz * pz - r * r)
                        if h < 0.0:
                            continue
                        t = -q - math.sqrt(h)
                        s = bb
                    if 0.1 < t < depth[y, x]:
                        depth[y, x] = t
                        idx[y, x] = i
                        par[y, x] = s / bb
    return depth, idx, par


@njit(cache=True, fastmath=True, parallel=True)
def hook(Q, cam, W, H, depth, idx):
    """The hook, drawn into the maps of the yarn."""
    ox = cam[0] - Q[9]; oy = cam[1] - Q[10]; oz = cam[2] - Q[11]
    bx = Q[0] * LENGTH; by = Q[1] * LENGTH; bz = Q[2] * LENGTH
    bb = bx * bx + by * by + bz * bz
    bo = bx * ox + by * oy + bz * oz
    c = bb * (ox * ox + oy * oy + oz * oz) - bo * bo - 25.0 * bb          # a cylinder of radius 5 holds hook and grip
    for y in prange(H):
        for x in range(W):
            dx, dy, dz = ray(cam, W, H, x, y)
            bd = bx * dx + by * dy + bz * dz
            a = bb - bd * bd
            q = bb * (ox * dx + oy * dy + oz * dz) - bo * bd
            h = q * q - a * c
            if h < 0.0:
                continue
            t = max(0.1, (-q - math.sqrt(h)) / a)
            end = min(depth[y, x], (-q + math.sqrt(h)) / a)
            for _ in range(80):
                if t > end:
                    break
                d, X = sd_world(cam[0] + dx * t, cam[1] + dy * t, cam[2] + dz * t, Q)
                if d < 0.004:
                    depth[y, x] = t
                    idx[y, x] = HOOK
                    break
                t += d * 0.95


def smooth_curve(x):
    """Catmull-Rom through the nodes, with one more point in the middle of every link."""
    x = np.asarray(x, float)
    p = np.vstack([2 * x[0] - x[1], x, 2 * x[-1] - x[-2]])
    out = np.empty((2 * len(x) - 1, 3))
    out[::2] = x
    out[1::2] = (9 * (p[1:-2] + p[2:-1]) - p[:-3] - p[3:]) / 16
    return out
