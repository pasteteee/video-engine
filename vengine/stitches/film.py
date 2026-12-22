"""The lesson as a film: where the camera stands, how the time runs, one picture after another.

Time only passes through the hook.  While it rests the scene stands still, and only then does the camera go to its next
place, so a viewer never sees yarn move without the hook.  Every step frames itself: the camera is set so that the ring,
the head of the hook and the yarn near it fill the free part of the picture.
"""
from __future__ import annotations

import math
from functools import cached_property
from pathlib import Path

import numpy as np
from PIL import Image

from ..build.comp import Brand, ease, hex_rgb
from . import look, raster, soft, words
from .hook import blend, unit
from .lesson import STEPS

FPS = 30
CAMERA_S, ARROW_S, HOLD_S, OUTRO_S = 0.5, 0.35, 0.15, 1.5    # camera on its way, arrow grows, rest after a part, end
FRAME = (0.07, 0.30, 0.93, 0.715)           # part of the picture between the hint and the loop counter
DIST, MIN_FOV = 105.0, 20.0                 # the camera's distance; it does not go closer than this field of view
JOLT, BEND_MM = 260.0, 0.7                  # mm/s2 a strand is jolted at most when the hook takes a corner; how long one is


class Style:
    """Colours and fonts from the channel profile (style.tokens, style.fonts)."""

    def __init__(self, channel=None):
        channel = channel or {}
        tokens = {k.upper(): v for k, v in channel.get('style', {}).get('tokens', {}).items()}
        self.brand = Brand(channel)
        self.ring = look.linear_hex(tokens.get('LESSON_RING', '#8fb0c9'))
        self.yarn = look.linear_hex(tokens.get('LESSON_YARN', '#e0523f'))
        self.wool = hex_rgb(tokens.get('LESSON_YARN', '#e0523f'))
        self.paper = (look.linear_hex(tokens.get('LESSON_PAPER', '#f6eee0')),
                      look.linear_hex(tokens.get('LESSON_PAPER_EDGE', '#e3d3bd')))


class Film:
    """records: the scenes of the lesson (moves.Record); steps: what the viewer is told about them (lesson.STEPS)."""

    def __init__(self, records, steps=STEPS, style=None):
        self.records, self.steps, self.style = list(records), steps, style or Style()
        self.across = look.frames(self.records)
        self.ids = {}
        for i, r in enumerate(self.records):
            self.ids.setdefault(r.move, []).append(i)
        missing = {m for s in steps for p in s.parts for m in p.moves} - set(self.ids)
        if missing:
            raise ValueError(f'the lesson has no moves {sorted(missing)}')
        self.cameras = [self._framed(s) for s in steps]
        self.frames = self._timeline()
        self._ground = {}

    # ---- the scene
    def scene(self, i):
        """(yarn nodes, their frames, hook pose, supply point, finished nodes) on the screen at record i, a real number."""
        a = int(np.floor(i))
        b, f = min(a + 1, len(self.records) - 1), i - a
        A, B = self.records[a], self.records[b]
        n = min(len(A.x), len(B.x))
        x = np.asarray(A.x[:n], float) * (1 - f) + np.asarray(B.x[:n], float) * f
        m = np.asarray(self.across[a][:n], float) * (1 - f) + np.asarray(self.across[b][:n], float) * f
        m /= np.linalg.norm(m, axis=1, keepdims=True)
        Q, S, W = blend(A.Q, B.Q, f), A.S * (1 - f) + B.S * f, A.W * (1 - f) + B.W * f
        u, _, v = np.linalg.svd(W[:, :3])
        G, t = u @ v, W[:, 3]
        return x @ G.T + t, m @ G.T, np.concatenate([G @ Q[:3], G @ Q[3:6], G @ Q[6:9], G @ Q[9:12] + t]), G @ S + t, A.i0

    @cached_property
    def _yarn(self):
        return soft.follow(self, FPS)

    def drawn(self, n):
        """What picture n shows: (yarn from the end of its tail to the hand, its frames, hook pose, finished nodes)."""
        x, m, i0 = self._yarn[n]
        return x, m, self.scene(self.frames[n]['i'])[2], i0

    # ---- cameras
    def _framed(self, step):
        names = step.frame or sum((p.moves for p in step.parts), ())
        ids = sum((self.ids[n] for n in names), [])
        points = []
        for i in sorted(set(int(k) for k in np.linspace(ids[0], ids[-1], 9))):
            if self.records[i].move not in names:
                continue
            x, _, Q, _, i0 = self.scene(float(i))
            touch = look._room(x, Q, look.R + 0.1, soft.SKIP) < look.R + 0.05
            tip, live = Q[9:12], x[i0:max(i0, len(x) - np.argmax(touch[::-1]))]            # without the strand to the hand
            ring = x[:i0][np.linalg.norm(self.records[i].x[:i0], axis=1) < 13.5]
            if step.close:
                ring = ring[np.linalg.norm(ring - tip, axis=1) < 20]
            points += [ring, tip + np.outer(np.linspace(0, 11, 5), Q[:3]),
                       live[np.linalg.norm(live, axis=1) < 26]]
        points = np.vstack(points)
        v, t, fov, W, Hh = unit(step.look), points.mean(0), 34.0, 540, 960
        for _ in range(30):
            cam = raster.camera(t + DIST * v, t, fov=fov)
            q = raster.project(cam, points, W, Hh)
            lo, hi = q.min(0), q.max(0)
            k = max((hi[0] - lo[0]) / (W * (FRAME[2] - FRAME[0])), (hi[1] - lo[1]) / (Hh * (FRAME[3] - FRAME[1])))
            fov = float(np.clip(np.degrees(2 * np.arctan(np.tan(np.radians(fov / 2)) * k)), MIN_FOV, 60))
            mm = 2 * DIST * np.tan(np.radians(fov / 2)) / Hh
            t = (t + cam[6:9] * ((lo[0] + hi[0]) / 2 - W * (FRAME[0] + FRAME[2]) / 2) * mm
                 - cam[9:12] * ((lo[1] + hi[1]) / 2 - Hh * (FRAME[1] + FRAME[3]) / 2) * mm)
        return v, t, fov * step.wide

    def camera(self, n):
        """Camera of picture n: at the place of its step, or on the way there from the step before."""
        fr = self.frames[n]
        w = ease(fr['q']) if fr['kind'] == 'camera' else 1.0
        (v0, t0, f0), (v1, t1, f1) = self.cameras[max(0, fr['step'] - 1)], self.cameras[fr['step']]
        g = math.acos(np.clip(v0 @ v1, -1, 1))
        v = v1 if w == 1 or g < 1e-4 else (math.sin((1 - w) * g) * v0 + math.sin(w * g) * v1) / math.sin(g)
        t = t0 + (t1 - t0) * w
        return raster.camera(t + DIST * v, t, fov=f0 + (f1 - f0) * w)

    # ---- time
    def _pace(self, a, b, seconds):
        """The way of the hook from record a to record b in so many seconds: q (0..1) -> place in the records.  It starts and
        stops gently, and takes corners slower, the hook's own as well as those where a strand is picked up or slips."""
        records = self.records[a:b + 1]
        way = np.array([r.path for r in records])
        places = [np.vstack([r.Q[9:12] + np.outer((0.0, 15.0, 30.0), r.Q[:3]), r.x[r.i0:]]) @ r.W[:, :3].T + r.W[:, 3]
                  for r in records]
        back = np.searchsorted(way, way - BEND_MM).clip(0, len(way) - 1)
        on = np.searchsorted(way, way + BEND_MM).clip(0, len(way) - 1)
        bend = np.zeros(len(way))
        for i in range(1, len(way) - 1):
            j, k = min(back[i], i - 1), max(on[i], i + 1)
            n = min(len(places[j]), len(places[i]), len(places[k]))
            u = (places[i][:n] - places[j][:n]) / (way[i] - way[j]) - (places[k][:n] - places[i][:n]) / (way[k] - way[i])
            bend[i] = np.linalg.norm(u[np.linalg.norm(places[i][:n], axis=1) < 30], axis=1).max() / BEND_MM
        length = way[-1] - way[0]
        slow = np.minimum((1 + (1.5 * length / seconds) ** 4 * (bend / JOLT) ** 2) ** 0.25, 2.0)
        s = np.linspace(way[0], way[-1], 600)
        m = int(np.ceil(3600 / (seconds * FPS)))                             # smooth over a few pictures
        w = np.exp(-0.5 * (np.arange(-m, m + 1) / m * 3) ** 2)
        slow = np.convolve(np.pad(np.interp(s, way, slow), m, 'edge'), w / w.sum(), 'valid')
        t = np.r_[0, np.cumsum(0.5 * (slow[1:] + slow[:-1]))]
        return lambda q: np.interp(np.interp(ease(q) * t[-1], t, s), way, np.arange(a, b + 1))

    def _timeline(self):
        """One dict per picture: i (place in the records), step, part, kind, q (share of this stretch), loops, born (first
        picture of the step), span (records of the part)."""
        out, at = [], 0.0
        for k, step in enumerate(self.steps):
            born, (before, after) = len(out), step.loops

            def add(kind, seconds, part, loops, places, span=None):
                n = int(round(seconds * FPS))
                for q in range(1, n + 1):
                    out.append(dict(i=float(places(q / n)), step=k, part=part, kind=kind, q=q / n, born=born, span=span,
                                    loops=loops(q / n) if callable(loops) else loops))
            if k and not step.stay:
                add('camera', CAMERA_S, 0, before, lambda q: at)
            for j, part in enumerate(step.parts):
                if not part.moves:
                    add('rest', part.seconds, j, before, lambda q: at)
                    continue
                ids = sum((self.ids[m] for m in part.moves), [])
                a, b = max(0, ids[0] - 1), ids[-1]
                last = after if j == len(step.parts) - 1 else before
                if part.arrow:
                    add('arrow', ARROW_S, j, before, lambda q: a, (a, b))
                add('move', part.seconds, j, lambda q: last if q > 0.6 else before, self._pace(a, b, part.seconds), (a, b))
                at = float(b)
                add('hold', HOLD_S, j, last, lambda q: at, (a, b))
        add('end', OUTRO_S, len(self.steps[-1].parts) - 1, after, lambda q: at)
        return out

    def __len__(self):
        return len(self.frames)

    # ---- one picture
    def picture(self, n, size=(1080, 1920), ss=2, text=True):
        """Picture n as a PIL image; ss: samples per pixel and side."""
        W, Hh = size
        x, m, Q, i0 = self.drawn(n)
        cam = self.camera(n)
        if (W * ss, Hh * ss) not in self._ground:
            self._ground = {(W * ss, Hh * ss): look.paper(W * ss, Hh * ss, *self.style.paper)}

        def colour(node):
            g = np.clip((node - i0 + 1.0) / 2.0, 0, 1)[:, None]
            return self.style.ring * (1 - g) + self.style.yarn * g
        img, depth, idx = look.picture(x, m, Q, cam, W * ss, Hh * ss, colour, self._ground[W * ss, Hh * ss])
        img = look.tone(img).reshape(Hh, ss, W, ss, 3).mean((1, 3))
        grain = np.random.default_rng(7).random((Hh, W, 1))               # the same in every picture: no banding, no noise
        im = Image.fromarray(np.uint8(np.clip(img * 255 + grain, 0, 255)))
        return self._write(im, n, cam, depth, idx) if text else im

    def _write(self, im, n, cam, depth, idx):
        fr, b, k = self.frames[n], self.style.brand, im.width / 1080
        step = self.steps[fr['step']]
        self._arrow(im, fr, step.parts[fr['part']].arrow, cam, depth, idx, k)
        big = Image.new('RGBA', (im.width * 2, im.height * 2), (0, 0, 0, 0))
        age = (n - fr['born']) / FPS
        words.rail(big, (n + 1) / len(self.frames), b.accent, 2 * k)
        words.title(big, step.title, age, b.accent if step.gold else b.text, b.ink, b, 2 * k)
        if fr['kind'] != 'camera' or age > 0.25:
            words.hint(big, step.parts[fr['part']].hint, b.text, b.ink, b, 2 * k)
        words.counter(big, fr['loops'], b.text, b.ink, b, 2 * k, self.style.wool)
        out = im.convert('RGBA')
        out.alpha_composite(big.resize(im.size, Image.LANCZOS))
        return out.convert('RGB')

    def _arrow(self, im, fr, kind, cam, depth, idx, k):
        """It grows before the hook starts, and fades once the hook is on its way."""
        if not kind or fr['kind'] not in ('arrow', 'move'):
            return
        waiting = fr['kind'] == 'arrow'
        grow = 1 - (1 - fr['q']) ** 2 if waiting else 1.0
        alpha = 1.0 if waiting else max(0.0, 1 - max(0.0, fr['q'] - 0.30) / 0.30)
        if alpha <= 0:
            return
        if kind == 'tip':
            P = np.array([self.scene(float(i))[2][9:12] for i in np.linspace(*fr['span'], 60)])
            for _ in range(30):
                P[1:-1] = 0.25 * P[:-2] + 0.5 * P[1:-1] + 0.25 * P[2:]
            P = np.vstack([P, P[-1] + unit(P[-1] - P[-6]) * np.linspace(0.5, 9.0, 18)[:, None]])
            eye = np.linalg.norm(P - cam[:3], axis=1)
        else:                                            # an arc round the top of the ring
            g = np.radians(np.linspace(118, 32, 60) if kind == 'cw' else np.linspace(32, 118, 60))
            P, eye = np.stack([18.5 * np.cos(g), 18.5 * np.sin(g), 0 * g + 3], -1), None
        path = raster.project(cam, P, *im.size)[:, :2]
        words.arrow(im, path, eye, depth, idx, k, self.style.brand.accent, self.style.brand.ink, grow, alpha, end=59)

    # ---- files
    def key_pictures(self):
        """Numbers of the pictures worth a look: every arrow fully drawn, and the end of every part."""
        kinds = [fr['kind'] for fr in self.frames] + [None]
        return [n for n in range(len(self.frames)) if kinds[n] in ('arrow', 'rest', 'hold') and kinds[n + 1] != kinds[n]]

    def save(self, folder, numbers=None, size=(1080, 1920), ss=2):
        """Pictures as <folder>/%04d.jpg; those already there are skipped, so a render can go on where it stopped."""
        folder = Path(folder)
        folder.mkdir(parents=True, exist_ok=True)
        for n in range(len(self.frames)) if numbers is None else numbers:
            out = folder / f'{n:04d}.jpg'
            if not out.exists():
                part = out.with_suffix('.part')
                self.picture(n, size, ss).save(part, format='JPEG', quality=96, subsampling=0)
                part.replace(out)
