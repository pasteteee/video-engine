# Spinning top: motion of the top (kinematic, physically plausible) and the camera.
# The top spins fast, leans at ~18 degrees and precesses; at TF time stops dead, the camera's momentum overshoots and settles.
import math
from mathutils import Vector
SPIN = 18.0                 # rev/s
OMEGA_P = 3.4               # precession, rad/s
THETA = math.radians(18)
TF = 5.6                    # freeze
DUR = TF + 1.0
def sm(x): x = max(0.0, min(1.0, x)); return x * x * (3 - 2 * x)
def state(t):
    t = min(t, TF)
    nut = math.radians(1.3) * math.sin(2 * math.pi * 6.5 * t) * math.exp(-t / 2.5)
    return {'phi': OMEGA_P * t + 0.6, 'theta': THETA + nut, 'psi': 2 * math.pi * SPIN * t, 'tip': (0.0, 0.0, 0.0)}
def axis_point(t, h):
    """World point at height h along the top's axis."""
    st = state(t); th, ph = st['theta'], st['phi']
    # rotate (0,0,h) by x-tilt then z-precession
    y = -math.sin(th) * h; z = math.cos(th) * h
    return Vector((-math.sin(ph) * y, math.cos(ph) * y, z))
def desired(t):
    tt = min(t, TF)
    az = math.radians(-115 + 34 * tt)                     # quick orbit round the table
    r = 0.36 - 0.08 * sm(tt / TF) - 0.03 * max(0.0, tt - 4.4)   # creeping in, pushing at the end so the stop jolts
    h = 0.055 + 0.065 * sm(tt / TF)
    c = axis_point(tt, 0.032)
    cp = Vector((math.cos(az) * r, math.sin(az) * r, h)) + Vector((c.x, c.y, 0))
    return cp, c
def camera_track(NF, FPS):
    out = []; sub = 8; dt = 1.0 / (FPS * sub)
    cp, ct = desired(0); cp = cp.copy(); ct = ct.copy(); vp = Vector(); vt = Vector()
    for f in range(NF):
        for k in range(sub):
            t = (f + k / sub) / FPS
            dp, dtg = desired(t)
            if t < TF: cp, ct = dp.copy(), dtg.copy()
            else:
                if vp.length == 0 and t - TF < dt * 1.5:   # carry the camera's speed into the stop
                    vp = (desired(TF)[0] - desired(TF - 0.01)[0]) / 0.01; vt = (desired(TF)[1] - desired(TF - 0.01)[1]) / 0.01
                w1, z1, w2, z2 = 16.0, 0.38, 22.0, 0.5
                vp += (-2 * z1 * w1 * vp - w1 * w1 * (cp - dp)) * dt; cp += vp * dt
                vt += (-2 * z2 * w2 * vt - w2 * w2 * (ct - dtg)) * dt; ct += vt * dt
        t = f / FPS
        out.append((cp.copy(), ct.copy(), 58.0, 2.8))
    return out
