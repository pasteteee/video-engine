# Free-kick flight in Blender axes (x right, y toward goal, z up): gravity + drag + Magnus.
import math
from mathutils import Vector
M, R, RHO, CD, CL = 0.43, 0.11, 1.2, 0.25, 0.24
TK = 1.6
def warp(t):
    """Sim seconds since the kick: super slow motion (0.06x) for 1 s, easing to a freeze over 0.5 s."""
    if t <= TK: return 0.0
    a = 0.06; t1 = TK + 1.0; t2 = t1 + 0.5
    if t <= t1: return a * (t - TK)
    u = min(t, t2) - t1
    return a * 1.0 + a * (u - u * u / (2 * 0.5))
class Flight:
    def __init__(s, P, dt): s.P, s.dt = P, dt
    def at(s, t):
        i = max(0, min(len(s.P) - 2, int(t / s.dt))); f = max(0.0, min(1.0, t / s.dt - i))
        return s.P[i].lerp(s.P[i + 1], f)
def simulate(speed=26, elev=18, yaw=7, tmax=1.6):
    A = math.pi * R * R; dt = 0.0005
    e, y = math.radians(elev), math.radians(yaw)
    p = Vector((0, 0, R)); v = Vector((speed * math.cos(e) * math.sin(y), speed * math.cos(e) * math.cos(y), speed * math.sin(e)))
    w = Vector((0, 0, 1)); P = []
    for i in range(int(tmax / dt)):
        P.append(p.copy()); s = v.length; q = 0.5 * RHO * A * s * s; vh = v / s
        fm = w.cross(vh).normalized() * q * CL; fd = -vh * q * CD
        a = (fm + fd) / M + Vector((0, 0, -9.81)); v = v + a * dt; p = p + v * dt
    return Flight(P, dt)
