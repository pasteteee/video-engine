"""Choreography of the magic ring lesson: what the hook and the fingers do, step by step. The yarn is never placed
here (after the first lay-out); every loop exists because the hook drew it through."""
from __future__ import annotations

import numpy as np

from .moves import Hook, SLOT_B, SLOT_M, catch, in_throat, loops_on_hook, unit
from .sim import World
from .stage import Stage

RING_R = 11.0
PINCH_TOP = 4.0
AXIS = unit((0.45, 0.0, 0.85))           # hook: tip -> handle, the working direction


def setup(ring_r=RING_R, tension=0.01, cross_deg=65.0):
    """Yarn laid as a loop for a right-handed crocheter: the tail comes up from the lower right, goes once round
    counter-clockwise and the working yarn crosses behind the tail at the upper right, where the left thumb and
    middle finger pinch the crossing. The stitches are worked into the ring to the left of the crossing, right to
    left, and the working yarn runs behind the work to the left hand."""
    w = World()
    a0 = np.radians(cross_deg)
    ang = a0 + np.linspace(0.0, 2 * np.pi, 60)
    ring = [(ring_r * np.cos(a), ring_r * np.sin(a), 1.7 - 3.4 * k / 59) for k, a in enumerate(ang)]
    C = np.array(ring[-1])
    tan = np.array([-np.sin(a0), np.cos(a0), 0.0])
    F = np.array([-6.0, 32.0, -7.0])
    S = np.array(ring[0])
    pts = [tuple(S - tan * 30 + np.array([6.0, -4.0, 0.0])), tuple(S - tan * 12)] + ring \
        + [tuple(C + tan * 3.0 + np.array([0.0, 2.0, -1.5])), tuple(F)]
    w.lay(pts)
    n = w.n
    w.feed = dict(S=w.x[n - 1].copy(), dir=unit(F - C), pull=0.03, tension=tension)
    x = w.x[:n]
    iA = int(np.argmin(np.linalg.norm(x[:60] - S, axis=1)))                       # ring starts here (tail side)
    iB = int(60 + np.argmin(np.linalg.norm(x[60:] - C, axis=1)))                  # ring ends here (working side)
    for i in range(iB + 2):                      # the pinch
        if i >= iA - 6 and np.linalg.norm(x[i, :2] - C[:2]) < 7.0:
            w.grips[i] = x[i].copy()
    w.grips[0] = x[0].copy()
    st = Stage(w, Hook((14, 0, 24), AXIS, (0, 1, 0)))
    w.settle()
    st.info = dict(iA=iA, iB=iB, C=C, ring_r=ring_r, last=iB + 1, loops=0, log=[])
    return st


def on_hook(st):
    """Highest-numbered link that touches the hook (its head or shaft): where the working yarn leaves the hook."""
    w = st.w; h = st.hook
    q = w.x[:w.n] - h.tip
    lx = q @ h.axis
    rad = np.linalg.norm(q - np.outer(lx, h.axis), axis=1)
    near = np.where((lx > -1.0) & (lx < 45.0) & (rad < 3.0 + 1.5 * w.r + 0.6))[0]
    return int(near.max()) if len(near) else st.info["last"]


def _strand_link(st, height=None, dist=None, free=False):
    """A link of the working yarn (between the hook or the last stitch and the supply): the one nearest a given
    height, or a given distance along the yarn from where it leaves the hook."""
    w = st.w; x = w.x[:w.n]
    lo = st.info["last"] + 2 if free else max(st.info["last"], on_hook(st)) + 3
    cand = np.arange(lo, w.n - 3)
    if height is not None:
        return int(cand[np.argmin(np.abs(x[cand, 1] - height))])
    return int(min(lo + int(dist / w.d), w.n - 4))


def check(st, tag, want_loops=None):
    w = st.w
    yy, yb, sl = w.measure()
    rec = dict(tag=tag, frame=len(st.frames), n=w.n, yarn_overlap=yy, body_overlap=yb, stretch=sl,
               throat=in_throat(w, st.hook), loops=loops_on_hook(w, st.hook))
    st.info["log"].append(rec)
    return rec


def insert(st, P, depth=13.0, frames=20):
    """Hook through the ring at P (front to back), throat up."""
    h = Hook(st.hook.tip, AXIS, (0, 1, 0)).placed((depth, 0, 0), P)
    pre = h.placed((0, 0, 0), h.tip + AXIS * (depth + (2 if st.eye is not None else 6)))
    st.go(max(6, frames // 2), hook=pre)
    st.release()                                   # a loop held in the throat slides back onto the shaft
    st.go(frames, hook=h)


F_LOW = np.array([-4.0, 2.0, -28.0])        # supply point while a loop is drawn through the ring
F_HIGH = np.array([-6.0, 34.0, -8.0])       # supply point for a yarn over above the work


def ring_links(st):
    return list(range(st.info["iA"], st.info["iB"] + 1))


def legs(st):
    """How the two legs of the loop held by the hook go through the ring: (towards the work, towards the supply)."""
    from .moves import passes
    w = st.w
    t = in_throat(w, st.hook)
    if t < 0:
        t = on_hook(st)
    a = tuple(st.hook.axis)
    if t <= st.info["iB"] + 6:
        return (0, 0)
    return (passes(w, ring_links(st), st.info["iB"] + 5, t, (0, 0, -1), a),
            passes(w, ring_links(st), t, w.n - 1, a, (0, 0, -1)))


def pull_up(st, P, out=7.0, frames=16):
    """Catch the working yarn behind the ring and bring it to the front through the ring."""
    w = st.w
    q = _strand_link(st, height=P[1], free=True)
    catch(st, q, lift=1.0)
    lp = st.hook.local(P)
    # back to the middle of the hole; the yarn hand lowers the yarn so it follows the hook straight through
    st.go(8, hook=st.hook.placed((lp[0], 0, 0), P), feed=F_LOW)
    h = st.hook
    st.go(frames, hook=h.placed((SLOT_B[0], 0, 0), np.array(P) + h.axis * out))


def arch_top(st):
    """Highest point of the ring right now."""
    w = st.w
    k = max(ring_links(st), key=lambda i: w.x[i, 1])
    return w.x[k].copy()


def raise_loop(st, rise=9.0, frames=10, shaft=15.0):
    """With a loop in the throat in front of the work: lift the hook above the work (the throat keeps facing the
    way it caught the yarn, so the loop rides along), push it forward so the loop slides onto the shaft, and only
    then turn the throat up for the next yarn over."""
    h = st.hook
    top = np.array([1.0, arch_top(st)[1] + rise, 0.0])
    up = h.placed((SLOT_B[0], 0, 0), top + h.axis * 7)
    st.go(frames, hook=h.placed((0, 0, 0), h.tip + (up.tip - h.tip) * 0.5))
    # both legs now lead down from the hook: turning the throat up lays the loop over it
    st.go(8, hook=st.hook.turned(up=(0, 1, 0), pivot_local=(SLOT_B[0], 0, 0)))
    up = st.hook.placed((SLOT_B[0], 0, 0), top + h.axis * 7)
    st.go(frames, hook=up)
    st.release()                                   # the loop leaves the throat for the shaft
    st.go(12, hook=st.hook.placed((shaft, 0, 0), top))
    st.go(frames, feed=F_HIGH)
    return top


def yarn_over(st, height):
    q = _strand_link(st, height=height)
    catch(st, q, lift=1.0)


def max_stretch(st):
    w = st.w
    return float((np.linalg.norm(np.diff(w.x[:w.n], axis=0), axis=1) - w.d).max())


def draw_through(st, limit=40.0, ease_to=0.12):
    """Yarn in the throat, loops on the shaft: turn the throat sideways-down so the loops ride over the smooth back
    of the head, pull the hook back until they have slipped off the tip, then give back until the new loop is not
    strained."""
    from .moves import wraps
    h = st.hook
    st.go(8, hook=h.turned(up=tuple(-h.side), pivot_local=tuple(SLOT_B)))
    old = [(a, b) for a, b, _, _ in wraps(st.w, st.hook)]
    h0 = st.hook
    t = in_throat(st.w, h0)
    k = 0.0
    while k < limit:
        k += 1.0
        st.go(1, hook=h0.placed((0, 0, 0), h0.tip + h0.axis * k), linear=True)
        if all(a <= t + 4 <= b + 8 and a >= t - 12 for a, b, _, _ in wraps(st.w, st.hook)):
            break
    # throat up again, so the new loop hangs in it, then give back
    st.go(6, hook=st.hook.turned(up=(0, 1, 0), pivot_local=tuple(SLOT_B)))
    st.info['old'] = old
    return k


def snug(st, shaft=11.0, lift=4.5, frames=14, pull=0.25):
    """After a stitch: bring the hook back over the stitch just made, pushing it forward through its loop so the
    loop sits on the shaft, while the yarn hand takes up the slack."""
    w = st.w
    t = in_throat(w, st.hook)
    old = [ab for ab in st.info.get('old', []) if t < 0 or not (ab[0] - 12 <= t <= ab[1] + 12)]
    a, b = old[-1]
    B = w.x[a:b + 1].mean(axis=0)                       # the loop that has just been worked off
    home = Hook(st.hook.tip, AXIS, (0, 1, 0)).placed((shaft, 0, 0), B + np.array([0.0, lift, 0.0]))
    keep = w.feed['pull']
    w.feed['pull'] = pull
    st.go(frames, hook=home)
    st.go(6)
    w.feed['pull'] = keep
    return B


def hold_loops(st, below=3):
    """The left hand's fingers hold the work just under the hook: the legs of every loop on the shaft are pinned
    where they are. Returns the pinned links (give them to let_go)."""
    from .moves import wraps
    w = st.w
    pins = []
    for a, b, _, _ in wraps(w, st.hook):
        for i in (a - below, b + below):
            if 0 < i < w.n - 2 and i not in w.grips:
                w.grips[i] = w.x[i].copy()
                pins.append(i)
    return pins


def let_go(st, pins):
    for i in pins:
        st.w.grips.pop(i, None)


def home(st, anchor, lift=5.0, frames=12, pull=0.2):
    """After a stitch: carry the new loop (held in the throat) back down to just above the stitch while the yarn
    hand takes up the slack."""
    w = st.w
    keep = w.feed['pull']
    w.feed['pull'] = pull
    h = Hook(st.hook.tip, AXIS, (0, 1, 0)).placed(tuple(SLOT_B), np.asarray(anchor, float) + np.array([0.0, lift, 0.0]))
    st.go(frames, hook=h)
    w.feed['pull'] = keep


def hold_eye_loop(st, legs=5):
    """Fingers hold the legs of the loop that hangs in the throat."""
    w = st.w; e = st.eye
    pins = []
    if e is None:
        return pins
    for i in (e - legs, e + legs):
        if 0 < i < w.n - 2 and i not in w.grips:
            w.grips[i] = w.x[i].copy()
            pins.append(i)
    return pins


def single_crochet(st, P, rise=6.0, log=None):
    """One single crochet into the ring at P. Starts and ends with one loop held in the throat."""
    say = log or (lambda *_: None)
    st.go(8, feed=F_HIGH)
    h = Hook(st.hook.tip, AXIS, (0, 1, 0)).placed((13.0, 0, 0), P)
    pre = h.placed((0, 0, 0), h.tip + AXIS * 15.0)
    st.go(10, hook=pre); say('pre')
    pins = hold_eye_loop(st)
    st.release()
    st.go(16, hook=h); say('in')
    pull_up(st, P); say('pulled')
    top = raise_loop(st, rise=rise); say('raised')
    pins += hold_loops(st)
    knot = np.mean([st.w.x[i] for i in pins], axis=0)
    yarn_over(st, top[1] + 1); say('yo')
    draw_through(st); say('through')
    let_go(st, pins)
    home(st, knot); say('home')
