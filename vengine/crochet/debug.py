"""Quick orthographic debug views of a World (front and top), for developing moves without the renderer."""
from __future__ import annotations

import colorsys

import numpy as np
from PIL import Image, ImageDraw

from . import rope


def view(world, size=520, scale=7.0, center=(0, 0, 0), marks=()):
    cx, cy, cz = center
    img = Image.new("RGB", (size * 3, size), (250, 246, 240))
    dr = ImageDraw.Draw(img)
    views = [(0, 1, 2, "front x/y"), (0, 2, 1, "top x/z"), (2, 1, 0, "side z/y")]
    c3 = np.array([cx, cy, cz])

    def P(p, v):
        a, b, _d, _ = views[v]
        u = (p[a] - c3[a]) * scale + size / 2 + v * size
        w = size / 2 - (p[b] - c3[b]) * scale
        if v == 1:
            w = size / 2 + (p[b] - c3[b]) * scale
        return u, w

    for v in range(3):
        a, b, dpt, name = views[v]
        items = []
        # hook: sample surface points
        if world.H is not None:
            H = world.H
            R = H[:9].reshape(3, 3)
            for lx in np.arange(-0.5, 40, 0.5):
                for ang in np.arange(0, 2 * np.pi, np.pi / 10):
                    for rr in (2.5, 1.9, 1.2, 0.5):
                        l = np.array([lx, rr * np.cos(ang), rr * np.sin(ang)])
                        if abs(rope.sd_hook_local(*l)) < 0.32:
                            p = H[9:] + R.T @ l
                            items.append((p[dpt], p, 0.5, (90, 110, 200)))
        for c in world.cones:
            for t in np.linspace(0, 1, 8):
                p = c[:3] * (1 - t) + c[3:6] * t
                items.append((p[dpt], p, c[6] * (1 - t) + c[7] * t, (235, 190, 160)))
        n = world.n
        for i in range(n):
            col = colorsys.hsv_to_rgb((i * 0.004) % 1.0, 0.75, 0.9)
            items.append((world.x[i, dpt], world.x[i], world.r, tuple(int(k * 255) for k in col)))
        sign = 1 if v != 1 else 1
        items.sort(key=lambda it: it[0] * (1 if v != 1 else 1))
        for _, p, rad, col in items:
            u, w = P(p, v)
            if v * size - 20 < u < (v + 1) * size + 20:
                R_ = rad * scale
                dr.ellipse([u - R_, w - R_, u + R_, w + R_], fill=col, outline=tuple(int(k * 0.6) for k in col))
        for mk in marks:
            u, w = P(mk, v)
            dr.line([u - 5, w, u + 5, w], fill=(0, 0, 0)); dr.line([u, w - 5, u, w + 5], fill=(0, 0, 0))
        dr.text((v * size + 6, 4), name, fill=(0, 0, 0))
        dr.line([v * size, 0, v * size, size], fill=(0, 0, 0))
    return img


def sheet(imgs, cols=2):
    w, h = imgs[0].size
    rows = (len(imgs) + cols - 1) // cols
    out = Image.new("RGB", (w * cols, h * rows), (255, 255, 255))
    for k, im in enumerate(imgs):
        out.paste(im, ((k % cols) * w, (k // cols) * h))
    return out


def rview(stage, eye=(55, 45, 70), target=(0, 6, 0), size=(420, 420), fov=22, mark=()):
    """A small real render of the current state (occlusion makes over/under readable)."""
    from . import render, skin
    w = stage.w
    sk = skin.Skin(w.r, w.d).update(w.x[:w.n], w.squeeze)
    col = np.tile([0.95, 0.72, 0.18], (w.n, 1))
    for i in w.grips:
        if i < w.n:
            col[i] = (0.85, 0.3, 0.25)
    for i in mark:
        col[i] = (0.2, 0.7, 0.9)
    sk.colors = col
    fr = dict(yarn=sk.curve(w.x[:w.n]), H=w.H, prims=w.cones, groups=[[0, len(w.cones)]] if len(w.cones) else [])
    cam = render.camera(eye, target, fov_y=fov)
    return Image.fromarray(render.render(fr, cam, size, aa=1))
