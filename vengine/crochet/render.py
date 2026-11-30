"""Ray caster for the crochet scene: yarn (capsule chain with a plied-thread surface), the hook (the same signed
distance function the physics collides with), hands (smoothly blended round cones) and a table plane.

One key light with soft shadows, sky light with analytic ambient occlusion from nearby yarn, edge supersampling.
Everything is deterministic: the same scene always gives the same pixels, so a still yarn gives a still picture.
"""
from __future__ import annotations

import numpy as np
from numba import njit, prange

from . import rope

ID_BG, ID_PLANE, ID_YARN, ID_HOOK, ID_HAND = 0, 1, 2, 3, 4


@njit(cache=True, fastmath=True)
def _cap_hit(ox, oy, oz, dx, dy, dz, ax, ay, az, bx, by, bz, r):
    bax = bx - ax; bay = by - ay; baz = bz - az
    oax = ox - ax; oay = oy - ay; oaz = oz - az
    baba = bax * bax + bay * bay + baz * baz
    bard = bax * dx + bay * dy + baz * dz
    baoa = bax * oax + bay * oay + baz * oaz
    rdoa = dx * oax + dy * oay + dz * oaz
    oaoa = oax * oax + oay * oay + oaz * oaz
    a = baba - bard * bard
    b = baba * rdoa - baoa * bard
    c = baba * oaoa - baoa * baoa - r * r * baba
    h = b * b - a * c
    if h >= 0.0 and a > 1e-12:
        t = (-b - np.sqrt(h)) / a
        y = baoa + t * bard
        if y > 0.0 and y < baba:
            return t
        if y <= 0.0:
            ocx = oax; ocy = oay; ocz = oaz
        else:
            ocx = ox - bx; ocy = oy - by; ocz = oz - bz
        b = dx * ocx + dy * ocy + dz * ocz
        c = ocx * ocx + ocy * ocy + ocz * ocz - r * r
        h = b * b - c
        if h > 0.0:
            return -b - np.sqrt(h)
    return -1.0


@njit(cache=True, fastmath=True)
def _ray_seg_clear(ox, oy, oz, dx, dy, dz, ax, ay, az, bx, by, bz):
    """Closest approach of a ray and a segment: (distance, ray parameter)."""
    ux = bx - ax; uy = by - ay; uz = bz - az
    wx = ox - ax; wy = oy - ay; wz = oz - az
    a = 1.0
    b = dx * ux + dy * uy + dz * uz
    c = ux * ux + uy * uy + uz * uz
    d = dx * wx + dy * wy + dz * wz
    e = ux * wx + uy * wy + uz * wz
    den = a * c - b * b
    if den < 1e-9:
        s = 0.0
    else:
        s = (a * e - b * d) / den
    if s < 0.0:
        s = 0.0
    elif s > 1.0:
        s = 1.0
    t = b * s - d
    if t < 0.0:
        t = 0.0
    px = ox + dx * t - (ax + ux * s); py = oy + dy * t - (ay + uy * s); pz = oz + dz * t - (az + uz * s)
    return np.sqrt(px * px + py * py + pz * pz), t


@njit(cache=True, fastmath=True)
def _hand_sdf(px, py, pz, prims, pbound, g0, g1, k):
    """Smooth union of the round cones g0..g1. Returns (distance, index of the nearest cone)."""
    best = 1e9
    bi = -1
    acc = 1e9
    for c in range(g0, g1):
        bd = np.sqrt((px - pbound[c, 0]) ** 2 + (py - pbound[c, 1]) ** 2 + (pz - pbound[c, 2]) ** 2) - pbound[c, 3]
        if bd > acc + k:
            continue
        dd = rope.sd_round_cone(px, py, pz, prims[c, 0], prims[c, 1], prims[c, 2], prims[c, 3], prims[c, 4],
                                prims[c, 5], prims[c, 6], prims[c, 7])
        if dd < best:
            best = dd; bi = c
        if acc > 1e8:
            acc = dd
        else:
            h = k - abs(acc - dd)
            if h < 0.0:
                h = 0.0
            h /= k
            acc = min(acc, dd) - h * h * k * 0.25
    return acc, bi


@njit(cache=True, fastmath=True)
def build_grid(caps, ncap, cs, margin):
    lo = np.empty(3); hi = np.empty(3)
    for k in range(3):
        lo[k] = 1e18; hi[k] = -1e18
    for c in range(ncap):
        r = caps[c, 6] + margin
        for k in range(3):
            a = min(caps[c, k], caps[c, 3 + k]) - r
            b = max(caps[c, k], caps[c, 3 + k]) + r
            if a < lo[k]:
                lo[k] = a
            if b > hi[k]:
                hi[k] = b
    if ncap == 0:
        for k in range(3):
            lo[k] = 0.0; hi[k] = 1.0
    dims = np.empty(3, np.int64)
    for k in range(3):
        dims[k] = max(1, int((hi[k] - lo[k]) / cs) + 1)
    ncell = dims[0] * dims[1] * dims[2]
    count = np.zeros(ncell + 1, np.int64)
    for ps in range(2):
        if ps == 1:
            for i in range(ncell):
                count[i + 1] += count[i]
            items = np.empty(count[ncell], np.int64)
            fill = count[:-1].copy()
        for c in range(ncap):
            r = caps[c, 6] + margin
            i0 = int((min(caps[c, 0], caps[c, 3]) - r - lo[0]) / cs); i1 = int((max(caps[c, 0], caps[c, 3]) + r - lo[0]) / cs)
            j0 = int((min(caps[c, 1], caps[c, 4]) - r - lo[1]) / cs); j1 = int((max(caps[c, 1], caps[c, 4]) + r - lo[1]) / cs)
            k0 = int((min(caps[c, 2], caps[c, 5]) - r - lo[2]) / cs); k1 = int((max(caps[c, 2], caps[c, 5]) + r - lo[2]) / cs)
            for i in range(max(0, i0), min(dims[0] - 1, i1) + 1):
                for j in range(max(0, j0), min(dims[1] - 1, j1) + 1):
                    for kk in range(max(0, k0), min(dims[2] - 1, k1) + 1):
                        cell = (i * dims[1] + j) * dims[2] + kk
                        if ps == 0:
                            count[cell + 1] += 1
                        else:
                            items[fill[cell]] = c
                            fill[cell] += 1
    return lo, dims, count, items


@njit(cache=True, fastmath=True)
def _trace(ox, oy, oz, dx, dy, dz, tmax, shadow, kpen,
           caps, glo, gdims, gstart, gitems, cs,
           H, has_hook, prims, pbound, groups, ngroups, gsphere, ksm, plane, has_plane):
    """Nearest hit along a ray, or (shadow=True) the light that gets through (0..1).
    Returns t, id, index, soft."""
    best_t = tmax; bid = ID_BG; bidx = -1
    soft = 1.0
    # ---- yarn: walk the grid
    # ray / grid box
    t0 = 0.0; t1 = best_t
    ok = True
    for k in range(3):
        o = ox if k == 0 else (oy if k == 1 else oz)
        d = dx if k == 0 else (dy if k == 1 else dz)
        lo = glo[k]; hi = glo[k] + gdims[k] * cs
        if abs(d) < 1e-12:
            if o < lo or o > hi:
                ok = False
        else:
            ta = (lo - o) / d; tb = (hi - o) / d
            if ta > tb:
                ta, tb = tb, ta
            if ta > t0:
                t0 = ta
            if tb < t1:
                t1 = tb
    if ok and t0 < t1 and gitems.shape[0] > 0:
        t = t0 + 1e-6
        px = ox + dx * t; py = oy + dy * t; pz = oz + dz * t
        ix = min(gdims[0] - 1, max(0, int((px - glo[0]) / cs)))
        iy = min(gdims[1] - 1, max(0, int((py - glo[1]) / cs)))
        iz = min(gdims[2] - 1, max(0, int((pz - glo[2]) / cs)))
        sx = 1 if dx > 0 else -1; sy = 1 if dy > 0 else -1; sz = 1 if dz > 0 else -1
        tdx = cs / abs(dx) if abs(dx) > 1e-12 else 1e18
        tdy = cs / abs(dy) if abs(dy) > 1e-12 else 1e18
        tdz = cs / abs(dz) if abs(dz) > 1e-12 else 1e18
        nbx = glo[0] + (ix + (1 if dx > 0 else 0)) * cs
        nby = glo[1] + (iy + (1 if dy > 0 else 0)) * cs
        nbz = glo[2] + (iz + (1 if dz > 0 else 0)) * cs
        tmx = (nbx - ox) / dx if abs(dx) > 1e-12 else 1e18
        tmy = (nby - oy) / dy if abs(dy) > 1e-12 else 1e18
        tmz = (nbz - oz) / dz if abs(dz) > 1e-12 else 1e18
        while True:
            cell = (ix * gdims[1] + iy) * gdims[2] + iz
            tcell = min(tmx, min(tmy, tmz))
            for q in range(gstart[cell], gstart[cell + 1]):
                c = gitems[q]
                if shadow:
                    dist, tc = _ray_seg_clear(ox, oy, oz, dx, dy, dz, caps[c, 0], caps[c, 1], caps[c, 2],
                                              caps[c, 3], caps[c, 4], caps[c, 5])
                    cl = dist - caps[c, 6]
                    if cl <= 0.0:
                        if tc > 0.0:
                            return 0.0, ID_YARN, c, 0.0
                    elif tc > 1e-3:
                        s = kpen * cl / tc
                        if s < soft:
                            soft = s
                else:
                    th = _cap_hit(ox, oy, oz, dx, dy, dz, caps[c, 0], caps[c, 1], caps[c, 2],
                                  caps[c, 3], caps[c, 4], caps[c, 5], caps[c, 6])
                    if th > 1e-4 and th < best_t:
                        best_t = th; bid = ID_YARN; bidx = c
            if (not shadow) and best_t <= tcell:
                break
            if tmx <= tmy and tmx <= tmz:
                ix += sx; tmx += tdx
                if ix < 0 or ix >= gdims[0]:
                    break
            elif tmy <= tmz:
                iy += sy; tmy += tdy
                if iy < 0 or iy >= gdims[1]:
                    break
            else:
                iz += sz; tmz += tdz
                if iz < 0 or iz >= gdims[2]:
                    break
            if tcell > t1:
                break
    # ---- hook: sphere trace inside its bounding capsule
    if has_hook:
        ax = H[9]; ay = H[10]; az = H[11]
        bx = ax + H[0] * rope.HOOK_LEN; by = ay + H[1] * rope.HOOK_LEN; bz = az + H[2] * rope.HOOK_LEN
        dist, tc = _ray_seg_clear(ox, oy, oz, dx, dy, dz, ax, ay, az, bx, by, bz)
        if dist < rope.HOOK_R + 4.0:
            th = _cap_hit(ox, oy, oz, dx, dy, dz, ax, ay, az, bx, by, bz, rope.HOOK_R + 4.0)
            t = max(th, 1e-3)
            for _ in range(96):
                if t > best_t:
                    break
                dd = _hook_full(ox + dx * t, oy + dy * t, oz + dz * t, H)
                if dd < 2e-3 * (1.0 + 0.002 * t):
                    if shadow:
                        return 0.0, ID_HOOK, 0, 0.0
                    best_t = t; bid = ID_HOOK; bidx = 0
                    break
                if shadow:
                    s = kpen * dd / t
                    if s < soft:
                        soft = s
                t += dd
                if dd > 30.0:
                    break
    # ---- hands
    for g in range(ngroups):
        cx = gsphere[g, 0] - ox; cy = gsphere[g, 1] - oy; cz = gsphere[g, 2] - oz
        b = cx * dx + cy * dy + cz * dz
        c2 = cx * cx + cy * cy + cz * cz - gsphere[g, 3] ** 2
        h = b * b - c2
        if h <= 0.0:
            continue
        sq = np.sqrt(h)
        t = max(b - sq, 1e-3)
        tend = min(b + sq, best_t)
        for _ in range(128):
            if t > tend:
                break
            dd, pi = _hand_sdf(ox + dx * t, oy + dy * t, oz + dz * t, prims, pbound, groups[g, 0], groups[g, 1], ksm)
            if dd < 2e-3 * (1.0 + 0.002 * t):
                if shadow:
                    return 0.0, ID_HAND, pi, 0.0
                best_t = t; bid = ID_HAND; bidx = pi
                break
            if shadow:
                s = kpen * dd / t
                if s < soft:
                    soft = s
            t += dd * 0.92
    # ---- plane
    if has_plane and not shadow:
        den = plane[0] * dx + plane[1] * dy + plane[2] * dz
        if den < -1e-9:
            t = -(plane[0] * ox + plane[1] * oy + plane[2] * oz + plane[3]) / den
            if t > 1e-4 and t < best_t:
                best_t = t; bid = ID_PLANE; bidx = 0
    if shadow:
        if soft < 0.0:
            soft = 0.0
        if soft > 1.0:
            soft = 1.0
        return 0.0, ID_BG, -1, soft * soft * (3.0 - 2.0 * soft)
    return best_t, bid, bidx, 1.0


@njit(cache=True, fastmath=True)
def _hook_full(px, py, pz, H):
    """Hook with its handle (thumb rest and grip are for the eye only)."""
    qx = px - H[9]; qy = py - H[10]; qz = pz - H[11]
    x = H[0] * qx + H[1] * qy + H[2] * qz
    y = H[3] * qx + H[4] * qy + H[5] * qz
    z = H[6] * qx + H[7] * qy + H[8] * qz
    d = rope.sd_hook_local(x, y, z)
    # soft grip handle from 62 mm on
    g = rope.sd_round_cone(x, y, z, 66.0, 0.0, 0.0, 124.0, 0.0, 0.0, 4.8, 5.4)
    if g < d:
        d = g
    return d


@njit(cache=True, fastmath=True)
def _ao_yarn(px, py, pz, nx, ny, nz, caps, glo, gdims, gstart, gitems, cs, rad, selfc, capidx):
    """Sky occlusion at p from yarn within `rad`: each nearby link shades like a small ball.
    Links next to `selfc` along the same yarn are the surface itself and are skipped."""
    occ = 0.0
    i0 = int((px - rad - glo[0]) / cs); i1 = int((px + rad - glo[0]) / cs)
    j0 = int((py - rad - glo[1]) / cs); j1 = int((py + rad - glo[1]) / cs)
    k0 = int((pz - rad - glo[2]) / cs); k1 = int((pz + rad - glo[2]) / cs)
    for i in range(max(0, i0), min(gdims[0] - 1, i1) + 1):
        for j in range(max(0, j0), min(gdims[1] - 1, j1) + 1):
            for k in range(max(0, k0), min(gdims[2] - 1, k1) + 1):
                cell = (i * gdims[1] + j) * gdims[2] + k
                for q in range(gstart[cell], gstart[cell + 1]):
                    c = gitems[q]
                    if selfc >= 0 and abs(capidx[c] - capidx[selfc]) < 5:
                        continue
                    # count each link once: only from the cell that holds its midpoint
                    mx = 0.5 * (caps[c, 0] + caps[c, 3]); my = 0.5 * (caps[c, 1] + caps[c, 4]); mz = 0.5 * (caps[c, 2] + caps[c, 5])
                    ci = min(gdims[0] - 1, max(0, int((mx - glo[0]) / cs)))
                    cj = min(gdims[1] - 1, max(0, int((my - glo[1]) / cs)))
                    ck = min(gdims[2] - 1, max(0, int((mz - glo[2]) / cs)))
                    if ci != i or cj != j or ck != k:
                        continue
                    ddx = mx - px; ddy = my - py; ddz = mz - pz
                    l2 = ddx * ddx + ddy * ddy + ddz * ddz
                    if l2 > rad * rad or l2 < 1e-9:
                        continue
                    l = np.sqrt(l2)
                    cosn = (ddx * nx + ddy * ny + ddz * nz) / l
                    if cosn <= -0.2:
                        continue
                    r = caps[c, 6]
                    seg = np.sqrt((caps[c, 3] - caps[c, 0]) ** 2 + (caps[c, 4] - caps[c, 1]) ** 2 + (caps[c, 5] - caps[c, 2]) ** 2)
                    # a link of length seg and width 2r seen from l: solid-angle share, faded to the search radius
                    fall = 1.0 - l / rad
                    occ += (cosn + 0.2) / 1.2 * (2.0 * r * seg) / (3.14159 * max(l2, r * r)) * fall
    return occ


@njit(cache=True, fastmath=True)
def _shade(px, py, pz, vx, vy, vz, bid, bidx, t,
           caps, capattr, capidx, glo, gdims, gstart, gitems, cs,
           H, has_hook, prims, pbound, pattr, groups, ngroups, gsphere, ksm, plane, has_plane,
           L, light, mat):
    """Colour of the surface point. L: unit light direction. light: key rgb, sky rgb, ground bounce rgb.
    mat: hook rgb, hook spec, plane rgb, yarn plies, yarn twist, yarn bump."""
    upx = plane[0]; upy = plane[1]; upz = plane[2]
    spec = 0.0; gloss = 30.0
    selfc = -1
    sss = 0.0
    if bid == ID_YARN:
        c = bidx
        ax = caps[c, 0]; ay = caps[c, 1]; az = caps[c, 2]
        bax = caps[c, 3] - ax; bay = caps[c, 4] - ay; baz = caps[c, 5] - az
        l2 = bax * bax + bay * bay + baz * baz
        h = ((px - ax) * bax + (py - ay) * bay + (pz - az) * baz) / l2
        h = min(1.0, max(0.0, h))
        cx = ax + bax * h; cy = ay + bay * h; cz = az + baz * h
        nx = px - cx; ny = py - cy; nz = pz - cz
        nl = np.sqrt(nx * nx + ny * ny + nz * nz)
        nx /= nl; ny /= nl; nz /= nl
        # plied thread: ridges that wind around the yarn, fixed to the yarn's own material frame
        l = np.sqrt(l2)
        tx = bax / l; ty = bay / l; tz = baz / l
        m0x = capattr[c, 2] * (1 - h) + capattr[c, 5] * h
        m0y = capattr[c, 3] * (1 - h) + capattr[c, 6] * h
        m0z = capattr[c, 4] * (1 - h) + capattr[c, 7] * h
        dm = m0x * tx + m0y * ty + m0z * tz
        m0x -= dm * tx; m0y -= dm * ty; m0z -= dm * tz
        ml = np.sqrt(m0x * m0x + m0y * m0y + m0z * m0z)
        if ml < 1e-9:
            m0x = ty; m0y = -tx; m0z = 0.0; ml = np.sqrt(m0x * m0x + m0y * m0y) + 1e-9
        m0x /= ml; m0y /= ml; m0z /= ml
        m1x = ty * m0z - tz * m0y; m1y = tz * m0x - tx * m0z; m1z = tx * m0y - ty * m0x
        phi = np.arctan2(nx * m1x + ny * m1y + nz * m1z, nx * m0x + ny * m0y + nz * m0z)
        s = capattr[c, 0] * (1 - h) + capattr[c, 1] * h
        plies = mat[7]; twist = mat[8]; bump = mat[9]
        th = plies * (phi - twist * s)
        # ridge profile: round bumps with narrow grooves
        cth = np.cos(th)
        ridge = np.sqrt(0.5 + 0.5 * cth)                 # 1 on a ridge, 0 in a groove
        dr = -0.5 * np.sin(th) / (2.0 * max(ridge, 0.12))
        gphi = dr * plies * bump
        gs = -dr * plies * twist * bump * caps[c, 6]
        # tilt the normal along the around-yarn and along-yarn directions
        cxn = ty * nz - tz * ny; cyn = tz * nx - tx * nz; czn = tx * ny - ty * nx     # around direction
        nx -= cxn * gphi + tx * gs; ny -= cyn * gphi + ty * gs; nz -= czn * gphi + tz * gs
        nl = np.sqrt(nx * nx + ny * ny + nz * nz)
        nx /= nl; ny /= nl; nz /= nl
        groove = 0.80 + 0.20 * ridge
        # fine fibre streaks along the plies
        fib = 0.95 + 0.04 * np.sin(th * 7.0 + s * 3.1) + 0.05 * np.sin(s * 41.0 + phi * 13.0) * np.sin(s * 17.3 - phi * 7.0)
        cr = capattr[c, 8] * groove * fib; cg = capattr[c, 9] * groove * fib; cb = capattr[c, 10] * groove * fib
        selfc = c
        spec = 0.03; gloss = 8.0
        sss = 0.25
    elif bid == ID_HOOK:
        e = 0.01
        nx = _hook_full(px + e, py, pz, H) - _hook_full(px - e, py, pz, H)
        ny = _hook_full(px, py + e, pz, H) - _hook_full(px, py - e, pz, H)
        nz = _hook_full(px, py, pz + e, H) - _hook_full(px, py, pz - e, H)
        nl = np.sqrt(nx * nx + ny * ny + nz * nz) + 1e-12
        nx /= nl; ny /= nl; nz /= nl
        qx = px - H[9]; qy = py - H[10]; qz = pz - H[11]
        lx = H[0] * qx + H[1] * qy + H[2] * qz
        if lx > 61.0:
            cr = mat[10]; cg = mat[11]; cb = mat[12]; spec = 0.12; gloss = 20.0
        else:
            cr = mat[0]; cg = mat[1]; cb = mat[2]; spec = mat[3]; gloss = 60.0
    elif bid == ID_HAND:
        g = 0
        for gg in range(ngroups):
            if bidx >= groups[gg, 0] and bidx < groups[gg, 1]:
                g = gg
        e = 0.02
        g0 = groups[g, 0]; g1 = groups[g, 1]
        d1, _ = _hand_sdf(px + e, py, pz, prims, pbound, g0, g1, ksm); d2, _ = _hand_sdf(px - e, py, pz, prims, pbound, g0, g1, ksm)
        nx = d1 - d2
        d1, _ = _hand_sdf(px, py + e, pz, prims, pbound, g0, g1, ksm); d2, _ = _hand_sdf(px, py - e, pz, prims, pbound, g0, g1, ksm)
        ny = d1 - d2
        d1, _ = _hand_sdf(px, py, pz + e, prims, pbound, g0, g1, ksm); d2, _ = _hand_sdf(px, py, pz - e, prims, pbound, g0, g1, ksm)
        nz = d1 - d2
        nl = np.sqrt(nx * nx + ny * ny + nz * nz) + 1e-12
        nx /= nl; ny /= nl; nz /= nl
        c = bidx
        cr = pattr[c, 0]; cg = pattr[c, 1]; cb = pattr[c, 2]
        spec = 0.05; gloss = 14.0
        sss = 0.5
        if pattr[c, 3] > 0.5:                              # fingertip: nail on the back side
            ax = prims[c, 0]; ay = prims[c, 1]; az = prims[c, 2]
            bax = prims[c, 3] - ax; bay = prims[c, 4] - ay; baz = prims[c, 5] - az
            l2 = bax * bax + bay * bay + baz * baz
            h = ((px - ax) * bax + (py - ay) * bay + (pz - az) * baz) / l2
            cx = ax + bax * h; cy = ay + bay * h; cz = az + baz * h
            rx = px - cx; ry = py - cy; rz = pz - cz
            rl = np.sqrt(rx * rx + ry * ry + rz * rz) + 1e-9
            dn = (rx * pattr[c, 4] + ry * pattr[c, 5] + rz * pattr[c, 6]) / rl
            # rounded-rectangle nail: along the finger 0.42..1.12, around +-45 degrees
            u = (h - 0.77) / 0.37
            v = (1.0 - dn) / 0.30
            q = u * u * u * u + v * v
            if q < 1.0 and dn > 0.0:
                edge = min(1.0, (1.0 - q) * 6.0)
                cr = cr * (1 - edge) + 0.86 * edge; cg = cg * (1 - edge) + 0.52 * edge; cb = cb * (1 - edge) + 0.56 * edge
                spec = 0.05 + 0.45 * edge; gloss = 70.0
            elif h > 0.25:                                     # the pad of a fingertip is rosier than the rest
                t = min(1.0, (h - 0.25) / 0.5) * 0.35
                cg = cg * (1 - 0.22 * t); cb = cb * (1 - 0.16 * t)
    else:
        nx = upx; ny = upy; nz = upz
        cr = mat[4]; cg = mat[5]; cb = mat[6]
    # light
    ndl = nx * L[0] + ny * L[1] + nz * L[2]
    wrap = sss * 0.5
    dif = (ndl + wrap) / (1.0 + wrap)
    if dif < 0.0:
        dif = 0.0
    sh = 1.0
    if dif > 0.0:
        eps = 0.05
        _, _, _, sh = _trace(px + nx * eps + L[0] * eps, py + ny * eps + L[1] * eps, pz + nz * eps + L[2] * eps,
                             L[0], L[1], L[2], 1e9, True, 9.0,
                             caps, glo, gdims, gstart, gitems, cs,
                             H, has_hook, prims, pbound, groups, ngroups, gsphere, ksm, plane, has_plane)
    if bid == ID_PLANE:
        sh = 0.5 + 0.5 * sh                # the table is lit from all round: shadows on it are light
    occ = _ao_yarn(px, py, pz, nx, ny, nz, caps, glo, gdims, gstart, gitems, cs, 6.0, selfc, capidx)
    # occlusion from the hook and the hands: closeness along the normal, sampled from their distance fields
    for step in range(2):
        dd = 1.5 + 3.0 * step
        qx = px + nx * dd; qy = py + ny * dd; qz = pz + nz * dd
        dmin = dd
        if has_hook and bid != ID_HOOK:
            v = _hook_full(qx, qy, qz, H)
            if v < dmin:
                dmin = v
        if bid != ID_HAND:
            for g in range(ngroups):
                bx = qx - gsphere[g, 0]; by = qy - gsphere[g, 1]; bz = qz - gsphere[g, 2]
                if bx * bx + by * by + bz * bz < (gsphere[g, 3] + dd) ** 2:
                    v, _ = _hand_sdf(qx, qy, qz, prims, pbound, groups[g, 0], groups[g, 1], ksm)
                    if v < dmin:
                        dmin = v
        if dmin < dd:
            occ += (dd - max(dmin, 0.0)) / dd * (0.45 if step == 0 else 0.3)
    if has_plane and bid != ID_PLANE:
        hgt = plane[0] * px + plane[1] * py + plane[2] * pz + plane[3]
        ndn = -(nx * upx + ny * upy + nz * upz)
        if ndn > 0.0 and hgt < 12.0:
            occ += ndn * (1.0 - hgt / 12.0) * 0.5
    ao = 1.0 / (1.0 + 1.6 * occ)
    skyw = 0.5 + 0.5 * (nx * upx + ny * upy + nz * upz)
    ar = (light[3] * skyw + light[6] * (1 - skyw)) * ao
    ag = (light[4] * skyw + light[7] * (1 - skyw)) * ao
    ab = (light[5] * skyw + light[8] * (1 - skyw)) * ao
    k = dif * sh
    r = cr * (light[0] * k + ar); g = cg * (light[1] * k + ag); b = cb * (light[2] * k + ab)
    if bid == ID_YARN:
        # wool is fuzzy: loose fibres catch the light where the surface turns away from the eye
        fz = (1.0 - abs(nx * vx + ny * vy + nz * vz)) ** 3 * 0.30
        r += cr * fz * (light[0] * 0.5 + light[3]); g += cg * fz * (light[1] * 0.5 + light[4]); b += cb * fz * (light[2] * 0.5 + light[5])
    if sss > 0.0 and bid == ID_HAND:
        # warm bleed where the light grazes skin
        gz = max(0.0, 1.0 - abs(ndl)) ** 2 * 0.10 * sh
        r += gz * 0.9; g += gz * 0.25; b += gz * 0.15
    if spec > 0.0 and ndl > 0.0:
        hx = L[0] - vx; hy = L[1] - vy; hz = L[2] - vz
        hl = np.sqrt(hx * hx + hy * hy + hz * hz) + 1e-12
        nh = (nx * hx + ny * hy + nz * hz) / hl
        if nh > 0.0:
            sp = spec * nh ** gloss * sh * (gloss + 8.0) / 25.0
            r += sp * light[0]; g += sp * light[1]; b += sp * light[2]
    return r, g, b


@njit(cache=True, fastmath=True, parallel=True)
def render_kernel(Wd, Ht, cam, caps, capattr, capidx, glo, gdims, gstart, gitems, cs,
                  H, has_hook, prims, pbound, pattr, groups, ngroups, gsphere, ksm, plane, has_plane,
                  L, light, mat, bg, aa):
    """cam: origin(3) forward(3) right(3) up(3) tan_half_fov_y. Returns float image (Ht, Wd, 3), linear."""
    img = np.zeros((Ht, Wd, 3))
    ids = np.zeros((Ht, Wd), np.int32)
    dep = np.zeros((Ht, Wd))
    asp = Wd / Ht
    th = cam[12]
    for j in prange(Ht):
        for i in range(Wd):
            u = (2.0 * (i + 0.5) / Wd - 1.0) * th * asp
            v = (1.0 - 2.0 * (j + 0.5) / Ht) * th
            dx = cam[3] + cam[6] * u + cam[9] * v
            dy = cam[4] + cam[7] * u + cam[10] * v
            dz = cam[5] + cam[8] * u + cam[11] * v
            dl = np.sqrt(dx * dx + dy * dy + dz * dz)
            dx /= dl; dy /= dl; dz /= dl
            t, bid, bidx, _ = _trace(cam[0], cam[1], cam[2], dx, dy, dz, 1e9, False, 0.0,
                                     caps, glo, gdims, gstart, gitems, cs,
                                     H, has_hook, prims, pbound, groups, ngroups, gsphere, ksm, plane, has_plane)
            ids[j, i] = bid * 100000 + (bidx if bid == ID_HAND else 0)
            dep[j, i] = t
            if bid == ID_BG:
                img[j, i, 0] = bg[0]; img[j, i, 1] = bg[1]; img[j, i, 2] = bg[2]
            else:
                r, g, b = _shade(cam[0] + dx * t, cam[1] + dy * t, cam[2] + dz * t, dx, dy, dz, bid, bidx, t,
                                 caps, capattr, capidx, glo, gdims, gstart, gitems, cs,
                                 H, has_hook, prims, pbound, pattr, groups, ngroups, gsphere, ksm, plane, has_plane,
                                 L, light, mat)
                img[j, i, 0] = r; img[j, i, 1] = g; img[j, i, 2] = b
    if aa <= 1:
        return img
    out = img.copy()
    offs = np.array([[0.375, 0.125], [-0.125, 0.375], [-0.375, -0.125], [0.125, -0.375],
                     [0.25, 0.25], [-0.25, -0.25], [0.25, -0.25], [-0.25, 0.25]])
    ns = aa
    for j in prange(Ht):
        for i in range(Wd):
            me = ids[j, i]
            edge = (me // 100000) == ID_YARN
            if not edge:
                for dj in range(-1, 2):
                    for di in range(-1, 2):
                        jj = j + dj; ii = i + di
                        if jj >= 0 and jj < Ht and ii >= 0 and ii < Wd:
                            if ids[jj, ii] != me or abs(dep[jj, ii] - dep[j, i]) > 2.0:
                                edge = True
            if not edge:
                continue
            ar = 0.0; ag = 0.0; ab = 0.0
            for s in range(ns):
                u = (2.0 * (i + 0.5 + offs[s, 0]) / Wd - 1.0) * th * asp
                v = (1.0 - 2.0 * (j + 0.5 + offs[s, 1]) / Ht) * th
                dx = cam[3] + cam[6] * u + cam[9] * v
                dy = cam[4] + cam[7] * u + cam[10] * v
                dz = cam[5] + cam[8] * u + cam[11] * v
                dl = np.sqrt(dx * dx + dy * dy + dz * dz)
                dx /= dl; dy /= dl; dz /= dl
                t, bid, bidx, _ = _trace(cam[0], cam[1], cam[2], dx, dy, dz, 1e9, False, 0.0,
                                         caps, glo, gdims, gstart, gitems, cs,
                                         H, has_hook, prims, pbound, groups, ngroups, gsphere, ksm, plane, has_plane)
                if bid == ID_BG:
                    ar += bg[0]; ag += bg[1]; ab += bg[2]
                else:
                    r, g, b = _shade(cam[0] + dx * t, cam[1] + dy * t, cam[2] + dz * t, dx, dy, dz, bid, bidx, t,
                                     caps, capattr, capidx, glo, gdims, gstart, gitems, cs,
                                     H, has_hook, prims, pbound, pattr, groups, ngroups, gsphere, ksm, plane, has_plane,
                                     L, light, mat)
                    ar += r; ag += g; ab += b
            out[j, i, 0] = ar / ns; out[j, i, 1] = ag / ns; out[j, i, 2] = ab / ns
    return out


# ------------------------------------------------------------------ python side

def camera(eye, target, up=(0, 1, 0), fov_y=30.0):
    eye = np.asarray(eye, float); target = np.asarray(target, float)
    f = target - eye; f /= np.linalg.norm(f)
    r = np.cross(f, np.asarray(up, float)); r /= np.linalg.norm(r)
    u = np.cross(r, f)
    return np.concatenate([eye, f, r, u, [np.tan(np.radians(fov_y) / 2)]])


def project(cam, p, Wd, Ht):
    """World point -> pixel (x, y) and depth."""
    p = np.asarray(p, float) - cam[:3]
    z = p @ cam[3:6]
    x = (p @ cam[6:9]) / z / (cam[12] * Wd / Ht)
    y = (p @ cam[9:12]) / z / cam[12]
    return (x + 1) * 0.5 * Wd, (1 - y) * 0.5 * Ht, z


DEFAULT_LOOK = dict(
    light_dir=(-0.45, 0.80, 0.45),
    key=(2.25, 2.12, 1.95), sky=(0.62, 0.66, 0.74), bounce=(0.42, 0.36, 0.32),
    hook=(0.70, 0.74, 0.80), hook_spec=0.55, grip=(0.20, 0.42, 0.78),
    plane=(0.93, 0.87, 0.80), bg=(0.93, 0.87, 0.80),
    plies=3.0, twist=1.25, bump=0.34,
    exposure=0.47,
)


def tonemap(img, exposure=0.47):
    x = np.maximum(img * exposure, 0.0)
    x = x * (2.51 * x + 0.03) / (x * (2.43 * x + 0.59) + 0.14)      # filmic curve
    return (np.clip(x, 0, 1) ** (1 / 2.2) * 255 + 0.5).astype(np.uint8)


def render(frame, cam, size=(540, 960), aa=4, look=None):
    """frame: dict(yarn=dict(p, r, s, m, col), H or None, prims, pattr, groups, plane).
    Returns uint8 image."""
    lk = dict(DEFAULT_LOOK); lk.update(look or {})
    y = frame["yarn"]
    p = np.asarray(y["p"], float)
    n = len(p)
    ncap = max(0, n - 1)
    caps = np.zeros((ncap, 8)); capattr = np.zeros((ncap, 11)); capidx = np.zeros(ncap, np.int64)
    brk = y.get("breaks", ())
    if ncap:
        caps[:, 0:3] = p[:-1]; caps[:, 3:6] = p[1:]
        caps[:, 6] = 0.5 * (y["r"][:-1] + y["r"][1:])
        capattr[:, 0] = y["s"][:-1]; capattr[:, 1] = y["s"][1:]
        capattr[:, 2:5] = y["m"][:-1]; capattr[:, 5:8] = y["m"][1:]
        capattr[:, 8:11] = y["col"][:-1]
        capidx[:] = np.arange(ncap)
        if len(brk):
            keep = np.ones(ncap, bool); keep[np.asarray(brk, int) - 1] = False
            caps = caps[keep]; capattr = capattr[keep]; capidx = capidx[keep]; ncap = len(caps)
    cs = 3.0
    glo, gdims, gstart, gitems = build_grid(caps, ncap, cs, 1.6)
    H = frame.get("H")
    has_hook = H is not None
    prims = np.asarray(frame.get("prims", np.zeros((0, 8))), float).reshape(-1, 8)
    pattr = np.asarray(frame.get("pattr", np.zeros((len(prims), 7))), float).reshape(-1, 7)
    groups = np.asarray(frame.get("groups", np.zeros((0, 2))), np.int64).reshape(-1, 2)
    ksm = float(frame.get("ksm", 5.0))
    pbound = np.zeros((len(prims), 4))
    if len(prims):
        pbound[:, :3] = 0.5 * (prims[:, :3] + prims[:, 3:6])
        pbound[:, 3] = 0.5 * np.linalg.norm(prims[:, 3:6] - prims[:, :3], axis=1) + np.maximum(prims[:, 6], prims[:, 7])
    gsphere = np.zeros((len(groups), 4))
    for g, (a, b) in enumerate(groups):
        c = pbound[a:b, :3].mean(0)
        gsphere[g, :3] = c
        gsphere[g, 3] = (np.linalg.norm(pbound[a:b, :3] - c, axis=1) + pbound[a:b, 3]).max() + 0.5
    plane = frame.get("plane")
    has_plane = plane is not None
    plane = np.asarray(plane if has_plane else (0, 1, 0, 1e6), float)
    L = np.asarray(lk["light_dir"], float); L = L / np.linalg.norm(L)
    light = np.array(list(lk["key"]) + list(lk["sky"]) + list(lk["bounce"]), float)
    mat = np.array(list(lk["hook"]) + [lk["hook_spec"]] + list(lk["plane"]) + [lk["plies"], lk["twist"], lk["bump"]]
                   + list(lk["grip"]), float)
    img = render_kernel(size[0], size[1], cam, caps, capattr, capidx, glo, gdims, gstart, gitems, cs,
                        H if has_hook else np.zeros(12), has_hook, prims, pbound, pattr, groups, len(groups),
                        gsphere, ksm, plane, has_plane, L, light, mat, np.asarray(lk["bg"], float), aa)
    return tonemap(img, lk["exposure"])
