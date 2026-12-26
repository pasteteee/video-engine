"""Many strands in balance: stretch, bending, contact and soft anchors.  No strand ever passes another, because a step that
brings two of them closer than a part of their thickness is not taken."""
from __future__ import annotations

import math

import numpy as np
from numba import njit

K1, K3 = 6.0, 60.0                      # contact: soft at first touch and quickly hard, as in stitches.yarn


@njit(cache=True)
def pairs(X, link, real, reach, skip, most):
    """Pairs of links (the first one real) that may touch, from a grid over the middles of the links."""
    n = len(X)
    mid = np.empty((n, 3))
    half = 0.0
    for i in range(n - 1):
        if link[i]:
            d = 0.0
            for k in range(3):
                mid[i, k] = 0.5 * (X[i, k] + X[i + 1, k])
                d += (X[i + 1, k] - X[i, k]) ** 2
            half = max(half, 0.5 * math.sqrt(d))
    c = reach + 2 * half
    lo = np.full(3, 1e9)
    hi = np.full(3, -1e9)
    for i in range(n - 1):
        if link[i]:
            for k in range(3):
                lo[k] = min(lo[k], mid[i, k]); hi[k] = max(hi[k], mid[i, k])
    g = np.empty(3, np.int64)
    for k in range(3):
        g[k] = int((hi[k] - lo[k]) / c) + 1
    cell = np.full(n, -1, np.int64)
    start = np.zeros(g[0] * g[1] * g[2] + 1, np.int64)
    for i in range(n - 1):
        if link[i]:
            a, b, d = int((mid[i, 0] - lo[0]) / c), int((mid[i, 1] - lo[1]) / c), int((mid[i, 2] - lo[2]) / c)
            cell[i] = (a * g[1] + b) * g[2] + d
            start[cell[i] + 1] += 1
    for i in range(len(start) - 1):
        start[i + 1] += start[i]
    fill = start.copy()
    item = np.empty(n, np.int64)
    for i in range(n - 1):
        if link[i]:
            item[fill[cell[i]]] = i
            fill[cell[i]] += 1
    out = np.empty((most, 2), np.int32)
    m = 0
    for i in range(n - 1):
        if not link[i] or not real[i]:
            continue
        a0, a1, a2 = int((mid[i, 0] - lo[0]) / c), int((mid[i, 1] - lo[1]) / c), int((mid[i, 2] - lo[2]) / c)
        for x in range(max(0, a0 - 1), min(g[0], a0 + 2)):
            for y in range(max(0, a1 - 1), min(g[1], a1 + 2)):
                for z in range(max(0, a2 - 1), min(g[2], a2 + 2)):
                    q = (x * g[1] + y) * g[2] + z
                    for e in range(start[q], start[q + 1]):
                        j = item[e]
                        if real[j] and j <= i:                      # two real links: once
                            continue
                        if abs(i - j) < skip:                       # neighbours along the same strand
                            same = True
                            for k in range(min(i, j), max(i, j)):
                                if not link[k]:
                                    same = False
                                    break
                            if same:
                                continue
                        d = 0.0
                        for k in range(3):
                            d += (mid[i, k] - mid[j, k]) ** 2
                        if d < c * c and m < most:
                            out[m, 0] = i; out[m, 1] = j
                            m += 1
    return out[:m].copy()


@njit(cache=True)
def energy(X, base, link, real, rest, pr, r, ks, kb, stop, tight, G, hold, anchor, ka, kc=1.0):
    """X: nodes with their periodic copies, base: the free node that each of them is, G: gradient of the free nodes.
    Returns the energy and the smallest distance between two strands; 1e30 if it is below stop * 2 r."""
    G[:] = 0.0
    E, low, n, reach = 0.0, 1e9, len(X), 2 * r
    for i in range(n - 1):
        if not (link[i] and real[i]):
            continue
        a, b, h = base[i], base[i + 1], rest[i]
        dx, dy, dz = X[i + 1, 0] - X[i, 0], X[i + 1, 1] - X[i, 1], X[i + 1, 2] - X[i, 2]
        L = math.sqrt(dx * dx + dy * dy + dz * dz) + 1e-12
        s = L / h - 1
        E += 0.5 * ks * s * s * h
        f = ks * s / L
        G[a, 0] -= f * dx; G[a, 1] -= f * dy; G[a, 2] -= f * dz
        G[b, 0] += f * dx; G[b, 1] += f * dy; G[b, 2] += f * dz
        if i + 2 < n and link[i + 1]:                                       # bending
            c, k = base[i + 2], kb / (h * h * h)
            ex = X[i, 0] - 2 * X[i + 1, 0] + X[i + 2, 0]
            ey = X[i, 1] - 2 * X[i + 1, 1] + X[i + 2, 1]
            ez = X[i, 2] - 2 * X[i + 1, 2] + X[i + 2, 2]
            E += 0.5 * k * (ex * ex + ey * ey + ez * ez)
            G[a, 0] += k * ex; G[a, 1] += k * ey; G[a, 2] += k * ez
            G[c, 0] += k * ex; G[c, 1] += k * ey; G[c, 2] += k * ez
            G[b, 0] -= 2 * k * ex; G[b, 1] -= 2 * k * ey; G[b, 2] -= 2 * k * ez
        if tight > 0:                                                       # no bend is tighter than this radius
            m = int(round(2 * tight / h))
            ok = i + m < n
            if ok:
                for q in range(i, i + m):
                    if not link[q]:
                        ok = False
                        break
            if ok:
                least = 2 * tight * math.sin(m * h / (2 * tight)) * 1.03
                j = i + m
                dx, dy, dz = X[j, 0] - X[i, 0], X[j, 1] - X[i, 1], X[j, 2] - X[i, 2]
                L = math.sqrt(dx * dx + dy * dy + dz * dz) + 1e-12
                if L < least:
                    q = least - L
                    E += kc * (K1 * q * q * 0.5 + K3 * q**4 * 0.25)
                    f = -kc * (K1 * q + K3 * q**3) / L
                    b = base[j]
                    G[a, 0] -= f * dx; G[a, 1] -= f * dy; G[a, 2] -= f * dz
                    G[b, 0] += f * dx; G[b, 1] += f * dy; G[b, 2] += f * dz
    for e in range(len(pr)):                                                # contact of two links
        i, j = pr[e, 0], pr[e, 1]
        r0, r1, r2 = X[i, 0] - X[j, 0], X[i, 1] - X[j, 1], X[i, 2] - X[j, 2]
        u0, u1, u2 = X[i + 1, 0] - X[i, 0], X[i + 1, 1] - X[i, 1], X[i + 1, 2] - X[i, 2]
        v0, v1, v2 = X[j + 1, 0] - X[j, 0], X[j + 1, 1] - X[j, 1], X[j + 1, 2] - X[j, 2]
        A = u0 * u0 + u1 * u1 + u2 * u2 + 1e-12
        C = v0 * v0 + v1 * v1 + v2 * v2 + 1e-12
        F = v0 * r0 + v1 * r1 + v2 * r2
        D = u0 * r0 + u1 * r1 + u2 * r2
        B = u0 * v0 + u1 * v1 + u2 * v2
        den = A * C - B * B
        s = min(1.0, max(0.0, (B * F - D * C) / den)) if den > 1e-9 * A * C else 0.0
        t = (B * s + F) / C
        if t < 0:
            t = 0.0
            s = min(1.0, max(0.0, -D / A))
        elif t > 1:
            t = 1.0
            s = min(1.0, max(0.0, (B - D) / A))
        w0, w1, w2 = r0 + s * u0 - t * v0, r1 + s * u1 - t * v1, r2 + s * u2 - t * v2
        d = math.sqrt(w0 * w0 + w1 * w1 + w2 * w2) + 1e-12
        low = min(low, d)
        if d >= reach:
            continue
        if d < stop * reach:
            return 1e30, low
        k = 0.5 * (rest[i] + rest[j]) * kc * (1.0 if real[j] else 0.5)
        q = reach - d
        E += k * (K1 * q * q * 0.5 + K3 * q**4 * 0.25)
        f = -k * (K1 * q + K3 * q**3) / d
        a, b, c, g = base[i], base[i + 1], base[j], base[j + 1]
        for k in range(3):
            w = f * (w0 if k == 0 else w1 if k == 1 else w2)
            G[a, k] += (1 - s) * w; G[b, k] += s * w; G[c, k] -= (1 - t) * w; G[g, k] -= t * w
    if ka > 0:
        for i in range(len(G)):
            for k in range(3):
                q = X[i, k] - anchor[i, k]
                E += 0.5 * ka * hold[i] * q * q
                G[i, k] += ka * hold[i] * q
    return E, low


class Web:
    """x: free nodes, link[i]: node i is joined to the next one, h: length of the links (one number, or one per node).
    shifts: two steps of a lattice, if x is one period of an endless fabric whose yarn runs on into the next period.
    ka, anchor, hold: soft springs to a place, and the share of them that every node feels; frozen: nodes that stay."""

    def __init__(self, x, link, h, shifts=None, r=0.92, ks=300.0, kb=4.0, tight=0.95, stop=0.5, ka=0.0, anchor=None, hold=None,
                 frozen=None):
        self.x, self.n, self.own_link, self.h, self.shifts = np.array(x, float), len(x), np.asarray(link, bool), h, shifts
        self.r, self.ks, self.kb, self.tight, self.stop, self.ka, self.kc = r, ks, kb, tight, stop, ka, 1.0
        self.anchor = self.x.copy() if anchor is None else anchor
        self.hold = np.ones(self.n) if hold is None else hold
        self.frozen = np.zeros(self.n, bool) if frozen is None else frozen
        self.layout()

    def layout(self):
        """Nodes with their copies; to be called again after `h` or `shifts` have changed."""
        n = self.n
        if self.shifts is None:
            self.base, self.step, self.link, self.real = np.arange(n), np.zeros((n, 3)), self.own_link, np.ones(n, bool)
        else:                                                               # rows of periods, each row one strand
            rows, along = (-2, -1, 0, 1, 2), range(-4, 5)
            places = [(i, j) for j in rows for i in along]
            self.base = np.tile(np.arange(n), len(places))
            self.step = np.repeat([i * self.shifts[0] + j * self.shifts[1] for i, j in places], n, axis=0)
            self.real = np.repeat([p == (0, 0) for p in places], n)
            self.link = np.ones(len(self.base), bool)
            self.link[len(along) * n - 1::len(along) * n] = False
        self.rest = np.full(len(self.base), self.h) if np.isscalar(self.h) else np.asarray(self.h)[self.base]

    def solve(self, turns=2000, most=0.08, tol=2e-3, memory=12, margin=0.6):
        """Down to the balance (L-BFGS); no node goes further than `most` in one turn."""
        n, x = self.n, self.x

        def spread(x):
            return x[self.base] + self.step

        def neighbours(x):
            skip = max(2, int(math.ceil(3.25 * self.r / np.median(self.rest))))
            self.pr = pairs(spread(x), self.link, self.real, 2 * self.r + margin, skip, 400 * len(self.base))
            self.at = x.copy()

        def value(x):
            if np.abs(x - self.at).max() > margin / 4:
                neighbours(x)
            G = np.zeros((n, 3))
            E, self.low = energy(spread(x), self.base, self.link, self.real, self.rest, self.pr, self.r, self.ks, self.kb,
                                 self.stop, self.tight, G, self.hold, self.anchor, self.ka, self.kc)
            G[self.frozen] = 0
            return E, G
        neighbours(x)
        E, G = value(x)
        if E > 1e29:
            raise ValueError(f'the web starts with an overlap: {self.low:.3f}')
        S, Y = [], []
        for turn in range(turns):
            d, share = -G, []
            for s, y in zip(S[::-1], Y[::-1]):
                share.append((s * d).sum() / (s * y).sum())
                d = d - share[-1] * y
            d = d * ((S[-1] * Y[-1]).sum() / (Y[-1] * Y[-1]).sum()) if S else d * 0.002
            for s, y, a in zip(S, Y, share[::-1]):
                d = d + (a - (y * d).sum() / (s * y).sum()) * s
            if (d * G).sum() >= 0:
                d, S, Y = -G * 0.002, [], []
            t = min(1.0, most / np.linalg.norm(d, axis=1).max())
            for _ in range(30):
                x1 = x + t * d
                E1, G1 = value(x1)
                if E1 <= E + 1e-4 * t * (d * G).sum() + 1e-12:
                    break
                t *= 0.4
            else:
                if not S:
                    break
                S, Y = [], []
                continue
            s, y = x1 - x, G1 - G
            if (s * y).sum() > 1e-12:
                S.append(s)
                Y.append(y)
            if len(S) > memory:
                S.pop(0)
                Y.pop(0)
            x, E, G = x1, E1, G1
            if np.abs(G).max() < tol:
                break
        self.x, self.E, self.turns, self.force = x, E, turn, np.abs(G).max()
        return self
