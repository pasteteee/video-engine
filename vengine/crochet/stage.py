"""Stage: runs the world frame by frame while the kinematic actors (hook, feed point, grips, finger cones) are
moved from where they are to where the choreography wants them. Records one snapshot per frame."""
from __future__ import annotations

import numpy as np

from . import rope
from .moves import Hook, SLOT_B, blend, ease
from .sim import World


class Stage:
    def __init__(self, world: World, hook: Hook, fps=30, sub=6):
        self.w = world; self.hook = hook; self.fps = fps; self.sub = sub
        self.frames = []            # snapshots
        self.record = True
        self.label = ""
        self.cones_fn = None        # callable() -> (cones, mu) for the hands at the current pose
        self.extra = {}             # anything the choreography wants stored with each frame (hand poses)
        self.max_speed = 0.0
        self.eye = None             # link the hook's throat holds (it may slide through, it cannot jump out)
        self.loops = []             # [link, x]: loops the hook carries on its shaft, nearest the tip first
        self.slide_thr = 0.06
        self.relax = 0; self.tol = 0.15       # extra solver passes while the yarn is strained
        world.set_hook(hook.H())

    def snap(self):
        w = self.w
        self.frames.append(dict(x=w.x[:w.n].copy(), sq=w.squeeze[:w.n].copy(), H=w.H.copy(),
                                label=self.label, moved=w.moved, extra=dict(self.extra)))

    def go(self, frames, hook: Hook | None = None, feed=None, grips=None, pivot=None, on_step=None, linear=False):
        """Move to the targets over `frames` frames. grips: {link: target point}."""
        w = self.w
        h0 = self.hook.copy()
        f0 = w.feed["S"].copy() if w.feed is not None else None
        g0 = {i: np.array(w.grips[i], float) for i in (grips or {})}
        total = frames * self.sub
        for k in range(total):
            s = (k + 1) / total
            s = s if linear else ease(s)
            if hook is not None:
                self.hook = blend(h0, hook, s, pivot)
                w.set_hook(self.hook.H())
            else:
                w.set_hook(self.hook.H())
            if feed is not None and f0 is not None:
                w.feed["S"] = f0 * (1 - s) + np.asarray(feed, float) * s
            if grips:
                for i, p in grips.items():
                    w.grips[i] = g0[i] * (1 - s) + np.asarray(p, float) * s
            if on_step is not None:
                on_step(s)
            self._carry()
            if self.cones_fn is not None:
                c, mu = self.cones_fn()
                w.set_cones(c, mu)
            w.step()
            for _ in range(self.relax):          # bodies stand still until the yarn has caught up with them
                if float((np.linalg.norm(np.diff(w.x[:w.n], axis=0), axis=1) - w.d).max()) < self.tol:
                    break
                w.step()
            self._slide()
            if (k + 1) % self.sub == 0 and self.record:
                self.snap()

    def hold_in_throat(self, link):
        self.release()
        self.eye = int(link)
        self.w.grips[self.eye] = self.hook.world(SLOT_B)

    def release(self):
        if self.eye is not None:
            self.w.grips.pop(self.eye, None)
            self.eye = None

    def shaft_point(self, x):
        """Where the top of a loop sits when it hangs on the shaft at x (does not depend on how the hook is rolled)."""
        h = self.hook
        u = np.array([0.0, 1.0, 0.0]); u = u - h.axis * (u @ h.axis); u = u / np.linalg.norm(u)
        return h.tip + h.axis * x + u * (rope.HOOK_R + self.w.r + 0.1)

    def _carry(self):
        w = self.w
        if self.eye is not None:
            w.grips[self.eye] = self.hook.world(SLOT_B)
        for link, x in self.loops:
            w.grips[link] = self.shaft_point(x)

    def _slide1(self, e, thr):
        w = self.w; x = w.x
        if e < 2 or e > w.n - 3:
            return e
        sp = np.linalg.norm(x[e + 1] - x[e]) - w.d
        sm = np.linalg.norm(x[e] - x[e - 1]) - w.d
        step = -1 if sp - sm > thr else (1 if sm - sp > thr else 0)
        if step and (e + step) not in w.grips:
            p = w.grips.pop(e)
            w.grips[e + step] = p
            return e + step
        return e

    def _slide(self, thr=None):
        """The hook is a pulley, not a clamp: when one side of a held yarn is tauter than the other, the yarn runs
        through by one link."""
        thr = self.slide_thr if thr is None else thr
        if self.eye is not None:
            self.eye = self._slide1(self.eye, thr)
        for L in self.loops:
            L[0] = self._slide1(L[0], thr)

    def to_shaft(self, x, frames=10, advance=True):
        """Guide the loop held in the throat out of the mouth and onto the shaft at x (throat up)."""
        w = self.w; e = self.eye
        if e is None:
            return
        self.eye = None
        top = rope.HOOK_R + w.r + 0.1
        up = Hook(self.hook.tip, self.hook.axis, (0, 1, 0))
        lA = np.array(SLOT_B, float); lM = np.array([rope.SLOT_MX + 0.6, top, 0.0]); lB = np.array([x, top, 0.0])
        h0 = self.hook.copy()
        total = frames * self.sub
        for k in range(total):
            s = ease((k + 1) / total)
            if advance:                      # the hook slides forward through the loop; the loop stays where it is
                self.hook = Hook(h0.tip - h0.axis * (x - SLOT_B[0]) * s, h0.axis, h0.up)
            lp = lA + (lM - lA) * (s / 0.5) if s < 0.5 else lM + (lB - lM) * ((s - 0.5) / 0.5)
            w.grips[e] = Hook(self.hook.tip, self.hook.axis, (0, 1, 0)).world(lp)
            self._carry()
            w.set_hook(self.hook.H())
            w.step()
            if (k + 1) % self.sub == 0 and self.record:
                self.snap()
        self.loops.insert(0, [e, float(x)])

    def hold(self, frames):
        self.go(frames)
