"""Crochet lessons: macro close-ups of the basic stitches and of the shapes toys are made of, with step captions.

    python -m vengine yarn tutorial list
    python -m vengine yarn tutorial LESSON OUTDIR [--size 720x1280] [--ss 2] [--frames a:b | --part i/n]
                                                   [--still t1,t2,...] [--no-captions]
    python -m vengine yarn tutorial mp4 OUTDIR        (frames -> OUTDIR/<lesson>.mp4 once all frames exist)

A lesson is one piece of yarn (an amikit spec of one part) made on a lesson clock: a list of steps, each either a
hold (a caption, nothing made) or work (stitches made at a given rate).  Slow work shows every stitch with the hook
going through its whole cycle (HookRig per_stitch) and the camera turning with the newest stitch, as a crocheter turns
the piece so the work stays in front; fast work is a time-lapse with the hook put down and the camera on the whole
piece.  Captions: the step, the round with its pattern line and stitch count, and in slow work the four moves of the
stitch on the hook (insert, pull up a loop, yarn over, pull through), timed to the hook.

Round counts are not guessed.  The shapes are the amigurumi.ai circle calculator's rounds for DK yarn (a 4.4 cm ball:
6 to 36, 5 even rounds, back to 6; a 1.5 x 4 cm tube for arms and legs; a 2.7 cm flat circle) and amikit's round-ear
preset, and every round line on screen is written from amikit's own expansion of those steps.

Tools in the picture (the hook, the magic ring's loop, later the hands) all go through Grow.tool_capsules(t): one call
per frame that concatenates `capsules(t)` of every object in `g.tools`.  A HandsRig with the same interface is added
with `lesson.tools.append(rig)`.

Writes OUTDIR/%04d.png (captions burned in), OUTDIR/lesson.json (the timeline and captions per frame).  Frames that
exist are skipped, so several processes can render --part i/n into one folder.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import sys
from pathlib import Path

import numpy as np

from .grow import FPS, Grow, _atomic_json, _gauss_smooth, _smoothstep

REAL_RATE = 0.5          # stitches per second of a calm crocheter (one sc in about two seconds): the time-lapse factor
YARN = dict(weight='DK', hook_mm=2.5, stitch_mm=4.0, round_mm=3.6, thickness_mm=1.9)

# shapes: rounds from the amigurumi.ai circle calculator (DK, gauge 3.8 x 3.4 mm), written as amikit steps
SHAPES = {
    'ball': dict(rounds=['mr 6', 'inc 6 to 36', 'even 5', 'dec 6 to 6'], end='closed', stuff='firm',
                 name='Ball (head, body)', size='4.4 cm'),
    'tube': dict(rounds=['mr 6', 'inc 6 to 12', 'even 10'], end='open', stuff='light',
                 name='Tube (arms, legs)', size='1.5 x 4 cm'),
    'circle': dict(rounds=['mr 6', 'inc 6 to 24'], end='open', stuff='none', name='Flat circle', size='2.7 cm'),
    'ear': dict(preset=('round', 18), end='open', stuff='none', name='Round ear (cup)', size='18 st'),
    # a practice cup for the first lesson: a flat base, then straight rounds of sc to practise on
    'cup': dict(rounds=['mr 6', 'inc 6 to 18', 'even 5'], end='open', stuff='none', name='Practice cup', size='18 st'),
}
# a first lesson is worked in thicker yarn on a 5 mm hook (the stitches are easy to see and to count): worsted /
# aran yarn, about 7 mm a stitch
YARN_BEGINNER = dict(weight='worsted', hook_mm=5.0, stitch_mm=7.0, round_mm=6.3, thickness_mm=3.4)
# the yarn of a lesson worked stitch by stitch on the hook: every stitch laid in the order the yarn really runs
# (stitch.Anatomy), drawn at its own thickness (3 mm, not the plump fabric look) so each loop reads, and the piece
# mirrored so a right-handed crocheter works from right to left with the right side facing the camera
YARN_LESSON = dict(YARN_BEGINNER, anatomy=True, width_mm=3.0, mirror=True)
# camera of the steps with the hook in the work: (radius mm, elevation, degrees round to the left of straight on,
# where the stitch sits in the frame as fractions from the middle: right, up)
VIEWS = {'macro': (25.0, 40.0, 14.0, (-0.14, 0.13)), 'hands': (88.0, 46.0, 6.0, (-0.10, 0.0))}
COLOURS = {'pink': '#e7a9b2', 'cream': '#f3e4c8', 'sage': '#a9c29a', 'blue': '#9cc0e0', 'yellow': '#f2cf6b'}

# the moves of one stitch, at the hook's own phases (hook.STITCH_MOVES: insert, yarn over, pull up, yarn over, pull
# through, then on to the next stitch), so the caption, the hook and the yarn hand's index finger change together
from .hook import STITCH_MOVES as _SM
_U = [u for u, _ in _SM]
MOVES = {
    'sc': [(_U[0], 'Insert', 'Insert the hook under both loops of the next stitch'),
           (_U[1], 'Yarn over', 'Yarn over: the hook catches the yarn from the index finger'),
           (_U[2], 'Pull up', 'Pull up a loop: 2 loops on the hook'),
           (_U[3], 'Yarn over', 'Yarn over again'),
           (_U[4], 'Pull through', 'Pull through both loops: 1 loop left, 1 sc made')],
    'ring': [(_U[0], 'Insert', 'Insert the hook into the middle of the ring'),
             (_U[1], 'Yarn over', 'Yarn over'),
             (_U[2], 'Pull up', 'Pull up a loop: 2 loops on the hook'),
             (_U[3], 'Yarn over', 'Yarn over again'),
             (_U[4], 'Pull through', 'Pull through both loops: 1 sc made over the ring')],
    'dec': [(_U[0], 'Front loops', 'Insert into the front loop of the next stitch and the one after it'),
            (_U[1], 'Yarn over', 'Yarn over'),
            (_U[2], 'Pull up', 'Pull through both front loops: 2 loops on the hook'),
            (_U[3], 'Yarn over', 'Yarn over again'),
            (_U[4], 'Pull through', 'Pull through the 2 loops: two stitches became one')],
}
OP_NAME = {'sc': 'single crochet (sc)', 'inc': 'increase (inc): 2 sc in one stitch',
           'dec': 'invisible decrease (dec)'}


# ------------------------------------------------------------------------------------------------- the lessons
def _H(secs, text, sub='', **kw):
    return dict(kind='hold', secs=secs, text=text, sub=sub, **kw)


def _W(to, text, sub='', secs=None, rate=None, **kw):
    return dict(kind='work', to=to, secs=secs, rate=rate, text=text, sub=sub, **kw)


LESSONS = {
    'first-sc': dict(
        title='Your first single crochet', shape='cup', colour='blue', el=34, zoom=30.0, yarn=YARN_LESSON,
        hands='knife', hands_rad=68.0, accent=(6, 'yellow'),
        steps=[_W(5, 'A practice cup', 'Five rounds made: now the stitch itself', secs=3.0),
               _H(3.2, 'Hold the hook like a knife', 'Index finger on top, thumb on the flat', hook=True,
                  view='hands'),
               _H(3.2, 'Yarn over the left index finger', 'Thumb and middle finger hold the work', hook=True,
                  view='hands'),
               _H(2.4, 'One loop on the hook', 'Every stitch starts and ends with it', hook=True, view='macro'),
               _W((6, 1), 'Round 6: 1 sc in each stitch', 'Watch one stitch slowly', rate=0.085, hook=True,
                  moves='sc', view='macro'),
               _W((6, 2), 'Once more', 'The same five moves', rate=0.13, hook=True, moves='sc', view='macro'),
               _W((6, 6), 'Again, a little faster', 'The same five moves every time', rate=0.4, hook=True,
                  moves='sc', view='hands'),
               _W((6, 12), 'At your own pace', 'Round 6 all the way round', rate=1.1, hook=True, view='hands'),
               _W(7, 'One more round', 'Every round of sc adds height', secs=3.0),
               _H(3.0, '18 sc a round, no increases', 'The sides grow straight up', orbit=True)]),
    'magic-ring': dict(
        title='Magic ring', shape='ball', colour='pink', el=58, zoom=17.0,
        steps=[_H(2.5, 'Magic ring', 'The start of every round piece', ring=6.0),
               _H(2.5, 'Wrap the yarn round two fingers', 'Tail in front, working yarn behind', ring=6.0, hook=True),
               _H(2.5, 'Insert the hook, pull up a loop', 'Chain 1: it does not count as a stitch', ring=2.6,
                  hook=True),
               _W(1, 'Round 1: 6 sc into the ring', 'Every stitch goes over both strands of the ring', rate=0.3,
                  hook=True, moves='ring', ring=2.6),
               _H(2.5, 'Pull the tail', 'The ring closes into a tight centre', ring=0.7, hook=True),
               _W(2, 'Round 2: inc in every stitch', '2 sc in each stitch: 6 becomes 12', rate=0.9, hook=True,
                  ring=0.7),
               _H(2.5, 'Round 2 done: 12 stitches', 'Count them: the ring is the base of every ball', ring=0.7,
                  orbit=True)]),
    'single-crochet': dict(
        title='Single crochet', shape='tube', colour='sage', el=32, zoom=18.0,
        steps=[_W(3, 'Rounds 1-3', 'Magic ring, increase to 12, one round even', secs=3.0),
               _H(2.0, 'Single crochet (sc)', 'The stitch every amigurumi is made of', hook=True),
               _W((4, 3), 'Round 4: 1 sc in each stitch', 'Work in a spiral, no slip stitch, no turning', rate=0.2,
                  hook=True, moves='sc'),
               _W(4, 'Repeat in every stitch', 'Same four moves, again and again', rate=1.0, hook=True),
               _H(2.5, 'Round 4: 12 sc', 'A round that does not grow: the sides go straight up', orbit=True)]),
    'increase': dict(
        title='Increase', shape='circle', colour='yellow', el=62, zoom=18.0,
        steps=[_W(2, 'Rounds 1-2', 'Magic ring with 6 sc, then 6 increases: 12', secs=2.5),
               _H(2.0, 'Increase (inc)', 'Two single crochets into one stitch', hook=True),
               _W((3, 'inc', 1), 'Round 3: {line}', 'sc, then 2 sc into the next stitch', rate=0.2, hook=True,
                  moves='sc'),
               _W(3, 'Repeat 6 times around', '6 increases a round keep a circle flat', rate=1.0, hook=True),
               _H(2.5, 'Round 3 done: 18 stitches', '6, 12, 18, 24 ... +6 every round', orbit=True)]),
    'decrease': dict(
        title='Invisible decrease', shape='ball', colour='blue', el=40, zoom=22.0,
        steps=[_W(11, 'Rounds 1-11', 'Increase to 36, then 5 rounds even', secs=4.5),
               _H(2.0, 'Invisible decrease (dec)', 'Two stitches into one, with no gap', hook=True),
               _W((12, 'dec'), 'Round 12: {line}', 'Single crochet up to the first decrease', rate=0.5, hook=True,
                  moves='sc'),
               _W((12, 'dec', 1), 'Now the decrease', 'Front loops only: it hides the stitch', rate=0.12, hook=True,
                  moves='dec'),
               _W(12, 'Repeat 6 times around', '36 becomes 30', rate=1.2, hook=True),
               _H(2.5, 'Round 12 done: 30 stitches', '-6 every round closes the ball', orbit=True)]),
    'ball': dict(
        title='Ball: head and body', shape='ball', colour='pink', el=30, zoom=20.0,
        steps=[_W(1, 'Round 1: 6 sc in a magic ring', '', rate=0.8, hook=True, moves='ring'),
               _W(6, 'Rounds 2-6: +6 every round', '12, 18, 24, 30, 36', secs=5.0),
               _H(1.8, 'Widest round: 36 stitches', 'The size of the ball is set here', orbit=True),
               _W(11, 'Rounds 7-11: 36 sc, no increases', 'Straight rounds make it a ball, not a dome', secs=4.0),
               _H(2.0, 'Stuff firmly now', 'Before the hole gets too small', orbit=True),
               _W(15, 'Rounds 12-15: -6 every round', '30, 24, 18, 12', secs=4.0),
               _W(16, 'Round 16: dec x6', '6 stitches left', rate=0.8, hook=True),
               _H(3.0, 'Pull the last 6 stitches closed', 'Thread the tail through the front loops', orbit=True)]),
    'tube': dict(
        title='Tube: arms and legs', shape='tube', colour='cream', el=28, zoom=18.0,
        steps=[_W(1, 'Round 1: 6 sc in a magic ring', '', rate=0.8, hook=True, moves='ring'),
               _W(2, 'Round 2: inc x6', '12 stitches: the width of the arm', rate=1.0, hook=True),
               _W(12, 'Rounds 3-12: 12 sc', '10 rounds even: the length of the arm', secs=6.0),
               _H(3.0, 'Stuff lightly, sew on by the opening', 'More rounds even = a longer arm or leg',
                  orbit=True)]),
    'flat-circle': dict(
        title='Flat circle', shape='circle', colour='yellow', el=60, zoom=18.0,
        steps=[_W(1, 'Round 1: 6 sc in a magic ring', '', rate=0.8, hook=True, moves='ring'),
               _W(2, 'Round 2: inc x6', '', rate=1.0, hook=True),
               _W(4, 'Rounds 3-4: +6 every round', '(1 sc, inc) x6, then (2 sc, inc) x6', secs=4.0),
               _H(3.0, '+6 every round stays flat', 'Soles, eye patches, cheeks, ear linings', orbit=True)]),
    'ear': dict(
        title='Round ear', shape='ear', colour='pink', el=35, zoom=18.0,
        steps=[_W(1, 'Round 1: 6 sc in a magic ring', '', rate=0.8, hook=True, moves='ring'),
               _W(3, 'Rounds 2-3: +6 every round', '12, then 18', secs=3.0),
               _W(4, 'Round 4: 18 sc', 'One round even turns the circle into a cup', secs=1.5),
               _W(6, 'Rounds 5-6: decrease a little', '18, 15, 13: the edge curls in', secs=2.5),
               _H(3.0, 'Do not stuff', 'Flatten it slightly and sew on by the opening', orbit=True)]),
}


def shape_spec(shape, colour='pink', yarn=None):
    """The one-part amikit spec of a lesson shape."""
    sh = dict(SHAPES[shape])
    if 'preset' in sh:
        sys.path.insert(0, os.environ.get('AMIKIT', '/home/user'))
        from amikit.presets import ear_rounds
        sh['rounds'] = ear_rounds(*sh['preset'])
    return {'name': f'lesson-{shape}', 'title': sh['name'], 'yarn': dict(yarn or YARN),
            'colours': {'yarn': COLOURS.get(colour, colour)},
            'parts': [{'id': shape, 'rounds': list(sh['rounds']), 'colour': 'yarn', 'end': sh['end'],
                       'stuff': sh['stuff']}],
            'assembly': [{'part': shape, 'axis': [0, 1, 0]}]}


def round_ops(steps):
    """Per round: the ops (sc / inc / dec) and, per stitch made, (op, which of the op's stitches)."""
    sys.path.insert(0, os.environ.get('AMIKIT', '/home/user'))
    from amikit.rounds import expand
    out = []
    for r in expand(steps):
        ops = [o for o in r.ops if o in ('sc', 'inc', 'dec')]
        made = []
        for o in ops:
            made += [(o, 0), (o, 1)] if o == 'inc' else [(o, 0)]
        out.append(dict(n=len(made), ops=ops, made=made))
    return out


def _unit_text(unit):
    parts, run = [], 0
    for o in unit:
        if o == 'sc':
            run += 1
            continue
        if run:
            parts.append(f'{run} sc'); run = 0
        parts.append(o)
    if run:
        parts.append(f'{run} sc')
    return ', '.join(parts)


def round_text(i, rd):
    """The pattern line of round i (from 1) as a designer writes it: '(1 sc, inc) x6 = 18'."""
    sys.path.insert(0, os.environ.get('AMIKIT', '/home/user'))
    from amikit.rounds import compress
    if i == 1:
        return f'{rd["n"]} sc in a magic ring'
    groups = compress(rd['ops'])
    if len(groups) == 1 and len(set(rd['ops'])) == 1:
        o = rd['ops'][0]
        body = f'{rd["n"]} sc' if o == 'sc' else f'{o} x{len(rd["ops"])}'
    else:
        body = ', '.join(f'({_unit_text(u)}) x{k}' if k > 1 else _unit_text(u) for u, k in groups)
    return f'{body} = {rd["n"]}'


# ------------------------------------------------------------------------------------------------- the clock
def timeline(lesson, rounds):
    """Steps -> segments with start/end time and start/end stitch (stitches counted over the whole piece)."""
    cum = np.concatenate([[0], np.cumsum([r['n'] for r in rounds])])

    def at(to):
        if isinstance(to, (list, tuple)) and isinstance(to[1], str):
            # (round, op[, 1]): just before (or just after) the first `op` of that round, from amikit's own order
            r, op = to[0], to[1]
            made = rounds[r - 1]['made']
            j = next(i for i, (o, q) in enumerate(made) if o == op and q == 0)
            if len(to) > 2 and to[2]:
                j += 2 if op == 'inc' else 1
            return float(cum[r - 1] + j)
        if isinstance(to, (list, tuple)):
            r, k = to
            return float(cum[r - 1] + k)
        return float(cum[int(to)])

    segs, t, s = [], 0.0, 0.0
    for st in lesson['steps']:
        sg = dict(st)
        s1 = s if st['kind'] == 'hold' else at(st['to'])
        if st['kind'] == 'hold':
            dur = float(st['secs'])
        else:
            dur = float(st['secs']) if st.get('secs') else (s1 - s) / float(st['rate'])
        rate = (s1 - s) / dur if dur > 0 else 0.0
        sg.update(t0=t, t1=t + dur, s0=s, s1=s1, rate=rate, fast=rate > 2.0)
        sg.setdefault('hook', False)
        segs.append(sg)
        t, s = t + dur, s1
    return segs, float(cum[-1]), cum


class Lesson(Grow):
    """A Grow on a lesson clock: one piece, macro camera turning with the work, the hook per stitch."""

    def __init__(self, name, size=(720, 1280), ss=2, mblur=2, floor=0.3, tool_palette=None, hands=None):
        self.name, self.L = name, LESSONS[name]
        hands = hands or self.L.get('hands')
        self._hands_on = bool(hands)
        spec = shape_spec(self.L['shape'], self.L.get('colour', 'pink'), self.L.get('yarn'))
        self.spec = spec
        self.rounds = round_ops(spec['parts'][0]['rounds'])
        self.segs, self.total, self.cum = timeline(self.L, self.rounds)
        dur = self.segs[-1]['t1']
        self._seg_cache = None
        acc = self.L.get('accent')
        if acc:
            h = COLOURS.get(acc[1], acc[1]).lstrip('#')
            tool_palette = list(tool_palette or []) + [[int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]]
        super().__init__(spec, size, dur=dur, reveal=0.0, ss=ss, mblur=mblur, floor=floor, hook=True, per_stitch=True,
                         tool_palette=tool_palette, hands=hands,
                         hands_rad=float(self.L.get('hands_rad', 38.0)))
        if acc and getattr(self.toy, 'anatomy', None):
            # the rounds of the lesson in a second colour (a colour change, as in a striped toy): the new stitches
            # and the yarn on the hook stand out from the fabric they are worked into.  In a colour change the last
            # pull through of the old colour's last stitch is already made with the new yarn, so its top loop is new
            marks = next(iter(self.toy.anatomy.values()))[1]
            g0 = int(self.cum[acc[0] - 1])
            self.C = self.C.copy()
            self.C[int(marks['top'][g0 - 1]):self.NY] = self.tool_pal + len(tool_palette) - 1
        self._hook_on()
        self.rig = None
        self._sim = {}
        an = getattr(self.toy, 'anatomy', None) or {}
        if an:
            # the stitch in work is real yarn on the hook (stitch.StitchRig), not a template uncovered node by node
            from .stitch import StitchRig
            a, marks = next(iter(an.values()))
            self.rig = StitchRig(self, a, marks, self.hook_pal, hook_mm=float(spec['yarn'].get('hook_mm', 5.0)))
            self.core, self.core_off = [], []
            self.tools = [self.rig]
            if self._hands_on:
                from .hands import StitchHands
                self.hands = StitchHands(self.rig, self.skin_pal)
                self.tools.append(self.hands)
        if any('ring' in sg for sg in self.segs):
            self.tools.append(RingLoop(self))

    # stitch made by film time t (a float: 3.4 = the 4th stitch of the piece is 40% made)
    def seg_at(self, t):
        for sg in self.segs:
            if t < sg['t1']:
                return sg
        return self.segs[-1]

    def stitch_at(self, t):
        sg = self.seg_at(t)
        if sg['kind'] == 'hold' or sg['t1'] <= sg['t0']:
            return sg['s1'] if t >= sg['t1'] else sg['s0']
        u = min(1.0, max(0.0, (t - sg['t0']) / (sg['t1'] - sg['t0'])))
        if sg['fast']:                                      # a time-lapse eases in and out
            u = _smoothstep(u)
        return sg['s0'] + (sg['s1'] - sg['s0']) * u

    def _node_starts(self):
        if self._seg_cache is None:
            sid = np.asarray(self.toy.yarn_sid)[:self.NY]
            r = sid // 100000
            g = self.cum[np.clip(r - 1, 0, len(self.cum) - 1)] + sid % 100000
            g = np.maximum.accumulate(g)
            starts = np.searchsorted(g, np.arange(int(self.total) + 1), side='left').astype(float)
            starts[-1] = self.NY
            self._seg_cache = starts
        return self._seg_cache

    def node_at(self, s):
        st = self._node_starts()
        k = int(np.clip(math.floor(s), 0, len(st) - 2))
        u = s - k
        return st[k] + (st[k + 1] - st[k]) * u

    def prog(self, t):
        return self.node_at(self.stitch_at(t)) / self.NY

    def face_at(self, t):
        return 0.0

    def hook_away(self, t):
        return float(self.hook._at(self.hook.away, t * FPS))

    def live_at(self, t):
        """True while the stitch is formed on the hook (slow work and the holds with the hook in the work)."""
        sg = self.seg_at(t)
        return bool(self.rig is not None and sg['hook'] and not sg['fast'] and self.stitch_at(t) >= 1.0)

    # ------------------------------------------------------------------------------------- the live yarn
    def sim_frame(self, k):
        """The yarn in work at frame k: dict n0, X (the live nodes), fi, fd (fabric nodes out of place and by how
        much), simulated frame after frame from the first live frame of the run (stitch.sim_step).  Frames are worked
        out in order and kept; simulate() does the whole film."""
        from .stitch import sim_step, relax
        if k in self._sim:
            return self._sim[k]
        j = k
        while j - 1 not in self._sim and j > 0 and self.live_at((j - 1) / FPS) and not self._sim_restart(j):
            j -= 1
        rig = self.rig
        ntail = int(60.0 / 0.5)
        for q in range(j, k + 1):
            t = q / FPS
            S = rig.guide(t)
            n0 = S['n0']
            prev = self._sim.get(q - 1)
            key = (round(float(S['s']), 7), round(self.hook_away(t), 4))
            cur = dict(n0=n0, G=S['G'], capsL=S['capsL'], capsF=S['capsF'], hole=S['hole'], m=S['m'], key=key,
                       still=0, free_turn=S['free_turn'], axis=S['axis'])
            if prev is None or self._sim_restart(q):
                pin = np.zeros(len(S['G']), bool)
                pin[:2] = True
                pin[-ntail:] = True
                st0 = dict(cur, X=relax(S['G'], S['capsL'], None, ry=rig.ry, pin=pin), fi=np.zeros(0, int),
                           fd=np.zeros((0, 3)), capsL=None, capsF=None)
                for _ in range(6):                           # let it come to rest against the fabric
                    st0['X'], st0['fi'], st0['fd'] = sim_step(st0, cur, self.X, rig.ry, ntail)
                cur.update(X=st0['X'], fi=st0['fi'], fd=st0['fd'])
            elif prev['key'] == key and prev['still'] >= 6:
                cur.update(X=prev['X'], fi=prev['fi'], fd=prev['fd'], still=prev['still'])   # come to rest
            else:
                if prev['n0'] != n0:
                    prev = self._hand_over(prev, n0, S['G'])
                cur['X'], cur['fi'], cur['fd'] = sim_step(prev, cur, self.X, rig.ry, ntail)
                cur['still'] = prev['still'] + 1 if prev['key'] == key else 0
            self._sim[q] = cur
            if q - 2 in self._sim:
                self._sim[q - 2].pop('capsL', None)
                self._sim[q - 2].pop('capsF', None)
        return self._sim[k]

    def _hand_over(self, prev, n0, G):
        """A stitch is finished: its yarn becomes fabric (still lying as the hook left it, it settles from there)
        and the live yarn starts further along."""
        d = n0 - prev['n0']
        if d <= 0:
            return dict(prev, n0=n0, G=G)
        Xp = prev['X']
        cut = int(np.argmin(np.linalg.norm(Xp[:max(8, 2 * d)] - self.X[n0], axis=1)))
        src = np.linspace(0.0, cut, d)
        new = np.stack([np.interp(src, np.arange(len(Xp)), Xp[:, c]) for c in range(3)], 1)
        fi = np.concatenate([prev['fi'], np.arange(prev['n0'], n0)])
        fd = np.concatenate([prev['fd'], new - self.X[prev['n0']:n0]])
        return dict(prev, n0=n0, X=Xp[cut:], G=G, fi=fi, fd=fd)

    def _sim_restart(self, q):
        """Frames the yarn is laid afresh from the choreography (debug stills only: `sim_restart = True` starts
        every stitch anew so a still late in the film does not need the whole film simulated)."""
        if not getattr(self, 'sim_restart', False) or q <= 0:
            return False
        return math.floor(self.stitch_at(q / FPS) + 1e-9) != math.floor(self.stitch_at((q - 1) / FPS) + 1e-9)

    def simulate(self, path=None, log=None):
        """Simulate the live yarn of the whole film; with a path the result is kept there and read back next time
        (render processes working on parts of one film must share it)."""
        import pickle
        if path and os.path.exists(path):
            with open(path, 'rb') as fh:
                self._sim = pickle.load(fh)
            return
        for k in range(self.NF):
            if self.live_at(k / FPS):
                self.sim_frame(k)
                if log and k % 60 == 0:
                    log('yarn sim %d/%d' % (k, self.NF))
        if path:
            keep = {k: {a: v[a] for a in ('n0', 'X', 'fi', 'fd', 'm', 'key', 'still', 'G', 'free_turn')}
                    for k, v in self._sim.items()}
            tmp = '%s.%d.tmp' % (path, os.getpid())
            with open(tmp, 'wb') as fh:
                pickle.dump(keep, fh)
            os.replace(tmp, path)

    def geometry(self, t):
        """What is drawn at film time t while a stitch is live: dict of the fabric nodes as they give way to the
        tools and to the live yarn (Xf, the chain up to node n0), the live yarn Y that continues it, the tool
        capsules and the rig's state S.  None when the stitch is not live (the template is uncovered, see
        Grow._draw).  check.py audits this."""
        if not self.live_at(t):
            return None
        from .stitch import _resample
        k = t * FPS
        k0 = int(math.floor(k + 1e-6))
        f = k - k0
        A = self.sim_frame(k0)
        B = self.sim_frame(k0 + 1) if (f > 1e-3 and self.live_at((k0 + 1) / FPS)) else None
        if B is not None and B['n0'] != A['n0']:
            A, B = (B if f > 0.5 else A), None

        def fabric(S_):
            Xf = self.X[:S_['n0']].copy()
            Xf[S_['fi']] += S_['fd']
            return Xf
        Y, n0, Xf = A['X'], A['n0'], fabric(A)
        if B is not None:
            n = min(len(Y), len(B['X']))
            Y = np.concatenate([Y[:n] * (1 - f) + B['X'][:n] * f, B['X'][n:]])
            Xf = Xf * (1 - f) + fabric(B) * f
        return dict(Xf=Xf, Y=_resample(Y, 0.5), n0=n0, tools=self.tool_capsules(t), S=self.rig.state(t))

    def _draw(self, t):
        G = self.geometry(t)
        if G is None:
            return super()._draw(t)
        from .toy import directors
        D, C = self.D, self.C
        Xf, Y, n0, tools, S = G['Xf'], G['Y'], G['n0'], G['tools'], G['S']
        self.live = S
        Xa = np.concatenate([Xf, Y])
        Da = np.concatenate([D[:n0], directors(Y)])
        ctop = int(C[int(self.rig.marks['top'][S['m'] - 1])])        # the colour of the yarn in work
        Ca = np.concatenate([C[:n0], np.full(len(Y), ctop, C.dtype)])
        Ca[max(0, n0 - 3):n0] = C[max(0, n0 - 3):n0]
        sh = np.concatenate([np.arange(n0), np.full(len(Y), -1)])
        return self.rn.render(Xa, Da, self.cam_at(t * FPS), colnode=Ca, radius=np.ones(len(Xa)), spheres=None,
                              gap=2.0, shape_idx=sh, capsules=tools)

    def _yield(self, Xf, caps, margin):
        """Fabric nodes pushed out of the tools, the push spread a little along the yarn so no node sticks out."""
        from .stitch import cap_depth, cap_push
        lo, hi = caps[:, :6].reshape(-1, 3).min(0) - 8.0, caps[:, :6].reshape(-1, 3).max(0) + 8.0
        idx = np.nonzero(np.all((Xf >= lo) & (Xf <= hi), axis=1))[0]
        if len(idx) == 0:
            return Xf
        d, _, _ = cap_depth(Xf[idx], caps, margin)
        if not (d > 0).any():
            return Xf
        dv = np.zeros_like(Xf)
        dv[idx] = cap_push(Xf[idx], caps, margin, iters=4) - Xf[idx]
        out = Xf + _gauss_smooth(dv, 2.5)
        out[idx] = cap_push(out[idx], caps, margin * 0.95, iters=4)
        return out

    def _plan(self):
        plan = []
        cnt = self.pieces[0]['counts']
        for i in range(self.NF):
            t = i / FPS
            s = self.stitch_at(t)
            n = int(self.node_at(s))
            rnd = int(np.clip(np.searchsorted(self.cum, s, side='left'), 1, len(cnt)))   # a finished round stays
            plan.append(dict(t=t, n=n, piece=self.pieces[0]['part'], name=self.pieces[0]['name'], pi=0, round=rnd,
                             rounds=len(cnt), st=float(s), count=int(cnt[rnd - 1]), face=0.0, s=n / self.NY))
        self.plan = plan

    # --------------------------------------------------------------------------------------------- camera
    def _camera(self):
        if getattr(self.toy, 'anatomy', None):
            return self._camera_live()
        X, NF = self.X, self.NF
        ctr = X[:self.NY].mean(0)
        az_tip, tg, rad, follow, el = np.zeros(NF), np.zeros((NF, 3)), np.zeros(NF), np.zeros(NF), np.zeros(NF)
        for k, f in enumerate(self.plan):
            sg = self.seg_at(f['t'])
            n = int(np.clip(f['n'], 30, self.NY - 1))
            tip = X[n]
            made = X[:n + 1:5]
            lo, hi = made.min(0), made.max(0)
            ext = float(np.linalg.norm(hi - lo))
            az_tip[k] = math.degrees(math.atan2(tip[0] - ctr[0], tip[2] - ctr[2]))
            axis_pt = np.array([ctr[0], tip[1], ctr[2]])
            fol = sg['hook'] and not sg['fast'] and not sg.get('orbit')
            follow[k] = 1.0 if fol else 0.0
            if fol:
                tg[k] = 0.6 * tip + 0.4 * axis_pt
                rad[k] = max(self.L.get('zoom', 11.0), 0.42 * ext)
            else:
                tg[k] = (lo + hi) / 2
                rad[k] = max(self.L.get('zoom', 11.0), 0.62 * ext)
            el[k] = float(sg.get('el', self.L.get('el', 35.0)))
        # the camera turns with the newest stitch while it is followed (the work kept in front, a little to the left
        # of the middle so the hook coming in from the right has room); between followed stretches it moves on
        # steadily from one to the next, the short way round
        a = np.degrees(np.unwrap(np.radians(az_tip))) + 28.0
        az = a.copy()
        fk = np.nonzero(follow > 0)[0]
        if len(fk) == 0:
            az = 25.0 + 8.0 * np.arange(NF) / FPS
        else:
            k = 0
            while k < NF:
                if follow[k] > 0:
                    k += 1
                    continue
                j = k
                while j < NF and follow[j] == 0:
                    j += 1
                if k == 0:
                    az[:j] = a[j] - 6.0 * (j - np.arange(j)) / FPS
                elif j >= NF:
                    az[k:] = az[k - 1] + 8.0 * (np.arange(k, NF) - k + 1) / FPS
                else:
                    a0, a1 = az[k - 1], a[j]
                    shift = 360.0 * round((a1 - a0) / 360.0)
                    a[j:] -= shift
                    az[j:] = a[j:]
                    a1 = a[j]
                    az[k:j] = a0 + (a1 - a0) * np.array([_smoothstep(v) for v in (np.arange(k, j) - k + 1) / (j - k + 1)])
                k = j
        self.az = _gauss_smooth(az, 0.35 * FPS)
        self.el = _gauss_smooth(el, 0.6 * FPS)
        self.tg = _gauss_smooth(tg, 0.4 * FPS)
        self.rad = _gauss_smooth(rad, 0.6 * FPS)
        if getattr(self, '_hands_on', False) and self.L.get('shift'):
            # with the hands in the shot the work sits low and a little left of the middle: the raised index finger
            # with the yarn needs the room above it, the hook hand the room to the upper right
            sx, sy = self.L['shift']
            r_ = np.maximum(self.rad, self.min_rad)[:, None]
            a_ = np.radians(self.az)
            right = np.stack([np.cos(a_), np.zeros_like(a_), -np.sin(a_)], 1)
            self.tg = self.tg + r_ * (sy * np.array([0.0, 1.0, 0.0])[None, :] + sx * right)
        self.k_rest = NF - 1

    def _camera_live(self):
        """Camera of a lesson worked on the hook: in the steps with the hook it stands where the crocheter looks
        from (in front of the stitch, a little to its left, above), close on the stitch ('macro') or back far enough
        for both hands ('hands'); the work is turned to the stitch, so the hands stay put in the frame.  Other steps
        show the whole piece."""
        X, NF = self.X, self.NF
        an = next(iter(self.toy.anatomy.values()))[0]
        self.min_rad = 0.0
        az, tg, rad, el, live = np.zeros(NF), np.zeros((NF, 3)), np.zeros(NF), np.zeros(NF), np.zeros(NF, bool)
        for k, f in enumerate(self.plan):
            sg = self.seg_at(f['t'])
            n = int(np.clip(f['n'], 30, self.NY - 1))
            made = X[:n + 1:5]
            lo, hi = made.min(0), made.max(0)
            ext = float(np.linalg.norm(hi - lo))
            fr = an.frame_at(max(1.0, f['st']))
            lv = bool(sg['hook'] and not sg['fast'] and not sg.get('orbit'))
            live[k] = lv
            r_, e_, a_, off = VIEWS[sg.get('view', 'hands')]
            a_ = math.radians(a_)
            d = fr['eo'] * math.cos(a_) + fr['ew'] * math.sin(a_)
            az[k] = math.degrees(math.atan2(d[0], d[2]))
            if lv:
                rad[k], el[k] = r_, e_
                # what the frame holds: the stitch, the loop on the hook, the strand going up to the finger
                right = np.cross([0.0, 1.0, 0.0], d)
                right /= np.linalg.norm(right) + 1e-9
                vw = 1.66 * r_                                   # width of the view at the target, mm
                tg[k] = fr['Pp'] + fr['ew'] * 2.0 - right * off[0] * vw - np.array([0.0, 1.0, 0.0]) * off[1] * vw * 16 / 9
            else:
                tg[k] = (lo + hi) / 2
                rad[k] = max(self.L.get('zoom', 11.0), 0.62 * ext)
                el[k] = float(sg.get('el', self.L.get('el', 35.0)))
        a = np.degrees(np.unwrap(np.radians(az)))
        out = a.copy()
        k = 0
        while k < NF:                                            # steps without the hook: turn on steadily between
            if live[k]:
                k += 1
                continue
            j = k
            while j < NF and not live[j]:
                j += 1
            if k == 0:
                out[:j] = a[min(j, NF - 1)] - 6.0 * (j - np.arange(j)) / FPS
            elif j >= NF:
                out[k:] = out[k - 1] + 8.0 * (np.arange(k, NF) - k + 1) / FPS
            else:
                out[k:j] = out[k - 1] + (a[j] - out[k - 1]) * np.array(
                    [_smoothstep(v) for v in (np.arange(k, j) - k + 1) / (j - k + 1)])
            k = j
        self.az = _gauss_smooth(out, 0.35 * FPS)
        self.el = _gauss_smooth(el, 0.5 * FPS)
        self.tg = _gauss_smooth(tg, 0.4 * FPS)
        self.rad = np.exp(_gauss_smooth(np.log(rad), 0.5 * FPS))
        self.k_rest = NF - 1

    def _hook_on(self):
        """The hook is in the work only in the steps that use it; it slides in and out along its shaft."""
        h = self.hook
        on = np.array([1.0 if self.seg_at(k / FPS)['hook'] and not self.seg_at(k / FPS)['fast'] else 0.0
                       for k in range(self.NF)])
        on = np.clip(_gauss_smooth(on, (0.3 if self._hands_on else 0.18) * FPS), 0, 1)
        h.away = (1.0 - np.array([_smoothstep(v) for v in on])) * 220.0
        h.on = h.away < 219.0

    # --------------------------------------------------------------------------------------------- captions
    def caption(self, k):
        """What the overlay shows at frame k."""
        t = k / FPS
        sg = self.seg_at(t)
        f = self.plan[min(k, self.NF - 1)]
        s = f['st']
        r = f['round']
        rd = self.rounds[r - 1]
        j = int(np.clip(math.floor(s - self.cum[r - 1]), 0, rd['n'] - 1))
        op, q = rd['made'][j]
        fill = dict(line=round_text(r, rd).split(' = ')[0] if r > 1 else round_text(r, rd), n=rd['n'])
        c = dict(title=self.L['title'], text=sg['text'].format(**fill), sub=sg.get('sub', '').format(**fill), round=r, count=rd['n'],
                 line=round_text(r, rd), seg=self.segs.index(sg), last=sg is self.segs[-1], t0=sg['t0'], t1=sg['t1'], fast=sg['fast'],
                 speed=round(sg['rate'] / REAL_RATE) if sg['fast'] else 0)
        if sg['kind'] == 'work' and sg.get('moves') and not sg['fast']:
            mv = 'dec' if op == 'dec' else sg['moves']
            u = (s % 1.0)
            steps = MOVES[mv]
            m = max(i for i, (u0, _, _) in enumerate(steps) if u >= u0)
            c.update(moves=[x[1] for x in steps], move=m, move_text=steps[m][2],
                     stitch=j + 1, op=op, op_part=q, op_name=OP_NAME.get(op, op))
        elif sg['kind'] == 'work' and not sg['fast']:
            c.update(stitch=j + 1, op=op, op_part=q, op_name=OP_NAME.get(op, op))
        return c


class RingLoop:
    """The magic ring's loop of yarn round the centre of round 1, its size per frame from the steps (`ring`, mm), and
    the tail hanging from it.  Pulling the tail shrinks it to the tight centre."""

    def __init__(self, g):
        self.g = g
        cnt = g.pieces[0]['counts']
        st = g._node_starts()
        r1 = g.X[: int(st[min(len(st) - 1, cnt[0] + (cnt[1] if len(cnt) > 1 else 0))])]
        self.c = r1.mean(0)
        w, v = np.linalg.eigh(np.cov((r1 - self.c).T))
        self.n = v[:, 0]                                   # the ring's plane: the flat way of rounds 1-2
        self.e1 = v[:, 2]
        self.e2 = np.cross(self.n, self.e1)
        if self.n @ (g.X[:g.NY].mean(0) - self.c) > 0:     # the back of the piece (the tail goes to the wrong side)
            self.n = -self.n
        rs = []
        prev = 6.0
        for k in range(g.NF):
            sg = g.seg_at(k / FPS)
            rs.append(float(sg.get('ring', prev)))
            prev = rs[-1]
        self.r = _gauss_smooth(np.array(rs), 0.35 * FPS)
        self.col = int(g.C[0])
        self.ry = 0.5 * g.d * 0.9

    def capsules(self, t):
        k = int(np.clip(round(t * FPS), 0, len(self.r) - 1))
        r = float(self.r[k])
        rows = []
        ang = np.linspace(0, 2 * math.pi, 17)
        pts = [self.c + r * (self.e1 * math.cos(a) + self.e2 * math.sin(a)) + self.n * 0.4 for a in ang]
        for a, b in zip(pts[:-1], pts[1:]):
            rows.append([*a, *b, self.ry, self.col, 6])
        # the tail: from the ring down through the back and away
        p0 = pts[12]
        p1 = p0 + self.n * 3.0 - self.e2 * 2.0
        p2 = p1 + self.n * 6.0 - self.e2 * 30.0 + self.e1 * 4.0
        rows.append([*p0, *p1, self.ry, self.col, 6])
        rows.append([*p1, *p2, self.ry, self.col, 6])
        return np.asarray(rows, float)


# ------------------------------------------------------------------------------------------------- overlay
_BR = []


def _brand():
    if not _BR:
        from ..build.comp import Brand
        _BR.append(Brand({}))
    return _BR[0]


SYMBOL = {'sc': 'x', 'inc': 'V', 'dec': 'A'}       # crochet chart symbols (a decrease is drawn as an inverted V)


def overlay(im, c, k, fps=FPS):
    """Burn the lesson captions into a frame (PIL image, any size; laid out for portrait)."""
    from PIL import Image, ImageDraw
    from ..build.comp import Brand
    st = _brand()
    W, H = im.size
    s = W / 1080.0
    t = k / fps
    a_in = _smoothstep((t - c['t0']) / 0.25)
    a_out = 1.0 - _smoothstep((t - (c['t1'] - 0.25)) / 0.25) if c['t1'] - c['t0'] > 0.8 else 1.0
    alpha = max(0.0, min(a_in if c['seg'] > 0 else 1.0, 1.0 if c.get('last') else a_out))
    base = im.convert('RGBA')
    lay = Image.new('RGBA', base.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    ink = tuple(st.ink)
    cream = tuple(st.text)
    acc = tuple(st.accent)

    def font(face, px):
        return st.font(face, max(10, int(px * s)))

    def wrap(text, f, width):
        words, lines, cur = text.split(), [], ''
        for w_ in words:
            nxt = (cur + ' ' + w_).strip()
            if d.textlength(nxt, font=f) <= width or not cur:
                cur = nxt
            else:
                lines.append(cur); cur = w_
        if cur:
            lines.append(cur)
        return lines

    # top: lesson pill and the round chip
    f1 = font('U', 34)
    tt = c['title'].upper()
    tw = d.textlength(tt, font=f1)
    x0, y0 = 48 * s, 64 * s
    d.rounded_rectangle([x0, y0, x0 + tw + 56 * s, y0 + 70 * s], radius=35 * s, fill=ink + (235,))
    d.text((x0 + 28 * s, y0 + 35 * s), tt, font=f1, fill=acc + (255,), anchor='lm')
    f2 = font('O', 38)
    chip = f"ROUND {c['round']}  ·  {c['count']} STS"
    cw = d.textlength(chip, font=f2)
    y1 = y0 + 92 * s
    d.rounded_rectangle([x0, y1, x0 + cw + 48 * s, y1 + 62 * s], radius=31 * s, fill=cream + (235,))
    d.text((x0 + 24 * s, y1 + 31 * s), chip, font=f2, fill=ink + (255,), anchor='lm')
    f3 = font('Os', 34)
    d.text((x0 + 6 * s, y1 + 82 * s), c['line'], font=f3, fill=ink + (230,), anchor='lm',
           stroke_width=max(1, int(4 * s)), stroke_fill=cream + (200,))
    if c.get('speed'):
        sp = f"TIME-LAPSE x{c['speed']}"
        f4 = font('O', 32)
        sw = d.textlength(sp, font=f4)
        d.rounded_rectangle([W - 48 * s - sw - 44 * s, y0, W - 48 * s, y0 + 60 * s], radius=30 * s,
                            fill=acc + (240,))
        d.text((W - 48 * s - sw / 2 - 22 * s, y0 + 30 * s), sp, font=f4, fill=ink + (255,), anchor='mm')

    # bottom card: the step, its sub line, the four moves of the stitch
    A = int(255 * alpha)
    fT, fS, fM = font('O', 58), font('Os', 38), font('O', 30)
    pad = 40 * s
    width = W - 2 * 48 * s - 2 * pad
    lines = wrap(c['text'], fT, width)
    subl = wrap(c['sub'], fS, width) if c['sub'] else []
    mt = wrap(c['move_text'], fS, width) if c.get('moves') else []
    h = pad + 70 * s * len(lines) + 50 * s * len(subl) + (150 * s + 50 * s * len(mt) if c.get('moves') else 0) + pad
    yb = H - 150 * s - h
    d.rounded_rectangle([48 * s, yb, W - 48 * s, yb + h], radius=36 * s, fill=cream + (int(236 * alpha),))
    y = yb + pad
    for ln in lines:
        d.text((48 * s + pad, y), ln, font=fT, fill=ink + (A,)); y += 70 * s
    for ln in subl:
        d.text((48 * s + pad, y + 6 * s), ln, font=fS, fill=ink + (int(A * 0.75),)); y += 50 * s
    if c.get('moves'):
        y += 24 * s
        x = 48 * s + pad
        gap = 12 * s
        cw_ = (width - gap * (len(c['moves']) - 1)) / len(c['moves'])
        fMv = fM
        while fMv.size > 0.55 * fM.size and \
                max(d.textlength(f'{i + 1} {m_}', font=fMv) for i, m_ in enumerate(c['moves'])) > cw_ - 14 * s:
            fMv = st.font('O', fMv.size - 1)
        for i, mname in enumerate(c['moves']):
            on = i == c['move']
            d.rounded_rectangle([x, y, x + cw_, y + 64 * s], radius=18 * s,
                                fill=(acc if on else ink) + (int(A * (1.0 if on else 0.14)),))
            d.text((x + cw_ / 2, y + 32 * s), f'{i + 1} {mname}', font=fMv, fill=ink + (A,), anchor='mm')
            x += cw_ + gap
        y += 84 * s
        for ln in mt:
            d.text((48 * s + pad, y), ln, font=fS, fill=ink + (A,)); y += 50 * s
    # the stitch counter with its chart symbol, just above the card
    if c.get('stitch'):
        lab = f"stitch {c['stitch']}/{c['count']}  ·  {c['op_name']}"
        if c['op'] == 'inc':
            lab += f"  ({c['op_part'] + 1} of 2)"
        fC = font('O', 32)
        lw = d.textlength(lab, font=fC)
        yc = yb - 84 * s
        d.rounded_rectangle([48 * s, yc, 48 * s + lw + 120 * s, yc + 64 * s], radius=32 * s, fill=ink + (225,))
        cx, cy, rr = 48 * s + 44 * s, yc + 32 * s, 15 * s
        wln = max(2, int(5 * s))
        if c['op'] == 'sc':
            d.line([cx - rr, cy - rr, cx + rr, cy + rr], fill=acc + (255,), width=wln)
            d.line([cx - rr, cy + rr, cx + rr, cy - rr], fill=acc + (255,), width=wln)
        elif c['op'] == 'inc':
            d.line([cx - rr, cy - rr, cx, cy + rr, cx + rr, cy - rr], fill=acc + (255,), width=wln, joint='curve')
        else:
            d.line([cx - rr, cy + rr, cx, cy - rr, cx + rr, cy + rr], fill=acc + (255,), width=wln, joint='curve')
        d.text((48 * s + 84 * s, yc + 32 * s), lab, font=fC, fill=cream + (255,), anchor='lm')
    return Image.alpha_composite(base, lay).convert('RGB')


# ------------------------------------------------------------------------------------------------- CLI
def _mp4(out):
    meta = json.loads((Path(out) / 'lesson.json').read_text())
    n = meta['frames']
    have = sum(1 for k in range(n) if (Path(out) / ('%04d.png' % k)).exists())
    if have < n:
        print(f'{have}/{n} frames: not all rendered yet')
        return 1
    mp4 = Path(out) / f"{meta['lesson']}.mp4"
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-framerate', str(FPS), '-i', str(Path(out) / '%04d.png'),
                    '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '18', '-movflags', '+faststart', str(mp4)],
                   check=True)
    print(mp4)
    return 0


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    if not argv or argv[0] in ('-h', '--help'):
        print(__doc__)
        return 0
    if argv[0] == 'list':
        for k, L in LESSONS.items():
            segs, total, _ = timeline(L, round_ops(shape_spec(L['shape'])['parts'][0]['rounds']))
            print(f"{k:16s} {segs[-1]['t1']:5.1f} s  {L['title']}  ({SHAPES[L['shape']]['name']})")
        return 0
    if argv[0] == 'mp4':
        return _mp4(argv[1])
    ap = argparse.ArgumentParser(prog='vengine yarn tutorial')
    ap.add_argument('lesson', choices=sorted(LESSONS)); ap.add_argument('out')
    ap.add_argument('--size', default='720x1280'); ap.add_argument('--ss', type=int, default=2)
    ap.add_argument('--mblur', type=int, default=2)
    ap.add_argument('--frames'); ap.add_argument('--part', default='0/1')
    ap.add_argument('--still', help='comma separated seconds: OUT/still.jpg')
    ap.add_argument('--no-captions', action='store_true')
    ap.add_argument('--upscale', help='WxH: render at --size, scale up to this size, then burn the captions in at it '
                                      '(sharp text on a cheaper render)')
    ap.add_argument('--hands', choices=['knife', 'pencil'], help='show the crocheter\'s hands holding hook and yarn')
    a = ap.parse_args(argv)
    from PIL import Image
    W, H = [int(v) for v in a.size.split('x')]
    g = Lesson(a.lesson, (W, H), ss=a.ss, mblur=a.mblur, hands=a.hands)
    os.makedirs(a.out, exist_ok=True)
    if g.rig is not None and not a.still:
        g.simulate(os.path.join(a.out, 'sim.pkl'))
    caps = [g.caption(k) for k in range(g.NF)]
    _atomic_json(dict(lesson=a.lesson, title=g.L['title'], shape=g.L['shape'], spec=g.spec, fps=FPS, size=[W, H],
                      frames=g.NF, dur=g.dur, rounds=[round_text(i + 1, r) for i, r in enumerate(g.rounds)],
                      steps=[{k: v for k, v in sg.items()} for sg in g.segs], captions=caps),
                 os.path.join(a.out, 'lesson.json'))

    def frame(k):
        im = Image.fromarray(g.frame(k))
        if a.upscale:
            im = im.resize(tuple(int(v) for v in a.upscale.split('x')), Image.LANCZOS)
        return im if a.no_captions else overlay(im, caps[k], k)

    if a.still:
        ims = [frame(int(round(float(t) * FPS))).resize((W // 2, H // 2), Image.LANCZOS) for t in a.still.split(',')]
        sh = Image.new('RGB', (W // 2 * len(ims), H // 2))
        for j, im in enumerate(ims):
            sh.paste(im, (j * W // 2, 0))
        sh.save(os.path.join(a.out, 'still.jpg'), quality=90)
        return 0
    if a.frames:
        f0, f1 = [int(v) for v in a.frames.split(':')]
    else:
        pi, pn = [int(v) for v in a.part.split('/')]
        f0, f1 = g.NF * pi // pn, g.NF * (pi + 1) // pn
    for k in range(max(0, f0), min(g.NF, f1)):
        fn = os.path.join(a.out, '%04d.png' % k)
        if os.path.exists(fn):
            continue
        tmp = fn + '.tmp.png'
        frame(k).save(tmp)
        os.replace(tmp, fn)
    return 0


if __name__ == '__main__':
    sys.exit(main())
