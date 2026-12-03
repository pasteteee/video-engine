"""The growth shot (vengine.yarn.grow.Grow, with the hook) on the cozy set: a crocheted mat and yarn balls."""
from __future__ import annotations

import math

import numpy as np

from vengine.yarn.grow import Grow, FPS, _smoothstep


class GrowSet(Grow):
    def __init__(self, spec, props, prop_pal, **kw):
        super().__init__(spec, **kw)
        pal = np.asarray(self.rn.palette, float)
        self.prop_c0 = len(pal)
        self.rn.palette = np.concatenate([pal, np.asarray(prop_pal, float)])
        scene = [self.X] + [Xc for _, _, Xc in self.core]
        n0 = sum(len(s) for s in scene)
        self.props = []
        for Xp, Dp, Cp in props:
            self.props.append((Xp, Dp, np.asarray(Cp, np.int32) + self.prop_c0, n0 + np.arange(len(Xp))))
            n0 += len(Xp)
        self.rn.set_scene(np.concatenate(scene + [p[0] for p in props]))
        # the floor plane: under the mat
        self.rn.plane_p[1] = min(float(np.min(p[0][:, 1])) for p in props) - 0.5 * self.rn.r

    def _draw(self, t):
        X, D, C, NY = self.X, self.D, self.C, self.NY
        nf = self.prog(t) * NY
        face = self.face_at(t)
        n = max(min(NY, int(math.ceil(nf)) + 1), 30)
        idx = [np.arange(n)]
        rs = [np.clip((nf - np.arange(n)) / self.taper, 0.0, 1.0) ** 0.5]
        nface = len(X) - NY
        if face > 0 and nface > 0:
            ff = face * nface
            m = min(nface, int(math.ceil(ff)) + 1)
            idx.append(NY + np.arange(m))
            rs.append(np.clip((ff - np.arange(m)) / self.taper, 0.0, 1.0) ** 0.5)
        Xs = [X[i] for i in idx]; Ds = [D[i] for i in idx]; Cs = [C[i] for i in idx]; sh = list(idx)
        for (s0, s1, Xc), off in zip(self.core, self.core_off):
            m = min(n, s1) - s0
            if m > 20:
                Xs.append(Xc[:m]); Ds.append(D[s0:s0 + m]); Cs.append(C[s0:s0 + m] + self.NP)
                rs.append(np.clip((nf - (s0 + np.arange(m))) / self.taper, 0.0, 1.0) ** 0.5)
                sh.append(off + np.arange(m))
        for Xp, Dp, Cp, sp_idx in self.props:
            Xs.append(Xp); Ds.append(Dp); Cs.append(Cp); rs.append(np.ones(len(Xp))); sh.append(sp_idx)
        sp = self.spheres.copy()
        if len(sp):
            sp[:, 3] *= _smoothstep((face - 0.35) / 0.4)
        k = t * FPS
        return self.rn.render(np.concatenate(Xs), np.concatenate(Ds), self.cam_at(k), colnode=np.concatenate(Cs),
                              radius=np.concatenate(rs), spheres=sp, gap=2.0, shape_idx=np.concatenate(sh),
                              details=getattr(self.toy, 'details', None), details_t=face,
                              capsules=self.hook.capsules(t) if self.hook is not None else None)


class RoundsGrow(GrowSet):
    """Growth shot where the hook always works the newest stitch.

    Instead of a time-lapse of the whole toy (rounds flying by too fast for a hook to follow), chosen rounds are shown
    at a crochet pace the eye can follow (about a second a round), with jump cuts between them.  sched: list of
    (piece name, first round, last round, seconds per round).  Everything between two entries appears made at the cut."""

    def __init__(self, spec, props, prop_pal, sched, face_s=1.4, **kw):
        self.sched_spec = sched
        self.face_s = face_s
        super().__init__(spec, props, prop_pal, **kw)
        if self.hook is not None:
            from vengine.yarn.hook import HookRig
            te = self.T_end / self.dur
            self.hook = HookRig(self, self.hook_pal, hook_mm=float((spec.get('yarn') or {}).get('hook_mm', 4.0)),
                                per_stitch=True, enter=0.3, leave=(te - 0.005, te + 0.06))
            # placed on the newest stitch (per_stitch), but drawn with the steady dip: a full in-and-out cycle for every
            # stitch would run at 10-60 cycles a second here and strobe
            self.hook.per_stitch = False

    def _sched(self):
        if getattr(self, '_segs', None) is not None:
            return self._segs
        by = {p['name']: p for p in self.pieces}
        segs, t = [], 0.0
        for name, r0, r1, spr in self.sched_spec:
            p = by[name]
            cum = np.concatenate([[0], np.cumsum(p['counts'])])
            nps = (p['end'] - p['start']) / cum[-1]
            for r in range(r0, r1 + 1):
                a = p['start'] + cum[r - 1] * nps
                b = p['start'] + cum[r] * nps
                segs.append((t, t + spr, a, b))
                t += spr
        self._segs, self.T_end = segs, t
        self.cuts = [s[0] for i, s in enumerate(segs) if i and abs(s[2] - segs[i - 1][3]) > 1]
        return segs

    def prog(self, t):
        segs = self._sched()
        if t >= self.T_end:
            return 1.0
        for t0, t1, a, b in segs:
            if t < t1:
                u = max(0.0, (t - t0) / (t1 - t0))
                return (a + (b - a) * u) / self.NY
        return 1.0

    def face_at(self, t):
        self._sched()
        return _smoothstep((t - self.T_end - 0.1) / self.face_s)
