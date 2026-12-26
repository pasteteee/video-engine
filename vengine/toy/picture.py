"""One picture of a toy that is being made.

The work stands still while the shutter is open and is drawn once, sharp; the hook and the yarn that it moves are drawn as
often as their way needs, and the picture shows the mean.  What the light finds on finished yarn (how open the sky is, how
much room a strand has) stays from picture to picture.

Lengths are in units of the hook here (those of the solver divided by SIZE), because the lesson's renderer draws it."""
from __future__ import annotations

import math
from functools import lru_cache

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter1d

from ..stitches import look, raster
from . import light as li
from .hook import SIZE, unit
from .shape import R_YARN, UP

ONE = UP / SIZE                         # one unit of the lesson, for yarn as thick as that of the toy
R, PITCH = R_YARN * ONE, 11.0 * ONE     # radius of the yarn, length of one turn of its plies
SKIP = math.ceil(3.0 * R / (0.5 / SIZE))    # so many points along the yarn do not count as other yarn
PLIES = np.arange(4)
FAR_EYE = 420.0                         # way from the camera to the work, units of the solver
MIDDLE, CORNERS = '#f6eee0', '#e3d3bd'  # the paper


@lru_cache(4)
def paper(W, H):
    return look.paper(W, H, look.linear_hex(MIDDLE), look.linear_hex(CORNERS))


class Strand:
    """Yarn with one more point in the middle of every link: points P, texture frames M, N across it, and s, the place along the
    yarn where its texture is.  nodes: n x 3; m: their frames (a unit vector across the yarn); along: node numbers."""

    def __init__(self, nodes, m, along):
        self.P = P = raster.smooth_curve(nodes)
        T, M = look._tangents(P), np.empty_like(P)
        M[::2], M[1::2] = m, m[:-1] + m[1:]
        M -= (M * T).sum(1, keepdims=True) * T
        self.M = M / (np.linalg.norm(M, axis=1, keepdims=True) + 1e-12)
        self.N = np.cross(T, self.M)
        self.s = np.interp(np.arange(len(P)) * 0.5, np.arange(len(nodes)), along) / SIZE

    def __len__(self):
        return len(self.P)


class Shadow:
    """Which yarn the key light reaches: a map of the yarn as the lamp sees it."""

    def __init__(self, P, L=look.LIGHT):
        self.L, self.U = L, unit(np.cross(L, (0, 0, 1.0)))
        self.V = np.cross(L, self.U)
        u, v = P @ self.U, P @ self.V
        self.lo, self.px = np.array((u.min() - 6, v.min() - 6)), 0.18 * ONE
        self.n = int(max(np.ptp(u), np.ptp(v)) / self.px) + 80

    def map(self, A, B, r):
        return li.shadow_map(A, B, r, self.L, self.U, self.V, self.lo, self.px, self.n)

    def key(self, ids, y, rad, top):
        out = np.ones((len(y), li.ROUND), np.float32)
        li.key_at(ids, y.P, y.M, y.N, rad, self.L, self.U, self.V, self.lo, self.px, top, ONE, out)
        return out


def plies(y, a, link, ids=None):
    """Middles of the four plies and their directions, and the capsules between them (ends A, B, radius r; 0: no capsule).
    a: thickness as a share of R.  ids: only the links near these points are needed."""
    n = len(y)
    k = slice(0, n) if ids is None else slice(max(0, ids[0] - 2), min(n, ids[-1] + 4))
    C, CT, A, B, r = np.empty((4 * n, 3)), np.empty((4 * n, 3)), np.empty((4 * (n - 1), 3)), np.empty((4 * (n - 1), 3)), np.zeros(4 * (n - 1))
    f, m = (look.PLY_OFF * R * a[k])[:, None], k.stop - k.start
    for q in PLIES:
        g = 2 * np.pi * (y.s[k] / PITCH + q / 4)
        c = y.P[k] + f * (np.cos(g)[:, None] * y.M[k] + np.sin(g)[:, None] * y.N[k])
        i, j = q * n + k.start, q * (n - 1) + k.start
        C[i:i + m], CT[i:i + m] = c, look._tangents(c)
        A[j:j + m - 1], B[j:j + m - 1] = c[:-1], c[1:]
        r[j:j + m - 1] = np.where(link[k][:-1], look.PLY_R * R * 0.5 * (a[k][:-1] + a[k][1:]), 0.0)
    return C, CT, A, B, r


def capsules_of(links, n):
    """Numbers of the capsules of these links of a yarn with n points."""
    return (links[None] + PLIES[:, None] * (n - 1)).ravel()


class Light:
    """What stays from picture to picture on the yarn of one stitch (in the frame of the toy)."""

    def __init__(self):
        self.P = None

    def update(self, P, M, N, link):
        """Thickness (as a share of R) and open sky for the yarn as it lies now."""
        G, n = li.grid(P), len(P)
        room = sky = np.arange(n)
        if self.P is None:
            self.room, self.sky = np.full(n, R), np.ones((n, li.ROUND), np.float32)
        else:
            m = min(n, len(self.P))
            d = np.linalg.norm(P[:m] - self.P[:m], axis=1) > 0.04
            moved = np.vstack([P[:m][d], self.P[:m][d], P[m:], self.P[m:]])
            if n > len(self.room):
                self.room = np.r_[self.room, np.full(n - len(self.room), R)]
                self.sky = np.vstack([self.sky, np.ones((n - len(self.sky), li.ROUND), np.float32)])
            if len(moved):
                room, sky = li.near(P, moved, 2 * R + 1.0), li.near(P, moved, 6.0 * ONE + R)
            else:
                room = sky = np.arange(0)
        if len(sky) or self.P is None:
            li.room_at(room, P, link, R, SKIP, G, self.room)
            self.a = self.room[:n] / R
            li.slope(self.a, link)
            li.sky_at(sky, P, M, N, self.a * R, link, G, 6.0 * ONE, self.sky)
            self.P = P.copy()
        return self.a.copy(), self.sky[:n]


def box_of(points, reach, cam, W, H):
    """The part of the picture that shows these points, each one so big."""
    p = raster.project(cam, points, W, H)
    m = reach * H / 2 / cam[12] / np.maximum(p[:, 2], 1.0) + 3
    return (int(np.clip((p[:, 0] - m).min(), 0, W)), int(np.clip((p[:, 0] + m).max() + 1, 0, W)),
            int(np.clip((p[:, 1] - m).min(), 0, H)), int(np.clip((p[:, 1] + m).max() + 1, 0, H)))


def in_hook(Q, A=np.eye(3), b=np.zeros(3)):
    """The hook, turned by A and moved by b, in units of the hook."""
    return np.r_[Q[:3] @ A, Q[3:6] @ A, Q[6:9] @ A, (Q[9:12] @ A + b) / SIZE]


def scene_yarn(old, old_m, scene, F, O):
    """The yarn and the hook of a scene in the frame F, O of the picture; old: the finished yarn that never moves."""
    A, b = scene['F'].T @ F, (scene['O'] - O) @ F
    x, m = scene['x'].astype(float) @ A + b, scene['m'].astype(float)
    k = len(m) - int((m == 0).all(1).sum())                             # the strand to the hand has no frames yet
    m = m @ A
    m[k:] = 0
    look._along(look._tangents(x), m, k)
    y = Strand(np.vstack([old, x / SIZE]), np.vstack([old_m, m]), np.r_[np.arange(len(old)), scene['along'].astype(float)])
    return y, in_hook(scene['Q'], A, b)


def draw(ball, part, scenes, frame, cam, W=540, H=960, ss=2, light=None):
    """Linear picture of one or more scenes of a stitch (see `scenes.build`), ss times as big, seen in the frame (F, O)."""
    w, h, K, L, cam = W * ss, H * ss, len(scenes), look.LIGHT, np.asarray(cam, float)
    F, O = frame
    old, old_m = (ball.x[:part['lo']] - O) @ F / SIZE, part['old_m'].astype(float) @ F
    first = 2 * len(old)
    yarns = [scene_yarn(old, old_m, s, F, O) for s in scenes]
    mid = K // 2
    y, hook = yarns[mid]
    n = len(y)
    link = np.ones(n, bool)
    link[-1] = False
    a, sky = (light or Light()).update(y.P @ F.T + O / SIZE, y.M @ F.T, y.N @ F.T, link)
    li.by_hook(np.arange(first, n), y.P, hook, R, a)
    li.slope(a, link)

    def colour(n):
        return part['colour'][np.minimum(np.arange(n) // 2, len(part['colour']) - 1)]
    col = colour(n)
    C, CT, A, B, r = plies(y, a, link)
    shadow = Shadow(y.P, L)
    key = shadow.key(np.arange(n), y, a * R, shadow.map(A, B, r))
    # the yarn near the hook is seen in its metal
    t = np.clip((y.P[::2] - hook[9:12]) @ hook[:3], 0, 60)
    i = np.nonzero(np.linalg.norm(y.P[::2] - hook[9:12] - t[:, None] * hook[:3], axis=1) < 26)[0]
    thick = (a * R)[::2][i].copy()
    thick[np.r_[np.diff(i) > 1, True]] = -1e3
    mirror = look._light_hook(hook, y.P[::2][i].copy(), thick, col[::2][i].copy(), L, cam[:3])
    # which yarn moves while the shutter is open
    live = np.zeros(n, bool)
    if K > 1:
        c = min(len(q) for q, _ in yarns)
        d = np.max([np.linalg.norm(q.P[first:c:2] - y.P[first:c:2], axis=1) for q, _ in yarns], axis=0) > 0.12 / SIZE
        moves = np.ones((n - first + 1) // 2, bool)
        moves[:len(d)] = d
        live[first:] = np.repeat(np.convolve(moves, np.ones(5), 'same') > 0, 2)[:n - first]
    still = capsules_of(np.nonzero(~(live[:-1] | live[1:]))[0], n)
    depth, idx = np.full((h, w), np.float32(raster.FAR)), np.full((h, w), np.int32(raster.NOTHING))
    par = np.zeros((h, w), np.float32)
    raster.more_capsules(still, A, B, r, cam, w, h, depth, idx, par)
    if K == 1:
        raster.hook(hook, cam, w, h, depth, idx)
    img, lights = paper(w, h).copy(), np.stack([key, sky], -1).astype(float)
    look.shade(img, depth, idx, par, n - 1, C, CT, y.P, y.M, y.N, y.s, col, lights, mirror, hook, cam, L, 1)
    if K == 1:
        return img
    out, one, top = img.copy(), img.copy(), shadow.map(A[still], B[still], r[still])
    dk, ik, pk = depth.copy(), np.full((h, w), np.int32(raster.NOTHING)), np.zeros((h, w), np.float32)
    for q, hook in yarns:
        m = len(q)
        moving, thick, e = np.ones(m, bool), np.ones(m), min(n, m)
        moving[:e], thick[:e] = live[:e], a[:e]
        ids, bright = np.nonzero(moving)[0], np.ones((m, li.ROUND, 2))
        places = hook[9:12] + np.linspace(-6, 140, 74)[:, None] * hook[:3]
        box = box_of(np.vstack([places, q.P[ids]]), 6.0, cam, w, h)
        if box[0] >= box[1] or box[2] >= box[3]:
            continue
        ends = np.ones(m, bool)
        ends[-1] = False
        if len(ids):
            rad = thick * R
            li.room_at(ids, q.P, ends, R, SKIP, li.grid(q.P), rad)
            thick = rad / R
            li.by_hook(ids, q.P, hook, R, thick)
            li.slope(thick, ends)
        Ck, CTk, Ak, Bk, rk = plies(q, thick, ends, ids if len(ids) else np.arange(1))
        if len(ids):
            caps = capsules_of(np.nonzero(moving[:-1] | moving[1:])[0], m)
            near = np.unique(np.clip(ids[:, None] + np.arange(-2, 3), 0, m - 1))
            bright[:, :, 0] = shadow.key(near, q, thick * R, np.maximum(top, shadow.map(Ak[caps], Bk[caps], rk[caps])))
            bright[:e, :, 1] = sky[:e]
            raster.more_capsules(caps, Ak, Bk, rk, cam, w, h, dk, ik, pk)
        raster.hook(hook, cam, w, h, dk, ik, box)
        look.shade(one, dk, ik, pk, m - 1, Ck, CTk, q.P, q.M, q.N, q.s, colour(m), bright, mirror, hook, cam, L, 1, box)
        here = slice(box[2], box[3]), slice(box[0], box[1])
        out[here] += np.where((ik[here] != raster.NOTHING)[..., None], one[here] - img[here], 0) / K
        dk[here], ik[here] = depth[here], raster.NOTHING
    return out


def draw_strands(strands, cam, W, H, ss=2):
    """Linear picture and depth map of whole strands without a hook: [(nodes, linear colour or one colour per node), ...]."""
    parts, link, col, n0 = [], [], [], 0.0
    for nodes, colour in strands:
        t = look._tangents(nodes)
        m = np.empty_like(t)
        m[0] = unit(np.cross(t[0], (0.3, 0.2, 1.0)))
        look._along(t, m, 1)
        parts.append(Strand(nodes, m, n0 + np.arange(len(nodes))))
        n0 += len(nodes) + 3.0
        link += [True] * (len(parts[-1]) - 1) + [False]
        col.append(np.repeat(np.broadcast_to(colour, nodes.shape), 2, 0)[:len(parts[-1])])
    y, link, col, cam = parts[0], np.array(link), np.vstack(col), np.asarray(cam, float)
    for k in ('P', 'M', 'N', 's'):
        setattr(y, k, np.concatenate([getattr(p, k) for p in parts]))
    a, sky = Light().update(y.P, y.M, y.N, link)
    C, CT, A, B, r = plies(y, a, link)
    shadow = Shadow(y.P)
    key = shadow.key(np.arange(len(y)), y, a * R, shadow.map(A, B, r))
    caps = np.nonzero(r > 0)[0]
    depth, idx, par = raster.capsules(A[caps], B[caps], r[caps], cam, W * ss, H * ss)
    idx = np.where(idx >= 0, caps[np.maximum(idx, 0)].astype(np.int32), idx)
    img, nothing = paper(W * ss, H * ss).copy(), np.r_[1.0, 0, 0, 0, 1, 0, 0, 0, 1, 1e6, 1e6, 1e6]
    look.shade(img, depth, idx, par, len(y) - 1, C, CT, y.P, y.M, y.N, y.s, col, np.stack([key, sky], -1).astype(float),
               np.zeros((look.HOOK_N, look.HOOK_ROUND, 6)), nothing, cam, look.LIGHT, 1)
    return img, depth


def finish(img, H):
    """Linear light -> a picture H high, with a little grain that hides steps in the colour."""
    ss = img.shape[0] // H
    W = img.shape[1] // ss
    img = look.tone(img).reshape(H, ss, W, ss, 3).mean((1, 3))
    return Image.fromarray(np.uint8(np.clip(img * 255 + np.random.default_rng(7).random((H, W, 1)), 0, 255)))


# ---------------------------------------------------------------- where the camera stands
def camera(view, at, wide, W, H, dist=FAR_EYE):
    """view: direction to the camera, at: what it looks at, wide: how much it sees there (units of the solver)."""
    at = np.asarray(at, float) / SIZE
    return raster.camera(at + view * dist / SIZE, at, fov=np.degrees(2 * np.arctan(wide / 2 / dist * H / W)))


class Path:
    """The frame of the picture: in slow stitches that of the hole, in fast ones a smooth way round the work, which turns evenly."""

    def __init__(self, toy, ball):
        self.toy, first, n = toy, int(np.argmax(ball.round == 2)), min(len(ball.spots), toy.last + 7)
        self.s, self.t = np.arange(first, n), np.arange(first, n, 0.1)
        holes = [ball.hole(s) for s in self.s]
        f = np.clip(self.t - 0.45 - first, 0, len(holes) - 1)
        i = np.clip(f.astype(int), 0, len(holes) - 2)
        g = (f - i)[:, None]
        O, F = np.array([v.O for v in holes]), np.array([v.F for v in holes])
        self.O = gaussian_filter1d(O[i] * (1 - g) + O[i + 1] * g, 9.0, axis=0, mode='nearest')
        self.F = gaussian_filter1d(F[i] * (1 - g[..., None]) + F[i + 1] * g[..., None], 9.0, axis=0, mode='nearest')
        self.F = _square(self.F)
        self.mid = np.array([ball.x[:ball.first[s]].mean(0) for s in self.s])               # of the work before every stitch
        fast = np.array([np.clip((0.95 - toy.seconds(s)) / 0.45, 0, 1) for s in range(n)])
        fast = gaussian_filter1d(fast, 0.8, mode='nearest')
        self.fast = fast * fast * (3 - 2 * fast)

    def frame(self, p, F0, O0):
        """After p stitches; F0, O0: the hole right now."""
        k = float(np.clip((p - self.t[0]) / 0.1, 0, len(self.t) - 1.001))
        i, w = int(k), float(np.interp(p, np.arange(len(self.fast)) + 0.5, self.fast))
        F = self.F[i] * (1 - (k - i)) + self.F[i + 1] * (k - i)
        O = self.O[i] * (1 - (k - i)) + self.O[i + 1] * (k - i)
        return _square(F0 * (1 - w) + F * w), O0 * (1 - w) + O * w

    def look_at(self, p, F, O):
        """Direction to the camera, what it looks at, how much it sees; in the frame F, O."""
        view, share, wide = self.toy.camera(p)
        mid = (np.array([np.interp(p, self.s, self.mid[:, c]) for c in range(3)]) - O) @ F
        return view, np.array((0, 3.0, 0)) * (1 - share) + mid * share, wide


def _square(F):
    """The rotation that is nearest to F."""
    u, _, v = np.linalg.svd(F)
    return u @ v


def picture(ball, part, scenes, path, light=None, W=540, H=960, ss=2):
    """The finished picture of a list of scenes."""
    s = scenes[len(scenes) // 2]
    frame = path.frame(s['done'], s['F'], s['O'])
    return finish(draw(ball, part, scenes, frame, camera(*path.look_at(s['done'], *frame), W, H), W, H, ss, light), H)
