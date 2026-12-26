"""A piece of fabric with one working yarn, and the hook that moves it in small steps.

As in `stitches.yarn` nothing moves by itself: after every step of the hook the yarn settles where its energy is least, and
friction holds it there.  Finished stitches are fabric (w = 1): they only give way a little where something presses on them."""
from __future__ import annotations

import math

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import reverse_cuthill_mckee
from scipy.spatial import cKDTree

from ..stitches.yarn import PARAMS, tangents
from .forces import carry, energy, farthest, hook_gaps, neighbours, slip, solve_band, yarn_gaps
from .hook import ROD, blend, travel

# the yarn of the lesson; ksf, softer: finished yarn stretches more easily, and is allowed to
YARN = dict(PARAMS, h=1.0, mu=0.15, mul=0.75, ksf=60.0, softer=2.5)
SKIN = 0.8                              # how far the yarn may move (both sides together) before its neighbours are listed again
FAR = 30.0                              # fabric further away from the hole than this is not touched
WORKING = 0.999                         # nodes with a smaller share w are working yarn
PER_NODE = ('x', 'anchor', 'home', 'rest', 'fill', 'w', 'rad_home')


class Fabric:
    """x: nodes of the finished yarn, then of the working yarn up to where the strand hangs free; w: their shares; i0: first
    node of the working yarn; rad: radius of the finished yarn; S: the hand; Q: the hook; center: the hole that is worked;
    down: where the weight pulls; seat, finger: how the hand holds the loops on the hook (see `forces`)."""

    def __init__(self, x, w, i0, rad, S, Q, center, down, seat, ka=0.05):
        self.p, self.ka0, self.i0 = dict(YARN), ka, int(i0)
        p, r, h, tight = self.p, self.p['r'], self.p['h'], self.p['tight']
        self.x, self.home, self.anchor = (np.array(x, float) for _ in range(3))
        self.w, self.rad_home = np.array(w, float), np.array(rad, float)
        self.rest = np.r_[np.linalg.norm(np.diff(self.x, axis=0), axis=1), h]
        self.S, self.Q, self.center, self.down = (np.array(v, float) for v in (S, Q, center, down))
        self.seat, self.finger = np.array(seat, float), np.array([11.5, 0.0, 0.0, 0.0])
        self.fill = np.where(self.w > 0.5, ROD, 0.0)                    # for finished yarn the hook has no throat
        self.fc, self.near, self.before = np.zeros((len(x), 2)), np.ones(len(x)), self.x
        self.drag = self.last_drag = 0.0
        self.m = int(round(2 * tight / h))
        self.reach = 2 * tight * math.sin(self.m * h / (2 * tight)) * 1.03
        self.ex = int(math.ceil(3.25 * r / h))                          # so many neighbours along the yarn do not touch
        self.most, self.why, self.went, self.H, self.end = p.get('most', 0.15), '', None, None, self.i0
        self.shares()
        self.select()
        self.settle_friction()

    def state(self):
        return {k: v.copy() if isinstance(v, np.ndarray) else v for k, v in self.__dict__.items() if k not in ('H', 'g')}

    def restore(self, state):
        for k, v in state.items():
            setattr(self, k, v.copy() if isinstance(v, np.ndarray) else v)
        self.H = None
        self.select()
        self.settle_friction()

    # ---- what follows from the shares w
    def shares(self):
        c = np.zeros((len(self.x), 3))
        c[1:-1] = self.home[:-2] - 2 * self.home[1:-1] + self.home[2:]
        self.bend0, self.ka = c * self.w[:, None], self.ka0 * self.w
        self.rad = self.p['r'] * (1 - self.w) + self.rad_home * self.w

    def select(self):
        """Live are all nodes of the working yarn, and the fabric near them, near the hook or out of its place.  They are
        numbered so that neighbours come close together: then the matrix is a narrow band."""
        x, n, live = self.x, len(self.x), self.w < WORKING
        fab = np.nonzero(~live)[0]
        if len(fab):
            go = ((x[fab] - self.home[fab]) ** 2).sum(1) > 0.1**2
            near = np.abs(x[fab] - self.center).max(1) < FAR
            q, hit = fab[near], np.zeros(len(fab), bool)
            if len(q):
                gap = hook_gaps(x[q], 0, len(q), self.Q, np.full(len(q), ROD)) - self.rad[q]
                k = x[live]
                k = k[np.abs(k - self.center).max(1) < FAR]
                if len(k):
                    gap = np.minimum(gap, np.sqrt(((x[q][:, None] - k[None]) ** 2).sum(2).min(1)) - self.rad[q] - self.p['r'])
                hit[near] = gap < 0.9
            b = np.zeros(n, bool)
            b[fab[go | hit]] = True
            for s in (1, 2):
                live[:-s] |= b[s:]
                live[s:] |= b[:-s]
            live |= b
            rest = (self.w >= WORKING) & ~live
            x[rest] = self.home[rest]
        live[0] = live[1] = False
        self.live = L = np.nonzero(live)[0]
        self.at, k = np.full(n, -1, np.int64), len(L)
        T = cKDTree(x[L]).query_pairs(3.2, output_type='ndarray')
        T = T[np.linalg.norm(x[L[T[:, 0]]] - x[L[T[:, 1]]], axis=1) < 0.75 + self.rad[L[T[:, 0]]] + self.rad[L[T[:, 1]]]]
        q = np.nonzero(np.diff(L) == 1)[0]
        a, b = np.r_[T[:, 0], q], np.r_[T[:, 1], q + 1]
        graph = coo_matrix((np.ones(2 * len(a)), (np.r_[a, b], np.r_[b, a])), shape=(k, k)).tocsr()
        self.at[L[reverse_cuthill_mckee(graph, symmetric_mode=True)]] = np.arange(k)
        a, m, c = self.at >= 0, self.m, np.zeros(n, bool)
        c[1:-1] = a[:-2] | a[1:-1] | a[2:]
        self.Lk, self.Ct = np.nonzero(a[:-1] | a[1:])[0], np.nonzero(c)[0]              # links and corners that can move
        k = np.nonzero(a[:-m] | a[m:])[0]
        self.Tg = k[np.minimum(self.w[k], self.w[k + m]) < WORKING]
        lo, hi = x[L].min(0) - 4, x[L].max(0) + 4
        self.J = np.nonzero(np.all((x > lo) & (x < hi), axis=1)[:-1])[0]                # links that they can touch
        self.listed, self.clear = None, 10**6

    def _list(self, x):
        self.ptr, self.nb, b = neighbours(x, self.at, self.live, self.J, self.rad, self.ex, self.p['h'], self.m, SKIN)
        self.listed, z = x, 3 * len(self.live)
        if self.H is None or self.H.shape[0] != z or self.H.shape[1] < b:
            self.H, self.g, self.clear = np.zeros((z, b + 30)), np.zeros(z), b + 30

    # ---- one step
    def step(self, Q1):
        """The hook goes to the pose Q1, in as many parts as the yarn needs.  False: it cannot, and `why` says why."""
        self.select()
        self.settle_friction()
        Q0, done, share = self.Q.copy(), 0.0, 1.0
        while done < 1.0 - 1e-9:
            f = min(1.0, done + share)
            Qa, Qb = self.Q, blend(Q0, Q1, f)
            if not self._settle(Qa, Qb):
                self.Q = Qa
                share *= 0.5
                if share < 1 / 256:
                    return False
                continue
            L = self.Lk
            e = np.linalg.norm(self.x[L + 1] - self.x[L], axis=1) / self.rest[L]
            e = (e - 1) / np.where(self.w[L] > 0.5, self.p['softer'], 1.0)
            e[L >= len(self.x) - 4] = 0                                 # the end that the hand has just given
            if e.max() > self.most:
                self.why = f'stretched by {e.max():.0%} at node {L[np.argmax(e)] - self.i0}'
                return False
            slip(self.x, self.anchor, self.live, self.tg, self.p['delta'])
            done, share = f, min(1.0, share * 1.6)
        self._feed()
        return True

    def _settle(self, Qa, Qb):
        x0, way = self.x, travel(Qa, Qb)
        limit = max(self.p['vmax'] * way, 0.05)
        self.Q = Qb
        guesses = [carry(x0, self.live, Qa, Qb, self.rad, self.fill), x0]
        if self.went is not None and len(self.went[0]) <= len(x0) and self.went[1] > 0:     # most yarn goes on as it went
            v, L = np.zeros_like(x0), self.live[self.live < len(self.went[0])]
            v[L] = self.went[0][L] * min(2.0, way / self.went[1])
            guesses.insert(0, x0 + v)
        for guess in guesses:
            if self._energy(guess) > 1e29:
                continue
            self.x, self.before, self.drag = guess, x0, self.last_drag
            ok = self.solve()
            while ok and self._ran(x0) > limit and self.drag < 20.0:
                self.drag, self.x = max(0.01, 3.0 * self.drag), guess
                ok = self.solve()
            if ok:
                slow = self._ran(x0) > 0.6 * limit
                self.last_drag = self.drag if slow else self.drag / 3.0 if self.drag > 0.004 else 0.0
                self.drag, self.went = 0.0, (self.x - x0, way)
                return True
            self.last_drag = self.drag = 0.0
            self.x = x0
        self.why = 'overlap'
        return False

    def _ran(self, x0):
        """The longest way of the yarn, across itself, near the work."""
        L = self.live
        d, t = self.x[L] - x0[L], self.tg[L]
        d = d - (d * t).sum(1, keepdims=True) * t
        return (np.linalg.norm(d, axis=1) * self.near[L]).max()

    def _energy(self, x, want=False):
        if self.listed is None or farthest(x, self.listed, self.live) > 0.5 * SKIN:
            self._list(x)
        p = self.p
        E, wide = energy(x, self.rest, self.bend0, self.w, self.home, self.ka, self.at, self.live, self.Lk, self.Ct, self.Tg,
                         self.ptr, self.nb, self.m, self.reach, self.ex, self.Q, self.S, self.down, self.i0, self.anchor,
                         self.fc, self.tg, self.fill, self.rad, self.seat, self.finger, self.before, self.near, self.drag,
                         self.clear, p['r'], p['h'], p['weight'], p['ks'], p['ksf'], p['kb'], p['kc'], p['kh'], p['delta'],
                         p['T'], self.H, self.g, want)
        if want:
            self.clear, self.wide = self.H.shape[1] if E > 1e29 else wide + 1, wide
        return E

    def solve(self, tol=8e-3, turns=40):
        """Newton's method down to the balance.  False: something overlaps."""
        order = self.at[self.live]
        for _ in range(turns):
            E = self._energy(self.x, True)
            if E > 1e29:
                return False
            H, g = self.H, self.g
            for more in (1e-6, 2e-2, 2.0, 50.0):
                H[:, 0] += more
                dx, info = solve_band(H, g, self.wide)
                if info == 0:
                    break
            dx = dx.reshape(-1, 3)
            big, slope = np.abs(dx).max(), float(g @ dx.ravel())
            s = min(1.0, 0.35 / big)
            for _ in range(24):
                y = self.x.copy()
                y[self.live] += s * dx[order]
                if self._energy(y) <= E + 1e-4 * s * slope + 1e-10:
                    break
                s *= 0.5
            else:
                return True
            self.x = y
            if s * big < tol:
                return True
        return True

    # ---- between the steps
    def settle_friction(self):
        """Friction for the next step, from how hard the yarn is pressed now."""
        x, p, I = self.x, self.p, np.nonzero(self.w < WORKING)[0]
        d, N = np.empty(len(I)), np.empty(len(I))
        yarn_gaps(x, I, self.J, self.rad, self.ex, d, N, p['h'])
        touch = d < 2.05 * p['r']
        touch |= hook_gaps(x, I[0], I[-1] + 1, self.Q, np.zeros(len(x)))[I - I[0]] < 1.05 * p['r']
        self.touching = I[touch]
        self.end = int(I[touch].max()) if touch.any() else self.i0      # further on the strand hangs free
        N *= 1 - self.w[I]
        base = p['fc'] * p['h'] * np.clip((self.end - I) * p['h'] / 4.0, 0, 1) * (1 - self.w[I])
        self.fc[:] = 0
        self.fc[I, 0], self.fc[I, 1], self.tg = base + p['mu'] * N, base + p['mul'] * N, tangents(x)
        past = (np.arange(len(x)) - self.end) * p['h']
        self.near = np.maximum(np.clip(1.0 - (past - 5.0) / 8.0, 0.0, 1.0),
                               np.clip((22.0 - np.linalg.norm(x - self.center, axis=1)) / 8.0, 0.0, 1.0))

    def _feed(self):
        """The hand gives yarn, or takes it back: the solved part always ends `supply` before the hand."""
        h, far, n = self.p['h'], self.p['supply'], len(self.x)
        while np.linalg.norm(self.x[-1] - self.S) > far + h:
            u = self.S - self.x[-1]
            q = self.x[-1] + u / np.linalg.norm(u) * h
            for k, v in zip(PER_NODE, (q, q, q, h, 0.0, 0.0, self.p['r'])):
                setattr(self, k, np.concatenate([getattr(self, k), [v]]))
        while np.linalg.norm(self.x[-1] - self.S) < far and len(self.x) > self.i0 + 20:
            for k in PER_NODE:
                setattr(self, k, getattr(self, k)[:-1])
        if len(self.x) != n:
            self.fc = np.zeros((len(self.x), 2))
            self.shares()
            self.select()
            self.settle_friction()

    def gaps(self):
        """The smallest distances: working yarn to yarn, to the hook, and fabric to the hook."""
        I = np.nonzero(self.w < WORKING)[0]
        d, N = np.empty(len(I)), np.empty(len(I))
        yarn_gaps(self.x, I, self.J, self.rad, self.ex, d, N, 1.0)
        hook = hook_gaps(self.x, 0, len(self.x), self.Q, self.fill)
        return d.min(), hook[I[0]:I[-1] + 1].min(), hook[self.w > WORKING].min()
