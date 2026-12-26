"""Does anything pass through anything?  Every picture of the film is measured, not only what the solver has kept apart.

Between two steps of the solver the yarn is mixed, it lags a little, and what is left of the stitch before melts away; so the
smallest distances are measured on the yarn as it is drawn:

  yarn   between the middle lines of two strands (they touch at 2.3; the yarn is soft; at 0 they would cross)
  hook   from a middle line to the surface of the hook (it touches at 1.15; below 0 the hook would be inside the strand)

No picture of the bee comes near YARN and HOOK; what is below them is reported."""
from __future__ import annotations

import pickle

import numpy as np

from .hook import gaps
from .light import grid, yarn_gap

YARN, HOOK = 0.35, 0.2


def smallest(old, scenes):
    """The closest strands and the closest hook in one picture.  old: the finished yarn, in space."""
    yarn, hook = 99.0, 99.0
    for s in scenes if len(scenes) < 3 else (scenes[0], scenes[len(scenes) // 2], scenes[-1]):
        x = s['x'].astype(float)
        P = np.vstack([(old - s['O']) @ s['F'], x])
        link = np.ones(len(P), bool)
        link[-1] = False
        yarn = min(yarn, yarn_gap(np.arange(len(old), len(P)), P, link, grid(P))[0])
        hook = min(hook, gaps(x, s['Q']).min())
    return float(yarn), float(hook)


def measure(ball, file):
    """Every picture of a stitch: rows of (picture, closest strands, closest hook)."""
    with open(file, 'rb') as f:
        z = pickle.load(f)
    return [(z['number'] + j, *smallest(ball.x[:z['lo']], scenes)) for j, scenes in enumerate(z['pictures'])]


def problems(rows):
    return [f'picture {n}: strands {y:.2f}, hook {h:.2f}' for n, y, h in rows if y < YARN or h < HOOK]
