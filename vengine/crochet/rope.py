"""Yarn as a chain of links. The only thing in the engine that has physics.

The yarn is a polyline of particles `d` apart, each a ball of radius `r`. Nothing here has inertia: every step is a
projection from the previous state onto the constraints, so a link moves only when something makes it move (a
kinematic body pushes it, a neighbour pulls it, a grip carries it). When no body moves, nothing moves.

Constraints, solved Gauss-Seidel style with alternating sweeps along the chain:
  * link length (inextensible),
  * a minimum bend radius (no straightening force: yarn is limp and keeps the shape it was left in),
  * yarn against yarn: a soft shell at 2r (gives slightly under tension, which is the "squeeze" the renderer shows)
    and a hard core that never gives,
  * yarn against kinematic bodies (round cones for fingers, an exact hook shape with a real throat),
  * friction at every contact (position based, static and kinetic),
  * grips (links carried by a body) and a feed (the supply end pays yarn out under tension and takes slack back).

Units are millimetres. No physics library: numpy for storage, numba only to compile these loops.
"""
from __future__ import annotations

import numpy as np
from numba import njit

# hook shape, local frame: tip at the origin, axis +X towards the handle, throat opens towards +Y
HOOK_R = 2.2          # shaft radius
HOOK_TIP_R = 1.25     # tip ball radius
HOOK_TIP_X = 1.25     # tip ball centre
HOOK_HEAD_X = 3.7     # where the head reaches the shaft radius
HOOK_LEN = 150.0
SLOT_BX, SLOT_BY = 4.4, 0.0      # bottom of the throat
SLOT_MX, SLOT_MY = 8.2, 3.3       # mouth of the throat
SLOT_R = 1.75


@njit(cache=True, fastmath=True)
def sd_round_cone(px, py, pz, ax, ay, az, bx, by, bz, ra, rb):
    """Distance to a capsule with two radii (exact for the convex hull of two balls)."""
    bax = bx - ax; bay = by - ay; baz = bz - az
    l2 = bax * bax + bay * bay + baz * baz
    pax = px - ax; pay = py - ay; paz = pz - az
    if l2 < 1e-12:
        return np.sqrt(pax * pax + pay * pay + paz * paz) - max(ra, rb)
    l = np.sqrt(l2)
    y = (pax * bax + pay * bay + paz * baz) / l
    x2 = pax * pax + pay * pay + paz * paz - y * y
    x = np.sqrt(x2) if x2 > 0 else 0.0
    rr = ra - rb
    if abs(rr) >= l:                      # one ball inside the other
        if ra > rb:
            return np.sqrt(pax * pax + pay * pay + paz * paz) - ra
        return np.sqrt((px - bx) ** 2 + (py - by) ** 2 + (pz - bz) ** 2) - rb
    s = rr / l                            # sine of the cone half angle
    c = np.sqrt(1.0 - s * s)
    # coordinate along the cone side
    k = y * s + x * c                      # distance direction projection
    t = y * c - x * s                      # position along the slanted side
    if t < 0.0:
        return np.sqrt(x * x + y * y) - ra
    if t > l * c:
        return np.sqrt(x * x + (y - l) * (y - l)) - rb
    return k - ra


@njit(cache=True, fastmath=True)
def sd_hook_local(x, y, z):
    """Hook body with the throat cut out. Local frame (see constants)."""
    body = sd_round_cone(x, y, z, HOOK_TIP_X, 0.0, 0.0, HOOK_HEAD_X, 0.0, 0.0, HOOK_TIP_R, HOOK_R)
    # shaft
    cx = min(max(x, HOOK_HEAD_X), HOOK_LEN)
    sh = np.sqrt((x - cx) ** 2 + y * y + z * z) - HOOK_R
    if sh < body:
        body = sh
    # throat: a 2D capsule in XY, cut through the full width
    bax = SLOT_MX - SLOT_BX; bay = SLOT_MY - SLOT_BY
    pax = x - SLOT_BX; pay = y - SLOT_BY
    h = (pax * bax + pay * bay) / (bax * bax + bay * bay)
    if h < 0.0:
        h = 0.0
    elif h > 1.0:
        h = 1.0
    dx = pax - bax * h; dy = pay - bay * h
    slot = np.sqrt(dx * dx + dy * dy) - SLOT_R
    return max(body, -slot)


@njit(cache=True, fastmath=True)
def sd_hook(px, py, pz, H):
    """H: 12 floats, rows of the world->local rotation (9) then the tip position (3)."""
    qx = px - H[9]; qy = py - H[10]; qz = pz - H[11]
    x = H[0] * qx + H[1] * qy + H[2] * qz
    y = H[3] * qx + H[4] * qy + H[5] * qz
    z = H[6] * qx + H[7] * qy + H[8] * qz
    return sd_hook_local(x, y, z)


@njit(cache=True, fastmath=True)
def _slot_d(x, y):
    """Distance to the throat's centre line minus its radius (negative inside the throat). 2D, any z."""
    bax = SLOT_MX - SLOT_BX; bay = SLOT_MY - SLOT_BY
    pax = x - SLOT_BX; pay = y - SLOT_BY
    h = (pax * bax + pay * bay) / (bax * bax + bay * bay)
    if h < 0.0:
        h = 0.0
    elif h > 1.0:
        h = 1.0
    dx = pax - bax * h; dy = pay - bay * h
    return np.sqrt(dx * dx + dy * dy) - SLOT_R, dx, dy


@njit(cache=True, fastmath=True)
def hook_push(px, py, pz, H, rad):
    """Push a ball of radius `rad` out of the hook. Returns new position and the depth it was in.
    A ball whose centre got into the thin metal under the throat goes back into the throat, never through it."""
    qx = px - H[9]; qy = py - H[10]; qz = pz - H[11]
    x = H[0] * qx + H[1] * qy + H[2] * qz
    y = H[3] * qx + H[4] * qy + H[5] * qz
    z = H[6] * qx + H[7] * qy + H[8] * qz
    if x < -rad - 0.5 or x > HOOK_LEN + rad or y * y + z * z > (HOOK_R + rad + 2.0) ** 2:
        return px, py, pz, 0.0
    depth = 0.0
    e = 0.02
    for _ in range(3):
        sd, sdx, sdy = _slot_d(x, y)
        if sd > 0.0 and sd < 1.6 and y * y + z * z < HOOK_R * HOOK_R and x > SLOT_BX - SLOT_R - 1.6:
            # centre is inside the metal right next to the throat: back into the throat
            l = np.sqrt(sdx * sdx + sdy * sdy)
            pen = sd + rad
            if l > 1e-9:
                x -= sdx / l * pen; y -= sdy / l * pen
                depth += pen
            continue
        dd = sd_hook_local(x, y, z)
        pen = rad - dd
        if pen <= 0.0:
            break
        gx = sd_hook_local(x + e, y, z) - sd_hook_local(x - e, y, z)
        gy = sd_hook_local(x, y + e, z) - sd_hook_local(x, y - e, z)
        gz = sd_hook_local(x, y, z + e) - sd_hook_local(x, y, z - e)
        gl = np.sqrt(gx * gx + gy * gy + gz * gz)
        if gl < 1e-9:
            gx = 0.0; gy = 1.0; gz = 0.0; gl = 1.0
        x += gx / gl * pen; y += gy / gl * pen; z += gz / gl * pen
        depth += pen
    if depth == 0.0:
        return px, py, pz, 0.0
    wx = H[0] * x + H[3] * y + H[6] * z + H[9]
    wy = H[1] * x + H[4] * y + H[7] * z + H[10]
    wz = H[2] * x + H[5] * y + H[8] * z + H[11]
    return wx, wy, wz, depth


@njit(cache=True, fastmath=True)
def hook_carry(px, py, pz, H0, H1):
    """Where a point glued to the hook at pose H0 is at pose H1."""
    qx = px - H0[9]; qy = py - H0[10]; qz = pz - H0[11]
    x = H0[0] * qx + H0[1] * qy + H0[2] * qz
    y = H0[3] * qx + H0[4] * qy + H0[5] * qz
    z = H0[6] * qx + H0[7] * qy + H0[8] * qz
    return (H1[0] * x + H1[3] * y + H1[6] * z + H1[9],
            H1[1] * x + H1[4] * y + H1[7] * z + H1[10],
            H1[2] * x + H1[5] * y + H1[8] * z + H1[11])


@njit(cache=True, fastmath=True)
def push_out(x, i, r, cones, ncones, H, has_hook):
    """Put link i back outside every body (no friction). Used inside the length sweeps so that a pull
    travels along the yarn around the hook and the fingers in one pass, like a real thread being drawn."""
    px = x[i, 0]; py = x[i, 1]; pz = x[i, 2]
    for c in range(ncones):
        ax = cones[c, 0]; ay = cones[c, 1]; az = cones[c, 2]
        bx = cones[c, 3]; by = cones[c, 4]; bz = cones[c, 5]
        ra = cones[c, 6]; rb = cones[c, 7]
        rm = max(ra, rb) + r
        mx = 0.5 * (ax + bx); my = 0.5 * (ay + by); mz = 0.5 * (az + bz)
        hl = 0.5 * np.sqrt((bx - ax) ** 2 + (by - ay) ** 2 + (bz - az) ** 2) + rm
        if (px - mx) ** 2 + (py - my) ** 2 + (pz - mz) ** 2 > hl * hl:
            continue
        dd = sd_round_cone(px, py, pz, ax, ay, az, bx, by, bz, ra, rb)
        pen = r - dd
        if pen <= 0.0:
            continue
        e = 0.02
        gx = sd_round_cone(px + e, py, pz, ax, ay, az, bx, by, bz, ra, rb) - sd_round_cone(px - e, py, pz, ax, ay, az, bx, by, bz, ra, rb)
        gy = sd_round_cone(px, py + e, pz, ax, ay, az, bx, by, bz, ra, rb) - sd_round_cone(px, py - e, pz, ax, ay, az, bx, by, bz, ra, rb)
        gz = sd_round_cone(px, py, pz + e, ax, ay, az, bx, by, bz, ra, rb) - sd_round_cone(px, py, pz - e, ax, ay, az, bx, by, bz, ra, rb)
        gl = np.sqrt(gx * gx + gy * gy + gz * gz)
        if gl < 1e-9:
            continue
        px += gx / gl * pen; py += gy / gl * pen; pz += gz / gl * pen
    if has_hook:
        px, py, pz, _ = hook_push(px, py, pz, H, r)
    x[i, 0] = px; x[i, 1] = py; x[i, 2] = pz


@njit(cache=True, fastmath=True)
def build_pairs(x, n, r, skip, margin, live, pairs):
    """Candidate yarn-yarn contacts: links closer than 2r+margin, more than `skip` apart along the yarn,
    at least one of them live. Returns the count."""
    lim2 = (2.0 * r + margin) ** 2
    m = 0
    cap = pairs.shape[0]
    for i in range(n):
        xi = x[i, 0]; yi = x[i, 1]; zi = x[i, 2]
        li = live[i]
        for j in range(i + skip + 1, n):
            if not (li or live[j]):
                continue
            dx = x[j, 0] - xi
            if dx > 2.0 * r + margin or dx < -(2.0 * r + margin):
                continue
            dy = x[j, 1] - yi; dz = x[j, 2] - zi
            if dx * dx + dy * dy + dz * dz < lim2:
                if m < cap:
                    pairs[m, 0] = i; pairs[m, 1] = j
                    m += 1
    return m


@njit(cache=True, fastmath=True)
def solve(x, xs, w, n, d, r, pairs, npairs, cones, cones0, ncones, cone_mu, H, H0, has_hook,
          iters, soft, core, bend, mu_yarn, mu_hook, grip_i, grip_p, ngrip, squeeze, rest2, rest3, kshape, lead):
    """One quasi-static step. x: positions (changed in place). xs: positions at the start of the step.
    w: inverse mass per link (0 = held). cones/cones0: round cones now / at the start of the step
    (ax ay az bx by bz ra rb). grip_i/grip_p: links held at given world points.
    squeeze: out, per link, how far the soft shell is pressed in (0..1 of r)."""
    two_r = 2.0 * r
    core_d = two_r * core
    bend_d = bend * d
    for i in range(n):
        squeeze[i] = 0.0
    for it in range(iters):
        # grips first: these are where the hands put the yarn
        for g in range(ngrip):
            i = grip_i[g]
            x[i, 0] = grip_p[g, 0]; x[i, 1] = grip_p[g, 1]; x[i, 2] = grip_p[g, 2]
        # link length, sweeping both ways. In each sweep the link further along takes most of the correction, so a
        # pull at one end reaches the other end in the same sweep; bodies are respected on the way.
        for sweep in range(2):
            for kk in range(n - 1):
                i = kk if sweep == 0 else n - 2 - kk
                j = i + 1
                wi = w[i]; wj = w[j]
                if wi + wj == 0.0:
                    continue
                dx = x[j, 0] - x[i, 0]; dy = x[j, 1] - x[i, 1]; dz = x[j, 2] - x[i, 2]
                l = np.sqrt(dx * dx + dy * dy + dz * dz)
                if l < 1e-9:
                    continue
                if sweep == 0:
                    fi = 1.0 - lead; fj = lead
                else:
                    fi = lead; fj = 1.0 - lead
                fi *= wi; fj *= wj
                fs = fi + fj
                fi /= fs; fj /= fs
                c = (l - d) / l
                x[i, 0] += dx * c * fi; x[i, 1] += dy * c * fi; x[i, 2] += dz * c * fi
                x[j, 0] -= dx * c * fj; x[j, 1] -= dy * c * fj; x[j, 2] -= dz * c * fj
                if abs(l - d) > 1e-4:
                    if sweep == 0:
                        if wj > 0.0:
                            push_out(x, j, r, cones, ncones, H, has_hook)
                    elif wi > 0.0:
                        push_out(x, i, r, cones, ncones, H, has_hook)
        # minimum bend radius
        for i in range(n - 2):
            j = i + 2
            wi = w[i]; wj = w[j]
            ws = wi + wj
            if ws == 0.0:
                continue
            dx = x[j, 0] - x[i, 0]; dy = x[j, 1] - x[i, 1]; dz = x[j, 2] - x[i, 2]
            l = np.sqrt(dx * dx + dy * dy + dz * dz)
            if l >= bend_d or l < 1e-9:
                continue
            c = (l - bend_d) / l / ws
            x[i, 0] += dx * c * wi; x[i, 1] += dy * c * wi; x[i, 2] += dz * c * wi
            x[j, 0] -= dx * c * wj; x[j, 1] -= dy * c * wj; x[j, 2] -= dz * c * wj
        # shape memory: the yarn keeps the curve it was left in (plastic: sim.py lets the memory follow the yarn)
        if kshape > 0.0:
            for i in range(n - 2):
                j = i + 2
                wi = w[i]; wj = w[j]
                ws = wi + wj
                if ws == 0.0:
                    continue
                dx = x[j, 0] - x[i, 0]; dy = x[j, 1] - x[i, 1]; dz = x[j, 2] - x[i, 2]
                l = np.sqrt(dx * dx + dy * dy + dz * dz)
                if l < 1e-9:
                    continue
                c = kshape * (l - rest2[i]) / l / ws
                x[i, 0] += dx * c * wi; x[i, 1] += dy * c * wi; x[i, 2] += dz * c * wi
                x[j, 0] -= dx * c * wj; x[j, 1] -= dy * c * wj; x[j, 2] -= dz * c * wj
            for i in range(n - 3):
                j = i + 3
                wi = w[i]; wj = w[j]
                ws = wi + wj
                if ws == 0.0:
                    continue
                dx = x[j, 0] - x[i, 0]; dy = x[j, 1] - x[i, 1]; dz = x[j, 2] - x[i, 2]
                l = np.sqrt(dx * dx + dy * dy + dz * dz)
                if l < 1e-9:
                    continue
                c = kshape * (l - rest3[i]) / l / ws
                x[i, 0] += dx * c * wi; x[i, 1] += dy * c * wi; x[i, 2] += dz * c * wi
                x[j, 0] -= dx * c * wj; x[j, 1] -= dy * c * wj; x[j, 2] -= dz * c * wj
        # yarn against yarn
        for p in range(npairs):
            i = pairs[p, 0]; j = pairs[p, 1]
            wi = w[i]; wj = w[j]
            ws = wi + wj
            if ws == 0.0:
                continue
            dx = x[j, 0] - x[i, 0]; dy = x[j, 1] - x[i, 1]; dz = x[j, 2] - x[i, 2]
            l = np.sqrt(dx * dx + dy * dy + dz * dz)
            if l >= two_r:
                continue
            if l < 1e-9:
                dx = 0.0; dy = 1.0; dz = 0.0; l = 1e-9
            nx = dx / l; ny = dy / l; nz = dz / l
            pen = two_r - l
            if l < core_d:
                corr = (core_d - l) + (two_r - core_d) * soft
            else:
                corr = pen * soft
            sq = (pen - corr) / r
            if sq > squeeze[i]:
                squeeze[i] = sq
            if sq > squeeze[j]:
                squeeze[j] = sq
            ci = corr * wi / ws; cj = corr * wj / ws
            x[i, 0] -= nx * ci; x[i, 1] -= ny * ci; x[i, 2] -= nz * ci
            x[j, 0] += nx * cj; x[j, 1] += ny * cj; x[j, 2] += nz * cj
            # friction: undo the sideways slip this step, up to mu * depth
            rx = (x[i, 0] - xs[i, 0]) - (x[j, 0] - xs[j, 0])
            ry = (x[i, 1] - xs[i, 1]) - (x[j, 1] - xs[j, 1])
            rz = (x[i, 2] - xs[i, 2]) - (x[j, 2] - xs[j, 2])
            rn = rx * nx + ry * ny + rz * nz
            rx -= rn * nx; ry -= rn * ny; rz -= rn * nz
            rl = np.sqrt(rx * rx + ry * ry + rz * rz)
            if rl > 1e-9:
                f = mu_yarn * pen
                k = 1.0 if rl <= f else f / rl
                x[i, 0] -= rx * k * wi / ws; x[i, 1] -= ry * k * wi / ws; x[i, 2] -= rz * k * wi / ws
                x[j, 0] += rx * k * wj / ws; x[j, 1] += ry * k * wj / ws; x[j, 2] += rz * k * wj / ws
        # yarn against bodies
        for i in range(n):
            if w[i] == 0.0:
                continue
            px = x[i, 0]; py = x[i, 1]; pz = x[i, 2]
            for c in range(ncones):
                ax = cones[c, 0]; ay = cones[c, 1]; az = cones[c, 2]
                bx = cones[c, 3]; by = cones[c, 4]; bz = cones[c, 5]
                ra = cones[c, 6]; rb = cones[c, 7]
                rm = max(ra, rb) + r
                mx = 0.5 * (ax + bx); my = 0.5 * (ay + by); mz = 0.5 * (az + bz)
                hl = 0.5 * np.sqrt((bx - ax) ** 2 + (by - ay) ** 2 + (bz - az) ** 2) + rm
                if (px - mx) ** 2 + (py - my) ** 2 + (pz - mz) ** 2 > hl * hl:
                    continue
                dd = sd_round_cone(px, py, pz, ax, ay, az, bx, by, bz, ra, rb)
                pen = r - dd
                if pen <= 0.0:
                    continue
                e = 0.02
                gx = sd_round_cone(px + e, py, pz, ax, ay, az, bx, by, bz, ra, rb) - sd_round_cone(px - e, py, pz, ax, ay, az, bx, by, bz, ra, rb)
                gy = sd_round_cone(px, py + e, pz, ax, ay, az, bx, by, bz, ra, rb) - sd_round_cone(px, py - e, pz, ax, ay, az, bx, by, bz, ra, rb)
                gz = sd_round_cone(px, py, pz + e, ax, ay, az, bx, by, bz, ra, rb) - sd_round_cone(px, py, pz - e, ax, ay, az, bx, by, bz, ra, rb)
                gl = np.sqrt(gx * gx + gy * gy + gz * gz)
                if gl < 1e-9:
                    continue
                gx /= gl; gy /= gl; gz /= gl
                px += gx * pen; py += gy * pen; pz += gz * pen
                # friction against the moving surface: the body point under the link moved by (cone - cone0)
                # (approximated by the motion of the nearer end blend)
                bax = bx - ax; bay = by - ay; baz = bz - az
                l2 = bax * bax + bay * bay + baz * baz
                h = 0.0
                if l2 > 1e-12:
                    h = ((px - ax) * bax + (py - ay) * bay + (pz - az) * baz) / l2
                    h = min(1.0, max(0.0, h))
                sx = (cones[c, 0] - cones0[c, 0]) * (1 - h) + (cones[c, 3] - cones0[c, 3]) * h
                sy = (cones[c, 1] - cones0[c, 1]) * (1 - h) + (cones[c, 4] - cones0[c, 4]) * h
                sz = (cones[c, 2] - cones0[c, 2]) * (1 - h) + (cones[c, 5] - cones0[c, 5]) * h
                rx = px - xs[i, 0] - sx; ry = py - xs[i, 1] - sy; rz = pz - xs[i, 2] - sz
                rn = rx * gx + ry * gy + rz * gz
                rx -= rn * gx; ry -= rn * gy; rz -= rn * gz
                rl = np.sqrt(rx * rx + ry * ry + rz * rz)
                if rl > 1e-9:
                    f = cone_mu[c] * pen
                    k = 1.0 if rl <= f else f / rl
                    px -= rx * k; py -= ry * k; pz -= rz * k
            if has_hook:
                qx, qy, qz, dep = hook_push(px, py, pz, H, r)
                if dep > 0.0:
                    if mu_hook > 0.0:
                        cx, cy, cz = hook_carry(xs[i, 0], xs[i, 1], xs[i, 2], H0, H)
                        rx = qx - cx; ry = qy - cy; rz = qz - cz
                        nx = qx - px; ny = qy - py; nz = qz - pz
                        nl = np.sqrt(nx * nx + ny * ny + nz * nz)
                        if nl > 1e-9:
                            nx /= nl; ny /= nl; nz /= nl
                            rn = rx * nx + ry * ny + rz * nz
                            rx -= rn * nx; ry -= rn * ny; rz -= rn * nz
                            rl = np.sqrt(rx * rx + ry * ry + rz * rz)
                            if rl > 1e-9:
                                f = mu_hook * dep
                                k = 1.0 if rl <= f else f / rl
                                qx -= rx * k; qy -= ry * k; qz -= rz * k
                    px = qx; py = qy; pz = qz
            x[i, 0] = px; x[i, 1] = py; x[i, 2] = pz
    for g in range(ngrip):
        i = grip_i[g]
        x[i, 0] = grip_p[g, 0]; x[i, 1] = grip_p[g, 1]; x[i, 2] = grip_p[g, 2]


@njit(cache=True, fastmath=True)
def measure(x, n, d, r, skip, cones, ncones, H, has_hook, live):
    """What the tests look at: deepest yarn-yarn overlap, deepest yarn-body overlap, worst link stretch (mm)."""
    yy = 0.0; yb = 0.0; st = 0.0
    for i in range(n - 1):
        l = np.sqrt((x[i + 1, 0] - x[i, 0]) ** 2 + (x[i + 1, 1] - x[i, 1]) ** 2 + (x[i + 1, 2] - x[i, 2]) ** 2)
        if abs(l - d) > st:
            st = abs(l - d)
    for i in range(n):
        for j in range(i + skip + 1, n):
            dx = x[j, 0] - x[i, 0]
            if dx > 2 * r or dx < -2 * r:
                continue
            l = np.sqrt(dx * dx + (x[j, 1] - x[i, 1]) ** 2 + (x[j, 2] - x[i, 2]) ** 2)
            if 2 * r - l > yy:
                yy = 2 * r - l
        for c in range(ncones):
            dd = sd_round_cone(x[i, 0], x[i, 1], x[i, 2], cones[c, 0], cones[c, 1], cones[c, 2],
                               cones[c, 3], cones[c, 4], cones[c, 5], cones[c, 6], cones[c, 7])
            if r - dd > yb:
                yb = r - dd
        if has_hook:
            dd = sd_hook(x[i, 0], x[i, 1], x[i, 2], H)
            if r - dd > yb:
                yb = r - dd
    return yy, yb, st
