"""Stitches of the toy as a lesson: slow, step by step, with arrows and hints, as `vengine.stitches` shows its first stitch.

`records` turns what `single.solve` has found into a run for `stitches.film.Film`: lengths in mm of the lesson's hook, seen
from the hole of the first stitch.  Every move is named '<number> <kind> <move>' ('1 inc1 yo1 under'), so the steps of the
film can be told from the run itself (`steps`):

  near, in         the hook goes to the hole and through it
  yo1 ...          behind the work it goes under the yarn (under), takes it (lift) and has it in its throat (catch)
  lower, pull a    back out with the new loop;  in a decrease `first ...`, and all of it once more in the second hole: `... b`
  raise, yo2 ...   the hook goes up, under the yarn again and catches it
  through both     and pulls it through all loops;  new loop ...: the new loop slides onto the shaft
  on               the stitch goes home, the hook goes to the next one"""
from __future__ import annotations

import numpy as np

from ..stitches.lesson import Part, Step
from ..stitches.moves import Record
from .hook import SIZE
from .single import unfold

BEHIND = -3.0                           # there the tip is out of the hole, at the back of the work
FRONT, BACK = (-42, 30, 86), (-30, 78, -52)
TWICE = ('near', 'in', 'yo1 under', 'yo1 lift', 'yo1 catch', 'lower', 'pull a')     # what a decrease does in both holes


def _named(record, O, F):
    """The names of the moves, as told above."""
    second, last = '', ''
    for p in record:
        name = p.name.replace('first of two', 'first')
        if name == 'yo1 near':
            second = ' b' if second or last.startswith('first') else ''
            name = 'near'
        elif name == 'yo1 under' and (p.Q[9:12] - O) @ F[:, 2] > BEHIND and last[:4] in ('near', 'in', 'in b'):
            name = 'in'
        elif name == 'hand':                                            # the hand helps in the middle of a move
            name = last.removesuffix(' b')
        last = name + second * (name in TWICE)
        yield last


def records(ball, solved):
    """solved: some stitches in one go (`single.solve` with `last`)."""
    hole = ball.hole(solved[0]['stitch'])
    O, F, out, path = hole.O, hole.F, [], 0.0
    for j, got in enumerate(solved, 1):
        old, here = ball.x[:got['lo']], ball.hole(got['stitch'])
        for p, x, name in zip(got['record'], unfold(got), _named(got['record'], here.O, here.F)):
            if name.startswith('start'):
                continue
            path += p.way / SIZE
            G, o, Q = p.frame[:9].reshape(3, 3).T, p.frame[9:12], p.Q
            out.append(Record(f'{j} {got["kind"]} {name}', (np.vstack([old, x]) - O) @ F / SIZE,
                              np.r_[Q[:3] @ F, Q[3:6] @ F, Q[6:9] @ F, (Q[9:12] - O) @ F / SIZE], (p.S - O) @ F / SIZE,
                              len(old) + p.i0, path, np.c_[G.T @ F, G.T @ (O - o) / SIZE]))
    return out


# ---------------------------------------------------------------- the same as steps of the film
def _loop(have, loops, hint):
    """Into the hole, and a loop out of it.  have: the names of the moves, with ' b' in the second hole of a decrease."""
    return [Step('Insert the hook', FRONT, (loops, loops), (Part(have('near', 'in'), 1.1, hint, 'tip'),)),
            Step('Yarn over', BACK, (loops, loops), (
                Part(have('yo1 under', 'yo1 lift'), 1.6, 'behind the work, under the yarn', 'tip'),
                Part(have('yo1 catch'), 0.6, 'and catch it'))),
            Step('Pull up a loop', FRONT, (loops, loops + 1), (Part(have('lower', 'pull a'), 1.4, 'back out of the stitch', 'tip'),))]


def steps(run):
    """The steps of a run: what is done, from where it is seen, how many loops are on the hook."""
    names = list(dict.fromkeys(r.move for r in run))
    stitches, out = list(dict.fromkeys(tuple(n.split(' ')[:2]) for n in names)), []
    into = dict(sc='under both loops of the stitch', inc1='under both loops of the stitch', inc2='into the same stitch again',
                dec='under both loops of the stitch')
    done = dict(sc='1 single crochet', inc1='1 single crochet', inc2='increase: 2 single crochet in 1 stitch',
                dec='decrease: 2 stitches are now 1')
    for j, kind in stitches:
        def have(*moves, after=''):
            return tuple(n for n in (f'{j} {kind} {m}{after}' for m in moves) if n in names)
        out += _loop(have, 1, into[kind])
        loops = 2
        if kind == 'dec':
            slide = Part(have('first over', 'first ride'), 0.9, 'let it slide onto the hook')
            out[-1] = Step(out[-1].title, FRONT, (1, 2), (*out[-1].parts, slide))
            out += _loop(lambda *moves: have(*moves, after=' b'), 2, 'now into the next stitch')
            loops = 3
        out += [Step('Yarn over', FRONT, (loops, loops), (
                    Part(have('raise', 'yo2 under', 'yo2 lift'), 1.8, 'under the yarn again', 'tip'),
                    Part(have('yo2 catch'), 0.6, 'and catch it'))),
                Step(f'Pull through {"both" if loops == 2 else "all 3"} loops', FRONT, (loops, 1), (
                    Part(have('through both'), 1.4, 'one after the other', 'tip'),
                    Part(have('new loop over', 'new loop ride'), 0.9, '1 loop stays on the hook')))]
        end = (j, kind) == stitches[-1]
        out.append(Step('Done!' if end else 'Next', FRONT, (1, 1), (Part(have('on'), 1.0, done[kind]),), gold=end))
    return tuple(out)
