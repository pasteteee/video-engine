"""The lesson: one single crochet into a ring, as moves of the hook and as steps of the film.

`single_crochet()` makes the moves one after another and returns the scene after every small step of the hook.  The names
of the moves are what `STEPS` refers to: which moves a viewer sees under which title, from where, and for how long.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.interpolate import CubicSpline

from .hook import SEAT, moved, pointing, pose, unit
from .moves import UP, Hand, strand_at, turn_z, under_strand
from .yarn import PARAMS, Yarn

RING_R = 12.0


# ---------------------------------------------------------------- the ring, before the hook comes
def _even(points, h):
    """A smooth curve through the points, as nodes h apart."""
    P = np.asarray(points, float)
    t = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1) ** 0.5)]
    q = CubicSpline(t, P)(np.linspace(0, t[-1], 4000))
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))]
    n = int(round(s[-1] / h))
    return np.stack([np.interp(np.linspace(0, s[-1], n + 1), s, q[:, k]) for k in range(3)], -1)


def ring(supply=(-0.75, 0.5, -0.43), turn=10.0, length=95.0, **params) -> Yarn:
    """Yarn laid into a ring: the tail comes in from the right and lies in front of the crossing, the working yarn leaves
    behind it towards the hand (direction `supply`).  turn: degrees the crossing is turned counter-clockwise."""
    def on_ring(deg, r=RING_R, z=0.0):
        a = np.radians(deg)
        return r * np.cos(a), r * np.sin(a), z
    P = [(34, -4, 6), (26, 5, 5), (18, 11, 3.6), on_ring(48, 13.2, 2.3)]
    P += [on_ring(a, z=1.35 * max(0, 1 - (a - 60) / 60)) for a in range(62, 122, 12)]
    P += [on_ring(a) for a in range(134, 360, 14)]
    P += [on_ring(a, z=-1.45 * min(1, (a - 360) / 45)) for a in range(368, 412, 10)]
    R, u = turn_z(turn), unit(unit(supply))
    end = R @ np.array(on_ring(412, RING_R + 0.6, -2.0))
    S = end + u * length
    h = params.get('h', PARAMS['h'])
    x = _even([tuple(R @ np.array(p, float)) for p in P] + [tuple(end + 3.8 * u)], h)
    out = S - x[-1]
    n = np.linalg.norm(out)
    strand = x[-1] + out / n * np.arange(h, n - PARAMS['supply'], h)[:, None]
    return Yarn(np.vstack([x, strand]), len(x) - 8, S, **params)


# ---------------------------------------------------------------- the moves
PLACE = 50.0                                # the stitch is made at this angle of the ring
AWAY = unit((-0.80, -0.16, -0.58))          # where the hook points while the loops are worked off


def single_crochet(log=None, **params) -> Hand:
    """Loop, chain 1, single crochet.  Returns the hand with all records; raises moves.Stuck if a move is impossible."""
    hand = _first_loop(ring(**params), log)
    _chain(hand)
    hand.place = PLACE
    _insert(hand)
    _loop_from_behind(hand)
    _finish(hand)
    return hand


def _first_loop(yarn, log):
    C, u = strand_at(yarn, 11.0)
    gate = np.array((C[0] + 0.8, 5.7, 0.0))                 # the shaft passes here: inside the ring, clear of its rim
    d = unit(C - gate)
    for _ in range(60):
        n = unit(np.cross(d, u))
        d = unit(C - 4.4 * n - gate)
    yarn.hook_on = True
    yarn.Q = moved(under_strand(C, u, d, 10.0, 4.4, n), -36 * d)
    hand = Hand(yarn, log=log)
    d = hand.catch('yo1', C, u, gate=gate, roll=(0, 30))
    q = yarn.Q.copy()
    hand.go('pull1', [moved(q, -5 * d),
                      moved(q, -11 * d + (0, -0.7, 0), unit(d + (-0.05, -0.35, 0))),
                      moved(q, -14 * d + (0, 1.2, 1.5), unit(d + (-0.15, -0.60, 0)))], during=hand.hold())
    q, up = yarn.Q.copy(), unit((-0.35, 0.10, -0.93))
    hand.go('raise1', [pointing((-2.5, 12.5, 8.0), unit(up - q[:3]), q[3:6]), pointing((-2, 18.5, 7.5), up, UP)])
    hand.slide('slide1', drop=(1.5, 1.5))
    return hand


def _chain(hand):
    C, u = strand_at(hand.yarn, 8.0)
    hand.catch('yo2', C, u, tipdir=(-0.26, 0.0, -0.97), lift=(4.6, 0.6), X=11.0, start=12.0, back=6.0, roll=(0, 30))
    throat = (-0.6, 0.77, 0.2)                              # towards the supply strand: turned away, it catches on the loop
    hand.go('pull2 a', [hand.at((-4, 17, -2), (-0.30, 0.0, -0.95), throat)])
    hand.go('pull2 b', [hand.at((-1, 18, 6), (-0.35, 0.05, -0.94), throat)])
    hand.go('pull2 c', [hand.at((-1.5, 20, 9), (-0.40, 0.05, -0.92), throat)])


def _insert(hand):
    """Into the ring, with the throat away from the chain: so the chain loop slides onto the shaft and does not catch."""
    d, gate, chain = unit((-0.37, -0.24, -0.9)), np.array((0.7, 4.5, 0)), np.array((9.5, 13.5, 7.5))
    v = chain - gate
    away = -unit(v - (v @ d) * d)
    hand.go('aim', [hand.seat_at(gate + d * (13.0 - gate[2]) / d[2], d, away)], during=hand.hold())
    hand.slide('slide2', way=(7.0, 5.0), drop=(0, 0))


def _loop_from_behind(hand):
    """The work is turned so that the yarn lies behind the ring, the hook takes it there and brings a loop to the front."""
    y = hand.yarn
    hand.turn('turn', PLACE + 110, -10)
    hand.loop_end = y.end
    C, u = strand_at(y, 11.0)
    d = hand.catch('yo3', C, u, tipdir=(-0.31, 0.0, -0.95), back=6.0, roll=(0, 20))
    hand.go('pull3', [moved(y.Q, -12 * d)], during=hand.hold())
    back = hand.R.T
    d0, w0, w1 = -back @ y.Q[:3], back @ y.Q[3:6], unit((-0.1, 0.95, -0.2))
    hand.turn('back', PLACE, -20)
    hand.go('raise3 a', [hand.seat_at((0, 8, 9.0), unit(d0 + AWAY), unit(w0 + w1))], during=hand.hold())
    hand.go('raise3 b', [hand.seat_at((-2.5, 18.9, 8.2), AWAY, w1)], during=hand.hold())
    hand.slide('slide3', drop=(1.5, 1.5))


def _finish(hand):
    """The last yarn over goes through both loops.  The hook passes behind the strand, so the viewer sees the yarn lie over
    it; the throat then looks across the two strands it pulls, so that it does not catch on the loops."""
    y, R = hand.yarn, hand.R
    hand.loop_end = y.end
    C, u = strand_at(y, 13.0)
    d = hand.catch('yo4', C, u, tipdir=(-0.636, -0.139, -0.759), side=-1, back=6.0, roll=(0, 20))
    q, across, along = y.Q.copy(), R @ np.array((-0.55, -0.21, 0.81)), R @ AWAY

    def back(way, share):
        """The hook way mm back along itself, the throat turned `across` by this share."""
        a = unit(d * (1 - share) + along * share)
        w = unit(q[3:6] * (1 - share) + unit(across - (across @ a) * a) * share)
        seat = q[9:12] + SEAT[0] * q[:3] + SEAT[1] * q[3:6] - way * d
        return pose(seat + SEAT[0] * a - SEAT[1] * unit(w - (w @ a) * a), -a, w)
    hold = hand.hold()
    hand.go('pull4 a', [back(2, 0.5), back(4, 1.0), back(16, 1.0)], during=hold)
    hand.go('pull4 b', [back(28, 1.0)], during=hold)
    hand.go('pull4 c', [back(38, 1.0)], during=hold)
    hand.go('settle a', [hand.at((8, 24, 16), (-0.75, -0.35, -0.55), (0.2, 0.7, -0.7))], during=hold)
    hand.go('settle b', [hand.at((0, 24, 8), (-0.75, -0.40, -0.50), (-0.2, 0.8, -0.5))], during=hold)


# ---------------------------------------------------------------- the same as steps of the film
@dataclass(frozen=True)
class Part:
    moves: tuple[str, ...]
    seconds: float
    hint: str
    arrow: str | None = None                # 'tip': the way of the hook's tip; 'cw', 'ccw': the work turns


@dataclass(frozen=True)
class Step:
    title: str
    look: tuple[float, float, float]        # the camera looks from this side
    loops: tuple[int, int]                  # loops on the hook before and after
    parts: tuple[Part, ...]
    frame: tuple[str, ...] = ()             # moves the picture must hold (default: those of the step)
    wide: float = 1.0                       # wider than the picture would frame itself
    close: bool = False                     # only the part of the ring near the hook has to be in the picture
    stay: bool = False                      # the camera stays where it was
    gold: bool = False


FRONT, ABOVE, BEHIND, SIDE = (-50, 36, 84), (-17, 87, 47), (-22, 64, 73), (-65, 25, 72)
ENDING = ('pull4 a', 'settle a', 'settle b')
STEPS = (
    Step('Single crochet', (-40, 40, 88), (0, 0), (Part((), 1.2, 'step by step, into a ring'),), wide=1.18, gold=True,
         frame=('yo1 near',)),
    Step('Insert the hook', FRONT, (0, 0), (Part(('yo1 near',), 1.1, 'into the ring, front to back', 'tip'),)),
    Step('Yarn over', FRONT, (0, 0), (
        Part(('yo1 under', 'yo1 lift'), 1.25, 'go under the yarn', 'tip'),
        Part(('yo1 catch',), 0.65, 'and catch it'))),
    Step('Pull up a loop', FRONT, (0, 1), (
        Part(('pull1', 'raise1'), 1.9, 'back out through the ring', 'tip'),
        Part(('slide1 a', 'slide1 b'), 1.0, 'let it slide onto the hook'))),
    Step('Yarn over', ABOVE, (1, 1), (
        Part(('yo2 near', 'yo2 under', 'yo2 lift'), 1.45, 'go under the yarn', 'tip'),
        Part(('yo2 catch',), 0.65, 'and catch it'))),
    Step('Pull through the loop', ABOVE, (1, 1), (
        Part(('pull2 a', 'pull2 b', 'pull2 c'), 1.9, 'that makes chain 1', 'tip'),)),
    Step('Insert the hook', FRONT, (1, 1), (
        Part(('aim', 'slide2 a', 'slide2 b'), 2.0, 'into the ring again', 'tip'),)),
    Step('Turn the work', (-58, 34, 80), (1, 1), (Part(('turn',), 1.6, 'the yarn is now behind the ring', 'cw'),)),
    Step('Yarn over', BEHIND, (1, 1), (
        Part(('yo3 near', 'yo3 under', 'yo3 lift'), 1.65, 'go under the yarn', 'tip'),
        Part(('yo3 catch',), 0.7, 'and catch it'))),
    Step('Pull up a loop', BEHIND, (1, 2), (
        Part(('pull3',), 1.0, 'back out through the ring', 'tip'),
        Part(('back',), 1.5, 'turn the work back', 'ccw'),
        Part(('raise3 a', 'raise3 b', 'slide3 a', 'slide3 b'), 1.7, 'now 2 loops are on the hook'))),
    Step('Yarn over', SIDE, (2, 2), (
        Part(('yo4 near', 'yo4 under', 'yo4 lift'), 1.25, 'go under the yarn', 'tip'),
        Part(('yo4 catch',), 0.65, 'and catch it')), close=True),
    Step('Pull through both loops', FRONT, (2, 1), (
        Part(('pull4 a', 'pull4 b', 'pull4 c'), 2.2, 'through one, then the other', 'tip'),), frame=ENDING),
    Step('Done!', FRONT, (1, 1), (
        Part(('settle a', 'settle b'), 1.6, '1 single crochet, 1 loop stays on the hook'),), frame=ENDING, stay=True, gold=True),
)
