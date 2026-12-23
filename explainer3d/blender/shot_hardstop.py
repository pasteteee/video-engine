# Free kick, "hard stop" cut: the ball rests, is struck, flies at speed with the camera chasing it,
# then freezes dead in mid-air before the wall; the camera's own momentum overshoots and settles.
import math
from mathutils import Vector
TK = 1.1          # kick (real seconds)
FLY = 0.6         # real seconds of flight before the freeze
RATE = 0.45       # sim speed during the flight (0.45 = a little slow motion, still clearly fast)
TF = TK + FLY     # freeze
DUR = TF + 1.0
def warp(t):
    if t <= TK: return 0.0
    return RATE * (min(t, TF) - TK)
def sm(x): x = max(0.0, min(1.0, x)); return x * x * (3 - 2 * x)
def desired(t, P):
    P = Vector(P)
    if t < TK:   # macro on the ball in the grass, slow push
        f = sm(t / TK)
        return P + Vector((-0.42, -0.62, 0.035)).lerp(Vector((-0.3, -0.46, 0.05)), f), P + Vector((0.05, 0.6, 0.0))
    # chase: behind and to the right, a little above, looking past the ball at the wall
    return P + Vector((0.38, -0.95, 0.17)), P + Vector((-0.1, 1.2, -0.04))
def camera_track(NF, FPS, Pfun):
    """Spring-follow the desired camera, so the camera lags the kick and overshoots the freeze."""
    out = []; sub = 8; dt = 1.0 / (FPS * sub)
    cp, ct = desired(0, Pfun(0)); cp = cp.copy(); ct = ct.copy(); vp = Vector(); vt = Vector()
    for f in range(NF):
        for k in range(sub):
            t = (f + k / sub) / FPS
            dp, dtg = desired(t, Pfun(t))
            if t < TK: cp, ct = dp.copy(), dtg.copy(); vp = Vector(); vt = Vector(); continue
            w1, z1, w2, z2 = 15.0, 0.42, 22.0, 0.55
            vp += (-2 * z1 * w1 * vp - w1 * w1 * (cp - dp)) * dt; cp += vp * dt
            vt += (-2 * z2 * w2 * vt - w2 * w2 * (ct - dtg)) * dt; ct += vt * dt
        t = f / FPS
        lens = 55 - 27 * sm((t - TK) / 0.35)
        fstop = 2.2 + 3.3 * sm((t - TK) / 0.35)
        out.append((cp.copy(), ct.copy(), lens, fstop))
    return out
