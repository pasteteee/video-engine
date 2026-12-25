"""What is written over the picture: progress rail, title, hint, loop counter and the arrow that shows the hook's way.

Drawn for a 1080 x 1920 frame and scaled to the size asked for.  The arrow follows the real path of the hook's tip in the
scene; where yarn is nearer than the path the arrow is hidden, so it goes under the yarn just as the hook will.
"""
from __future__ import annotations

import math

import numpy as np
from numba import njit
from PIL import Image, ImageDraw, ImageFilter

from . import raster

RAIL_Y, TITLE_Y, HINT_Y, COUNT_Y = 156, 330, 424, 1448
SAFE = 980                                  # titles are not wider than this
SHAFT, HEAD, RIM = 17.0, 58.0, 6.0          # arrow: thickness, length of the head, outline
WOOL = (224, 82, 63)


def title(im, text, age, colour, ink, brand, k):
    """Pops in within a fifth of a second."""
    pop = min(1.0, age / 0.22)
    scale = 0.82 + 0.18 * (1 - (1 - pop) ** 2) + 0.05 * math.sin(pop * math.pi)
    d = ImageDraw.Draw(im)
    size = 74 if len(text) < 17 else 62
    w = d.textlength(text, font=brand.font('U', round(size * k)))
    size *= min(1.0, SAFE * k / w)
    font, x, y = brand.font('U', max(4, round(size * scale * k))), im.width / 2, TITLE_Y * k
    a, stroke = int(255 * min(1, age / 0.12)), max(1, int(size * 0.11 * k))
    shadow = Image.new('RGBA', im.size, (0, 0, 0, 0))
    half = ink + (int(a * .45),)
    ImageDraw.Draw(shadow).text((x, y + 7 * k), text, font=font, anchor='mm', fill=half, stroke_width=stroke, stroke_fill=half)
    box = (0, int(y - 110 * k), im.width, int(y + 120 * k))
    im.alpha_composite(shadow.crop(box).filter(ImageFilter.GaussianBlur(7 * k)), box[:2])
    ImageDraw.Draw(im).text((x, y), text, font=font, anchor='mm', fill=colour + (a,), stroke_width=stroke, stroke_fill=ink + (a,))


def hint(im, text, paper, ink, brand, k):
    d, font, y = ImageDraw.Draw(im), brand.font('Os', round(40 * k)), HINT_Y * k
    w, x = d.textlength(text, font=font), im.width / 2
    d.rounded_rectangle((x - w / 2 - 30 * k, y - 34 * k, x + w / 2 + 30 * k, y + 34 * k), 34 * k, fill=paper + (235,))
    d.text((x, y), text, font=font, anchor='mm', fill=ink + (255,))


def counter(im, loops, paper, ink, brand, k, wool=WOOL):
    """A small hook with as many loops on it as there are on the big one."""
    d, font, y = ImageDraw.Draw(im), brand.font('Os', round(36 * k)), COUNT_Y * k
    text = f"{loops} loop{'' if loops == 1 else 's'} on the hook"
    w, rod = d.textlength(text, font=font), 150 * k
    x = (im.width - (w + rod + 78 * k)) / 2
    d.rounded_rectangle((x, y - 40 * k, x + w + rod + 78 * k, y + 40 * k), 40 * k, fill=paper + (240,), outline=ink + (40,),
                        width=max(1, int(2 * k)))
    x += 30 * k
    d.rounded_rectangle((x, y - 9 * k, x + rod, y + 9 * k), 9 * k, fill=(168, 174, 186, 255))
    for q in range(loops):
        c = x + rod / 2 + (q - (loops - 1) / 2) * 40 * k
        d.rounded_rectangle((c - 12 * k, y - 26 * k, c + 12 * k, y + 26 * k), 12 * k, outline=wool + (255,), width=int(9 * k))
    d.text((x + rod + 24 * k, y), text, font=font, anchor='lm', fill=ink + (255,))


def rail(im, share, colour, k):
    d, y = ImageDraw.Draw(im), RAIL_Y * k
    d.rounded_rectangle((90 * k, y - 6 * k, 990 * k, y + 6 * k), 6 * k, fill=(255, 255, 255, 215))
    d.rounded_rectangle((90 * k, y - 6 * k, (90 + max(12, 900 * share)) * k, y + 6 * k), 6 * k, fill=colour + (255,))


# ---------------------------------------------------------------- the arrow
@njit(cache=True)
def _field(q, far, half, head, x0, y0, w, h):
    """Signed distance in pixels to the arrow (a shaft of the half thickness `half` along q, and the triangle `head`), and
    how far from the eye the path is at the nearest place of the shaft."""
    dist = np.empty((h, w))
    eye = np.empty((h, w))
    for i in range(h):
        for j in range(w):
            x = x0 + j + 0.5
            y = y0 + i + 0.5
            best = 1e18
            for a in range(len(q) - 1):
                bx = q[a + 1, 0] - q[a, 0]; by = q[a + 1, 1] - q[a, 1]
                t = ((x - q[a, 0]) * bx + (y - q[a, 1]) * by) / (bx * bx + by * by + 1e-12)
                t = min(1.0, max(0.0, t))
                e = (x - q[a, 0] - t * bx) ** 2 + (y - q[a, 1] - t * by) ** 2
                if e < best:
                    best = e
                    eye[i, j] = far[a] + (far[a + 1] - far[a]) * t
            edge = 1e18
            left = 0
            for a in range(3):
                b = (a + 1) % 3
                bx = head[b, 0] - head[a, 0]; by = head[b, 1] - head[a, 1]
                px = x - head[a, 0]; py = y - head[a, 1]
                t = min(1.0, max(0.0, (px * bx + py * by) / (bx * bx + by * by + 1e-12)))
                edge = min(edge, (px - t * bx) ** 2 + (py - t * by) ** 2)
                left += 1 if bx * py - by * px > 0.0 else 0
            inside = left == 0 or left == 3
            dist[i, j] = min(math.sqrt(best) - half, -math.sqrt(edge) if inside else math.sqrt(edge))
    return dist, eye


def _lengths(q):
    return np.r_[0, np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))]


def _seen(q, eye, depth, idx, scale):
    """Per point of the path: is it in sight, or does yarn cover it?"""
    h, w = depth.shape
    x, y = (q[:, 0] * scale).astype(int), (q[:, 1] * scale).astype(int)
    out = (x < 0) | (x >= w) | (y < 0) | (y >= h)
    x, y = np.clip(x, 0, w - 1), np.clip(y, 0, h - 1)
    return out | (idx[y, x] < 0) | (depth[y, x] > eye - 0.2)


def _stop(L, seen, end, head):
    """Number of the point where the arrow ends.  The whole head has to be in sight: at the end of the path, or a little
    further, where the path comes out behind the yarn, or else before the yarn."""
    for n in [*range(end, len(L)), *range(end - 1, 0, -1)]:
        if seen[(L >= L[n] - head) & (L <= L[n])].all():
            return n
    return end


def arrow(im, path, eye, depth, idx, k, colour, ink, grow=1.0, alpha=1.0, offset=26.0, end=None):
    """An arrow along `path` (points in pixels of `im`) to its point number `end`; what follows is only used if the head
    would be hidden there.  eye: distance of every point from the camera, to hide the arrow behind nearer yarn (depth and
    idx: maps of the picture, any whole multiple of its size); None: always on top.  grow: share of the arrow that has been
    drawn already; offset: gap between the start of the path and the arrow."""
    q, L = np.asarray(path, float), _lengths(path)
    scale = depth.shape[1] / im.width
    if eye is not None:
        n = _stop(L, _seen(q, eye, depth, idx, scale), len(q) - 1 if end is None else end, HEAD * k) + 1
        q, eye, L = q[:n], eye[:n], L[:n]
    if L[-1] < 70 * k:
        return
    start = offset * k if eye is not None else 0.0
    end = start + (L[-1] - start) * grow
    if end - start < 30 * k:
        return
    t = np.linspace(start, end, 60)
    p = np.stack([np.interp(t, L, q[:, 0]), np.interp(t, L, q[:, 1])], -1)
    far = np.interp(t, L, eye) if eye is not None else np.zeros(len(t))
    size = min(HEAD * k, 0.6 * (end - start))
    shaft = t < end - 0.8 * size
    if shaft.sum() < 2:
        return
    p0, far0 = p[shaft], far[shaft]
    u = p[-1] - p0[-1]
    u /= np.linalg.norm(u) + 1e-9
    side = 0.62 * size * np.array((-u[1], u[0]))
    head = np.stack([p[-1], p0[-1] + side, p0[-1] - side])
    rim, pad = RIM * k, (SHAFT / 2 + RIM + 2) * k
    x0, y0 = np.maximum(np.floor(np.minimum(p0.min(0), head.min(0)) - pad).astype(int), 0)
    x1, y1 = np.minimum(np.ceil(np.maximum(p0.max(0), head.max(0)) + pad).astype(int), im.size)
    if x1 <= x0 or y1 <= y0:
        return
    d, z = _field(p0, far0, SHAFT / 2 * k, head, x0, y0, x1 - x0, y1 - y0)
    paint, all_ = np.clip(0.5 - d, 0, 1), np.clip(0.5 + rim - d, 0, 1)
    if eye is not None:                                  # share of every pixel that yarn covers
        n = int(round(scale))
        hidden = (idx >= 0)[y0 * n:y1 * n, x0 * n:x1 * n] & (
            depth[y0 * n:y1 * n, x0 * n:x1 * n] < np.repeat(np.repeat(z, n, 0), n, 1) - 0.2)
        all_ = all_ * (1 - hidden.reshape(y1 - y0, n, x1 - x0, n).mean((1, 3)))
    a = (alpha * 0.93 * all_)[..., None]
    box = (x0, y0, x1, y1)
    rgb = np.array(ink) * (1 - paint[..., None]) + np.array(colour) * paint[..., None]
    old = np.asarray(im.crop(box).convert('RGB'), float)
    im.paste(Image.fromarray(np.uint8(np.round(old * (1 - a) + rgb * a))), box[:2])
