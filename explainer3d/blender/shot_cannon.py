# Cannonball, "hard stop" shot: a cannon on a sea cliff fires; the camera chases the ball out over the sea,
# then time stops dead with the ball mid-air and the smoke hanging; the camera's momentum overshoots and settles.
import math
from mathutils import Vector
TK = 1.3          # fire (real seconds)
FLY = 1.15        # real seconds of flight before the freeze
RATE = 0.075      # sim speed during the flight (bullet-time; the ball does 120 m/s)
TF = TK + FLY
SWING = 1.6       # frozen time: the camera's momentum carries it round to a side view
DUR = TF + SWING + 0.2
V0 = 120.0        # muzzle speed, m/s
G = 9.81
MUZ = Vector((0.0, 1.618, 0.698))            # muzzle after the cannon is turned to face +y
AX = Vector((0.0, 0.998, 0.045)).normalized()  # barrel axis (about 2.6 deg up)
def warp(t):
    if t <= TK: return 0.0
    return RATE * (min(t, TF) - TK)
def ball(tau):
    """Ball centre at sim time tau since firing (no drag: the explainer's own model)."""
    if tau <= 0: return MUZ - AX * 0.12
    v = AX * V0
    return MUZ + v * tau + Vector((0, 0, -0.5 * G * tau * tau))
def sm(x): x = max(0.0, min(1.0, x)); return x * x * (3 - 2 * x)
def desired(t):
    tau = warp(t); P = ball(tau)
    if t < TK:   # low behind the breech, slow push along the barrel toward the sea
        f = sm(t / TK)
        cp = Vector((-1.25, -1.9, 1.02)).lerp(Vector((-0.95, -1.15, 0.98)), f)
        return cp, MUZ + Vector((0.6, 14, -1.2))
    # chase from behind-right; after the freeze the offset swings round to a side view (+x, looking -x)
    u = sm((t - TF) / SWING) if t > TF else 0.0
    a0, a1 = math.atan2(-2.0, 1.6), math.atan2(0.15, 1.0)
    a = a0 + (a1 - a0) * u; r = 2.56 + (3.4 - 2.56) * u; h = 0.35 + (0.2 - 0.35) * u
    cp = P + Vector((math.cos(a) * r, math.sin(a) * r, h))
    ct = P + Vector((-0.3, 5.0, -0.4)).lerp(Vector((0.0, 1.0, -0.12)), u)
    return cp, ct
def camera_track(NF, FPS):
    out = []; sub = 8; dt = 1.0 / (FPS * sub)
    cp, ct = desired(0); cp = cp.copy(); ct = ct.copy(); vp = Vector(); vt = Vector()
    for f in range(NF):
        for k in range(sub):
            t = (f + k / sub) / FPS
            dp, dtg = desired(t)
            if t < TK: cp, ct = dp.copy(), dtg.copy(); vp = Vector(); vt = Vector(); continue
            w1, z1, w2, z2 = 9.0, 0.45, 14.0, 0.55
            vp += (-2 * z1 * w1 * vp - w1 * w1 * (cp - dp)) * dt; cp += vp * dt
            vt += (-2 * z2 * w2 * vt - w2 * w2 * (ct - dtg)) * dt; ct += vt * dt
        t = f / FPS
        # recoil kick on the camera at the shot
        u = t - TK; shk = Vector()
        if 0 <= u < 0.5:
            a = 0.05 * math.exp(-u / 0.12)
            shk = Vector((math.sin(u * 91) * a, math.sin(u * 67 + 1) * a * 0.6, math.sin(u * 113 + 2) * a))
        lens = 32 - 6 * sm((t - TK) / 0.5) + 6 * sm((t - TF) / SWING)
        fstop = 4.0 + 2.0 * sm((t - TK) / 0.5)
        out.append((cp + shk, ct + shk * 3, lens, fstop))
    return out
