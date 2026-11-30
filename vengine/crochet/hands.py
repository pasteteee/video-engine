"""Hands: a jointed rig of rounded cones (the renderer blends them into skin). They are not simulated: the fingers
are placed, like the hook, and the yarn collides with them.

A hand has a wrist frame (origin, x towards the fingers, y out of the back of the hand) and joint angles: every
finger spreads and bends at the knuckle and bends at its two further joints; the thumb swings at its base and bends
at two joints. Fingertips are put on targets by solving for the joint angles, never by stretching the bones.
All lengths are millimetres.
"""
from __future__ import annotations

import numpy as np
from scipy.optimize import least_squares

SKIN = (0.74, 0.45, 0.38)

# name: (knuckle position (along, lateral towards the thumb), bone lengths, radii at the four joints)
FINGERS = {
    "index": ((90.0, 27.0), (41.0, 24.0, 19.0), (9.2, 8.2, 7.4, 6.6)),
    "middle": ((94.0, 8.0), (45.0, 27.0, 20.0), (9.4, 8.4, 7.6, 6.8)),
    "ring": ((88.0, -11.0), (42.0, 26.0, 19.0), (8.9, 7.9, 7.2, 6.4)),
    "pinky": ((77.0, -28.0), (33.0, 19.0, 17.0), (7.8, 6.9, 6.3, 5.7)),
}
THUMB = ((24.0, 31.0), (44.0, 33.0, 26.0), (13.0, 10.6, 9.2, 8.0))


def _unit(v):
    v = np.asarray(v, float)
    return v / max(float(np.linalg.norm(v)), 1e-12)


def sd_cones(pts, prims):
    """Distance from every point (m, 3) to every rounded cone (c, 8: a, b, ra, rb): (m, c)."""
    a = prims[None, :, 0:3]; b = prims[None, :, 3:6]; ra = prims[None, :, 6]; rb = prims[None, :, 7]
    ba = b - a
    l2 = np.sum(ba * ba, -1)
    rr = ra - rb
    a2 = l2 - rr * rr
    il2 = 1.0 / l2
    pa = pts[:, None, :] - a
    y = np.sum(pa * ba, -1)
    z = y - l2
    q = pa * l2[..., None] - ba * y[..., None]
    x2 = np.sum(q * q, -1)
    y2 = y * y * l2
    z2 = z * z * l2
    k = np.sign(rr) * rr * rr * x2
    d_b = np.sqrt(x2 + z2) * il2 - rb
    d_a = np.sqrt(x2 + y2) * il2 - ra
    d_m = (np.sqrt(np.maximum(x2 * a2 * il2, 0.0)) + y * rr) * il2 - ra
    return np.where(np.sign(z) * a2 * z2 > k, d_b, np.where(np.sign(y) * a2 * y2 < k, d_a, d_m))


class Hand:
    def __init__(self, left=True, scale=1.0):
        self.s = 1.0 if left else -1.0          # which way the thumb is
        self.k = float(scale)
        self.o = np.zeros(3)
        self.ex = np.array([1.0, 0.0, 0.0]); self.ey = np.array([0.0, 1.0, 0.0])
        # spread, knuckle bend, middle-joint bend (the last joint follows the middle one)
        self.ang = {n: np.array([0.0, 0.3, 0.4]) for n in FINGERS}
        self.thumb = np.array([0.9, 0.5, 0.2, 0.3])        # swing out, swing to the palm side, two bends

    # ---------------------------------------------------------------------------------------------- frame
    def place(self, origin, x, y):
        self.o = np.asarray(origin, float)
        self.ex = _unit(x)
        y = np.asarray(y, float)
        self.ey = _unit(y - self.ex * (y @ self.ex))
        return self

    @property
    def ez(self):
        return np.cross(self.ex, self.ey) * self.s          # towards the thumb

    def at(self, along, lateral, up=0.0):
        return self.o + (self.ex * along + self.ez * lateral + self.ey * up) * self.k

    # --------------------------------------------------------------------------------------------- fingers
    def finger(self, name, ang=None):
        """Joint positions of a finger: knuckle, middle joint, last joint, tip. Also the back direction of the
        last bone (for the nail)."""
        (al, lat), L, _ = FINGERS[name]
        a, t1, t2 = self.ang[name] if ang is None else ang
        t3 = 0.65 * t2
        d = np.cos(a) * self.ex + np.sin(a) * self.ez
        p = [self.at(al, lat)]
        th = 0.0
        for ln, t in zip(L, (t1, t2, t3)):
            th += t
            p.append(p[-1] + (np.cos(th) * d - np.sin(th) * self.ey) * ln * self.k)
        back = np.sin(th) * d + np.cos(th) * self.ey
        return np.array(p), back

    def thumb_chain(self, ang=None):
        (al, lat), L, _ = THUMB
        ph, ps, f1, f2 = self.thumb if ang is None else ang
        d = np.cos(ps) * (np.cos(ph) * self.ex + np.sin(ph) * self.ez) - np.sin(ps) * self.ey
        n = -self.ez * 0.55 - self.ey * 0.55 + self.ex * 0.35      # the thumb bends across the palm
        n = _unit(n - d * (n @ d))
        p = [self.at(al, lat, -4.0)]
        th = 0.0
        for ln, t in zip(L, (0.0, f1, f2)):
            th += t
            p.append(p[-1] + (np.cos(th) * d + np.sin(th) * n) * ln * self.k)
        back = -np.sin(th) * d + np.cos(th) * n
        return np.array(p), -back

    def tip(self, name):
        return (self.thumb_chain()[0] if name == "thumb" else self.finger(name)[0])[-1]

    def pad(self, name, where="pad"):
        """A place on the last bone of a finger: the middle of its pad (what touches the thing it holds), its
        back (where a strand lies over it), its side towards the thumb, or the tip."""
        if name == "thumb":
            p, back = self.thumb_chain(); r = THUMB[2][3]
        else:
            p, back = self.finger(name); r = FINGERS[name][2][3]
        if where == "tip":
            return p[-1]
        c = 0.35 * p[-2] + 0.65 * p[-1]
        if where == "centre":
            return c
        if where == "pad":
            return c - back * r * self.k
        if where == "back":
            return c + back * r * self.k
        side = _unit(np.cross(p[-1] - p[-2], back)) * self.s
        return c + side * r * self.k * (1.0 if where == "side" else -1.0)

    # ---------------------------------------------------------------------------------------------- solve
    LIM = (np.array([-0.35, -0.35, 0.0]), np.array([0.35, 1.6, 1.75]))
    TLIM = (np.array([0.1, -0.3, -0.2, -0.2]), np.array([1.5, 1.4, 1.1, 1.3]))

    def fit(self, targets, wrist=True, w_pos=0.04, w_rot=6.0, w_ang=0.25, home=None, w_face=4.0, avoid=None):
        """Put places of the fingers on targets: {finger: (point, where[, {"facing": v, "across": [v, ..]}])}.
        The named fingers bend; if `wrist`, the
        whole hand may also shift and turn a little from `home` (origin, x, y; default: where it is now).
        avoid: (points, clearance, weight): yarn the skin must stay clear of (centres; clearance from them).
        Returns the worst miss (mm)."""
        names = list(targets)
        o0, x0, y0 = (self.o.copy(), self.ex.copy(), self.ey.copy()) if home is None else \
            (np.asarray(home[0], float), _unit(home[1]), _unit(home[2]))
        a0 = [self.thumb.copy() if n == "thumb" else self.ang[n].copy() for n in names]
        lo = [self.TLIM[0] if n == "thumb" else self.LIM[0] for n in names]
        hi = [self.TLIM[1] if n == "thumb" else self.LIM[1] for n in names]
        v0 = np.concatenate(a0); vlo = np.concatenate(lo); vhi = np.concatenate(hi)
        nw = 6 if wrist else 0

        def put(v):
            if wrist:
                t, r = v[:3], v[3:6]
                th = float(np.linalg.norm(r))
                if th > 1e-9:
                    k = r / th
                    rot = lambda q: q * np.cos(th) + np.cross(k, q) * np.sin(th) + k * (k @ q) * (1 - np.cos(th))
                else:
                    rot = lambda q: q
                self.o = o0 + t; self.ex = rot(x0); self.ey = rot(y0)
            j = nw
            for n, a in zip(names, a0):
                if n == "thumb":
                    self.thumb = v[j:j + len(a)].copy()
                else:
                    self.ang[n] = v[j:j + len(a)].copy()
                j += len(a)

        wt = [float(targets[n][2].get("w", 1.0)) if len(targets[n]) > 2 else 1.0 for n in names]

        def miss():
            return [self.pad(n, targets[n][1]) - np.asarray(targets[n][0], float) for n in names]

        def turn():
            out = []
            for n in names:
                if len(targets[n]) < 3:
                    continue
                p, back = self.thumb_chain() if n == "thumb" else self.finger(n)
                want = targets[n][2]
                if "facing" in want:               # the pad looks this way
                    out.append((-back - _unit(want["facing"])) * w_face)
                if "across" in want:               # the last two bones lie across these directions
                    for b in (_unit(p[-1] - p[-2]), _unit(p[-2] - p[-3])):
                        out.append(np.array([b @ _unit(v) for v in want["across"]]) * w_face * want.get("wa", 1.0))
            return out

        def res(v):
            put(v)
            out = [m * k for m, k in zip(miss(), wt)] + turn()
            if avoid is not None and len(avoid[0]):
                d = sd_cones(np.asarray(avoid[0], float), self.prims(forearm=0.0)[0]).min(axis=1)
                out.append(np.maximum(0.0, avoid[1] - d) * avoid[2])
            if wrist:
                out += [v[:3] * w_pos, v[3:6] * w_rot]
            out.append((v[nw:] - v0) * w_ang)
            return np.concatenate(out)

        w0 = getattr(self, "_wr", None) if (wrist and home is not None) else None
        start = np.concatenate([np.zeros(nw) if w0 is None else w0, np.clip(v0, vlo + 1e-3, vhi - 1e-3)])
        b = (np.concatenate([np.full(nw, -np.inf), vlo]), np.concatenate([np.full(nw, np.inf), vhi]))
        sol = least_squares(res, start, bounds=b, xtol=1e-5, ftol=1e-7, max_nfev=60)
        put(sol.x)
        if wrist and home is not None:
            self._wr = sol.x[:6].copy()            # the next frame starts from here: the hand does not jump
        return float(max(np.linalg.norm(m) * (k >= 1.0) for m, k in zip(miss(), wt)))

    # ---------------------------------------------------------------------------------------------- shape
    def prims(self, color=SKIN, forearm=150.0):
        """Rounded cones (a, b, ra, rb) and their attributes (colour, nail flag, nail direction)."""
        k = self.k
        P = []; A = []

        def add(a, b, ra, rb, nail=None):
            P.append(np.concatenate([a, b, [ra * k, rb * k]]))
            A.append(np.concatenate([color, [0.0, 0.0, 0.0, 0.0] if nail is None else np.concatenate([[1.0], nail])]))

        # palm: a bone to every knuckle, flesh between the bones, the ball of the thumb, the heel of the hand
        # and the web between thumb and forefinger
        K = list(FINGERS.values())
        for (al, lat), _, R in K:
            add(self.at(10.0, lat * 0.60, -1.0), self.at(al, lat), 12.5, R[0] + 1.2)
        for ((a0, l0), _, R0), ((a1, l1), _, R1) in zip(K[:-1], K[1:]):
            add(self.at(14.0, (l0 + l1) * 0.30, -2.0), self.at(0.5 * (a0 + a1) - 9.0, 0.5 * (l0 + l1), -2.5), 12.0, 8.6)
        tp, _ = self.thumb_chain()
        add(self.at(8.0, 13.0, -6.0), 0.3 * self.at(30.0, 22.0, -9.0) + 0.7 * tp[1], 15.0, 11.5)   # the ball of the thumb
        add(self.at(10.0, -18.0, -4.0), self.at(56.0, -26.0, -4.0), 13.5, 11.0)
        add(self.at(THUMB[0][0] + 8.0, THUMB[0][1], -5.0), self.at(FINGERS["index"][0][0] - 12.0, FINGERS["index"][0][1] + 1.0, -3.0),
            9.0, 7.5)
        if forearm > 0:
            add(self.at(-forearm, 9.0, 1.0), self.at(2.0, 8.0, -1.0), 20.0, 13.5)
            add(self.at(-forearm, -9.0, 1.0), self.at(2.0, -9.0, -1.0), 20.0, 13.0)
        cuts = [0, len(P)]                          # the palm is one piece of skin, every finger is its own
        for name, (_, _, R) in FINGERS.items():
            p, back = self.finger(name)
            for j in range(3):
                add(p[j], p[j + 1], R[j], R[j + 1], back if j == 2 else None)
            for j in (1, 2):                        # the joints are a little thicker than the bones between them
                add(p[j], p[j] + 0.5 * _unit(p[j + 1] - p[j]), R[j] * 1.03, R[j] * 1.03)
            cuts.append(len(P))
        p, back = self.thumb_chain()
        R = THUMB[2]
        for j in range(3):
            add(p[j], p[j + 1], R[j], R[j + 1], back if j == 2 else None)
        add(p[1], p[1] + 0.5 * _unit(p[2] - p[1]), R[1] * 1.03, R[1] * 1.03)
        add(p[2], p[2] + 0.5 * _unit(p[3] - p[2]), R[2] * 1.03, R[2] * 1.03)
        cuts.append(len(P))
        self.cuts = cuts
        return np.array(P), np.array(A)

    def copy(self):
        h = Hand(self.s > 0, self.k)
        h.o = self.o.copy(); h.ex = self.ex.copy(); h.ey = self.ey.copy()
        h.ang = {n: a.copy() for n, a in self.ang.items()}
        h.thumb = self.thumb.copy()
        if hasattr(self, "_wr"):
            h._wr = self._wr.copy()
        return h


def scene(hands):
    """prims, pattr and groups of several hands for the renderer and the collision cones."""
    P = []; A = []; G = []
    n = 0
    for h in hands:
        p, a = h.prims()
        P.append(p); A.append(a); G.extend([n + c0, n + c1] for c0, c1 in zip(h.cuts[:-1], h.cuts[1:])); n += len(p)
    if not P:
        return np.zeros((0, 8)), np.zeros((0, 7)), np.zeros((0, 2), int)
    return np.vstack(P), np.vstack(A), np.array(G)
