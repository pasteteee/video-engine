"""Round 1 over the magic ring: a starting chain and single crochets, made the way they are made by hand.

The yarn is links with contacts (sim.py). What is new here is who moves it: every loop is led by the thing that
holds it. A loop in the throat follows the throat, a loop on the shaft follows the shaft, a loop that has been
worked off lies down into the shape of the finished stitch (guide.py) as the hook draws the next loop through it,
and finished work is held by the fingers. Yarn that nothing holds - the strand to the yarn hand, the tail - is
free. So the yarn only moves when the hook, the fingers or the yarn hand move.
"""
from __future__ import annotations

import numpy as np

from . import rope
from .guide import Path, Ring, catmull, in_throat, on_shaft, on_strand
from .moves import Hook, blend, ease, unit
from .sim import World
from .stage import Stage

AXIS = unit((0.45, 0.0, 0.85))            # hook: tip -> handle
UP = np.array([0.0, 1.0, 0.0])
SIDE = np.cross(AXIS, UP)                 # to the crocheter's left and a little forward
SH = 12.5                                 # where the working loop rides on the shaft (mm from the tip)
GAP = 3.4                                 # distance between two loops on the shaft
DEPTH = 14.0                              # how far the hook goes through the ring
INSET = 1.8                               # how far past the middle of the stitch the hook goes under the ring
FILLET = 5.2                              # radius of the strand's bend over the yarn finger (finger + yarn)
HW = 7.0                                  # height of the hook above the top edge while it works over it


def smooth(t):
    t = float(np.clip(t, 0.0, 1.0))
    return t * t * (3 - 2 * t)


def on_line(pts, lengths):
    """Points along the polyline `pts` at the given distances from its start (the last piece runs on)."""
    pts = np.asarray(pts, float)
    seg = np.linalg.norm(np.diff(pts, axis=0), axis=1)
    cum = np.concatenate([[0.0], np.cumsum(seg)])
    out = []
    for t in lengths:
        t = float(min(t, cum[-1]))
        k = int(min(np.searchsorted(cum, t, side="right") - 1, len(seg) - 1))
        out.append(pts[k] + (pts[k + 1] - pts[k]) * ((t - cum[k]) / max(seg[k], 1e-9)))
    return np.array(out)


class RingWork(Stage):
    def __init__(self, R=12.0, a=8.6, fps=30, sub=6, strength=0.55):
        self.rg = Ring(R, a)
        rg = self.rg
        w = World()
        self.g = 0
        rg.phi0 = self.phi_for(0)
        d = w.d
        # the yarn as it lies before the first stitch: tail, once round, crossing behind the tail, off to the hand
        wc = rg.hole(0) - 7.5
        ww = np.linspace(wc, wc + 2 * np.pi * R, 90)
        fr = (ww - wc) / (2 * np.pi * R)
        ring = np.array([rg.W(q, 0.0, 1.6 * (1 - smooth(f / 0.06)) - 3.1 * smooth((f - 0.9) / 0.1)) for q, f in zip(ww, fr)])
        t1 = ring[0]
        tan = unit(ring[1] - ring[0])
        rad = unit(np.array([t1[0], t1[1], 0.0]))
        # the tail: a short end that leaves the ring outwards and to the front
        tail = [t1 - tan * 3.0 + rad * 9.0 + np.array([0.0, 0.0, 7.0]), t1 - tan * 2.6 + rad * 4.5 + np.array([0.0, 0.0, 4.2])]
        S0 = np.array([-12.0, R + 24.0, -12.0])
        self.F = np.array([-82.0, -24.0, -192.0])     # the ball of yarn, far outside the picture
        w.lay(np.vstack([catmull(np.vstack([tail, ring]), per=0.3), [S0]]))
        n = w.n
        x = w.x[:n]
        iE = int(np.argmin(np.linalg.norm(x[20:] - ring[-1], axis=1))) + 20
        w.feed = None
        self.S = x[n - 1].copy()            # the yarn hand
        w.mu_yarn = 0.05; w.mu_hook = 0.03
        w.lead_max = 1.5
        w.core = 0.74                       # yarn squeezes to three quarters where loops are drawn tight
        w.kshape = 0.0                      # led yarn takes the shape it is led into
        hook = Hook((14, R + 12, 30), AXIS, UP)
        super().__init__(w, hook, fps=fps, sub=sub)
        self.E = iE                         # last link the fingers hold; the led yarn starts here
        self.k = strength
        self.slide = 3.0                    # how far along its path a link is led in one step (mm)
        self.window = 14.0                  # ... and how far along the path it is looked for
        self.goal = None
        self.far = 2.5
        self.fab = {}                       # link -> (radius, angle - phi0, z): finished work, turned by the fingers
        for i in range(iE + 1):
            self._hold(i)
        self.p = dict(open=0.0, has0=False, lift0=1.0, s0=1.0, x0=SH, n1=False, b1=0.0, lift1=0.0, s1=0.0, x1=SH,
                      n2=False, b2=0.0, lift2=0.0, s2=0.0, x2=SH, d2=0.0, c1=0.0, m1=0.0)
        self.len1 = None; self.len2 = None
        self.info = dict(iB=iE, ring_r=R, log=[])
        self._fabric()
        self._lead()
        for _ in range(30):
            w.step()

    # ------------------------------------------------------------------------------------------------ fabric
    def phi_for(self, g):
        """The fingers turn the work so that the place of stitch g is at the top."""
        return np.pi / 2 - self.rg.hole(g) / self.rg.R

    def _hold(self, i):
        p = self.w.x[i]
        self.fab[i] = (float(np.hypot(p[0], p[1])), float(np.arctan2(p[1], p[0]) - self.rg.phi0), float(p[2]))

    def _fabric(self):
        ph = self.rg.phi0
        g = self.w.grips
        for i, (rho, al, z) in self.fab.items():
            g[i] = np.array([rho * np.cos(ph + al), rho * np.sin(ph + al), z])

    # ------------------------------------------------------------------------------------------- the led yarn
    def _live(self, fin, lift, s, x, slack=0.0, flip=False, drawn=1.0, drape=True):
        """A loop on its way: in the throat (lift 0..1 raises it to the mouth), onto the shaft (s 0..1), along the
        shaft to x; once x passes the head it is worked off and lies down as `fin`. Until the loop has been drawn
        (drawn 0..1) its second leg does not come back to the work: it still runs on to the yarn hand."""
        hk = self.hook
        bi, bo = fin[0], fin[-1]
        stems = [fin[1], fin[7]]
        if flip and drape:
            # the hook is down in front of the work: the legs of the working loop drape over the top edge
            low = self._low(hk.tip + hk.axis * x)
            if low > 0.0:
                for k in (0, 1):
                    q = stems[k]
                    rad = float(np.hypot(q[0], q[1])); ph = float(np.arctan2(q[1], q[0]))
                    edge = np.array([(self.rg.R + 9.4) * np.cos(ph), (self.rg.R + 9.4) * np.sin(ph), 5.6 - 2.6 * k])
                    stems[k] = q * (1 - low) + edge * low
        A = in_throat(hk, bi, bo, lift, flip, stems)
        if drawn < 1.0:
            out = A[6] + unit(self.S - A[6]) * 3.0
            t = smooth(drawn)
            A0 = in_throat(hk, bi, out, lift, flip, (stems[0], None))
            A = A0 * (1 - t) + A * t
        if s <= 0.0:
            return A
        B = on_shaft(hk, x, bi, bo, self.w.r, slack, flip, stems)
        C = A * (1 - s) + B * s
        e = smooth((-1.0 - x) / 4.0)             # it lies down only once it is past the tip
        return C * (1 - e) + fin * e

    def _over(self, L, fin, x):
        """The working loop while the hook is down in front of the work: its legs come up through the top loop
        of the stitch before, so on their way down to the hook they go over that loop's front strand. Two more
        points on each leg carry them round it."""
        rg = self.rg; g = self.g
        if getattr(self, "_front_g", None) != g:
            X = catmull(np.array(rg.top(g - 2)), per=0.2)
            self._front = X[X[:, 2] > 2.5]
            self._front_g = g
        F = self._front
        h = rg.hole(g - 1)
        L = L.copy()
        out = []
        for k, (i, j, dw) in enumerate(((1, 2, -0.6), (7, 6, 0.8))):
            # how steeply the leg rises from the work to the hook: only a leg that leans forward lies on the strand
            v = L[j] - fin[i]
            th = np.degrees(np.arctan2(float(np.hypot(L[j][0], L[j][1]) - np.hypot(fin[i][0], fin[i][1])), float(v[2])))
            low = smooth((62.0 - th) / 24.0)
            L[i] = L[i] * (1 - low) + fin[i] * low
            wk = rg.top(g - 1)[i][0] + dw
            f = F[np.argmin(np.abs(F[:, 0] - wk))]
            q1 = rg.W(wk, f[1] + 2.1, f[2] - 2.1)
            q2 = rg.W(wk, f[1] + 2.1, f[2] + 2.1)
            a = L[i] + (L[j] - L[i]) / 3.0
            b = L[i] + (L[j] - L[i]) * 2.0 / 3.0
            out.append((a * (1 - low) + q1 * low, b * (1 - low) + q2 * low))
        return np.vstack([L[:2], out[0][0], out[0][1], L[2:7], out[1][1], out[1][0], L[7:]])

    def _low(self, p):
        """0 while the point p of the hook is above the top edge of the work, 1 when it is down at the ring."""
        return smooth((self.rg.Ht + 3.0 - (float(np.hypot(p[0], p[1])) - self.rg.R)) / 8.0)

    def way_out(self, g):
        """Where the yarn leaves the last finished stitch (g - 1) on its way to the yarn hand: out under the
        back of the leg loop, clear of it. The next stitch takes it from here down the back."""
        w, u, o = self.rg.pre(g)[0]
        return self.rg.W(w + 0.2, u + 0.3, o - 2.2)

    def ctrl(self):
        w = self.w; rg = self.rg; p = self.p; g = self.g
        P = [w.x[self.E].copy()]
        S = self.S
        if p["has0"]:
            T0 = rg.Wn(rg.top(g - 1))
            L0 = self._live(T0, p["lift0"], p["s0"], p["x0"], p["open"], True, drape=g < 2)
            if g >= 2:
                L0 = self._over(L0, T0, p["x0"])
            P += list(L0[1:])
        post = rg.Wn(rg.post(g))
        pre = rg.Wn(rg.pre(g))
        if p["has0"]:
            b = smooth(p["b1"]) if p["n1"] else 0.0
            P.append(self.way_out(g) * (1 - b) + pre[0] * b); pre = pre[1:]
        if p["m1"] > 0.0 and not p["n1"]:
            # the yarn hand has laid the strand over the hook, across the mouth of the throat
            M = self.mouth()
            on = P[-1] + unit(S - P[-1]) * float(np.linalg.norm(M - P[-1]))
            P.append(on * (1 - smooth(p["m1"])) + M * smooth(p["m1"]))
        if p["n1"]:
            loop = self._live(rg.Wn(rg.leg(g)), p["lift1"], p["s1"], p["x1"], p["open"])
            seg = np.vstack([pre, loop, post[:1]])
            t = smooth((p["c1"] - 0.2) / 0.5)
            if t < 1.0:
                # the throat is still behind the ring: the yarn it has caught is a plain bend, down the back to
                # the throat and off to the hand. Only as the hook carries it to the front does it bend under
                # the ring strand, and the two legs of the loop appear.
                k = len(pre)
                st_ = seg.copy()
                a, b = loop[2], loop[6]
                st_[k] = pre[-1] + (a - pre[-1]) / 3.0
                st_[k + 1] = pre[-1] + (a - pre[-1]) * 2.0 / 3.0
                u = unit(S - b)
                for q in (1, 2, 3):
                    st_[k + 6 + q] = b + u * 2.0 * q
                seg = st_ * (1 - t) + seg * t
            b = smooth(p["b1"])
            if b < 1.0:
                seg = on_line([P[-1], self.M1, S], self.len1) * (1 - b) + seg * b
            P += list(seg)
        if p["n2"]:
            loop = self._live(rg.Wn(rg.top(g)), p["lift2"], p["s2"], p["x2"], 0.0, True, p["d2"])
            t = smooth(p["d2"])
            out = loop[-1] + unit(S - loop[-1]) * 2.5
            seg = np.vstack([post[1:], loop, [out * (1 - t) + self.way_out(g + 1) * t]])
            b = smooth(p["b2"])
            if b < 1.0:
                seg = on_strand(P[-1], S, self.len2) * (1 - b) + seg * b
            P += list(seg)
        return np.array(P)

    def mouth(self):
        """Just above the mouth of the throat: where a strand laid over the hook lies before it drops in."""
        return self.hook.world(np.array([rope.SLOT_MX + 0.3, rope.SLOT_MY + 1.0, 0.0]))

    def exit_point(self):
        return self.ctrl()[-1]

    def _lead(self):
        """Tell every link past the fingers where it is led: along the loops, then straight to the yarn hand.
        A link that is not where it should be is not pulled straight there (that could be through other yarn):
        it is led along the path, a little at a time, the way yarn slides through a stitch.
        The hand keeps the strand taut: it lets out exactly the yarn the loops take and takes back what they
        give, so links enter and leave the scene at the hand and nowhere else."""
        w = self.w
        C = self.ctrl()
        S = self.S
        self.last = C[-1]                                 # where the strand leaves the work for the hand
        dvec = S - C[-1]
        dn = float(np.linalg.norm(dvec))
        u = dvec / dn if dn > 1e-6 else np.array([0.0, 1.0, 0.0])
        if len(C) >= 2:
            path = Path(C)
            X = path.X; L = path.length
        else:
            X = C[-1][None]; L = 0.0
        # ... straight on to the yarn hand, over its finger (a round bend) and away to the ball
        f = self.F - S
        df = float(np.linalg.norm(f)); f = f / df
        c = float(np.clip(-(u @ f), -0.999, 0.999))          # the strand lies round the finger: a fillet
        rho = min(FILLET / max(np.sqrt((1 - c) / (1 + c)), 0.35), 0.45 * dn)
        k = max(2, int(np.ceil((dn - rho) / 0.4)))
        straight = C[-1][None] + u[None] * (np.arange(1, k + 1) / k * (dn - rho))[:, None]
        tt = np.linspace(0.0, 1.0, 12)[1:, None]
        a_, b_ = S - u * rho, S + f * rho
        bend = (1 - tt) ** 2 * a_ + 2 * tt * (1 - tt) * S + tt ** 2 * b_
        kf = max(2, int(np.ceil((df - rho) / 0.4)))
        X = np.vstack([X, straight, bend, b_[None] + f[None] * (np.arange(1, kf + 1) / kf * (df - rho))[:, None]])
        sx = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(X, axis=0), axis=1))])
        m = max(2, int(sx[-1] / w.d))                     # links past the fingers
        want = np.arange(1, m + 1) * w.d
        have = min(m, w.n - self.E - 1)                   # links that are already there
        goal = np.stack([np.interp(want, sx, X[:, c]) for c in range(3)], 1)
        T = goal.copy()
        if have > 0:
            # a link that is far from its place and away from the hook slides there along the path
            cur = w.x[self.E + 1:self.E + 1 + have]
            far = np.linalg.norm(cur - goal[:have], axis=1) > self.far
            q = cur - self.hook.tip
            lx = q @ self.hook.axis
            far &= (np.linalg.norm(q - np.outer(lx, self.hook.axis), axis=1) > 7.0) | (lx < -3.0)
            idx = np.where(far)[0]
            if len(idx):
                D = np.linalg.norm(cur[idx, None] - X[None], axis=2)
                D[np.abs(sx[None] - want[idx, None]) > self.window] = 1e9
                at = sx[np.argmin(D, axis=1)]
                ok = D.min(axis=1) < 1e8
                go = at + np.clip(want[idx] - at, -self.slide, self.slide)
                Ts = np.stack([np.interp(go, sx, X[:, c]) for c in range(3)], 1)
                T[idx[ok]] = Ts[ok]
        self.goal = goal
        n_new = self.E + 1 + m
        w.grips.pop(w.n - 1, None)
        while w.n < n_new:                                # yarn comes off the hand
            w.x[w.n] = T[w.n - self.E - 1]
            w.live[w.n] = True
            w.squeeze[w.n] = 0.0
            w.n += 1
        w.n = n_new                                       # (or goes back to it)
        w.grips[w.n - 1] = self.goal[-1]
        w.targets = (self.E + 1, T[:-1], self.k)

    def run(self, frames, hook=None, feed=None, phi0=None, pivot=None, **params):
        """Move the hook, the yarn hand, the work and the loops to their next places over `frames` frames."""
        w = self.w
        h0 = self.hook.copy()
        f0 = self.S.copy()
        p0 = {k: self.p[k] for k in params}
        ph0 = self.rg.phi0
        total = max(1, frames * self.sub)
        for k in range(total):
            s = ease((k + 1) / total)
            if hook is not None:
                self.hook = blend(h0, hook, s, pivot)
            w.set_hook(self.hook.H())
            if feed is not None:
                self.S = f0 * (1 - s) + np.asarray(feed, float) * s
            for key, v in params.items():
                self.p[key] = p0[key] * (1 - s) + v * s
            if phi0 is not None:
                self.rg.phi0 = ph0 * (1 - s) + phi0 * s
                self._fabric()
            self._lead()
            w.step()
            if (k + 1) % self.sub == 0 and self.record:
                self.snap()

    def snap(self):
        super().snap()
        self.frames[-1].update(S=self.S.copy(), C=self.last.copy(), E=self.E, phi0=self.rg.phi0, g=self.g)

    def rest(self, frames):
        self.run(frames)

    def lag(self):
        """How far the worst link is from where it is led (mm)."""
        m = min(len(self.goal), self.w.n - self.E - 1)
        return float(np.linalg.norm(self.w.x[self.E + 1:self.E + 1 + m] - self.goal[:m], axis=1).max())

    def calm(self, tol=1.0, most=20):
        """Hold everything still until the yarn has finished sliding to where it was led."""
        for _ in range(most):
            if self.lag() < tol:
                break
            self.run(1)

    # ------------------------------------------------------------------------------------------------ poses
    def work_pose(self, g):
        """Hook in front of the top edge, throat up, the working loop on its shaft over the top of stitch g - 1."""
        rg = self.rg
        wq = rg.ptop(g - 1) + 1.5 if g > 0 else rg.hole(0)
        return Hook((0, 0, 0), AXIS, UP).placed((SH, 0, 0), rg.W(wq, rg.Ht + HW, 2.6))

    def _x_over(self, hook, wq):
        """Where on the shaft of `hook` a loop sits when it stays over the place wq of the top edge (in front
        of the work when the hook is down at the ring)."""
        rg = self.rg
        low = self._low(hook.tip + hook.axis * SH)
        return float(max(SH, (rg.W(wq, rg.Ht + HW, 2.6 + 4.5 * low) - hook.tip) @ hook.axis))

    # ---------------------------------------------------------------------------------------------- a stitch
    def stitch(self, say=lambda *_: None):
        """One stitch into the ring: with a loop on the hook it is a single crochet; the very first one (no loop
        yet) is the starting loop and its chain."""
        rg = self.rg; w = self.w; g = self.g; p = self.p
        # the hook goes in a little further on than the middle of the stitch: on its way out it leans towards
        # the stitch before, and the first leg of the loop needs room between them
        Hc = rg.W(rg.hole(g) + INSET, -(rg.r + rope.HOOK_R + 0.5), 0.0)
        has0 = p["has0"]
        w0 = rg.ptop(g - 1) + 1.5
        flat = Hook((0, 0, 0), AXIS, UP)

        # 1. in front of the place, then under the ring. The throat is turned away from the working loop, whose
        # legs then ride over the smooth back of the head and not over the mouth.
        self.label = "insert" if has0 else "start"
        turned = Hook((0, 0, 0), AXIS, unit(SIDE - UP))
        pre = turned.placed((0, 0, 0), Hc + AXIS * 4.0)
        through = flat.placed((DEPTH, 0, 0), Hc)
        if has0:
            # the tip is behind the work: it comes back to the front over the top edge, then goes down in front
            # of the ring. Straight down it would go through the stitch before.
            above = turned.placed((0, 0, 0), pre.tip + UP * 18.0)
            self.run(8, hook=above, x0=self._x_over(above, w0))
            self.run(8, hook=pre, x0=self._x_over(pre, w0))
        else:
            self.run(14, hook=pre)
        say("ready")
        kw = dict(x0=self._x_over(through, w0)) if has0 else {}
        self.run(10, hook=turned.placed((DEPTH, 0, 0), Hc), **kw)
        # behind the ring the throat turns up, and the yarn hand lays the strand over the hook, across the mouth
        # of the throat, and holds it down behind the ring on the far side of the hook
        self.run(5, hook=through)
        S1 = np.array([Hc[0] - 13.0, rg.R - 3.0, -17.0])
        self.run(8, feed=S1, m1=1.0); say("in")

        # 2. yarn over: the strand drops into the throat
        C = self.ctrl()
        ex = C[-2] if len(C) > 1 else w.x[self.E].copy()
        self.label = "yarn over"
        self.M1 = self.mouth()
        Lm = float(np.linalg.norm(self.M1 - ex))
        n = 12 if has0 else 13
        self.len1 = np.maximum(Lm + (np.arange(n) - (n - 6)) * 1.1, 0.25 * (np.arange(n) + 1))
        p["n1"] = True; p["b1"] = 0.0; p["lift1"] = 0.0; p["s1"] = 0.0
        self.run(8, hook=through.placed((0, 0, 0), through.tip + UP * 1.2 + AXIS * 2.5), b1=1.0); say("yo")

        # 3. pull up a loop: back through the ring, up to the working place, the loop moves onto the shaft
        self.label = "pull up"
        out = flat.placed((rope.SLOT_BX, 0, 0), Hc + AXIS * 6.0)
        kw = dict(x0=self._x_over(out, w0)) if has0 else {}
        self.run(12, hook=out, c1=1.0, **kw); say("pulled")
        wp = flat.placed((SH, 0, 0), rg.W(rg.hole(g) + 0.3, rg.Ht + HW, 2.6))
        S2 = rg.W(rg.hole(g) + 4.0, 26.0, -14.0)
        mid = flat.placed((rope.SLOT_BX, 0, 0), rg.W(rg.hole(g) + 0.3, rg.Ht + HW, 2.6))
        kw = dict(x0=self._x_over(mid, w0) + 1.0) if has0 else {}
        self.run(10, hook=mid, feed=S2, **kw); say("up")        # the loop rides up in the throat ...
        self.run(5, lift1=1.0)                                  # ... comes out of it ...
        kw = dict(x0=SH + GAP) if has0 else {}
        self.run(8, hook=wp, s1=1.0, x1=SH, **kw); say("two loops" if has0 else "loop")    # ... onto the shaft

        # 4. yarn over. The hook, throat up, waits just behind the strand; the yarn hand brings the strand from
        # the front over the hook to the back, and the hook draws back so that it drops into the throat.
        self.label = "yarn over 2"
        root = self.exit_point()
        lat = float((root - wp.world((SH, 0, 0))) @ SIDE)
        yp = wp.placed((0, 0, 0), wp.tip + SIDE * (lat - 4.8))
        self.run(8, hook=yp, feed=root + SIDE * 4.0 + UP * 30.0); say("turned")
        K = yp.world(np.array([rope.SLOT_MX + 0.9, rope.SLOT_MY + 1.7, 0.0]))
        Lm = float(np.linalg.norm(K - root))
        self.len2 = np.maximum(Lm + (np.arange(12) - 6) * 1.1, 0.25 * (np.arange(12) + 1))
        p["n2"] = True; p["b2"] = 0.0; p["lift2"] = 1.0; p["s2"] = 0.0; p["d2"] = 0.0
        S3 = K + unit(-SIDE * 1.0 + UP * 0.7 - AXIS * 0.6) * 24.0
        self.run(12, feed=S3, b2=1.0); say("yo 2")
        kw = dict(x1=SH - 4.2, open=2.0, lift2=0.0)
        if has0:
            kw["x0"] = SH + GAP - 4.2
        caught = yp.placed((0, 0, 0), yp.tip + AXIS * 4.2)
        self.run(8, hook=caught, **kw); say("caught")

        # 5. draw through: the loops slide over the head and lie down as the stitch; the hook comes back over it
        # the loops stay where they are; the hook draws back out of them, and they close as the head leaves
        self.label = "pull through"
        back = SH - 4.2 + 5.5 + (GAP if has0 else 0.0)
        off = caught.placed((0, 0, 0), caught.tip + AXIS * back + UP * 2.0)
        kw = dict(x1=SH - 4.2 - back, d2=1.0)
        if has0:
            kw["x0"] = -5.5
        self.run(22, hook=off, **kw); say("through")
        hover = flat.placed((rope.SLOT_BX, 0, 0), rg.W(rg.ptop(g) + 0.5, rg.Ht + HW + 2.0, 1.5))
        self.run(8, hook=hover, feed=rg.W(rg.hole(g) + 4.0, 26.0, -14.0), open=0.0)
        self.calm(); say("settled")

        # 6. the stitch is finished: the fingers take it, the work turns, the new loop goes onto the shaft
        self.label = "done"
        nxt = self.phi_for(g + 1)
        self.finish()
        ph = rg.phi0; rg.phi0 = nxt
        wp2 = self.work_pose(self.g)
        S4 = rg.W(rg.hole(self.g) + 4.0, 26.0, -14.0)
        rg.phi0 = ph
        mid = flat.placed((rope.SLOT_BX, 0, 0), wp2.world((SH, 0, 0)))
        self.run(10, hook=mid, phi0=nxt, feed=S4)
        self.run(5, lift0=1.0)
        self.run(8, hook=wp2, s0=1.0); say("rest")

    def finish(self):
        """Hand the finished stitch to the fingers: everything up to the loop that is still in the throat. That
        loop is the working loop of the next stitch."""
        w = self.w; p = self.p
        C = self.ctrl()
        head = Path(C[:len(C) - 9])                    # up to the first point of the new loop
        m = int(head.length / w.d)
        for i in range(self.E + 1, self.E + m + 1):
            self._hold(i)
        self.E = self.E + m
        self._fabric()
        self.g += 1
        p.update(open=0.0, has0=True, lift0=0.0, s0=0.0, x0=SH, n1=False, n2=False, b1=0.0, b2=0.0, lift1=0.0, s1=0.0, x1=SH,
                 lift2=0.0, s2=0.0, x2=SH, d2=0.0, c1=0.0, m1=0.0)
