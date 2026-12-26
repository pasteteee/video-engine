"""The end of the film: the piece is closed and turns to the viewer, then its eyes, wings and feelers come.

These parts are not crocheted by the hook in the film: the wings are the first rounds of the same work, laid flat, the
feelers are pieces of yarn, the eyes are glass beads.  What there is, and when, is in the `ending` of the toy's file."""
from __future__ import annotations

import math

import numpy as np
from numba import njit
from scipy.interpolate import CubicSpline
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation, Slerp

from ..build.comp import ease
from ..stitches import look, raster
from .hook import SIZE, unit
from .picture import R_YARN, UP, Path, camera, draw_strands, finish

# the toy lies on its side: the work began at its face
FACE, UP_SIDE = np.array((0, -1.0, 0)), np.array((0, 0, 1.0))
SIDE = np.cross(FACE, UP_SIDE)
THICK = R_YARN * UP                     # radius of the yarn as it is drawn
VIEW, AT, WIDE = np.array((-0.10, 0.30, 0.95)), np.array((0, 16.0, 0)), 112.0       # the last camera


@njit(cache=True)
def beads(img, depth, cam, C, R, H, W, L):
    """Glass beads with the middles C and the radius R: black, they mirror the light of the room."""
    k = H / 2 / cam[12]
    for b in range(len(C)):
        p = C[b] - cam[:3]
        z = p @ cam[3:6]
        sx, sy, s = W / 2 + (p @ cam[6:9]) / z * k, H / 2 - (p @ cam[9:12]) / z * k, R * k / z * 1.1 + 2
        for y in range(max(0, int(sy - s)), min(H, int(sy + s) + 1)):
            for x in range(max(0, int(sx - s)), min(W, int(sx + s) + 1)):
                dx, dy, dz = raster.ray(cam, W, H, x, y)
                od = -(p[0] * dx + p[1] * dy + p[2] * dz)
                h = od * od - (p @ p - R * R)
                if h <= 0:
                    continue
                t = -od - math.sqrt(h)
                if t >= depth[y, x]:
                    continue
                nx, ny, nz = (dx * t - p[0]) / R, (dy * t - p[1]) / R, (dz * t - p[2]) / R
                c = -(nx * dx + ny * dy + nz * dz)
                rx, ry, rz = dx + 2 * c * nx, dy + 2 * c * ny, dz + 2 * c * nz
                room = look._studio(rx, ry, rz, L)
                shine = max(0.0, rx * L[0] + ry * L[1] + rz * L[2]) ** 90 * 2.2
                edge, mirror = min(1.0, h / (R * R) * 14), 0.045 + 0.955 * (1 - c) ** 5
                for q in range(3):
                    img[y, x, q] = img[y, x, q] * (1 - edge) + edge * (0.010 + mirror * room[q] * 1.3 + shine)
                if edge > 0.5:
                    depth[y, x] = t


def even(P):
    """The same line with a node on every unit of its length."""
    way = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]
    k = np.linspace(0, way[-1], int(way[-1]) + 1)
    return np.stack([np.interp(k, way, P[:, i]) for i in range(3)], -1)


def outside(x, y, angle):
    """Point of the surface at the height y along the axis and the angle from the upper side, and the direction out."""
    d, c = np.cos(angle) * UP_SIDE + np.sin(angle) * SIDE, x[:, [0, 2]].mean(0)
    v = x[np.abs(x[:, 1] - y) < 4.0] - np.array((c[0], 0, c[1]))
    r = v @ d
    far = np.linalg.norm(v - np.outer(r, d) - np.outer(v[:, 1], (0, 1, 0)), axis=1)
    return np.array((c[0], y, c[1])) + d * (r[far < 4.5].max() + THICK), d


def out_along(x, c, d, near=4.0):
    """Where a ray from c along d leaves the piece."""
    v = x - c
    r = v @ d
    far = np.linalg.norm(v - np.outer(r, d), axis=1)
    return c + d * (r[(far < near) & (r > 0)].max() + THICK)


def stuffing(x, pitch=2.2, deep=6.6):
    """Yarn that nobody looks through: a coil a little under the surface, and a flat one right behind the first ring."""
    c, lo, hi = x[:, [0, 2]].mean(0), x[:, 1].min(), x[:, 1].max()
    ys, near = np.linspace(lo + 3, hi - 6, 60), cKDTree(x)
    wide = [np.quantile(np.linalg.norm(x[np.abs(x[:, 1] - y) < 3.0][:, [0, 2]] - c, axis=1), 0.5) - deep for y in ys]
    wide = np.maximum(wide, 1.0)

    def at(r, a, y):
        return np.array((c[0] + r * np.cos(a), y, c[1] + r * np.sin(a)))
    wall, a, y = [], 0.0, ys[0]
    while y < ys[-1]:
        r, steep = np.interp(y, ys, wide), abs(np.interp(y + 0.5, ys, wide) - np.interp(y - 0.5, ys, wide))
        wall.append(at(r, a, y))
        turn = 1.0 / max(r, 1.0)
        a, y = a + turn, y + pitch * turn / (2 * np.pi) / max(1.0, steep * 1.2 + 0.6)

    def flat(y, wide):
        out, a = [], 0.0
        while pitch * a / (2 * np.pi) < wide:
            r = pitch * a / (2 * np.pi)
            out.append(at(r, a, y))
            a += 1.0 / max(r, 1.2)
        return np.array(out)
    free = [y for y in np.arange(lo + 2.0, lo + 14.0, 0.25) if near.query(flat(y, 9.0))[0].min() > 2.2]
    y = free[0] if free else lo + 14.0
    return np.array(wall), flat(y, np.interp(y, ys, wide))


def feeler(p, out, side):
    """A piece of yarn that grows from p, with a small curl at its end."""
    ends = np.array((p - out * 4.0, p + out * 9 + FACE * 2.0 + side * 2.5, p + out * 18 + FACE * 5.0 + side * 8.0))
    f, tip = CubicSpline((0, 1, 2), ends)(np.linspace(0, 2, 200)), FACE * 0.6 + side * 0.8
    t = unit(f[-1] - f[-2])
    n, w = unit(tip - (tip @ t) * t), np.linspace(0, 1.15 * 2 * np.pi, 240)
    r = (5.2 - 2.8 * w / w[-1])[:, None]
    curl = f[-1] + n * 5.2 - np.cos(w)[:, None] * n * r + np.sin(w)[:, None] * t * r
    return even(np.vstack([f[:-1], curl]))


class Ending:
    def __init__(self, toy, ball, closed):
        """closed: nodes of the piece with its end closed and its ring tightened (`shape.close`, `shape.tighten`)."""
        self.data = data = toy.data['ending']
        self.path = Path(toy, ball)
        x, own = closed, np.maximum(ball.own, 0)
        lo, hi = x[:, 1].min(), x[:, 1].max()
        self.middle = np.array((x[:, 0].mean(), 0.5 * (lo + hi), x[:, 2].mean()))
        wool = np.array([look.linear_hex(toy.wool(r)) for r in range(1, ball.round.max() + 1)])
        inside, behind = stuffing(x)
        levels = np.linspace(inside[0, 1], inside[-1, 1], 40)
        near = [np.median(ball.round[own][np.abs(x[:, 1] - y) < 2.5]) for y in levels]
        rounds = np.interp(inside[:, 1], levels, near).round().astype(int)
        self.body = [(x, wool[ball.round[own] - 1]), (inside, wool[np.clip(rounds, 1, len(wool)) - 1] * 0.55),
                     (behind, wool[0] * 0.8)]
        self.wings, self.feelers, self.eyes = [], [], []
        for sign in (-1, 1):
            side = sign * SIDE
            if 'wings' in data:
                w = data['wings']
                p, _ = outside(x, lo + w['height'] * (hi - lo), sign * w['aside'])
                out, flat = unit(0.70 * UP_SIDE + 0.70 * side - 0.10 * FACE), ball.x[:ball.first[w['stitches']]]
                flat = (flat - (flat[:, 0].mean(), 0, flat[:, 2].mean())) * (1, -1, 1)
                face = 0.80 * FACE + 0.25 * side + 0.35 * UP_SIDE
                face = unit(face - (face @ out) * out)
                wing = p + out * (np.hypot(flat[:, 0], flat[:, 2]).max() - 3.0) + np.outer(flat[:, 0], out)
                wing += np.outer(flat[:, 2], np.cross(face, out)) + np.outer(flat[:, 1] - flat[:, 1].mean(), face)
                self.wings.append((wing, look.linear_hex(w['colour']), out))
            if 'feelers' in data:
                w = data['feelers']
                p, out = outside(x, lo + w['height'] * (hi - lo), sign * w['aside'])
                f = feeler(p, out, side)
                self.feelers.append((f, look.linear_hex(w['colour']), unit(f[14] - f[0])))
            if 'eyes' in data:
                w = data['eyes']
                d = np.cos(w['aside']) * FACE + np.sin(w['aside']) * (np.cos(w['up']) * UP_SIDE + np.sin(w['up']) * side)
                p = out_along(x, np.array((self.middle[0], lo + w['height'] * (hi - lo), self.middle[2])), unit(d))
                p = p - unit(d) * 1.9
                self.eyes.append((p, unit(p - self.middle)))
        # as the last stitch has left the picture
        hole = ball.hole(toy.last)
        self.F, self.O = self.path.frame(toy.last + 0.98, hole.F, hole.O)
        self.view, self.at, self.wide = self.path.look_at(toy.last + 0.98, self.F, self.O)

    def _turned(self, t):
        """Axes of the picture in the frame of the toy, and how far it has turned (0..1), after t seconds."""
        front = unit(np.array((-0.72 + 0.34 * ease(np.clip((t - 1.7) / 4.6, 0, 1)), -0.10, 0.69)))
        up = unit(np.array((0, 1.0, 0)) - front[1] * front)
        show = np.stack([FACE, UP_SIDE, SIDE], -1) @ np.stack([front, up, np.cross(front, up)], -1).T
        q = ease(np.clip((t - 0.45) / 1.25, 0, 1))
        return Slerp((0, 1), Rotation.from_matrix(np.stack([self.F, show])))(q).as_matrix(), q

    def picture(self, t, W=540, H=960, ss=2):
        """t: seconds since the last stitch."""
        def coming(parts, name, way):
            """The parts that have come, and those that are on their way."""
            for part, at in zip(parts, self.data[name]['at'] if parts else ()):
                if t >= at:
                    yield part, part[-1] * way * (1 - np.clip((t - at) / 0.42, 0, 1)) ** 3
        F, q = self._turned(t)

        def seen(x):
            return (x - self.middle) @ F + ((self.middle - self.O) @ self.F) * (1 - q)
        strands = list(self.body) + [(p[0] + d, p[1]) for p, d in coming(self.wings, 'wings', 46)]
        strands += [(p[0] + d, p[1]) for p, d in coming(self.feelers, 'feelers', 40)]
        cam = camera(unit(self.view * (1 - q) + VIEW * q), self.at * (1 - q) + AT * q, self.wide * (1 - q) + WIDE * q, W, H)
        img, depth = draw_strands([(seen(x) / SIZE, c) for x, c in strands], cam, W, H, ss)
        eyes = [seen(p[0] + d) / SIZE for p, d in coming(self.eyes, 'eyes', 34)]
        if eyes:
            beads(img, depth, np.asarray(cam, float), np.array(eyes), self.data['eyes']['radius'] / SIZE, H * ss, W * ss, look.LIGHT)
        return finish(img, H)
