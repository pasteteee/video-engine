"""A cozy yarn set for Instagram Reels: finished yarn toys (vengine.yarn Dancer) standing on a crocheted mat, with
wound yarn balls around, all drawn by the yarn renderer so props and toys share real yarn, light and shadow.

Per-piece control: pose(...) takes, per dancer, a dict piece -> (R, t) offset applied after the rig (explode views)
plus the usual rig pose, and an optional per-node colour override (colour waves along the yarn).
"""
from __future__ import annotations

import math

import numpy as np

from vengine.yarn.dance import Dancer, rot
from vengine.yarn.toy import toy_yarn, directors
from vengine.yarn.render import Renderer, Camera


def hexrgb(h):
    h = h.lstrip('#')
    return [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]


def lin(c):
    c = np.asarray(c, float)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4).tolist()


def mat_yarn(rounds=26, bands=None):
    """A flat crocheted round (mr 6, +6 per round): yarn nodes lying in the y = 0 plane, centred, and a colour band
    index per node (band k = rounds in bands[k])."""
    spec = {"name": "mat", "yarn": {"weight": "DK", "hook_mm": 2.5},
            "colours": {"a": "#ffffff"},
            "parts": [{"id": "mat", "rounds": ["mr 6", f"inc 6 to {6 * rounds}"], "colour": "a", "end": "open"}],
            "assembly": [{"part": "mat"}], "face": []}
    X, D, C, pal, d, toy = toy_yarn(spec)
    # lay it flat: the disc's normal is its smallest principal axis
    c = X.mean(0)
    u, s, vt = np.linalg.svd(X - c, full_matrices=False)
    n = vt[2]
    if n[1] < 0:
        n = -n
    a = np.cross(n, [0, 1, 0])
    if np.linalg.norm(a) > 1e-6:
        R = rot(a, math.degrees(math.acos(np.clip(n[1], -1, 1))))
        X = (X - c) @ R.T
    else:
        X = X - c
    rr = np.linalg.norm(X[:, [0, 2]], axis=1)
    # it comes out a shallow dome: take the smooth bulge out, keep the stitch relief
    cf = np.polyfit(rr, X[:, 1], 4)
    X[:, 1] -= np.polyval(cf, rr)
    X[:, 1] -= X[:, 1].min()
    band = np.zeros(len(X), np.int32)
    if bands:
        edge = rr.max()
        rnd = rr / edge * rounds
        for k, (r0, r1) in enumerate(bands):
            band[(rnd >= r0) & (rnd < r1)] = k + 1
    return X, directors(X), band, d


def yarn_ball(R, d, seed=0, wraps=None):
    """A wound ball of yarn: great circles round a sphere of radius R, bunched in a few winding directions as a real
    ball (each wrap a separate chain; consecutive wraps start far apart, so the renderer breaks them)."""
    rng = np.random.default_rng(seed)
    wraps = wraps or int(6.0 * (4 * math.pi * R * R) / (2 * math.pi * R * d))
    out = []
    axes = [rng.normal(size=3) for _ in range(4)]
    for k in range(wraps):
        ax = axes[k % 4] + rng.normal(size=3) * 0.35
        ax /= np.linalg.norm(ax)
        e1 = np.cross(ax, rng.normal(size=3)); e1 /= np.linalg.norm(e1)
        e2 = np.cross(ax, e1)
        n = int(2 * math.pi * R / 0.5) + 1
        th = np.linspace(0, 2 * math.pi, n) + rng.uniform(0, 2 * math.pi)
        rr = R + d * (0.35 + 0.65 * k / wraps)            # later wraps lie on top
        P = rr * (np.cos(th)[:, None] * e1 + np.sin(th)[:, None] * e2)
        out.append(P)
        out.append(np.full((1, 3), 1e4 + 50.0 * k))        # a far node: a gap the renderer does not draw
    X = np.concatenate(out)
    keep = np.abs(X[:, 0]) < 1e3
    return X, keep


class YarnSet:
    """Dancers + props in one yarn scene.  props: list of (X, D, colour index per node into prop_pal)."""

    def __init__(self, dancers, places, props=(), prop_pal=(), W=1080, H=1920, ss=2, soft=1.35, core_shade=0.85,
                 ao=0.6, floor=0.42, bg=None, extra_pal=(), exposure=1.40):
        self.dancers, self.places = dancers, places
        pal, off = [], []
        for dn in dancers:
            off.append(len(pal))
            pal += [list(c) for c in dn.pal]
        self.prop_off = len(pal)
        pal += [list(c) for c in prop_pal]
        self.extra_off = len(pal)
        pal += [list(c) for c in extra_pal]
        self.NP = len(pal)
        pal2 = pal + [[v * core_shade for v in c] for c in pal]
        self.off = off
        Xs, Ds, Cs, self.slices = [], [], [], []
        n = 0
        for i, dn in enumerate(dancers):
            Xs.append(dn.X); Ds.append(dn.D); Cs.append(dn.C + off[i])
            self.slices.append(('yarn', i, None, n, n + len(dn.X))); n += len(dn.X)
        for i, dn in enumerate(dancers):
            for k, Xc in dn.core:
                p = dn.pieces[k]
                Xs.append(Xc); Ds.append(dn.D[p['start']:p['end']]); Cs.append(dn.C[p['start']:p['end']] + off[i] + self.NP)
                self.slices.append(('core', i, k, n, n + len(Xc))); n += len(Xc)
        for j, (Xp, Dp, Cp) in enumerate(props):
            Xs.append(Xp); Ds.append(Dp); Cs.append(np.asarray(Cp, np.int32) + self.prop_off)
            self.slices.append(('prop', j, None, n, n + len(Xp))); n += len(Xp)
        self.Xrest = np.concatenate(Xs); self.Drest = np.concatenate(Ds)
        self.Crest = np.concatenate(Cs).astype(np.int32)
        d = dancers[0].d
        r = d / 2 / soft
        self.r, self.d = r, d
        kw = dict(shadow_floor=float(floor), backdrop_y=-0.5 * r - 0.01)
        if bg is not None:
            kw.update(bg_top=tuple(bg[0]), bg_bot=tuple(bg[1]))
        self.rn = Renderer(W, H, ss=ss, r=r, h=0.5, soft=soft, palette=pal2, ao=ao, exposure=exposure, **kw)
        Xp = self.placed_rest()
        self.rn.set_scene(Xp)
        self.rn.extent *= 1.2
        self.Q0, self.c0 = self.rn._shape
        self.Q0 = self.Q0.copy()
        for i, (x, z, face) in enumerate(places):
            R = rot([0, 1, 0], face)
            for kind, di, k, a, b in self.slices:
                if kind in ('yarn', 'core') and di == i:
                    self.Q0[a:b] = self.Q0[a:b] @ R

    def placed_rest(self):
        Xp = self.Xrest.copy()
        for i, (x, z, face) in enumerate(self.places):
            R = rot([0, 1, 0], face)
            for kind, di, k, a, b in self.slices:
                if kind in ('yarn', 'core') and di == i:
                    Xp[a:b] = Xp[a:b] @ R.T + [x, 0.0, z]
        return Xp

    def pose(self, poses, extra=None):
        """poses: per dancer (local rotations, (R0, t0) root, offsets {piece index: (R, t) world after rig}).
        Pieces turn about their own centre for offsets."""
        from vengine.yarn.details import Details
        X = np.empty_like(self.Xrest); D = np.empty_like(self.Drest); Q = np.empty_like(self.Q0)
        TR = []
        for i, dn in enumerate(self.dancers):
            local, (R0, t0), offs = (list(poses[i]) + [None])[:3]
            x, z, face = self.places[i]
            Rf = rot([0, 1, 0], face)
            tr = dn.transforms(local, (Rf @ R0, Rf @ t0 + np.array([x, 0.0, z])))
            if offs:
                for kk, (Ro, to) in offs.items():
                    R, t = tr[kk]
                    p = dn.pieces[kk]
                    c = R @ dn.X[p['start']:p['end']].mean(0) + t
                    tr[kk] = (Ro @ R, Ro @ (t - c) + c + to)
            TR.append(tr)
        for kind, i, k, a, b in self.slices:
            if kind == 'prop':
                X[a:b] = self.Xrest[a:b]; D[a:b] = self.Drest[a:b]; Q[a:b] = self.Q0[a:b]
                continue
            dn = self.dancers[i]
            if kind == 'yarn':
                for kk, p in enumerate(dn.pieces):
                    R, t = TR[i][kk]
                    s, e = a + p['start'], a + p['end']
                    X[s:e] = self.Xrest[s:e] @ R.T + t; D[s:e] = self.Drest[s:e] @ R.T; Q[s:e] = self.Q0[s:e] @ R.T
            else:
                R, t = TR[i][k]
                X[a:b] = self.Xrest[a:b] @ R.T + t; D[a:b] = self.Drest[a:b] @ R.T; Q[a:b] = self.Q0[a:b] @ R.T
        det = Details(None, None, 1.0)
        for i, dn in enumerate(self.dancers):
            for k, it in dn.items:
                R, t = TR[i][k]
                it2 = dict(it)
                it2['V'] = it['V'] @ R.T + t; it2['N'] = it['N'] @ R.T; it2['C'] = it['C'] @ R.T + t
                row = it['row'].copy(); row[0] += self.off[i]
                for s0 in (6, 9, 12):
                    row[s0:s0 + 3] = R @ row[s0:s0 + 3]
                it2['row'] = row
                det.items.append(it2)
        sp = []
        for i, dn in enumerate(self.dancers):
            for k, s in dn.spheres:
                R, t = TR[i][k]
                s2 = s.copy(); s2[:3] = R @ s[:3] + t; s2[4] += self.off[i]; sp.append(s2)
        return X, D, Q, det, np.array(sp).reshape(-1, 5)

    def render(self, poses, cam, colnode=None, capsules=None):
        X, D, Q, det, sp = self.pose(poses)
        self.rn._shape = (Q, self.c0)
        C = self.Crest if colnode is None else colnode
        return self.rn.render(X, D, cam, colnode=C, spheres=sp, gap=2.0, details=det, details_t=1.0, capsules=capsules)

    def mask(self):
        """Toy-and-prop coverage of the last render at output size (float 0..1)."""
        m = (self.rn.idb > 0).astype(np.float32)
        ss = self.rn.ss
        H, W = m.shape[0] // ss, m.shape[1] // ss
        return m[:H * ss, :W * ss].reshape(H, ss, W, ss).mean(axis=(1, 3))


def cam_orbit(target, az, el, dist, fov=18.0):
    a, e = math.radians(az), math.radians(el)
    v = np.array([math.sin(a) * math.cos(e), math.sin(e), math.cos(a) * math.cos(e)])
    return Camera(np.asarray(target, float) + v * dist, np.asarray(target, float), up=(0, 1, 0), fov=fov)


def cozy_props(d, floor_y=0.0, rounds=24, mat_cols=('#f3e7d3', '#d98c7a', '#a9c2a0', '#d98c7a', '#c9a27e'),
               bands=((0, 4), (9, 11), (17, 19), (22, 40)), balls=(('#f0b84a', 17, -70, -40), ('#8fc25a', 14, 62, -55),
                                                                  ('#e98aa2', 11, 86, -10)), scale=1.0):
    """The crocheted mat under the toy (its top just under floor_y) and wound yarn balls on it.  Returns props and
    their palette (sRGB 0..1; the renderer linearises)."""
    Xm, Dm, Bm, _ = mat_yarn(rounds=rounds, bands=list(bands))
    Xm = Xm * scale
    Xm[:, 1] += floor_y - Xm[:, 1].max() - 0.3 * d
    props = [(Xm, Dm, Bm)]
    pal = [hexrgb(h) for h in mat_cols]
    top = floor_y
    for k, (hx, R, x, z) in enumerate(balls):
        Xb, keep = yarn_ball(R, d, seed=k + 3)
        Xb = Xb + [x * scale, R + top, z * scale]
        props.append((Xb, directors(Xb), np.full(len(Xb), len(pal), np.int32)))
        pal.append(hexrgb(hx))
    return props, pal
