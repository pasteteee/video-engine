"""What the renderer sees of the yarn: a smooth centre line, a radius that gives a little where the yarn is squeezed,
and a material frame that stays glued to each link so the plied-thread pattern never crawls along a still yarn."""
from __future__ import annotations

import numpy as np


def _unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)


def _tangents(x):
    t = np.empty_like(x)
    t[1:-1] = x[2:] - x[:-2]
    t[0] = x[1] - x[0]; t[-1] = x[-1] - x[-2]
    return _unit(t)


def _rotate_to(m, t0, t1):
    """Rotate vectors m by the smallest rotation taking t0 to t1 (row-wise)."""
    ax = np.cross(t0, t1)
    c = np.sum(t0 * t1, axis=1, keepdims=True)
    k = 1.0 / (1.0 + np.maximum(c, -0.999))
    return m * c + np.cross(ax, m) + ax * np.sum(ax * m, axis=1, keepdims=True) * k


class Skin:
    def __init__(self, r, d, color=(0.95, 0.72, 0.18), sub=2):
        self.r = r; self.d = d; self.sub = sub
        self.color = np.asarray(color, float)
        self.t = None; self.m = None; self.sq = None
        self.colors = None                    # optional per-link colours

    def update(self, x, squeeze):
        x = np.asarray(x, float); n = len(x)
        t = _tangents(x)
        if self.m is None:
            m = np.zeros((n, 3))
            a = np.cross(t[0], [0.0, 0.0, 1.0])
            if np.linalg.norm(a) < 0.1:
                a = np.cross(t[0], [0.0, 1.0, 0.0])
            m[0] = a / np.linalg.norm(a)
            for i in range(1, n):
                m[i] = _rotate_to(m[i - 1:i], t[i - 1:i], t[i:i + 1])[0]
            self.sq = np.zeros(n)
        else:
            k = min(n, len(self.m))
            m = np.zeros((n, 3))
            m[:k] = _rotate_to(self.m[:k], self.t[:k], t[:k])
            for i in range(k, n):                              # links just fed from the supply
                m[i] = _rotate_to(m[i - 1:i], t[i - 1:i], t[i:i + 1])[0]
            sq = np.zeros(n); sq[:k] = self.sq[:k]; self.sq = sq
        m = _unit(m - t * np.sum(m * t, axis=1, keepdims=True))
        self.m = m; self.t = t
        s = np.asarray(squeeze[:n], float)
        for _ in range(3):
            s = np.concatenate([[s[0]], 0.25 * s[:-2] + 0.5 * s[1:-1] + 0.25 * s[2:], [s[-1]]])
        dlt = s - self.sq
        self.sq = self.sq + np.where(np.abs(dlt) > 0.02, dlt * 0.35, 0.0)   # ignore solver noise
        return self

    def curve(self, x):
        """Smooth samples for the renderer: p, r, s, m, col."""
        x = np.asarray(x, float); n = len(x); sub = self.sub
        P = np.concatenate([x[:1] * 2 - x[1:2], x, x[-1:] * 2 - x[-2:-1]])
        out = []; ms = []; rs = []; ss = []; cs = []
        rad = self.r * (1.0 - 0.5 * np.clip(self.sq, 0, 0.5))
        col = self.colors if self.colors is not None and len(self.colors) >= n else np.tile(self.color, (n, 1))
        for k in range(sub):
            u = k / sub
            p0 = P[:-3]; p1 = P[1:-2]; p2 = P[2:-1]; p3 = P[3:]
            q = 0.5 * ((2 * p1) + (-p0 + p2) * u + (2 * p0 - 5 * p1 + 4 * p2 - p3) * u * u + (-p0 + 3 * p1 - 3 * p2 + p3) * u ** 3)
            out.append(q)
            ms.append(self.m[:-1] * (1 - u) + self.m[1:] * u)
            rs.append(rad[:-1] * (1 - u) + rad[1:] * u)
            ss.append((np.arange(n - 1) + u) * self.d)
            cs.append(col[:n - 1])
        p = np.stack(out, 1).reshape(-1, 3); m = np.stack(ms, 1).reshape(-1, 3)
        r = np.stack(rs, 1).reshape(-1); s = np.stack(ss, 1).reshape(-1); c = np.stack(cs, 1).reshape(-1, 3)
        p = np.concatenate([p, x[-1:]]); m = np.concatenate([m, self.m[-1:]]); r = np.concatenate([r, rad[-1:]])
        s = np.concatenate([s, [(n - 1) * self.d]]); c = np.concatenate([c, col[n - 1:n]])
        return dict(p=p, r=r, s=s, m=m, col=c)
