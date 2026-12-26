"""Checks what is drawn, picture by picture: the same plies, the same hook and the same moments as the film.

A viewer sees a mistake at once, so nothing here is judged by the plan of the lesson, only by what ends up on the screen:

  hook      gap between the plies of the yarn and the hook (mm; below 0: the hook is inside the yarn)
  yarn      gap between plies at two different places of the yarn (mm; below 0: yarn is inside yarn)
  thin      the thinnest place of the yarn, as a share of its free thickness (it is drawn thinner where there is no room, so
            this is where a hook inside the yarn shows first)
  supply    how far the place where the hand holds the yarn wanders on the screen (mm)
  step      longest way of the yarn near the work between two pictures (mm, sideways)
  ahead     the same as a multiple of the hook's own way: yarn that runs ahead of the hook moves by itself
  after     how far the yarn near the work still goes, from picture to picture, a quarter of a second after the hook stopped
  resting   pictures in which the solved scene changes although the hook rests
"""
from __future__ import annotations

import math

import numpy as np
from numba import njit

from . import look
from .hook import LENGTH, sd_local, travel

# (limit, True: must not fall below it / False: must not exceed it)
LIMITS = dict(hook=(-0.02, True), yarn=(-0.02, True), thin=(0.55, True), supply=(0.01, False), step=(2.0, False),
              ahead=(2.6, False), after=(0.15, False), resting=(0, False))


@njit(cache=True)
def _segments(p1, q1, p2, q2):
    """Distance between two straight pieces."""
    d1 = q1 - p1
    d2 = q2 - p2
    r = p1 - p2
    a = d1 @ d1 + 1e-12
    e = d2 @ d2 + 1e-12
    f = d2 @ r
    c = d1 @ r
    b = d1 @ d2
    den = a * e - b * b
    s = min(1.0, max(0.0, (b * f - c * e) / den)) if den > 1e-12 else 0.0
    t = (b * s + f) / e
    if t < 0.0:
        t = 0.0
        s = min(1.0, max(0.0, -c / a))
    elif t > 1.0:
        t = 1.0
        s = min(1.0, max(0.0, (b - c) / a))
    w = r + s * d1 - t * d2
    return math.sqrt(w @ w)


@njit(cache=True)
def _gaps(P, C, r, links, Q, skip):
    n = links + 1
    plies = len(C) // n
    hook = 9.0
    yarn = 9.0
    far = (2 * look.R + 0.7) ** 2
    for k in range(plies):
        for i in range(n):
            a = C[k * n + i] - Q[9:12]
            X = Q[0:3] @ a
            if -4.0 < X < LENGTH + 10:
                hook = min(hook, sd_local(X, Q[3:6] @ a, Q[6:9] @ a) - r[k * links + min(i, links - 1)])
    for i in range(links):
        for j in range(i + skip, links):
            if (P[i, 0] - P[j, 0]) ** 2 + (P[i, 1] - P[j, 1]) ** 2 + (P[i, 2] - P[j, 2]) ** 2 > far:
                continue
            for a in range(plies):
                for b in range(plies):
                    yarn = min(yarn, _segments(C[a * n + i], C[a * n + i + 1], C[b * n + j], C[b * n + j + 1])
                               - r[a * links + i] - r[b * links + j])
    return hook, yarn


def measure(film, numbers=None):
    """name -> (worst value, picture number)."""
    worst = {k: (9.0 if low else 0.0, 0) for k, (_, low) in LIMITS.items()}

    def note(key, value, n):
        if (value < worst[key][0]) if LIMITS[key][1] else (value > worst[key][0]):
            worst[key] = (float(value), int(n))
    S0, resting = film.scene(0.0)[3], 0
    for n in range(len(film)) if numbers is None else numbers:
        fr = film.frames[n]
        x, m, Q, _ = film.drawn(n)
        note('supply', np.linalg.norm(film.scene(fr['i'])[3] - S0), n)
        y = look.plies(x, m, Q)
        hook, yarn = _gaps(y['P'], y['C'], y['r'], y['links'], Q, 11)
        note('hook', hook, n)
        note('yarn', yarn, n)
        note('thin', y['a'].min(), n)
        if n == 0:
            continue
        if fr['kind'] != 'move' and film.frames[n - 1]['i'] != fr['i']:
            resting += 1
            worst['resting'] = (resting, n)
        x0, _, Q0, _ = film.drawn(n - 1)
        d = sideways(x0, x)
        note('step', d, n)
        if travel(Q0, Q) > 0.3:
            note('ahead', d / travel(Q0, Q), n)
        if n > 7 and film.frames[n - 8]['i'] == fr['i']:
            note('after', d, n)
    return worst


def sideways(x0, x):
    """Longest way across the strand that any yarn near the work goes between two pictures."""
    k = min(len(x), len(x0))
    x, x0 = np.asarray(x[:k], float), np.asarray(x0[:k], float)
    d, t = x - x0, look._tangents(x)
    return np.linalg.norm(d - (d * t).sum(1, keepdims=True) * t, axis=1)[np.linalg.norm(x, axis=1) < 26].max()


def merge(parts):
    """Worst values of a film that was measured in parts."""
    out = {}
    for key, (_, low) in LIMITS.items():
        if key == 'resting':
            out[key] = (sum(p[key][0] for p in parts), max(p[key][1] for p in parts))
        else:
            out[key] = (min if low else max)((p[key] for p in parts), key=lambda v: v[0])
    return out


def problems(worst):
    return [f'{key}: {worst[key][0]:.3f} in picture {worst[key][1]} (limit {limit})' for key, (limit, low) in LIMITS.items()
            if (worst[key][0] < limit if low else worst[key][0] > limit)]
