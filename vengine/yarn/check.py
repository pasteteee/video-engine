"""Self-check of a lesson's geometry, run before any frame is shown to a person.

A lesson with a live stitch (stitch.StitchRig) is real geometry: yarn nodes, hook and hand capsules.  So the things
a viewer would call broken can be measured without rendering:

  yarn-in-hook     the live yarn's tube cuts into the hook
  yarn-in-hand     ... into a finger or the palm
  yarn-in-yarn     two stretches of the live yarn share a place
  yarn-in-fabric   the live yarn runs through the stitches already made
  fabric-in-hook   a finished stitch is not pushed aside by the hook
  hook-in-hand     the hook cuts through a finger of the yarn hand
  joint-range      a finger joint is bent further than a joint goes, or backwards
  bone-length      a finger bone changes its length (a finger stretched like rubber)
  joint-jump       a joint turns faster than a hand can
  guide-gap        the simulated yarn cannot follow the choreography (it asks for the impossible)
  yarn-pop         yarn appears, vanishes or jumps between two frames (a loop from nowhere)
  hook-jump        the hook teleports

    python -m vengine.yarn.check first-sc            # the table, exit code 1 when something is over its limit
    python -m vengine.yarn.check first-sc --every 3  # every third frame
"""
from __future__ import annotations

import math
import sys

import numpy as np

FPS = 30

# limits, in units of the yarn's radius ry unless said otherwise
LIMITS = {
    'yarn-in-hook': 0.30, 'yarn-in-hand': 0.35, 'yarn-in-yarn': 0.70, 'yarn-in-fabric': 0.80,
    'fabric-in-hook': 0.45, 'hook-in-hand': 0.6,
    'guide-gap': 3.0, 'joint-range': 0.0, 'bone-length': 0.05, 'joint-jump': 0.12, 'yarn-pop': 0.0, 'hook-jump': 0.0,
}


def _cap_depth(X, caps, rx):
    """Per point: how deep a tube of radius rx round it sits in the capsules (mm, <= 0: clear), and which capsule."""
    X = np.asarray(X, float)
    best = np.full(len(X), -1e9)
    who = np.zeros(len(X), int)
    for ci, c in enumerate(np.asarray(caps, float)):
        a, b, rr = c[0:3], c[3:6], c[6]
        ba = b - a
        u = np.clip(((X - a) @ ba) / (float(ba @ ba) + 1e-12), 0.0, 1.0)
        d = np.linalg.norm(X - (a + u[:, None] * ba), axis=1)
        dep = rr + rx - d
        m = dep > best
        best[m], who[m] = dep[m], ci
    return best, who


def _caps_depth(H, C):
    """How deep the capsules H cut into the capsules C (mm)."""
    from .stitch import cap_depth
    u = np.linspace(0.0, 1.0, 9)[None, :, None]
    P = (H[:, None, 0:3] * (1 - u) + H[:, None, 3:6] * u).reshape(-1, 3)
    r = np.repeat(H[:, 6], 9)
    C = np.asarray(C, float)
    A, BA = C[:, 0:3], C[:, 3:6] - C[:, 0:3]
    XA = P[:, None, :] - A[None]
    uu = np.clip((XA * BA[None]).sum(2) / ((BA * BA).sum(1) + 1e-12)[None], 0.0, 1.0)
    d = np.linalg.norm(XA - uu[..., None] * BA[None], axis=2)
    return float((C[None, :, 6] + r[:, None] - d).max())


def _hausdorff(A, B):
    from scipy.spatial import cKDTree
    if len(A) == 0 or len(B) == 0:
        return 0.0
    return float(cKDTree(B).query(A)[0].max())


def finger_angles(pts):
    """Flexion of the two joints of a finger given its four joint points (radians, signed: positive bends the way
    the finger's first bend goes), and its three bone lengths."""
    d = [pts[i + 1] - pts[i] for i in range(3)]
    L = [float(np.linalg.norm(v)) for v in d]
    d = [v / (l + 1e-12) for v, l in zip(d, L)]
    n0 = np.cross(d[0], d[1])
    out = []
    for i in (0, 1):
        n = np.cross(d[i], d[i + 1])
        a = math.atan2(float(np.linalg.norm(n)), float(d[i] @ d[i + 1]))
        out.append(a if float(n @ n0) >= -1e-9 else -a)
    return out, L


class Report:
    def __init__(self):
        self.rows = {}
        self.trace = {}

    def add(self, kind, t, value, note=''):
        self.trace.setdefault(round(t, 4), {})[kind] = float(value)
        r = self.rows.get(kind)
        if r is None or value > r[1]:
            self.rows[kind] = (t, float(value), note, (r[3] if r else 0))
        if value > LIMITS_ABS.get(kind, 0.0):
            t0, v0, n0, cnt = self.rows[kind]
            self.rows[kind] = (t0, v0, n0, cnt + 1)

    def bad(self):
        return {k: v for k, v in self.rows.items() if v[1] > LIMITS_ABS.get(k, 0.0)}

    def text(self):
        out = ['%-15s %8s %8s %7s  %s' % ('check', 'worst', 'limit', 'frames', 'at')]
        for k in LIMITS:
            if k not in self.rows:
                continue
            t, v, note, cnt = self.rows[k]
            out.append('%-15s %8.2f %8.2f %7d  t=%.2f %s %s' % (k, v, LIMITS_ABS[k], cnt, t, note,
                                                                 '' if v <= LIMITS_ABS[k] else '<-- FAIL'))
        return '\n'.join(out)


LIMITS_ABS = dict(LIMITS)


def check(g, every=1, t0=None, t1=None, log=None):
    """Audit the lesson g (tutorial.Lesson) over its live frames.  Returns a Report."""
    from scipy.spatial import cKDTree
    from .hands import SEG
    rig = g.rig
    ry = rig.ry
    for k in ('yarn-in-hook', 'yarn-in-hand', 'yarn-in-yarn', 'yarn-in-fabric', 'fabric-in-hook', 'hook-in-hand', 'guide-gap'):
        LIMITS_ABS[k] = LIMITS[k] * ry
    LIMITS_ABS['yarn-pop'] = 0.0
    rep = Report()
    hands = getattr(g, 'hands', None)
    skip = int(math.ceil(3.2 * ry / 0.5))
    prev = None
    for k in range(0, g.NF, every):
        t = k / FPS
        if (t0 is not None and t < t0) or (t1 is not None and t > t1):
            continue
        G = g.geometry(t)
        if G is None:
            prev = None
            continue
        S, Y, Xf, tools = G['S'], G['Y'], G['Xf'], G['tools']
        P = S['P']
        away = float(g.hook_away(t))
        tag = 'st %d ph %d e %.2f' % (S['m'], P['ph'], P['e'])
        hook = rig.hook_caps(P, contact=True)
        hole = S['fr']['hole']
        # the yarn that is in the picture: up to where it runs off to the ball
        work = Y[:max(8, len(Y) - int(60.0 / 0.5))]
        d, who = _cap_depth(work, hook, ry)
        rep.add('yarn-in-hook', t, d.max(), tag + ' cap %d' % who[int(d.argmax())])
        if hands is not None:
            sk = hands.skin(t)[:, :7]
            d, who = _cap_depth(work, sk, ry)
            rep.add('yarn-in-hand', t, d.max(), tag + ' cap %d node %d/%d' % (who[int(d.argmax())], int(d.argmax()),
                                                                              len(work)))
            # the hook against the yarn hand (the hook hand holds it, that contact is meant)
            _, yrows = hands._rows(t)
            yr = np.asarray(yrows, float)
            yr = yr[np.round((yr[:, 8] - 7.0) * 10.0) < 6][:, :7]
            near = np.linalg.norm(0.5 * (yr[:, 0:3] + yr[:, 3:6]) - P['tip'], axis=1) < 70.0
            dep = _caps_depth(hook[:28], yr[near]) if near.any() else 0.0
            rep.add('hook-in-hand', t, dep, tag)
            # joints
            Lh = hands._yarn(t, S['hfr'])[0]
            ang = {}
            for f, pts in list(Lh.j.items()) + [('hook-' + f, p) for f, p in hands.R_hook.j.items()]:
                a, L = finger_angles(np.asarray(pts, float))
                base = f.replace('hook-', '')
                rep.add('bone-length', t, max(abs(l - s) for l, s in zip(L, SEG[base])), f)
                lo, hi = (-0.25, 1.75) if base != 'thumb' else (-0.6, 1.5)
                for j, x in enumerate(a):
                    rep.add('joint-range', t, max(lo - x, x - (hi if j == 0 else 1.45)), '%s joint %d %.0f deg' % (
                        f, j + 2, math.degrees(x)))
                ang[f] = a
        else:
            ang = None
        # the yarn against itself
        pairs = cKDTree(work).query_pairs(2.0 * ry, output_type='ndarray')
        if len(pairs):
            pairs = pairs[np.abs(pairs[:, 0] - pairs[:, 1]) > skip]
        if len(pairs):
            dd = np.linalg.norm(work[pairs[:, 0]] - work[pairs[:, 1]], axis=1)
            j = int(dd.argmin())
            rep.add('yarn-in-yarn', t, 2.0 * ry - dd[j], tag + ' nodes %d,%d' % tuple(pairs[j]))
        else:
            rep.add('yarn-in-yarn', t, 0.0, tag)
        # the yarn against the fabric (the first nodes continue the fabric's own chain)
        nearf = Xf[np.linalg.norm(Xf - hole, axis=1) < 40.0]
        if len(nearf) and len(work) > 2 * skip:
            dd, jj = cKDTree(nearf).query(work[2 * skip:])
            j = int(dd.argmin())
            rep.add('yarn-in-fabric', t, 2.0 * ry - dd[j], tag + ' node %d' % (j + 2 * skip))
            d, who = _cap_depth(nearf, hook, ry)
            rep.add('fabric-in-hook', t, d.max(), tag + ' cap %d' % who[int(d.argmax())])
        sm = g._sim.get(k)
        if sm is not None:
            n = min(len(sm['X']), len(sm['G'])) - int(60.0 / 0.5)
            gap = np.linalg.norm(sm['X'][:n] - sm['G'][:n], axis=1)
            if sm.get('free_turn') is not None:
                gap[sm['free_turn'][:n]] = 0.0           # a loop turning on the shaft is where it may be
            rep.add('guide-gap', t, gap.max(), tag + ' node %d/%d' % (int(gap.argmax()), n))
        # between frames
        cur = dict(t=t, k=k, tip=P['tip'] - P['U'] * away, work=np.concatenate([nearf, work[:max(8, len(work) - 120)]]), ang=ang, away=away,
                   F=np.asarray(S['F'], float))
        if prev is not None and k - prev['k'] == every:
            mv = float(np.linalg.norm(cur['tip'] - prev['tip']))
            lim_h = every * 9.0                         # 270 mm a second: a quick hand, not a teleport
            rep.add('hook-jump', t, mv - lim_h, tag + ' %.1f mm' % mv)
            h = max(_hausdorff(cur['work'], prev['work']), _hausdorff(prev['work'], cur['work']))
            fm = float(np.linalg.norm(cur['F'] - prev['F']))
            lim_y = every * 3.0 + 1.6 * mv + 1.6 * fm + abs(cur['away'] - prev['away'])
            rep.add('yarn-pop', t, h - lim_y, tag + ' %.1f mm, hook moved %.1f' % (h, mv))
            if ang is not None and prev['ang'] is not None:
                dj = max(abs(a - b) for f in ang for a, b in zip(ang[f], prev['ang'][f]))
                rep.add('joint-jump', t, dj / every, tag)
        prev = cur
        if log and k % (30 * every) == 0:
            log('t=%.1f' % t)
    return rep


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    from .tutorial import Lesson
    name = argv[0] if argv and not argv[0].startswith('--') else 'first-sc'
    opt = lambda key, d: next((type(d)(a.split('=')[1]) for a in argv if a.startswith('--%s=' % key)), d)
    g = Lesson(name, (90, 160), ss=1, mblur=1)
    g.sim_restart = '--restart' in argv
    sim = next((a.split('=', 1)[1] for a in argv if a.startswith('--sim=')), None)
    if sim:
        g.simulate(sim)
    rep = check(g, every=opt('every', 1), t0=opt('t0', -1.0), t1=opt('t1', 1e9), log=(lambda m: print(m, file=sys.stderr, flush=True)) if '-v' in argv else None)
    print(rep.text())
    if '--trace' in argv:
        ks = [k for k in LIMITS if k in rep.rows]
        print('     t ' + ' '.join('%7s' % k[-7:] for k in ks))
        for t in sorted(rep.trace):
            print('%6.2f ' % t + ' '.join('%7.2f' % rep.trace[t].get(k, 0) for k in ks))
    return 1 if rep.bad() else 0


if __name__ == '__main__':
    sys.exit(main())
