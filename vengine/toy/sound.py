"""The sound of the film: the music of the build shorts (`build.audio`), and a soft click for every stitch.

Everything comes from the script of the film (`film.script`): the groove enters with the first stitches and tightens on the
way, holds its breath after the last one, and drops when the finished toy shows its face; two bells for the title."""
from __future__ import annotations

from itertools import groupby

import numpy as np

from ..build import audio

FAST = 12                               # a stitch of fewer pictures than this is one of many: its click is quieter
FACE = 1.6                              # so many seconds after the last stitch the toy has turned to the viewer


def events(row, cuts, fps, beat):
    """What `build.audio.render` needs, in seconds, and the seconds that are to be cut off at the beginning of the music: they
    bring the drop onto a bar.  row, cuts: see `film.script`."""
    start, end, total = (n / fps for n in (*cuts, len(row)))
    drop, bar = end + FACE, 2 * beat
    skip = -drop % bar
    titles = [n / fps for n in range(len(row)) if row[n][3] and (n == 0 or row[n][3] != row[n - 1][3])]
    ticks, n = [], cuts[0]
    for _, part in groupby(row[cuts[0]:cuts[1]], key=lambda r: r[1]):
        k = len(list(part))
        ticks.append([(n + 0.6 * k) / fps + skip, n / len(row), int(k < FAST)])             # there the yarn is pulled through
        n += k
    return dict(T_GROW=round((start + skip) / bar) * bar, BREATH=drop + skip - bar, T_DONE=drop + skip,
                T_REAL=total + skip - 0.6, T_CTA=total + skip - 0.6, T_END=total + skip - 0.6, BEAT=beat, ticks=ticks,
                hook_words=[t + skip + 0.1 for t in titles if t < start], button=titles[-1] + skip,
                caps=[[t + skip, ''] for t in titles if start < t < end]), skip


def make(toy, row, cuts, fps, file):
    """The sound of the whole film as a .wav, as long as the film."""
    music = dict(bpm=75, key='F', seed=1) | toy.data.get('music', {})
    E, skip = events(row, cuts, fps, 60 / music['bpm'])
    x = audio.render(E, music['bpm'], music['key'], music['seed'])
    a, n = int(round(skip * audio.SR)), int(round(len(row) / fps * audio.SR))
    x = x[a:a + n]
    x = np.vstack([x, np.zeros((n - len(x), 2), x.dtype)])
    x[:441] *= np.linspace(0, 1, 441)[:, None]
    return audio.write_wav(file, x)
