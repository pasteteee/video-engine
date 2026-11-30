"""World: one yarn (rope.py) plus the kinematic things that move it: a hook, round-cone bodies (fingers), grips and
the yarn feed. Bodies are placed by the caller every step; the yarn answers.
"""
from __future__ import annotations

import numpy as np

from . import rope


def hook_pose(tip, axis, up):
    """12 floats for rope.sd_hook: rows = hook axes in world (x: tip->handle, y: throat side, z), then the tip."""
    ex = np.asarray(axis, float); ex = ex / np.linalg.norm(ex)
    ey = np.asarray(up, float); ey = ey - ex * (ey @ ex); ey = ey / np.linalg.norm(ey)
    ez = np.cross(ex, ey)
    return np.concatenate([ex, ey, ez, np.asarray(tip, float)])


def hook_point(H, local):
    """World position of a hook-local point."""
    R = H[:9].reshape(3, 3)
    return H[9:] + R.T @ np.asarray(local, float)


class World:
    def __init__(self, r=1.5, d=1.2, cap=6000):
        self.r = r; self.d = d
        self.skip = int(np.ceil(2 * r / d)) + 1          # links this close along the yarn overlap by design
        self.x = np.zeros((cap, 3)); self.n = 0
        self.w = np.ones(cap); self.live = np.ones(cap, np.bool_)
        self.squeeze = np.zeros(cap)
        self.rest2 = np.full(cap, 2 * d); self.rest3 = np.full(cap, 3 * d)
        self.kshape = 0.3; self.yld = 0.05
        self.lead = 0.85
        self.pairs = np.zeros((400000, 2), np.int32)
        self.cones = np.zeros((0, 8)); self.cones0 = np.zeros((0, 8)); self.cone_mu = np.zeros(0)
        self.H = None; self.H0 = None
        self.grips = {}                                  # link index -> world point
        self.feed = None                                 # dict(S, dir, pull)
        self.iters = 12
        self.soft = 0.35; self.core = 0.86; self.bend = 1.72
        self.mu_yarn = 0.2; self.mu_hook = 0.08
        self.moved = 0.0                                 # largest link move in the last step (mm)
        self.len_fed = 0.0
        self.stick = 0.0; self.stick_rest = 0.1      # static friction: moves smaller than this do not happen
        self._drive = None
        self.lead_max = 1.0
        self.targets = None                              # (first link, points (m, 3), strength): where the hook and
                                                         # the fingers lead these links; contacts still decide

    # ---- building
    def lay(self, pts):
        """Set the yarn to a polyline, resampled so that every link is exactly d long (chord length)."""
        pts = np.asarray(pts, float)
        seg = np.linalg.norm(np.diff(pts, axis=0), axis=1)
        s = np.concatenate([[0], np.cumsum(seg)])
        t = np.arange(0, s[-1], 0.02)
        dense = np.stack([np.interp(t, s, pts[:, k]) for k in range(3)], 1)
        out = [dense[0]]
        j = 0
        d2 = self.d * self.d
        while True:
            p = out[-1]
            while j < len(dense) and np.sum((dense[j] - p) ** 2) < d2:
                j += 1
            if j >= len(dense):
                break
            a = dense[j - 1]; b = dense[j]              # the point at distance d lies between these two
            ab = b - a; ap = a - p
            A = ab @ ab; B = 2 * (ap @ ab); C = ap @ ap - d2
            u = (-B + np.sqrt(max(B * B - 4 * A * C, 0.0))) / (2 * A) if A > 0 else 0.0
            out.append(a + ab * min(max(u, 0.0), 1.0))
        out = np.array(out)
        m = len(out)
        self.n = m
        self.x[:m] = out
        self.w[:] = 1.0
        self.set_shape()

    def settle(self, steps=200, tol=2e-4):
        """Let the yarn come to rest, then remember that shape. Returns the last movement (mm)."""
        for _ in range(steps):
            self.step()
            if self.moved < tol:
                break
        self.set_shape()
        return self.moved

    def set_shape(self, yld=None):
        """Shape memory. yld None: remember exactly the current curve. Otherwise plastic yield: the remembered
        curve follows the yarn only where it is bent further than `yld` (mm) from what it remembers, so a small
        push springs back and a real re-shaping stays."""
        n = self.n; x = self.x
        if n > 3:
            c2 = np.linalg.norm(x[2:n] - x[:n - 2], axis=1); c3 = np.linalg.norm(x[3:n] - x[:n - 3], axis=1)
            if yld is None:
                self.rest2[:n - 2] = c2; self.rest3[:n - 3] = c3
            else:
                d2 = c2 - self.rest2[:n - 2]; d3 = c3 - self.rest3[:n - 3]
                self.rest2[:n - 2] += np.sign(d2) * np.maximum(np.abs(d2) - yld, 0.0)
                self.rest3[:n - 3] += np.sign(d3) * np.maximum(np.abs(d3) - 1.5 * yld, 0.0)
            self.rest2[n - 2:n + 8] = 2 * self.d; self.rest3[n - 3:n + 8] = 3 * self.d

    def set_cones(self, cones, mu=None):
        c = np.asarray(cones, float).reshape(-1, 8)
        self.cones0 = self.cones if self.cones.shape == c.shape else c.copy()
        self.cones = c
        self.cone_mu = np.full(len(c), 0.6) if mu is None else np.asarray(mu, float)

    def set_hook(self, H):
        self.H0 = self.H if self.H is not None else H.copy()
        self.H = H

    # ---- one step
    def step(self):
        n = self.n; x = self.x
        xs = x[:n + 64].copy()
        w = self.w
        tg = self.targets
        tkey = None
        if tg is not None:
            i0, T, k = tg
            m_t = min(len(T), n - i0)
            if m_t > 0:
                # led, not thrown: a link is taken at most `lead_max` mm per step, so contacts always have a say
                dx = k * (T[:m_t] - x[i0:i0 + m_t])
                ln = np.linalg.norm(dx, axis=1)
                dx *= np.minimum(1.0, self.lead_max / np.maximum(ln, 1e-12))[:, None]
                x[i0:i0 + m_t] += dx
            tkey = T.tobytes()
        gi = np.fromiter(self.grips.keys(), np.int64, len(self.grips))
        gp = np.array([self.grips[i] for i in gi], float).reshape(-1, 3)
        wsave = w[gi].copy() if len(gi) else None
        if len(gi):
            w[gi] = 0.0
        f = self.feed
        e = n - 1
        wend = w[e]
        if f is not None:
            # the supply end sits on the feed line and is held like a brake: it gives yarn only when the last
            # link is stretched past `tension`, and takes slack back at `pull` per iteration
            t = float(np.clip((x[e] - f["S"]) @ f["dir"], -0.6 * self.d, 0.6 * self.d))
            x[e] = f["S"] + f["dir"] * t
            w[e] = 0.0
        m = rope.build_pairs(x, n, self.r, self.skip, 0.6, self.live, self.pairs)
        has_hook = self.H is not None
        H = self.H if has_hook else np.zeros(12); H0 = self.H0 if has_hook else np.zeros(12)
        args = (self.cones, self.cones0, len(self.cones), self.cone_mu, H, H0, has_hook)
        if f is not None:
            tau = f.get("tension", 0.03); pull = f.get("pull", 0.03)
            for _ in range(self.iters):
                rope.solve(x, xs, w, n, self.d, self.r, self.pairs, m, *args, 1, self.soft, self.core, self.bend,
                           self.mu_yarn, self.mu_hook, gi, gp, len(gi), self.squeeze, self.rest2, self.rest3, self.kshape, self.lead)
                k0 = max(0, e - 400)
                ex = np.linalg.norm(x[k0 + 1:e + 1] - x[k0:e], axis=1) - self.d     # stretch of the last links
                st = float(ex[-1])
                if st > tau:
                    # everything taut behind the brake gives at once: sum the excess back to the first slack link
                    slack = np.where(ex[::-1] <= tau)[0]
                    m_t = len(ex) if len(slack) == 0 else int(slack[0])
                    t -= float(np.sum(ex[len(ex) - m_t:] - tau))
                    t = max(t, -3.4 * self.d)
                elif st < 0.5 * tau:
                    t += min(pull, 0.5 * tau - st)
                x[e] = f["S"] + f["dir"] * t
                if t > 0.5 * self.d and n > 8:            # slack taken up: this link is back in the supply
                    w[e] = wend
                    n -= 1; self.n = n; e = n - 1; t -= self.d
                    wend = w[e]; w[e] = 0.0
                    x[e] = f["S"] + f["dir"] * t
                    self.len_fed -= self.d
                while t < -0.5 * self.d:                  # yarn paid out: new links come from the supply
                    w[e] = 1.0
                    t += self.d
                    x[n] = f["S"] + f["dir"] * t
                    xs[n] = x[n]
                    self.live[n] = True
                    n += 1; self.n = n; e = n - 1
                    wend = 1.0; w[e] = 0.0
                    self.len_fed += self.d
            w[e] = wend
        else:
            rope.solve(x, xs, w, n, self.d, self.r, self.pairs, m, *args, self.iters, self.soft, self.core, self.bend,
                       self.mu_yarn, self.mu_hook, gi, gp, len(gi), self.squeeze, self.rest2, self.rest3, self.kshape, self.lead)
        if len(gi):
            w[gi] = wsave
        # static friction. A link that would move less than `stick` stays; when nothing drives the yarn (hook,
        # fingers, grips and supply all stood still this step) the threshold is `stick_rest`, so a strained yarn
        # holds its shape instead of creeping.
        drive = (None if self.H is None else self.H.tobytes(), self.cones.tobytes(), gp.tobytes(),
                 None if f is None else f["S"].tobytes(), self.n, tkey)
        thr = self.stick_rest if drive == self._drive else self.stick
        self._drive = drive
        k0 = min(self.n, len(xs))
        dx = x[:k0] - xs[:k0]
        small = np.einsum('ij,ij->i', dx, dx) < thr * thr
        x[:k0][small] = xs[:k0][small]
        k = min(n, len(xs))
        self.moved = float(np.abs(x[:k] - xs[:k]).max()) if k else 0.0
        self.set_shape(self.yld)
        self.cones0 = self.cones
        self.H0 = self.H

    def measure(self):
        has_hook = self.H is not None
        return rope.measure(self.x, self.n, self.d, self.r, self.skip, self.cones, len(self.cones),
                            self.H if has_hook else np.zeros(12), has_hook, self.live)
