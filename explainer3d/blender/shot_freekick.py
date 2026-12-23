# Camera for the free-kick test shot. Returns (position, target, focal mm, f-stop) for real time t.
import math
from mathutils import Vector
from flight import TK, warp
def sm(x): x = max(0.0, min(1.0, x)); return x * x * (3 - 2 * x)
def lerp(a, b, f): return Vector(a).lerp(Vector(b), f)
def shake(t, a):   # light hand-held drift
    return Vector((math.sin(t * 2.1) + 0.5 * math.sin(t * 5.3 + 1), math.sin(t * 1.7 + 2) + 0.5 * math.sin(t * 4.1), 0.6 * math.sin(t * 2.9 + 4))) * a
def camera_at(t, P):
    P = Vector(P)
    if t < TK:      # macro on the ball resting in the grass, slow push
        f = sm(t / TK)
        cp = P + lerp((-0.42, -0.62, 0.035), (-0.3, -0.46, 0.05), f) + shake(t, 0.0025)
        ct = P + Vector((0.05, 0.6, 0.0))
        return cp, ct, 55, 2.2
    if t < TK + 1.6:   # whip alongside the ball as it leaves
        f = sm((t - TK) / 1.6)
        ft = sm((t - TK) / 0.45)   # the aim catches up with the ball fast, the dolly settles slower
        off = lerp((-0.3, -0.46, 0.05), (-0.7, -0.22, 0.08), f)
        cp = P + off + shake(t, 0.004); ct = P + lerp((0.05, 0.6, 0.0), (0.0, 0.07, 0.01), ft)
        return cp, ct, 55 - 5 * f, 2.2 + 0.6 * f
    # frozen: slow orbit that ends behind the ball, wall and goal in the background
    f = sm((t - TK - 1.6) / 4.6)
    th = math.radians(-197 + 110 * f)
    r = 0.73 - 0.2 * f
    cp = P + Vector((math.cos(th) * r, math.sin(th) * r, 0.07 + 0.08 * f))
    ct = P + lerp((0.0, 0.07, 0.01), (0, 0, 0.04), f)
    return cp, ct, 45, 2.8 + 3.0 * f
