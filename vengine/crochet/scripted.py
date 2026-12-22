"""Scripted crochet: a magic ring and single crochets with no physics at all, made to be copied from the video.

Every piece of yarn is written out as a path of control points. Each control point is held by one thing for each
key pose of the stitch: the hook (it rides on the hook), the work (it stays where it is in the ring and only turns
with the ring) or the yarn hand's index finger. Between key poses a point blends from its old holder to its new one.
So the yarn moves only when the hook, the finger or the turning ring moves it; finished stitches never move on their
own, and the yarn at rest is perfectly still. Nothing is simulated, so the same input gives the same film.

One stitch is cut into the moves a teacher names (insert, yarn over, pull up a loop, yarn over, pull through both),
each eased in and out so the eye can follow it, and the stitch being made is drawn in a lighter shade of the yarn.

Units are millimetres. World axes: x to the right, y up, z towards the camera. The ring lies in the z = 0 plane with
its centre at the origin, and the stitch in work is always at the top of the ring: after every stitch the ring turns
so the next one comes to the top, the way a crocheter turns the work in her fingers.

`python -m vengine crochet scripted OUT.mp4` films a magic ring and six single crochets.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field

import numpy as np

from . import render
from .moves import ease, unit
from .rope import HOOK_R

R = 12.0                 # ring radius (centre of the doubled ring)
RW = 1.3                 # the two strands of the magic ring sit at R - RW and R + RW
YR = 1.5                 # yarn radius
DPHI = 2 * np.pi / 7     # turn of the ring per stitch (six stitches leave a little room before the ring is closed)
D = 0.5                  # sample spacing of the yarn for the renderer
THROAT = np.array([4.6, 0.25, 0.0])       # where a caught yarn sits in the hook's throat (hook frame)
LOOP_R = HOOK_R + YR + 0.1                # radius of a loop sitting on the shaft
X_REST = 13.5                             # where the loop that waits on the hook sits along the shaft
X_SECOND = 8.5                            # where the newly pulled-up loop sits when two loops are on the hook
NL = 9                                    # control points of a loop

YARN = np.array([0.80, 0.34, 0.47])       # pink cotton
LIVE = np.array([0.98, 0.66, 0.42])       # the stitch being made: a warm light shade of the same yarn family
SKIN = np.array([0.93, 0.72, 0.60])
LOOK = dict(light_dir=(-0.35, 0.55, 0.75), plane=(0.95, 0.91, 0.87), bg=(0.95, 0.91, 0.87), grip=(0.20, 0.42, 0.78),
            bump=0.26, exposure=0.50)
CAMERA = dict(eye=(-32.0, 92.0, 150.0), target=(1.0, 9.0, 0.0), fov=27.0)
TOP = dict(eye=(-25.0, 175.0, 80.0), target=(0.0, 6.0, -4.0), fov=27.0)     # looks over the top of the ring: the
                                                                              # first yarn over happens behind it
SHOTS = {                                # view direction (from the work to the eye), distance, follow the hook
    "wide": ((-0.20, 0.55, 1.0), 175.0, 0.25),
    "front": ((-0.20, 0.45, 1.0), 135.0, 0.45),
    "insert": ((-0.35, 0.40, 1.0), 115.0, 0.55),
    "top": ((-0.15, 1.0, 0.45), 110.0, 0.35),       # over the top: the first yarn over happens behind the ring
    "pullup": ((-0.45, 0.20, 1.0), 110.0, 0.6),
    "loops": ((0.05, 0.35, 1.0), 95.0, 0.75),        # close on the two loops on the hook
    "yo2": ((-0.30, 1.0, 0.40), 110.0, 0.5),
    "side": ((-0.90, 0.35, 0.30), 115.0, 0.6),       # across the hook: the hook draws back through both loops
    "snug": ((-0.20, 0.55, 1.0), 130.0, 0.3),
}
MOVE_SHOTS = ["wide", "insert", "insert", "top", "pullup", "loops", "loops", "yo2", "side", "side", "snug", "front"]
CLOSE_STITCHES = 2                       # stitches filmed move by move; the rest from the front (and the side
                                         # for the pull-through)
TURN_SPLIT = 0.55                        # share of the turn spent turning; the rest the fingers move back
TOP_STITCHES = 2                         # the first stitches show the yarn over from above, the rest stay in front


# --------------------------------------------------------------------------------------------------- frames
def rz(a):
    c, s = np.cos(a), np.sin(a)
    return np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]])


@dataclass
class Pose:
    tip: np.ndarray
    axis: np.ndarray          # tip -> handle
    up: np.ndarray            # the side the throat opens to

    def __post_init__(self):
        self.tip = np.asarray(self.tip, float)
        self.axis = unit(self.axis)
        u = np.asarray(self.up, float)
        self.up = unit(u - self.axis * (u @ self.axis))

    @property
    def rot(self):            # columns: hook axes in world
        return np.stack([self.axis, self.up, np.cross(self.axis, self.up)], 1)

    def world(self, local):
        return self.tip + self.rot @ np.asarray(local, float)

    def local(self, p):
        return self.rot.T @ (np.asarray(p, float) - self.tip)

    def H(self):
        return np.concatenate([self.rot.T.reshape(-1), self.tip])


def blend_pose(a: Pose, b: Pose, e):
    return Pose(a.tip + (b.tip - a.tip) * e, a.axis * (1 - e) + b.axis * e, a.up * (1 - e) + b.up * e)


def shaft_loop(pose: Pose, x, toward, n=NL):
    """A loop round the hook's shaft at distance x from the tip, hook frame. Its two legs leave on the side that
    faces `toward` (a world point), as a loop does when the work hangs below the hook."""
    d = pose.local(toward) - np.array([x, 0.0, 0.0])
    a0 = np.arctan2(d[2], d[1])
    gap = 0.55
    ang = a0 + gap + (2 * np.pi - 2 * gap) * np.arange(n) / (n - 1)
    return np.stack([np.full(n, x), LOOP_R * np.cos(ang), LOOP_R * np.sin(ang)], 1)


# ------------------------------------------------------------------------------------- the finished stitch
def _top_loop(n=NL):
    """The loop that lies on top of the ring between a stitch and the one before it (the 'V' you work into next
    round). Stitch frame of the newer stitch: it reaches towards +x, where the older stitch is."""
    a = 0.5 * R * DPHI
    c = np.array([a * 0.95, R + 5.6, -0.6])
    th = np.radians(np.linspace(-55.0, 250.0, n))
    p = np.stack([c[0] + a * 0.80 * np.cos(th), np.full(n, c[1]), c[2] + 2.0 * np.sin(th)], 1)
    p[:, 1] -= p[:, 0] ** 2 / (2 * (R + 5.6))           # follow the curve of the ring
    return p


FINAL = {
    "E": [-0.7, R + 3.4, -2.6],
    "Of": [-0.6, R + 1.2, -3.1],
    "O": [-0.5, R - 2.4, -3.2],
    "Hh": [0.5, R - 4.6, -0.6],
    "Hh2": [-0.5, R - 4.6, -0.6],
    "B2": [-1.3, R - 3.6, -3.3],
    "Ob": [-1.7, R + 2.4, -3.2],
}
# the front of the stitch: the loop pulled up through the ring, now an upside-down U over the front of the ring
P_FINAL = np.array([[0.9, R - 3.0, 2.8], [1.6, R + 0.0, 3.2], [2.3, R + 2.8, 3.0], [2.1, R + 4.4, 2.0],
                    [0.0, R + 5.0, 1.0], [-2.1, R + 4.4, 2.0], [-2.3, R + 2.8, 3.0], [-1.6, R + 0.0, 3.2],
                    [-0.9, R - 3.0, 2.8]])          # narrow at the ring's inner edge, open at the top: the 'V'
                                                    # you see on the front of every single crochet

CHAIN = ([("Tp", i) for i in range(NL)] + [("E", 0), ("Of", 0), ("O", 0), ("Hh", 0)] + [("P", i) for i in range(NL)]
         + [("Hh2", 0), ("B2", 0), ("Ob", 0)] + [("T", i) for i in range(NL)])
OWN = CHAIN[:CHAIN.index(("Ob", 0)) + 1]       # what a finished stitch keeps: its top loop to its back leg


def final_points():
    out = {}
    tl = _top_loop()
    for i in range(NL):
        out[("Tp", i)] = tl[i]
        out[("P", i)] = P_FINAL[i]
    for k, v in FINAL.items():
        out[(k, 0)] = np.array(v, float)
    return out


# ------------------------------------------------------------------------------------------ key poses
REST = Pose([1.5, R + 9.0, 7.0], [0.75, 0.45, 0.48], [-0.3, -1.0, -0.2])
ENTER = Pose([0.6, R - 5.6, 5.5], [0.30, 0.20, 0.93], [0.0, 1.0, 0.0])
IN = Pose([-1.0, R - 8.4, -11.0], [0.26, 0.17, 0.95], [-0.1, 1.0, 0.2])
CATCH1 = Pose([-1.0, R - 8.2, -11.0], [0.26, 0.17, 0.95], [-0.1, 1.0, -0.35])
OUT = Pose([0.9, R - 5.4, 6.0], [0.30, 0.20, 0.93], [0.0, 0.6, -1.0])
TWO = Pose([1.2, R + 6.5, 6.0], [0.75, 0.45, 0.48], [-0.2, -0.3, -1.0])
FINGER_HIGH = np.array([-5.0, R + 34.0, -22.0])      # where the yarn crosses the yarn hand's index finger
WORK = np.array([0.0, R, 0.0])
BACK = np.array([-1.2, R - 3.4, -3.6])               # the yarn coming out of the ring behind the stitch
X_CATCH = (16.5, 11.5)                               # loops slide up the shaft while the hook reaches over the top


def _catch2():
    """The second yarn over: the hook reaches over the top of the ring and its throat meets the yarn where it rises
    behind the work to the finger. The finger stays still; only the hook moves."""
    d = FINGER_HIGH - BACK
    th = BACK + d * ((7.0 - (BACK[1] - R)) / d[1])           # the yarn 7 mm above the ring's centre line
    axis = unit([0.35, 0.30, 0.89]); up = unit([0.0, -0.3, -1.0])
    up = unit(up - axis * (up @ axis))
    return Pose(th - axis * THROAT[0] - up * THROAT[1], axis, up)


CATCH2 = _catch2()
THROUGH = Pose([5.5, R + 11.0, 12.5], [0.62, 0.42, 0.66], [-0.2, -0.5, -1.0])


@dataclass
class Key:
    """One key pose of a stitch: how long the move to it takes, the hook, the finger and who holds every point."""
    dur: float
    pose: Pose
    finger: np.ndarray
    hold: dict                                  # chain name -> ("H", local) | ("W", stitch frame) | ("seg",)
    step: str = ""                              # caption of the move that ends here
    live: float = 1.0                           # how much of the 'stitch in work' shade the live yarn has


def head_r(x):
    """Radius of the hook at distance x from the tip: the round tip, the head widening to the shaft."""
    from .rope import HOOK_TIP_R, HOOK_TIP_X, HOOK_HEAD_X
    if x <= HOOK_TIP_X:
        return HOOK_TIP_R
    return HOOK_TIP_R + (HOOK_R - HOOK_TIP_R) * min(1.0, (x - HOOK_TIP_X) / (HOOK_HEAD_X - HOOK_TIP_X))


def _radial(p):
    v = np.array([p[0], p[1], 0.0])
    n = np.linalg.norm(v)
    return v / n if n > 1e-9 else v


def _seg_point(p, a, b):
    ab = b - a
    t = np.clip((p - a) @ ab / max(ab @ ab, 1e-9), 0.0, 1.0)
    return a + ab * t


def stitch_keys(first=False, tempo=1.0):
    """Key poses of one single crochet into the ring. The stitch starts and ends with one loop on the hook at REST."""
    fin = final_points()
    tp_rest = shaft_loop(REST, X_REST, WORK)
    keys = []

    def hold(pose, tp=None, p=None, t=None, **kw):
        """Holders: defaults are 'seg' (the point is not made yet: it lies on the strand where the hook will catch
        it). tp, p, t: arrays of hook-frame loops or ('W', array) for the work."""
        h = {}
        for name in CHAIN:
            h[name] = ("seg",)
        if tp is not None:
            for i in range(NL):
                h[("Tp", i)] = tp[0] if isinstance(tp, tuple) else ("H", tp[i])
                if isinstance(tp, tuple):
                    h[("Tp", i)] = (tp[0], tp[1][i])
        for nm, arr in (("P", p), ("T", t)):
            if arr is None:
                continue
            for i in range(NL):
                h[(nm, i)] = (arr[0], arr[1][i]) if isinstance(arr, tuple) else ("H", arr[i])
        for k, v in kw.items():
            h[(k, 0)] = v
        return h

    W = lambda k: ("W", np.array(fin[(k, 0)], float) if isinstance(k, str) else k)
    throat = ("H", THROAT)
    at_throat = np.tile(THROAT, (NL, 1))
    s = 1.0 / tempo

    # 0: one loop on the hook, the yarn goes from it straight to the finger; as the hook goes down into the ring
    # the yarn comes to lie over the top of the ring
    over_front = ("W", np.array([0.6, R + 3.7, 2.2]))
    over_back = ("W", np.array([-0.4, R + 3.5, -2.6]))
    keys.append(Key(0.6 * s, REST, FINGER_HIGH, hold(REST, tp=tp_rest), "", 0.0))   # yarn straight to the finger
    # 1: insert the hook into the ring, front to back, under both strands
    tp_in = shaft_loop(IN, X_REST, WORK)
    for pose, dur in ((ENTER, 0.7), (IN, 0.8)):
        tl = shaft_loop(pose, X_REST, WORK)
        keys.append(Key(dur * s, pose, FINGER_HIGH, hold(pose, tp=tl, E=("H", tl[-1] * [1, 1.15, 1.15]), Of=over_front,
                                                         O=over_back), "Insert the hook into the ring"))
    # 2: yarn over: the finger lays the yarn into the throat behind the ring
    th1 = CATCH1.world(THROAT)
    o = over_back[1]
    finger1 = o + (th1 - o) * ((FINGER_HIGH[2] - o[2]) / (th1[2] - o[2]))   # straight down behind the work
    keys.append(Key(0.9 * s, CATCH1, finger1, hold(CATCH1, tp=tp_in, E=("H", tp_in[-1] * [1, 1.15, 1.15]),
                                                   Of=over_front, O=over_back, p=at_throat, t=at_throat,
                                                   Hh=throat, Hh2=throat, B2=throat, Ob=throat), "Yarn over"))
    # 3: pull up a loop: back out through the ring and up
    tl_out = shaft_loop(OUT, X_REST, WORK)
    hole1 = ("W", np.array([0.9, R - 4.5, 0.4])); hole2 = ("W", np.array([-0.9, R - 4.5, 0.4]))
    back = ("W", BACK.copy())
    keys.append(Key(0.9 * s, OUT, FINGER_HIGH, hold(OUT, tp=tl_out, E=("H", tl_out[-1] * [1, 1.15, 1.15]),
                                                     Of=over_front, O=over_back, p=at_throat, Hh=hole1, Hh2=hole2,
                                                     B2=back), "Pull up a loop"))
    tl_two = shaft_loop(TWO, X_REST, WORK)
    p_two = shaft_loop(TWO, X_SECOND, WORK)
    keys.append(Key(0.8 * s, TWO, FINGER_HIGH, hold(TWO, tp=tl_two, E=("H", tl_two[-1] * [1, 1.15, 1.15]),
                                                    Of=over_front, O=over_back, p=p_two, Hh=hole1, Hh2=hole2,
                                                    B2=back), "2 loops on the hook"))
    keys.append(Key(0.6 * s, TWO, FINGER_HIGH, keys[-1].hold, "2 loops on the hook"))
    # 4: yarn over again: the yarn comes up behind the ring, over its top and into the throat
    tl_c2 = shaft_loop(CATCH2, X_CATCH[0], WORK)
    p_c2 = shaft_loop(CATCH2, X_CATCH[1], WORK)
    th2 = CATCH2.world(THROAT)
    ob = BACK + (th2 - BACK) * 0.55
    finger2 = FINGER_HIGH
    keys.append(Key(0.9 * s, CATCH2, finger2, hold(CATCH2, tp=tl_c2, E=("H", tl_c2[-1] * [1, 1.15, 1.15]),
                                                   Of=over_front, O=over_back, p=p_c2, Hh=hole1, Hh2=hole2, B2=back,
                                                   Ob=("W", ob), t=at_throat), "Yarn over"))
    # 5: pull through both loops. The hook draws straight back along its shaft; the two loops stay where they are
    # in the air, slide down the shaft, over the narrowing head and off the tip, and close round the new loop
    # (holder "S": where the hook is decides how wide the loop is, nothing else)
    def slide(loop_local, x):
        c = CATCH2.world([x, 0.0, 0.0])
        ang = np.arctan2(loop_local[:, 2], loop_local[:, 1])
        return [("S", c, a) for a in ang]
    tp_s = slide(tl_c2, X_CATCH[0]); p_s = slide(p_c2, X_CATCH[1])
    back_off = X_CATCH[0] + 6.0
    mid = Pose(CATCH2.tip + CATCH2.axis * (X_CATCH[1] + 1.0), CATCH2.axis, CATCH2.up)
    through = Pose(CATCH2.tip + CATCH2.axis * back_off, CATCH2.axis, CATCH2.up)

    def hold_s(pose, **kw):
        h = hold(pose, **kw)
        for i in range(NL):
            h[("Tp", i)] = tp_s[i]; h[("P", i)] = p_s[i]
        return h
    common = dict(E=("W", CATCH2.world(tl_c2[-1] * [1, 1.15, 1.15])), Of=over_front, O=over_back, Hh=hole1,
                  Hh2=hole2, B2=back, Ob=("W", ob), t=at_throat)
    keys.append(Key(0.8 * s, mid, finger2, hold_s(mid, **common), "Pull through both loops"))
    keys.append(Key(0.8 * s, through, finger2, hold_s(through, **common), "Pull through both loops"))
    # 6: the yarn hand takes up the slack: the finger draws the yarn back and the new stitch snugs down on the ring
    tpf = ("W", np.array([fin[("Tp", i)] for i in range(NL)]))
    pf = ("W", np.array([fin[("P", i)] for i in range(NL)]))
    fin_hold = dict(tp=tpf, p=pf, E=W("E"), Of=W("Of"), O=W("O"), Hh=W("Hh"), Hh2=W("Hh2"), B2=W("B2"), Ob=W("Ob"))
    tug = FINGER_HIGH + unit(FINGER_HIGH - WORK) * 9.0
    keys.append(Key(0.7 * s, through, tug, hold(through, t=at_throat, **fin_hold), "Tighten: the yarn hand pulls"))
    # 7: back to rest with the new loop on the hook: one single crochet made
    keys.append(Key(0.8 * s, REST, FINGER_HIGH, hold(REST, t=tp_rest, **fin_hold), "1 single crochet", 0.0))
    return keys


# ----------------------------------------------------------------------------------------- the start
def ring_path():
    """The tail, two turns of the magic ring and the yarn that leaves the ring for the first loop on the hook.
    Ring frame (turns with the work)."""
    a0 = -0.95
    # the tail: a short end that lies along the outside of the ring, so it travels round with the ring as the
    # work turns instead of swinging out
    pts = [np.array([(R + RW + 3.4) * np.cos(a + np.pi / 2), (R + RW + 3.4) * np.sin(a + np.pi / 2), -1.2])
           for a in (a0 - 1.05, a0 - 0.75, a0 - 0.45)]
    pts.append(np.array([(R + RW + 1.6) * np.cos(a0 - 0.18 + np.pi / 2), (R + RW + 1.6) * np.sin(a0 - 0.18 + np.pi / 2), -0.4]))
    n = 60
    for k in range(2 * n + 1):
        a = a0 + 2 * np.pi * 2 * k / (2 * n)
        rad = R + RW - 2 * RW * np.clip((k - n * 0.85) / (n * 0.3), 0, 1)
        z = 1.0 * np.cos(np.pi * k / (2 * n))         # the second turn tucks behind where it crosses the tail
        pts.append(np.array([rad * np.cos(a + np.pi / 2), rad * np.sin(a + np.pi / 2), 0.35 * z]))
    # leaves the ring behind, up to the first loop, which is held like the top loop of a 'stitch 0'
    fin = final_points()
    b2 = rz(-DPHI) @ fin[("B2", 0)]
    ob = rz(-DPHI) @ fin[("Ob", 0)]
    pts += [b2, ob]
    return np.array(pts)


# ---------------------------------------------------------------------------------------- the timeline
@dataclass
class Lesson:
    stitches: int = 6
    tempo: tuple = (0.55, 0.8, 1.1, 1.5, 1.5, 1.5)    # the first stitch slowest
    turn: float = 1.3
    intro: float = 1.6
    close: float = 2.2          # pulling the tail closes the ring
    closed: float = 5.5         # radius the ring is pulled down to
    outro: float = 2.0
    fps: int = 30
    segs: list = field(default_factory=list)

    def __post_init__(self):
        t = self.intro
        self.segs = []
        for k in range(1, self.stitches + 1):
            tempo = self.tempo[min(k - 1, len(self.tempo) - 1)]
            keys = stitch_keys(first=(k == 1), tempo=tempo)
            t0 = t
            times = [t0]
            for kk in keys[1:]:
                times.append(times[-1] + kk.dur)
            self.segs.append(dict(k=k, keys=keys, times=times, t0=t0, t1=times[-1], turn=(times[-1], times[-1] + self.turn)))
            t = times[-1] + self.turn
        self.close_at = t
        self.duration = t + self.close + self.outro
        self.fin = final_points()
        self.ring = ring_path()

    # --- the camera
    def shot(self, t):
        """(view direction, distance, how much it looks at the hook's head rather than the top of the ring) for the
        move under way at time t. Each move of the first stitches has its own close view; later stitches are
        filmed from the front."""
        if t < self.intro or t > self.close_at:
            return SHOTS["wide"]
        sg = self.seg_at(t)
        times = sg["times"]
        if t > times[-1]:
            return SHOTS["wide"]
        i = int(np.clip(np.searchsorted(times, t), 1, len(times) - 1))
        name = MOVE_SHOTS[i]
        if sg["k"] > CLOSE_STITCHES:
            name = "side" if name == "side" else "front"
        return SHOTS[name]

    def camera(self, t, window=0.4, n=9):
        """Eye and target, smoothed over a short window so every cut is a glide: the target follows the hook's head,
        the view swings to the side that shows the move best."""
        ts = t + np.linspace(-window, window, n)
        w = np.exp(-0.5 * (np.linspace(-2, 2, n)) ** 2)
        d = np.zeros(3); dist = 0.0; tg = np.zeros(3)
        for tt, ww in zip(ts, w):
            v, ds, follow = self.shot(float(np.clip(tt, 0, self.duration)))
            st = self.state(float(np.clip(tt, 0, self.duration)))
            head = st["pose"].world([8.0, 0.0, 0.0])
            work = WORK - self.shrink(tt) * _radial(WORK)
            d += unit(v) * ww; dist += ds * ww; tg += (head * follow + work * (1 - follow)) * ww
        d = unit(d); dist /= w.sum(); tg /= w.sum()
        return dict(eye=tuple(tg + d * dist), target=tuple(tg), fov=24.0)

    # --- where are we
    def closing(self, t):
        """0 until the tail is pulled, 1 once the ring is closed."""
        return ease(np.clip((t - self.close_at) / self.close, 0, 1))

    def shrink(self, t):
        return (R - self.closed) * self.closing(t)

    def turned(self, t):
        """How many stitch turns the ring has made by time t (smooth), counting the start position as 1 turn
        before stitch 1, so stitch k is worked at turned == k."""
        kc = 1.0
        for sg in self.segs[:-1]:
            a, b = sg["turn"]
            kc += ease(np.clip((t - a) / ((b - a) * TURN_SPLIT), 0, 1))     # the fingers turn it, then re-grip
        return kc

    def seg_at(self, t):
        for sg in self.segs:
            if t <= sg["turn"][1] or sg is self.segs[-1]:
                return sg
        return self.segs[-1]

    # --- geometry of one moment
    def state(self, t):
        sg = self.seg_at(t)
        keys, times = sg["keys"], sg["times"]
        k = sg["k"]
        kc = self.turned(t)
        if t <= times[0]:
            i, e = 0, 0.0
        elif t >= times[-1]:
            i, e = len(keys) - 2, 1.0
        else:
            i = int(np.searchsorted(times, t) - 1)
            e = ease((t - times[i]) / (times[i + 1] - times[i]))
        ka, kb = keys[i], keys[i + 1]
        pose = blend_pose(ka.pose, kb.pose, e)
        finger = ka.finger + (kb.finger - ka.finger) * e      # the yarn hand moves in a plane behind the work
        Rw = rz((k - kc) * DPHI)            # the current stitch's frame (identity while it is worked)

        def place(h):
            if h[0] == "H":
                return pose.world(h[1])
            if h[0] == "W":
                return Rw @ h[1]
            if h[0] == "S":                   # a loop held in the air by the work, sliding off the hook
                c = Rw @ h[1]
                x = (c - pose.tip) @ pose.axis
                rr = head_r(x) + YR + 0.1 if x > -YR else 2 * YR + 0.1
                rot = pose.rot
                return c + rr * (np.cos(h[2]) * rot[:, 1] + np.sin(h[2]) * rot[:, 2])
            return None

        pts = []
        for name in CHAIN:
            a = place(ka.hold[name]); b = place(kb.hold[name])
            pts.append((a, b))
        live = ka.live + (kb.live - ka.live) * e
        # 'seg' points lie on the strand: where the throat is closest to the line between their known neighbours
        throat = pose.world(THROAT)
        for side in (0, 1):
            known = [p[side] for p in pts] + [finger]
            idx = [j for j, q in enumerate(known) if q is not None]
            for j, q in enumerate(known[:-1]):
                if q is None:
                    lo = max(x for x in idx if x < j) if any(x < j for x in idx) else None
                    hi = min(x for x in idx if x > j)
                    a = known[lo] if lo is not None else known[hi]
                    pts[j] = (_seg_point(throat, a, known[hi]), pts[j][1]) if side == 0 else \
                             (pts[j][0], _seg_point(throat, a, known[hi]))
        live_pts = np.array([a + (b - a) * e for a, b in pts])
        step = kb.step if e > 0 or i > 0 else ka.step
        dr = self.shrink(t)
        if dr > 0:
            pose = Pose(pose.tip - dr * _radial(WORK), pose.axis, pose.up)
        return dict(k=k, kc=kc, pose=pose, finger=finger, live=live_pts, live_mix=live, step=step,
                    done=k - 1 + (1 if (t >= times[-1] - 1e-6) else 0))

    def yarn(self, t):
        """Control points of the whole yarn, from the tail to the finger, and the colour mix of each."""
        st = self.state(t)
        k, kc = st["k"], st["kc"]
        R0 = rz((0 - kc) * DPHI + DPHI * 0)   # ring frame: stitch j's frame is the ring frame turned by j*DPHI
        pts = [R0 @ p for p in self.ring]
        mix = [0.0] * len(pts)
        for j in range(1, k):
            Rj = rz((j - kc) * DPHI)
            for name in OWN:
                pts.append(Rj @ self.fin[name]); mix.append(0.0)
        live = st["live"]
        n_own = len(OWN)
        for q, p in enumerate(live):
            pts.append(p); mix.append(st["live_mix"] if q < n_own else 1.0 * max(st["live_mix"], 0.0))
        dr = self.shrink(t)
        if dr > 0:                            # the ring is pulled closed: everything slides towards the centre
            pts = [p - dr * _radial(p) for p in pts]
            tail = unit(pts[0] - pts[1])
            for q, k in enumerate((2.5, 1.8, 1.1, 0.5)):          # the tail is what is pulled: it gets longer
                pts[q] = pts[q] + tail * dr * k
        f = st["finger"]
        pts += [f] + over_finger(f)
        mix += [st["live_mix"]] * 3
        # the loop that waits on the hook belongs to the stitch in work: light while it is worked
        return np.array(pts), np.array(mix), st


# ------------------------------------------------------------------------------------------- yarn curve
def _dedupe(P, M, tol=0.25, straight=0.05):
    """Drop control points that sit on top of the one before, or on the straight line between their neighbours
    (a point on a straight strand adds nothing but would bend the spline near it)."""
    keep = [0]
    for i in range(1, len(P)):
        if np.linalg.norm(P[i] - P[keep[-1]]) > tol:
            keep.append(i)
    keep.append(len(P) - 1) if keep[-1] != len(P) - 1 else None
    out = [keep[0]]
    for j in range(1, len(keep) - 1):
        a, p, b = P[out[-1]], P[keep[j]], P[keep[j + 1]]
        if np.linalg.norm(p - _seg_point(p, a, b)) > straight or np.linalg.norm(M[keep[j]] - M[out[-1]]) > 1e-6:
            out.append(keep[j])
    out.append(keep[-1])
    return P[out], M[out]


def curve(P, M, d=D):
    """Smooth centripetal Catmull-Rom through the control points, resampled every d mm along its length."""
    P, M = _dedupe(np.asarray(P, float), np.asarray(M, float))
    Q = np.concatenate([P[:1] * 2 - P[1:2], P, P[-1:] * 2 - P[-2:-1]])
    dense = []; dm = []
    for i in range(len(P) - 1):
        p0, p1, p2, p3 = Q[i], Q[i + 1], Q[i + 2], Q[i + 3]
        t0 = 0.0
        t1 = t0 + np.linalg.norm(p1 - p0) ** 0.5 + 1e-6
        t2 = t1 + np.linalg.norm(p2 - p1) ** 0.5 + 1e-6
        t3 = t2 + np.linalg.norm(p3 - p2) ** 0.5 + 1e-6
        m = max(2, int(np.linalg.norm(p2 - p1) / (d * 0.5)) + 1)
        tt = np.linspace(t1, t2, m, endpoint=False)[:, None]
        A1 = (t1 - tt) / (t1 - t0) * p0 + (tt - t0) / (t1 - t0) * p1
        A2 = (t2 - tt) / (t2 - t1) * p1 + (tt - t1) / (t2 - t1) * p2
        A3 = (t3 - tt) / (t3 - t2) * p2 + (tt - t2) / (t3 - t2) * p3
        B1 = (t2 - tt) / (t2 - t0) * A1 + (tt - t0) / (t2 - t0) * A2
        B2 = (t3 - tt) / (t3 - t1) * A2 + (tt - t1) / (t3 - t1) * A3
        dense.append((t2 - tt) / (t2 - t1) * B1 + (tt - t1) / (t2 - t1) * B2)
        u = np.linspace(0, 1, m, endpoint=False)
        dm.append(M[i] * (1 - u) + M[i + 1] * u)
    dense.append(P[-1:]); dm.append(M[-1:])
    X = np.concatenate(dense); MM = np.concatenate(dm)
    s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(X, axis=0), axis=1))])
    ss = np.arange(0, s[-1], d)
    p = np.stack([np.interp(ss, s, X[:, j]) for j in range(3)], 1)
    mix = np.interp(ss, s, MM)
    return p, ss, mix


def frame_vectors(p):
    """A material frame by parallel transport from the tail end. The tail never moves, so the frame of every part of
    the yarn that has not moved is the same from one picture to the next: the plies never crawl along a still yarn."""
    t = np.empty_like(p)
    t[1:-1] = p[2:] - p[:-2]; t[0] = p[1] - p[0]; t[-1] = p[-1] - p[-2]
    t /= np.maximum(np.linalg.norm(t, axis=1, keepdims=True), 1e-12)
    m = np.zeros_like(p)
    a = np.cross(t[0], [0.0, 0.0, 1.0]); m[0] = a / np.linalg.norm(a)
    for i in range(1, len(p)):
        v = m[i - 1] - t[i] * (m[i - 1] @ t[i])
        nv = np.linalg.norm(v)
        m[i] = v / nv if nv > 1e-9 else m[i - 1]
    return m


FINGER_DIR = unit([1.0, -0.15, 0.0])     # the index finger points at the work from the left


def finger_prims(f):
    """The yarn hand's index finger, the yarn lying over its middle bone at f. Round cones, skin coloured."""
    d = FINGER_DIR
    n = unit(np.array([0.0, 1.0, 0.0]) - d * d[1])
    c = f - n * (YR + 7.2)
    J = [c - d * 34.0, c - d * 9.0, c + d * 9.0, c + d * 19.0]
    Rr = [8.6, 7.6, 7.0, 6.2]
    prims = np.array([np.concatenate([J[i], J[i + 1], [Rr[i], Rr[i + 1]]]) for i in range(3)])
    pattr = np.array([np.concatenate([SKIN, [0.0, 0, 0, 0]]), np.concatenate([SKIN, [0.0, 0, 0, 0]]),
                      np.concatenate([SKIN, [1.0], n])])
    return prims, pattr


def over_finger(f):
    """Where the yarn goes after the finger: along its top and away to the rest of the yarn hand."""
    d = FINGER_DIR
    n = unit(np.array([0.0, 1.0, 0.0]) - d * d[1])
    return [f - d * 16.0 + n * 1.2, f - d * 70.0 + n * 8.0]


def _finger(tip, d, n, radii=(7.6, 6.9, 6.3, 5.6), lengths=(34.0, 14.0, 10.0), nail=True):
    """A finger as three round cones, from its knuckle to the ball of the tip at `tip`, pointing along d; n is the
    nail side."""
    J = [tip]
    for L in lengths[::-1]:
        J.insert(0, J[0] - d * L)
    prims = [np.concatenate([J[i], J[i + 1], [radii[i], radii[i + 1]]]) for i in range(3)]
    pattr = [np.concatenate([SKIN, [0.0, 0, 0, 0]])] * 2 + [np.concatenate([SKIN, [1.0 if nail else 0.0], n])]
    return prims, pattr


GRIP = np.pi / 2 - 1.5 * DPHI          # where the left thumb and middle finger pinch the ring (right of the work)


def holding_hand(lesson, t):
    """The left thumb (in front) and middle finger (behind) that pinch the ring. They turn the ring between stitches:
    they hold it and turn it, then let go and move back to their place. Nothing else turns the ring."""
    ang, lift = GRIP, 0.0
    for sg in lesson.segs[:-1]:
        a, b = sg["turn"]
        if a <= t <= b:
            u = (t - a) / (b - a)
            if u < TURN_SPLIT:
                ang = GRIP - DPHI * ease(u / TURN_SPLIT)
            else:
                v = (u - TURN_SPLIT) / (1 - TURN_SPLIT)
                ang = GRIP - DPHI * (1 - ease(v)); lift = 5.0 * np.sin(np.pi * v)
    rr = R - lesson.shrink(t)
    rad = np.array([np.cos(ang), np.sin(ang), 0.0])
    ring_pt = rad * rr
    prims, pattr = [], []
    for side in (1.0, -1.0):                       # thumb in front, middle finger behind
        ez = np.array([0.0, 0.0, side])
        r_tip = 5.8 if side > 0 else 5.4
        tip = ring_pt + ez * (YR + r_tip + 0.6 + lift) + rad * 0.5
        d = unit(-rad + np.array([0.0, 0.25 if side > 0 else -0.1, 0.0]) - ez * 0.12)   # lies along the ring
        n = unit(ez - d * (ez @ d))
        P, A = _finger(tip, d, n, radii=(8.0, 7.2, 6.5, 5.8) if side > 0 else (7.4, 6.6, 6.0, 5.4))
        prims += P; pattr += A
    return prims, pattr


def tail_pinch(lesson, t, tail_end, tail_dir):
    """The fingers that pull the tail to close the ring: they come in, take the tail's end and draw it out."""
    c = np.clip((t - (lesson.close_at - 0.7)) / 0.7, 0, 1)
    if c <= 0:
        return [], []
    tip0 = tail_end + tail_dir * 3.0
    come = (1 - ease(c)) * 60.0
    prims, pattr = [], []
    for side in (1.0, -1.0):
        ez = np.array([0.0, 0.0, side])
        tip = tip0 + ez * (YR + 5.0) + tail_dir * come
        d = unit(-tail_dir * 0.9 - ez * 0.4)
        n = unit(ez - d * (ez @ d))
        P, A = _finger(tip, d, n, radii=(7.0, 6.4, 5.8, 5.2))
        prims += P; pattr += A
    return prims, pattr


def push_out(p, prims, gap=0.05, rounds=4):
    """No yarn inside a finger: move every yarn sample that a finger overlaps to the finger's surface. This is a
    fit, not physics; with the fingers placed on the yarn it only flattens the contact."""
    p = p.copy()
    for c in list(prims) * rounds:              # a sample pushed out of one bone can land in the next one
        a, b, ra, rb = c[:3], c[3:6], c[6], c[7]
        ab = b - a; L2 = ab @ ab
        u = np.clip((p - a) @ ab / L2, 0, 1)
        q = a + u[:, None] * ab
        v = p - q
        dist = np.linalg.norm(v, axis=1)
        need = ra + (rb - ra) * u + YR + gap
        hit = dist < need
        if hit.any():
            dirn = v[hit] / np.maximum(dist[hit], 1e-9)[:, None]
            p[hit] = q[hit] + dirn * need[hit][:, None]
    return p


def scene(lesson: Lesson, t):
    P, M, st = lesson.yarn(t)
    p, s, mix = curve(P, M)
    col = YARN[None, :] * (1 - mix[:, None]) + LIVE[None, :] * mix[:, None]
    fp, fa = finger_prims(st["finger"])
    hp, ha = holding_hand(lesson, t)
    tp, ta = tail_pinch(lesson, t, P[0], unit(P[0] - P[1]))
    prims = np.array(list(fp) + hp + tp); pattr = np.array(list(fa) + ha + ta)
    p = push_out(p, prims)
    m = frame_vectors(p)
    groups = [[0, len(fp)]]
    k = len(fp)
    for n in [3] * ((len(hp) + len(tp)) // 3):
        groups.append([k, k + n]); k += n
    sc = dict(yarn=dict(p=p, r=np.full(len(p), YR), s=s, m=m, col=col), H=st["pose"].H(), prims=prims, pattr=pattr,
              groups=np.array(groups), ksm=3.0, plane=(0.0, 0.0, 1.0, 90.0))
    return sc, st


def picture(lesson, t, size=(540, 960), aa=2, camera=None):
    c = lesson.camera(t); c.update(camera or {})
    cam = render.camera(c["eye"], c["target"], fov_y=c["fov"])
    sc, st = scene(lesson, t)
    return render.render(sc, cam, size, aa=aa, look=LOOK), st


# ------------------------------------------------------------------------------------------ captions
def overlay(img, st, lesson, t):
    from PIL import Image, ImageDraw
    from .show import _font, NAVY, CREAM, YELLOW
    img = Image.fromarray(img) if not isinstance(img, Image.Image) else img
    W, Hh = img.size
    lay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    dr = ImageDraw.Draw(lay)
    if t < lesson.intro:
        f1 = _font("Unbounded-Bold.ttf", int(W * 0.085)); f2 = _font("Unbounded-Bold.ttf", int(W * 0.055))
        for txt, f, y, col in (("MAGIC RING", f1, 0.07, CREAM), ("+ 6 SINGLE CROCHET", f2, 0.135, YELLOW)):
            tw = dr.textlength(txt, font=f)
            dr.text(((W - tw) / 2, Hh * y), txt, font=f, fill=col, stroke_width=int(W * 0.008), stroke_fill=NAVY)
        cap = "Magic ring, 1 loop on the hook"
    else:
        n = lesson.stitches
        r = int(W * 0.017); gap = int(W * 0.052); x0 = W / 2 - gap * (n - 1) / 2; y = int(Hh * 0.07); pad = int(W * 0.03)
        dr.rounded_rectangle([x0 - r - pad, y - r - pad * 0.7, x0 + gap * (n - 1) + r + pad, y + r + pad * 0.7],
                             radius=r + pad, fill=CREAM + (235,))
        for k in range(n):
            cx = x0 + gap * k
            box = [cx - r, y - r, cx + r, y + r]
            if k < st["done"]:
                dr.ellipse(box, fill=NAVY)
            elif k == st["k"] - 1:
                dr.ellipse(box, fill=YELLOW, outline=NAVY, width=max(2, r // 4))
            else:
                dr.ellipse(box, outline=NAVY, width=max(2, r // 4))
        cap = st["step"]
        if t > lesson.duration - lesson.outro:
            cap = "%d single crochet in the ring" % n
        elif t > lesson.close_at:
            cap = "Pull the tail to close the ring"
        elif st["k"] > 0 and cap:
            cap = "%s" % cap
    if cap:
        f = _font("Unbounded-Bold.ttf", int(W * 0.056))
        while dr.textlength(cap, font=f) > W * 0.92 and f.size > 16:
            f = _font("Unbounded-Bold.ttf", f.size - 2)
        tw = dr.textlength(cap, font=f)
        y = int(Hh * 0.85)
        dr.text(((W - tw) / 2, y), cap, font=f, fill=CREAM, stroke_width=int(W * 0.008), stroke_fill=NAVY)
        sub = "stitch %d of %d" % (st["k"], lesson.stitches) if lesson.intro <= t <= lesson.close_at else ""
        if sub:
            f2 = _font("Onest-SemiBold.ttf", int(W * 0.038))
            tw = dr.textlength(sub, font=f2)
            dr.text(((W - tw) / 2, y + f.size * 1.35), sub, font=f2, fill=NAVY)
    return Image.alpha_composite(img.convert("RGBA"), lay).convert("RGB")


# --------------------------------------------------------------------------------------------- film
_JOB = {}


def _one(i):
    from PIL import Image
    L = _JOB["lesson"]; t = i / L.fps
    out = os.path.join(_JOB["dir"], "%05d.jpg" % i)
    if os.path.exists(out):
        return out
    img, st = picture(L, t, _JOB["size"], _JOB["aa"])
    overlay(img, st, L, t).save(out, quality=93)
    return out


def film(out, stitches=6, size=(540, 960), aa=2, work=None, frames=None, say=print):
    """Render the lesson to an mp4. The renderer runs its own threads, so frames are drawn one after another;
    pictures already in `work` are kept (a cut-short render goes on where it stopped)."""
    from .lesson import encode
    L = Lesson(stitches=stitches)
    work = work or os.path.splitext(out)[0] + "_frames"
    os.makedirs(work, exist_ok=True)
    n = int(L.duration * L.fps)
    idx = list(range(n)) if frames is None else list(frames)
    _JOB.update(lesson=L, dir=work, size=size, aa=aa)
    say("%d frames, %.1f s" % (len(idx), L.duration))
    pics = []
    for j, i in enumerate(idx):
        pics.append(_one(i))
        if j % 100 == 99:
            say("%d / %d" % (j + 1, len(idx)))
    if frames is None:
        encode(pics, out, L.fps)
    return pics
