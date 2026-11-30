"""The magic ring lesson, guided: the yarn is still links that collide and give, but every loop is led by something
that holds it - the throat, the shaft, or the fingers - so a stitch always comes out the same."""
from __future__ import annotations

import numpy as np

from . import rope
from .magic_ring import AXIS, F_HIGH, _strand_link, arch_top, ring_links, setup
from .moves import Hook, SLOT_B, catch, in_throat, unit

SH_NEAR, SH_FAR = 12.5, 16.0              # where loops ride on the shaft
F_BACK = np.array([-4.0, -6.0, -15.0])    # yarn hand lowered behind the work: the strand crosses behind the hole


def start(ring_r=11.0, tension=0.03, pull=0.2):
    st = setup(ring_r=ring_r, tension=tension)
    w = st.w
    w.feed['pull'] = pull
    for i in range(0, st.info['iB'] + 3):               # the fingers hold the whole ring
        w.grips[i] = w.x[i].copy()
    return st


def work_pose(st, P):
    """Hook above the edge of the ring, over the place being worked, throat up."""
    top = np.array([P[0], arch_top(st)[1] + 4.3, 0.0])
    return Hook(st.hook.tip, AXIS, (0, 1, 0)).placed((8.5, 0, 0), top), top


def insert(st, P, depth=9.0, frames=14):
    """Through the ring at P from the front; loops on the shaft stay in front of the ring."""
    h = Hook(st.hook.tip, AXIS, (0, 1, 0)).placed((depth, 0, 0), P)
    out = h.placed((0, 0, 0), h.tip + AXIS * (depth + 3))
    cur = st.hook
    lift = cur.placed((0, 0, 0), np.array([out.tip[0], max(cur.tip[1], out.tip[1]), out.tip[2] + 4.0]))
    lift = Hook(lift.tip, AXIS, (0, 1, 0))
    st.go(10, hook=lift)
    st.go(10, hook=out)
    st.go(frames, hook=h)


def pull_up(st, P, out=6.0):
    """Catch the working yarn behind the ring and bring it to the front through the ring."""
    st.go(10, feed=np.array([P[0] - 4.0, -8.0, -9.0]))
    w = st.w
    lo = max(st.info['last'], max([l for l, _ in st.loops] + [0])) + 3
    cand = np.array([i for i in range(lo, w.n - 3) if w.x[i, 2] < -2.0])
    q = int(cand[np.argmin(np.abs(w.x[cand, 1] - (P[1] + 0.5)))])
    catch(st, q, lift=1.0)
    lp = st.hook.local(P)
    st.go(8, hook=st.hook.placed((lp[0], 0, 0), P))
    h = st.hook
    st.go(14, hook=h.placed((SLOT_B[0], 0, 0), np.asarray(P, float) + h.axis * out))


def to_work(st, P):
    """Lift to the working position; the caught loop moves from the throat onto the shaft."""
    wp, top = work_pose(st, P)
    h = st.hook
    mid = h.placed((SLOT_B[0], 0, 0), top + AXIS * 7.0)
    st.go(10, hook=mid)
    st.go(8, hook=st.hook.turned(up=(0, 1, 0), pivot_local=(SLOT_B[0], 0, 0)), feed=F_HIGH)
    for L in st.loops:
        L[1] = max(L[1], SH_FAR) if L is st.loops[0] else L[1]
    st.to_shaft(SH_NEAR)
    st.go(12, hook=wp)
    return top


def yarn_over(st, top):
    q = _strand_link(st, height=top[1] + 1.0)
    catch(st, q, lift=1.0)


def draw_through(st):
    """The fingers hold the loops where they are; the hook turns its throat aside and backs out of them, drawing
    the caught yarn through."""
    w = st.w
    pins = []
    xmax = max([x for _, x in st.loops] + [8.0])
    for link, _ in st.loops:
        w.grips[link] = w.x[link].copy(); pins.append(link)
    st.loops = []
    h = st.hook
    side = unit(np.cross(h.axis, (0, 1, 0)))
    if side @ h.up < 0:
        side = -side
    st.go(8, hook=h.turned(up=tuple(side), pivot_local=(SLOT_B[0], 0, 0)))
    h = st.hook
    st.go(int(8 + xmax), hook=h.placed((0, 0, 0), h.tip + h.axis * (xmax + 4.0)))
    st.go(8, hook=st.hook.turned(up=(0, 1, 0), pivot_local=(SLOT_B[0], 0, 0)))
    return pins


def let_go(st, pins):
    for i in pins:
        st.w.grips.pop(i, None)


def tighten(st, by=4.0, frames=10):
    """The worked-off loops close around the new loop as the hook draws a little further."""
    h = st.hook
    st.go(frames, hook=h.placed((0, 0, 0), h.tip + h.axis * by * 0.6 + np.array([0.0, by * 0.8, 0.0])))


def chain(st, P, say=lambda *_: None):
    top = work_pose(st, P)[1]
    yarn_over(st, top); say('yo')
    pins = draw_through(st); say('through')
    let_go(st, pins)
    tighten(st); say('tight')
    st.to_shaft(SH_NEAR); say('on shaft')
    st.go(10, hook=work_pose(st, P)[0]); say('rest')
    freeze(st)


def first_loop(st, P, say=lambda *_: None):
    insert(st, P); say('in')
    pull_up(st, P); say('pulled')
    to_work(st, P); say('work')


def single_crochet(st, P, say=lambda *_: None):
    if st.loops:
        st.loops[0][1] = SH_FAR
    insert(st, P); say('in')
    pull_up(st, P); say('pulled')
    top = to_work(st, P); say('work')
    yarn_over(st, top); say('yo')
    pins = draw_through(st); say('through')
    let_go(st, pins)
    tighten(st); say('tight')
    st.to_shaft(SH_NEAR); say('on shaft')
    st.go(10, hook=work_pose(st, P)[0]); say('rest')
    freeze(st)


def freeze(st, legs=7):
    """The fingers take hold of everything already worked: all yarn up to the near leg of the loop on the hook."""
    w = st.w
    e = st.loops[0][0] if st.loops else (st.eye if st.eye is not None else w.n - 1)
    upto = max(0, e - legs)
    for i in range(st.info.get('frozen', 0), upto):
        if i not in w.grips:
            w.grips[i] = w.x[i].copy()
    st.info['frozen'] = max(st.info.get('frozen', 0), upto)
