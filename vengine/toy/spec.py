"""What is special about one toy: a JSON file in `toys/` (or anywhere else).

  rounds     the pattern, as amikit reads it ("mr 6", "inc 6 to 24", "even 3", "dec 3 to 6")
  colours    a letter for every wool;  stripes: the wool of every round
  stitches   first and last stitch (counted from 0) that the hook makes in the film
  hand       where the yarn comes from, seen from the hole (right, up, to the viewer), for some stitches; between them it is mixed
  seconds    how long a stitch takes in the film, for some stitches;  slow: exceptions;  decrease: a decrease takes longer
  camera     [stitch, from where the camera looks, how far it looks from the hole to the middle of the work (0..1), width it sees]
  opening, ending   see `film` and `ending`
"""
from __future__ import annotations

import json
from functools import cached_property
from pathlib import Path

import numpy as np

from .hook import unit

HERE = Path(__file__).parent / 'toys'
STRAND = np.array((3.5, 4.0, -2.5))                 # where the strand to the hand leaves a hole
REACH = 95.0                                        # how far away the hand is


def _table(rows, s):
    """Row of the table at the stitch s (a real number)."""
    T = np.array(rows, float)
    return np.array([np.interp(s, T[:, 0], T[:, c]) for c in range(1, T.shape[1])])


class Toy:
    def __init__(self, name):
        path = Path(name) if str(name).endswith('.json') else HERE / f'{name}.json'
        self.data = json.loads(path.read_text())
        self.name, self.title, self.rounds = path.stem, self.data['title'], list(self.data['rounds'])
        self.first, self.last = self.data['stitches']

    def wool(self, r):
        """Colour of round r (1, 2, ...) as #rrggbb."""
        stripes = self.data['stripes']
        return self.data['colours'][stripes[min(r, len(stripes)) - 1]]

    # ---- the hand
    def hand(self, s):
        """Direction from the hole of stitch s to the hand."""
        return unit(_table(self.data['hand'], s))

    def supply(self, s):
        """Place of the hand, in the frame of the hole."""
        return STRAND + REACH * self.hand(s)

    # ---- time and camera
    def seconds(self, s, kind='sc'):
        slow = self.data['slow'].get(str(s))
        if slow is not None:
            return slow
        return float(_table(self.data['seconds'], s)[0]) * (self.data['decrease'] if kind == 'dec' else 1.0)

    @cached_property
    def _camera(self):
        return [[s, *view, share, wide] for s, view, share, wide in self.data['camera']]

    def camera(self, p):
        """After p stitches: direction to the camera, share of the way from the hole to the middle of the work, width."""
        *view, share, wide = _table(self._camera, p)
        return unit(np.array(view)), float(share), float(wide)
