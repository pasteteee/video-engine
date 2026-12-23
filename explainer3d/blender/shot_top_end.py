# Spinning top, ending: time runs again from the frozen pose. Friction drains the spin, the precession speeds up,
# the wobble grows, the rim touches the table (tilt ~42.6 deg) and the top rolls round on its edge until it stops.
import math
from mathutils import Vector
import shot_top as T
DUR = 8.0
RIM_TILT = math.atan2(0.032, 0.0348)     # the rim reaches the table
RIM_TILT = math.pi / 2 - RIM_TILT if RIM_TILT > math.pi / 4 + 0.3 else math.atan(0.032 / 0.0348)
def sm(x): x = max(0.0, min(1.0, x)); return x * x * (3 - 2 * x)
_cache = {}
def _integrate():
    if _cache: return _cache
    dt = 1 / 600; t = 0.0; st0 = T.state(T.TF)
    phi, psi = st0['phi'], st0['psi']; out = []
    while t <= DUR + 0.01:
        spin = T.SPIN * math.exp(-t / 2.6) * (1 - sm((t - 6.0) / 2.0))            # rev/s, to zero by 8 s
        fall = sm((t - 3.2) / 2.2)
        wob = math.radians(1.0 + 7.0 * sm((t - 1.0) / 3.5)) * (1 - fall)
        theta = T.THETA + (RIM_TILT - T.THETA) * fall + wob * math.sin(2 * math.pi * (6.5 - 2.5 * sm(t / 4)) * t)
        theta = min(theta, RIM_TILT)
        wp = min(14.0, T.OMEGA_P * T.SPIN / max(spin, 0.5)) * (1 - sm((t - 6.0) / 2.0))  # precession speeds up, then dies
        out.append((t, phi, theta, psi)); phi += wp * dt; psi += 2 * math.pi * spin * dt; t += dt
    _cache['s'] = out; return _cache
def state(t):
    s = _integrate()['s']; i = max(0, min(len(s) - 1, int(round(t * 600))))
    _, phi, theta, psi = s[i]
    return {'phi': phi, 'theta': theta, 'psi': psi, 'tip': (0.0, 0.0, 0.0)}
def camera_track(NF, FPS):
    # start exactly where the frozen shot's camera settled, then drift up and back
    cp0, ct0, lens, fstop = T.camera_track(int(round(T.DUR * FPS)), FPS)[-1]
    out = []
    for f in range(NF):
        t = f / FPS; u = sm(t / DUR)
        rel = cp0 - Vector((ct0.x, ct0.y, 0))
        az = math.atan2(rel.y, rel.x) - math.radians(25) * u; r = rel.xy.length * (1 + 0.5 * u); h = rel.z + 0.06 * u
        cp = Vector((math.cos(az) * r, math.sin(az) * r, h)) + Vector((ct0.x, ct0.y, 0))
        ct = ct0.lerp(Vector((0, 0, 0.02)), u)
        out.append((cp, ct, lens - 8 * u, fstop + 1.5 * u))
    return out
