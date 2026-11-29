"""The crocheter's two hands: the right one holds the hook, the left one holds the work and tensions the yarn.

What a real crocheter does (amigurumi, right-handed), and what this rig copies:

* Hook hand, knife grip (default): the hand lies over the hook, palm down.  The handle runs under the palm with its
  end against the heel of the hand; the index finger lies along the top of the shaft with its pad on the thumb rest;
  the thumb presses the flat from the side; middle, ring and little fingers curl round the handle.  The fingers barely
  move: a stitch is made by the wrist and forearm pushing the hook along its own axis (insert, pull back) and by the
  thumb and index finger rolling it a little (yarn over turns the throat towards the yarn).  The hand rolls with the
  hook only about a third of the way; the rest is the hook turning between the finger pads.
  Pencil grip (`grip='pencil'`): the hook is held like a pen, the shaft lying in the crook between thumb and index
  finger, the end pointing up past the knuckles, thumb and index pads pinching the thumb rest, the middle finger under
  the shaft as a support.
* Yarn hand: thumb and middle finger pinch the work just behind the stitch being made (the thumb outside, the middle
  finger inside the opening), so the piece does not turn while the hook goes in.  The index finger is raised; the yarn
  runs from the hook up over its tip, back along its top, down between index and middle finger, and once round the
  little finger, which (with the ring finger) closes on it to give the drag.  The index finger lifts to take up the
  slack as the hook pulls a loop up and dips a little towards the hook as it catches the yarn (yarn over).
* Yarn: under that drag the strand between the hook and the index finger is nearly straight (a tensioned thread);
  slack, when the hook comes closer to the finger than the strand's rest length, shows as a shallow catenary sag
  (approximated by a parabola, sag = sqrt(3 d (L - d) / 8) for a strand of length L over a span d).  Where it goes over
  a finger it wraps the finger's surface.

All lengths are millimetres, like the yarn spec.  The hands are capsules for the renderer (ident 7, skin).
"""
from __future__ import annotations

import math

import numpy as np

from .hook import HookRig, _gauss, _smoothstep, _unit, stitch_move

SKIN = (0.86, 0.62, 0.50)        # light warm skin; the renderer adds the reddish scatter in the shade
NAIL = (0.93, 0.74, 0.68)
CREASE = (0.74, 0.50, 0.41)     # the fine lines over the knuckles

# an adult hand (about the 50th percentile), right hand, local frame: +y along the fingers, +z the back of the hand,
# +x from the thumb side to the little finger.  Wrist centre at the origin.
MCP = {'index': (-26.0, 92.0, 2.0), 'middle': (-7.0, 96.0, 3.0), 'ring': (11.0, 91.0, 2.0), 'little': (27.0, 82.0, 0.0)}
SEG = {'index': (40.0, 23.0, 18.0), 'middle': (44.0, 27.0, 19.0), 'ring': (41.0, 26.0, 19.0),
       'little': (32.0, 19.0, 17.0), 'thumb': (44.0, 31.0, 25.0)}
RAD = {'index': (8.6, 7.8, 7.0), 'middle': (8.9, 8.1, 7.2), 'ring': (8.4, 7.6, 6.9), 'little': (7.6, 6.9, 6.3),
       'thumb': (11.5, 9.6, 8.6)}
CMC = (-22.0, 22.0, -8.0)        # where the thumb's metacarpal starts, low on the thumb side of the palm


def _chain(base, target, lengths, start, ratio=(1.0, 0.75)):
    """Joint points of a finger reaching `target` from `base`.

    The first bone leaves the knuckle along `start` turned by the knuckle angle a; the next two joints bend by c and
    ratio[1] * c (a finger's middle joint bends most, the last one follows it: the tendons couple them).  a and c are
    solved so the tip lands on the target, within the joints' range; out of reach it comes as close as it can."""
    from scipy.optimize import least_squares
    base = np.asarray(base, float)
    L = np.asarray(lengths, float)
    if isinstance(target, dict):                      # a pose by angles: {'a': knuckle, 'c': curl, 'spread': radians}
        e1 = _unit(np.asarray(start, float))
        sp = float(target.get('spread', 0.0))
        e1 = _unit(e1 * math.cos(sp) + np.cross([0.0, 0.0, 1.0], e1) * math.sin(sp))
        e2 = _unit(np.cross(e1, np.cross([0.0, 0.0, -1.0], e1)) if 'bend' not in target else target['bend'])
        a, c = float(target['a']), float(target['c'])
        dj = float(target['d']) if 'd' in target else ratio[1] * c      # the last joint, given or coupled
        th = [a, a + ratio[0] * c, a + ratio[0] * c + dj]
        pts = [base]
        p = base.copy()
        for l, t in zip(L, th):
            p = p + l * (math.cos(t) * e1 + math.sin(t) * e2)
            pts.append(p)
        return np.array(pts)
    target = np.asarray(target, float)
    v = target - base
    e1 = _unit(np.asarray(start, float))
    w = v - e1 * float(np.dot(v, e1))
    e2 = _unit(w) if np.linalg.norm(w) > 1e-6 else _unit(np.cross(e1, [1.0, 0.0, 0.0]))
    tx, ty = float(np.dot(v, e1)), float(np.dot(v, e2))
    r = ratio

    def ang(x):
        a, c = x
        return np.array([a, a + r[0] * c, a + r[0] * c + r[1] * c])

    def res(x):
        th = ang(x)
        return [(L * np.cos(th)).sum() - tx, (L * np.sin(th)).sum() - ty, 0.05 * L.mean() * x[0] * 0.2]

    sol = least_squares(res, [0.3, 0.6], bounds=([-0.35, 0.0], [1.6, 1.95]))
    th = ang(sol.x)
    pts = [base]
    p = base.copy()
    for l, t in zip(L, th):
        p = p + l * (math.cos(t) * e1 + math.sin(t) * e2)
        pts.append(p)
    return np.array(pts)


def _frame(a, b):
    """Orthonormal 3x3 (rows) from a main direction a and a second one b (made perpendicular to a)."""
    a = _unit(a)
    b = _unit(b - a * float(np.dot(a, b)))
    return np.array([a, b, np.cross(a, b)])


class Hand:
    """One hand posed by fingertip targets in its own local frame (see the module constants), then placed rigidly."""

    def __init__(self, tips, left=False, starts=None):
        self.left = left
        st = {'index': (-0.08, 1.0, 0.0), 'middle': (0.0, 1.0, 0.0), 'ring': (0.06, 1.0, 0.0), 'little': (0.14, 1.0, 0.0),
              'thumb': (-0.62, 0.5, -0.6)}
        st.update(starts or {})
        self.j = {}
        for f in ('index', 'middle', 'ring', 'little', 'thumb'):
            self.j[f] = _chain(MCP[f] if f != 'thumb' else CMC, tips[f], SEG[f], st[f])

    def local_rows(self):
        """Capsules in the right-hand local frame: (a, b, radius, colour 0 skin / 1 nail, blend group).

        Blend groups (the renderer melts capsules of one group together and each finger into the palm): 0 palm and
        forearm, 1 thumb, 2-5 index to little, 6 nails, 7 skin creases (colour 2)."""
        grp = {'thumb': 1, 'index': 2, 'middle': 3, 'ring': 4, 'little': 5}
        rows = []
        for f, pts in self.j.items():
            rr = RAD[f] + (RAD[f][2] * 0.9,)
            bendn = np.cross(pts[1] - pts[0], pts[2] - pts[1])
            for i in range(3):
                # each bone as four short capsules: it tapers from joint to joint and is a little slimmer in the
                # middle of the phalanx than at its joints, so the finger reads as three bones, not one tube
                for q in range(4):
                    u0, u1 = q / 4.0, (q + 1) / 4.0
                    um = 0.5 * (u0 + u1)
                    r = (rr[i] * (1 - um) + rr[i + 1] * um) * (1.0 - 0.075 * math.sin(math.pi * um))
                    if i == 2:
                        r *= 1.0 + 0.05 * math.sin(math.pi * min(1.0, um * 1.4))     # the pad of the fingertip
                    rows.append((pts[i] * (1 - u0) + pts[i + 1] * u0, pts[i] * (1 - u1) + pts[i + 1] * u1, r, 0, grp[f]))
            # the two knuckles of the finger: the joint stands out on the back, more so the more it is bent, and the
            # skin over it shows its creases
            for i in (1, 2):
                d0, d1 = _unit(pts[i] - pts[i - 1]), _unit(pts[i + 1] - pts[i])
                bk = -_unit(d1 - d0) if np.linalg.norm(d1 - d0) > 0.05 else np.array([0.0, 0.0, 1.0])
                bend = float(np.linalg.norm(np.cross(d0, d1)))
                rows.append((pts[i] + bk * (0.6 + 1.2 * bend), pts[i] + bk * (0.6 + 1.2 * bend), rr[i] * 1.0, 0, grp[f]))
                side = _unit(np.cross(d0 + d1, bk))
                for off in ((-1.6, 0.0, 1.6) if i == 1 else (0.0,)):
                    c0 = pts[i] + _unit(d0 + d1) * off
                    rc = rr[i] * 1.02 + 0.6 + 1.0 * bend
                    arc = [c0 + rc * (bk * math.cos(a_) + side * math.sin(a_)) for a_ in np.linspace(-0.75, 0.75, 5)]
                    for a_, b_ in zip(arc[:-1], arc[1:]):
                        rows.append((a_, b_, 0.42, 2, 7))
            # the nail: a thin flat shell on the back of the last segment, short of the tip
            d = _unit(pts[3] - pts[2])
            back = np.array([0.0, 0.0, 1.0]) if f != 'thumb' else _unit(np.array([-0.5, 0.2, 0.8]))
            back = _unit(back - d * float(np.dot(back, d)))
            # which way the back faces follows the finger's own curl: away from the palm side of the bend
            bend = _unit(np.cross(pts[2] - pts[1], pts[3] - pts[2]) + 1e-9)
            if f != 'thumb' and np.linalg.norm(np.cross(pts[2] - pts[1], pts[3] - pts[2])) > 1e-3:
                n = _unit(np.cross(d, bend))
                back = n if float(np.dot(n, back)) > 0 else -n
            r = rr[2]
            a = pts[2] + d * (0.35 * SEG[f][2]) + back * (0.55 * r)
            b = pts[3] - d * (0.12 * r) + back * (0.45 * r)
            rows.append((a, b, 0.52 * r, 1, 6))
        # the palm: a soft slab, rows of capsules across it from the index side to the little finger side, thicker in
        # the middle and at the heel, plus the knuckle row; it reads as one pad, not as separate bones
        knuck = [np.array(MCP[f]) for f in ('index', 'middle', 'ring', 'little')]
        for y, rad, inset in ((14.0, 15.0, 6.0), (32.0, 15.5, 4.0), (50.0, 15.0, 2.0), (68.0, 13.5, 1.0)):
            a = np.array([-20.0 + inset, y, -1.5])
            b = np.array([21.0 - inset * 0.5, y + 2.0, -2.0])
            rows.append((a, b, rad, 0, 0))
        for f, kn in zip(('index', 'middle', 'ring', 'little'), knuck):
            rows.append((kn * np.array([1.0, 0.0, 0.0]) + np.array([0.0, 40.0, -2.0]), kn - np.array([0.0, 3.0, 1.0]),
                         RAD[f][0] + 3.0, 0, 0))
            rows.append((kn, kn, RAD[f][0] + 1.4, 0, 0))      # the knuckle
        rows.append((knuck[0], knuck[3], 9.5, 0, 0))           # the row of knuckles, one soft ridge
        # the ball of the thumb (thenar) and the heel on the little-finger side (hypothenar)
        t0 = self.j['thumb'][1]
        rows.append((np.array(CMC) + np.array([2.0, -6.0, 2.0]), t0 + np.array([4.0, -6.0, 3.0]), 14.0, 0, 1))
        rows.append((np.array([20.0, 10.0, -3.0]), np.array([24.0, 55.0, -3.0]), 12.5, 0, 0))
        # wrist and forearm, running out of the frame
        rows.append((np.array([0.0, 6.0, -1.0]), np.array([0.0, -40.0, -2.0]), 24.0, 0, 0))
        rows.append((np.array([0.0, -40.0, -2.0]), np.array([0.0, -260.0, -6.0]), 28.0, 0, 0))
        if self.left:
            m = np.array([-1.0, 1.0, 1.0])
            rows = [(np.asarray(a) * m, np.asarray(b) * m, r, c, gp) for a, b, r, c, gp in rows]
        return rows

    def point(self, f, i):
        p = np.array(self.j[f][i], float)
        if self.left:
            p[0] = -p[0]
        return p


def _place(rows, R, t, pal0, ident=7):
    out = []
    for a, b, r, c, gp in rows:
        A = R @ np.asarray(a, float) + t
        Bp = R @ np.asarray(b, float) + t
        out.append([*A, *Bp, r, pal0 + c, ident + 0.1 * gp])
    return out


def _sag_path(p0, p1, L, down, n=6):
    """A strand from p0 to p1 of rest length L: straight when taut, a shallow parabola when it has slack."""
    d = float(np.linalg.norm(p1 - p0))
    s = math.sqrt(max(0.0, 3.0 * d * (L - d) / 8.0)) if L > d else 0.0
    u = np.linspace(0.0, 1.0, n)
    return [p0 * (1 - x) + p1 * x + down * (4.0 * s * x * (1 - x)) for x in u]


class HandsRig:
    """The hook in a right hand and the working yarn on a left hand; same `capsules(t)` interface as HookRig.

    hook: a HookRig (per-stitch is the natural choice: the hands then do every stitch).  pal0: the palette index of the
    skin colour (the nail colour follows it)."""

    def __init__(self, hook: HookRig, pal0, grip='knife', hand_roll=0.33):
        self.hook, self.g, self.pal0 = hook, hook.g, int(pal0)
        self.grip, self.hand_roll = grip, float(hand_roll)
        g = self.g
        X = g.X
        NF = g.NF
        # where the yarn hand pinches the work: on the round being made, a little behind the hook and to its left
        pin = np.zeros((NF, 3)); pout = np.zeros((NF, 3))
        for k, f in enumerate(g.plan):
            p = g.pieces[f['pi']]
            n = int(np.clip(f['n'], p['start'] + 2, p['end'] - 1))
            nps = (p['end'] - p['start']) / max(1, sum(p['counts']))
            L = int(max(12, min(n - p['start'], f['count'] * nps)))
            seg = X[max(0, p['start'], n - L):n + 1]
            if len(seg) < 3:
                seg = X[p['start']:p['start'] + 12]
            ctr = seg.mean(0)
            if np.linalg.norm(seg - ctr, axis=1).mean() < 3.0:
                ctr = X[p['start']:n + 1].mean(0)
            # on a small round (a ring, an arm) the fingers would cover the work: they hold the far side of it
            rr = float(np.linalg.norm(seg - ctr, axis=1).mean())
            want = hook.P[k] - hook.right[k] * max(14.0, 2.2 * rr) - hook.up[k] * 3.0
            j = int(np.argmin(np.linalg.norm(seg - want, axis=1)))
            pin[k] = seg[j]
            pout[k] = _unit(seg[j] - ctr)
        s = 0.12 * hook.fps
        self.pin = _gauss(pin, s)
        self.pout = _unit(_gauss(pout, s))
        self._pose_hands()

    # ------------------------------------------------------------------------------------------- poses
    def _pose_hands(self):
        if self.grip == 'pencil':
            # pencil: the shaft through the crook of thumb and index, pinched by both pads; middle finger under it
            tips = {'index': (-36.0, 168.0, -6.0), 'thumb': (-46.0, 150.0, -18.0), 'middle': (-24.0, 160.0, -24.0),
                    'ring': (-6.0, 140.0, -34.0), 'little': (12.0, 118.0, -34.0)}
            self.R_hook = Hand(tips)
            pad = np.array([-41.0, 160.0, -14.0])        # between the two pads: where the thumb rest is held
            axis = _unit(np.array([0.30, -0.55, 0.78]))  # from the tip back past the knuckles, up out of the hand
        else:
            # knife: the handle lies diagonally in the palm, from under the index finger to the heel on the little
            # finger side; middle, ring and little fingers close round it in the crease at their roots; the index
            # finger lies along the top of the shaft, the thumb presses its side
            axis = _unit(np.array([0.34, -0.94, -0.07]))
            A = np.array([-22.0, 140.0, -14.0])
            pad = A - axis * 34.0                        # under the index pad
            tips = {'index': (-30.0, 172.0, -3.0), 'thumb': (-31.0, 128.0, -21.0),
                    'middle': {'a': 1.0, 'c': 1.3}, 'ring': {'a': 1.05, 'c': 1.35}, 'little': {'a': 1.1, 'c': 1.35}}
            self.R_hook = Hand(tips)
        self.pad_l, self.axis_l = pad, axis
        # yarn hand: thumb and middle pinch, index up (the yarn over it), ring and little closed on the yarn
        tips = {'thumb': (-30.0, 118.0, -30.0), 'middle': (-28.0, 130.0, -45.0), 'index': (-36.0, 166.0, 4.0),
                'ring': {'a': 0.9, 'c': 1.3}, 'little': {'a': 1.0, 'c': 1.35}}
        self.tips_yarn = tips
        self.L_yarn = Hand(tips, left=True)

    def _hook_xform(self, P):
        """Rotation and offset that put the hook hand on the hook (tip, shaft U) without rolling with it fully."""
        tip, U, V, roll = P['tip'], P['U'], P['V'], P['roll']
        # undo most of the hook's roll so the hand stays steady while the hook turns between the pads
        W0 = np.cross(U, V)
        back = -(V * math.cos(-roll * (1 - self.hand_roll)) + W0 * math.sin(-roll * (1 - self.hand_roll)))
        # the back of the hand faces up and towards the viewer, away from the work
        k = int(np.clip(round(self._k), 0, len(self.hook.up) - 1))
        upv = self.hook.up[k] - 0.5 * self.hook.fwd[k]
        back = _unit(0.35 * back + _unit(upv - U * float(np.dot(upv, U))))
        Fl = _frame(self.axis_l, np.array([0.0, 0.0, 1.0]))
        Fw = _frame(U, back)
        R = Fw.T @ Fl
        # the hook tip in hand-local: from the pad back down the axis by the pad's distance from the tip
        d_tip = 45.0 * P['sc'] if self.grip == 'knife' else 38.0 * P['sc']
        tip_l = self.pad_l - self.axis_l * d_tip
        return R, tip - R @ tip_l

    def _yarn_xform(self, k, away):
        """The yarn hand placed so its thumb-middle pinch sits on the rim at the pinch point."""
        hk = self.hook
        pin = self.hook._at(self.pin, k)
        out = _unit(self.hook._at(self.pout, k))
        right, up, fwd = (_unit(hk._at(a, k)) for a in (hk.right, hk.up, hk.fwd))
        Lh = self.L_yarn
        th, mi = Lh.point('thumb', 3), Lh.point('middle', 3)
        mid_l = 0.5 * (th + mi)
        # the palm faces the work and the hook hand (to the right, a little away from the camera), the fingers point
        # up and over the work, the thumb comes round the front of the rim and the middle finger behind it: from the
        # crocheter's side one sees the thumb side of the hand and the raised index finger, not a flat palm over the toy
        # the hand leans over to the right (about 40 degrees): the fingers point up and towards the hook, so the
        # raised index finger with the yarn is above and a little left of the stitch being made, not straight up
        fing_w = _unit(0.70 * up + 0.60 * right - 0.10 * fwd)
        palm_w = _unit(0.80 * right - 0.55 * up + 0.30 * fwd - 0.10 * out)
        Fl = _frame(np.array([0.0, 1.0, 0.0]), np.array([0.0, 0.0, -1.0]))
        Fw = _frame(fing_w, palm_w)
        R = Fw.T @ Fl
        t = pin - out * 5.0 - R @ mid_l                   # the pads on the fabric just inside the rim
        t = t - right * away * 0.6 - up * away * 0.4        # slides in and out from the lower left with the hook
        return R, t

    # ------------------------------------------------------------------------------------------- frame
    def capsules(self, t):
        hk = self.hook
        rows_hook = hk.capsules(t, strand=False)
        if len(rows_hook) == 0 or not hasattr(hk, 'pose'):
            return rows_hook
        self._k = t * hk.fps
        P = hk.pose
        rows = [list(r) for r in rows_hook]
        R, tr = self._hook_xform(P)
        rows += _place(self.R_hook.local_rows(), R, tr, self.pal0)
        # the yarn hand; its index finger lifts and dips with the stitch (tension / slack)
        u = P['u']
        lift = 0.0
        if u is not None:
            # the index finger gives the hook the yarn (dips towards it) on each yarn over, and lifts to take up the
            # slack while a loop is pulled up or pulled through: the same move table as the hook
            ph, e = stitch_move(u)
            bump = math.sin(math.pi * e)
            lift = {1: -5.0, 2: 4.0, 3: -5.0, 4: 3.0}.get(ph, 0.0) * bump
        tips = dict(self.tips_yarn)
        ix = np.array(tips['index'])
        tips['index'] = tuple(ix + np.array([0.0, -0.25 * lift, 1.0 * lift]))
        Ly = Hand(tips, left=True)
        self.L_yarn = Ly
        k = self._k
        Ry, ty = self._yarn_xform(k, P['away'])
        rows += _place(Ly.local_rows(), Ry, ty, self.pal0)
        # the working strand: throat -> over the index fingertip -> along the finger -> between index and middle ->
        # round the little finger -> away to the ball
        col, ry = P['col'], P['ry']
        dn = -_unit(hk._at(hk.up, k))

        def W(p):
            return Ry @ p + ty
        r_ix = RAD['index'][2]
        p2, p3 = Ly.point('index', 2), Ly.point('index', 3)
        d = _unit(p3 - p2)
        zl = np.array([0.0, 0.0, 1.0])                       # the back of the finger (local, unchanged by the mirror)
        zl = _unit(zl - d * float(np.dot(zl, d)))
        # under tension the yarn presses into the skin a little: centres a bit less than radius + yarn radius out
        wrap_front = W(p3 + d * (0.55 * r_ix) - zl * (0.55 * r_ix + ry))
        wrap_top = W(p3 + d * (0.95 * r_ix + ry))
        over_tip = W(p3 + zl * (0.85 * r_ix + ry) - d * 3.0)
        over_pip = W(p2 + np.array([0.0, 0.0, 0.85 * 7.8 + ry]))
        over_mcp = W(Ly.point('index', 1) + np.array([0.0, 0.0, 0.85 * 8.6 + ry]))
        between = W(0.5 * (Ly.point('index', 1) + Ly.point('middle', 1)) + np.array([0.0, -4.0, -2.0]))
        pinky = W(Ly.point('little', 1) + np.array([0.0, 0.0, -9.0]))
        ball = pinky + dn * 120.0 - _unit(hk._at(hk.right, k)) * 60.0
        throat = P['throat']
        span = float(np.linalg.norm(wrap_front - throat))
        # the drag of the little finger keeps it nearly taut; when the index finger dips to give the hook the yarn a
        # few millimetres of slack show as a sag (a pure function of the stitch phase: frames render in any order)
        L = span + 0.6 + 2.0 * max(0.0, -lift) / 4.0
        pts = _sag_path(throat, wrap_front, L, dn) + [wrap_top, over_tip, over_pip, over_mcp, between, pinky, ball]
        for a, b in zip(pts[:-1], pts[1:]):
            rows.append([*a, *b, ry, col, 6])
        return np.asarray(rows, float)


class StitchHands:
    """The two hands of a lesson worked on a stitch.StitchRig (the hook and the yarn there are real geometry).

    Hook hand: the knife grip of HandsRig, carried by the hook (the wrist makes the stitch); it rolls with the hook
    only part of the way, the hook turns between the finger pads.
    Yarn hand, as the crocheter sees it: the forearm comes from the crocheter, the hand lies over the edge of the
    work to the left of the stitch.  The thumb presses the right side of the fabric, the middle finger goes over the
    edge and presses the wrong side against it (the pinch that keeps the piece from turning); ring and little finger
    curl in the palm, closed on the yarn.  The index finger stays raised behind the work: the yarn comes up from the
    hook, over its middle bone, down between index and middle finger and through the closed fingers.  It bends at its
    knuckle by a few degrees: down to give the hook the yarn on a yarn over, up to take the slack when a loop is
    drawn.  Every finger is a chain of three bones turning at its joints (see _chain); nothing is moved by sliding a
    fingertip about."""

    # joint angles in radians: a knuckle, c middle joint, d last joint
    YARN = {'middle': {'a': 0.85, 'c': 0.62, 'd': 0.28}, 'ring': {'a': 1.05, 'c': 1.25, 'd': 0.6},
            'little': {'a': 1.15, 'c': 1.30, 'd': 0.6}, 'index': {'a': 0.12, 'c': 0.50, 'd': 0.28, 'spread': -0.10}}

    def __init__(self, rig, pal0, hand_roll=0.33, pinch=(3.0, 1.0)):
        self.rig, self.pal0, self.hand_roll = rig, int(pal0), float(hand_roll)
        self.pinch = pinch                    # where the work is held: stitches left of the stitch, rounds below
        axis = _unit(np.array([0.34, -0.94, -0.07]))
        A = np.array([-22.0, 140.0, -14.0])
        self.pad_l, self.axis_l = A - axis * 34.0, axis
        self.R_hook = Hand({'index': (-30.0, 172.0, -3.0), 'thumb': (-31.0, 128.0, -21.0),
                            'middle': {'a': 1.0, 'c': 1.3}, 'ring': {'a': 1.05, 'c': 1.35},
                            'little': {'a': 1.1, 'c': 1.35}})
        rig.finger = self.finger
        rig.skin = self.skin
        rig.pads = self.pads
        self._cache = (None, None)

    # ---------------------------------------------------------------------------------------- the yarn hand
    def _yarn_hand(self, lift):
        """The yarn hand's pose; lift: radians the index finger is raised at its knuckle (negative: dipped)."""
        tips = {k: dict(v) for k, v in self.YARN.items()}
        tips['index']['a'] -= lift
        tips['index']['c'] -= 0.5 * lift
        # the thumb comes under the palm to meet the middle finger's pad through the fabric
        mid = _chain(MCP['middle'], tips['middle'], SEG['middle'], (0.0, 1.0, 0.0))
        d = _unit(mid[3] - mid[2])
        palmar = _unit(np.cross(np.cross(mid[2] - mid[1], mid[3] - mid[2]), d))
        if palmar @ (np.array(MCP['middle']) - mid[3]) < 0:
            palmar = -palmar
        gap = 2.0 * self.rig.ry + 2.2                       # two layers of nothing: one fabric between the pads
        tips['thumb'] = tuple(mid[3] - d * 4.0 + palmar * (RAD['middle'][2] + RAD['thumb'][2] + gap))
        return Hand(tips, left=True), palmar * np.array([-1.0, 1.0, 1.0])

    def _lift(self, t):
        if t is None:
            return 0.0
        g = self.rig.g
        s = float(g.stitch_at(t))
        if not g.live_at(t) or float(g.hook_away(t)) > 40.0:
            return 0.0
        ph, e = stitch_move(s % 1.0)
        return {1: -0.07, 2: 0.06, 3: -0.07, 4: 0.06}.get(ph, 0.0) * math.sin(math.pi * e)

    def _yarn_xform(self, fr, Lh, palmar):
        eo, ew, eu = fr['eo'], fr['ew'], fr['eu']
        th, mi = Lh.point('thumb', 3), Lh.point('middle', 3)
        mid_l = 0.5 * (th + mi)
        # the thumb in front of the fabric, the middle finger behind it, the back of the hand up: on a round piece
        # the fabric at the pinch faces left of the stitch, so the forearm comes in from the lower left
        Fl = _frame(_unit(th - mi), np.array([0.0, 0.0, 1.0]))
        Fw = _frame(eo, eu + 0.25 * ew)
        R = Fw.T @ Fl
        pin = fr['hole'] - eu * (self.pinch[1] * self.rig.an.round_h) + eo * 0.3
        return R, pin - R @ mid_l

    def _yarn(self, t, fr):
        fr = fr.get('pinch', fr)
        key = (t, id(fr))
        if self._cache[0] == key:
            return self._cache[1]
        Lh, palmar = self._yarn_hand(self._lift(t))
        R, tr = self._yarn_xform(fr, Lh, palmar)
        if t is not None:                      # it comes in from the lower left as the hook comes in
            away = float(self.rig.g.hook_away(t))
            tr = tr + R @ np.array([0.0, -1.0, 0.0]) * away
        out = (Lh, R, tr)
        self._cache = (key, out)
        return out

    def finger(self, t, fr):
        """Where the working strand runs after it leaves the work: over the index finger's middle bone, down between
        index and middle finger, through the closed ring and little fingers, and away to the ball."""
        Lh, R, tr = self._yarn(t, fr)
        ry = self.rig.ry
        W = lambda p: R @ np.asarray(p, float) + tr
        p1, p2, p3 = Lh.point('index', 1), Lh.point('index', 2), Lh.point('index', 3)
        mm = Lh.point('middle', 1)
        d = _unit(p2 - p1)
        zb = np.array([0.0, 0.0, 1.0])
        zb = _unit(zb - d * float(zb @ d))                   # the back of the finger
        to_mid = _unit(np.cross(d, zb))
        if to_mid @ (mm - p1) < 0:
            to_mid = -to_mid
        c = _lerp3(p1, p2, 0.62)                             # on the middle bone
        rf = RAD['index'][1] + ry
        over = [c - to_mid * rf * 0.95 - zb * rf * 0.35, c - to_mid * rf * 0.62 + zb * rf * 0.78,
                c + zb * rf * 1.0 - d * 1.0, c + to_mid * rf * 0.70 + zb * rf * 0.70 - d * 2.5,
                c + to_mid * rf * 1.0 - zb * rf * 0.4 - d * 5.0]
        between = 0.5 * (Lh.point('index', 0) + Lh.point('middle', 0)) + np.array([0.0, 10.0, -14.0])
        palm = Lh.point('ring', 0) + np.array([0.0, -6.0, -19.0])
        out = Lh.point('little', 0) + np.array([0.0, -22.0, -20.0])
        pts = [W(p) for p in over + [between, palm, out]]
        far = pts[-1] + fr['eo'] * 120.0 - fr['eu'] * 90.0 + fr['ew'] * 30.0
        return pts + [far]

    # ---------------------------------------------------------------------------------------- rows
    def _hook_xform(self, P):
        tip, U, V, roll, fr = P['tip'], P['U'], P['N'], P['roll'], P['fr']
        W0 = np.cross(U, V)
        back = -(V * math.cos(-roll * (1 - self.hand_roll)) + W0 * math.sin(-roll * (1 - self.hand_roll)))
        upv = fr['eu'] + 0.5 * fr['eo']
        back = _unit(0.25 * back + _unit(upv - U * float(np.dot(upv, U))))
        R = _frame(U, back).T @ _frame(self.axis_l, np.array([0.0, 0.0, 1.0]))
        tip_l = self.pad_l - self.axis_l * 62.0              # the index pad on the thumb rest
        return R, tip - R @ tip_l

    def _rows(self, t):
        rig = self.rig
        S = rig.state(t)
        P, fr = S['P'], S['hfr']
        R, tr = self._hook_xform(P)
        rows = _place(self.R_hook.local_rows(), R, tr, self.pal0)
        Lh, Ry, ty = self._yarn(t, fr)
        yrows = _place(Lh.local_rows(), Ry, ty, self.pal0)
        return rows, yrows

    def skin(self, t):
        """Capsules the live yarn must stay out of (both hands, without the crease lines and nails)."""
        a, b = self._rows(t)
        rows = np.asarray(a + b, float)
        gp = np.round((rows[:, 8] - 7.0) * 10.0)
        return rows[gp < 6]

    def pads(self, t):
        """The capsules the fabric gives way to: the pinching thumb and middle finger of the yarn hand."""
        _, b = self._rows(t)
        rows = np.asarray(b, float)
        gp = np.round((rows[:, 8] - 7.0) * 10.0)
        return rows[(gp == 1) | (gp == 3)]

    def capsules(self, t):
        if float(self.rig.g.hook_away(t)) >= 219.0:
            return np.zeros((0, 9))
        a, b = self._rows(t)
        return np.asarray(a + b, float)


def _lerp3(a, b, u):
    return np.asarray(a, float) * (1 - u) + np.asarray(b, float) * u
