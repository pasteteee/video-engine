"""The film of a toy: opening, every stitch, ending, and the words over them.  Its pictures:

  begin/0000.jpg   the ring and the first stitch, from the lesson's run (`stitches.lesson`), in the wool of the toy
  main/00000.jpg   the stitches made by the hook, from the scenes
  end/0000.jpg     the piece turns to the viewer (`ending`)"""
from __future__ import annotations

import pickle
import subprocess
from functools import lru_cache
from itertools import groupby
from pathlib import Path

import numpy as np
from PIL import Image

from ..build.comp import hex_rgb
from ..stitches import look, words
from ..stitches.film import Film, Style
from ..stitches.moves import load_run
from .ending import Ending
from .picture import Light, picture
from .picture import Path as Way
from .scenes import FPS

INK, PAPER = (59, 42, 32), (255, 251, 244)
KIND = dict(sc='single crochet', inc1='increase, 2 in one', inc2='increase, 2 in one', dec='decrease, 2 together')
FADE = 6                                # pictures of the cross fade between two parts
SHARE = 24                              # so many pictures of opening and ending are drawn in one go


def save(im, file):
    file.parent.mkdir(parents=True, exist_ok=True)
    part = file.with_suffix('.part')
    im.save(part, format='JPEG', quality=95, subsampling=0)
    part.replace(file)


def count(toy, part):
    return int(round(toy.data[part]['seconds'] * FPS))


@lru_cache(1)
def _lesson(run, wool):
    style = Style()
    style.ring = style.yarn = look.linear_hex(wool)
    return Film(load_run(run), style=style)


def begin(toy, run, folder, numbers, size, ss=2):
    """The lesson's first stitch, much faster: its pictures where the hook moves, few of those where it waits."""
    film = _lesson(run, toy.wool(1))
    pace = np.cumsum([{'move': 1.0, 'camera': 0.5, 'end': 0.0}.get(f['kind'], 0.08) for f in film.frames])
    which = np.interp(np.linspace(pace[0], pace[-1], count(toy, 'opening')), pace, np.arange(len(film))).round().astype(int)
    for j in numbers:
        save(film.picture(int(which[j]), size=size, ss=ss, text=False), folder / 'begin' / f'{j:04d}.jpg')


def _open(file):
    with open(file, 'rb') as f:
        return pickle.load(f)


def parts(scenes):
    """(file, its first picture, number of pictures, stitch) of every stitch."""
    out, number = [], 0
    for file in sorted(Path(scenes).glob('s*.pkl')):
        z = _open(file)
        if z['number'] != number:
            raise ValueError(f'{file.name} begins with picture {z["number"]}, not {number}: build the scenes again')
        out.append((file, number, len(z['pictures']), z['stitch']))
        number += len(z['pictures'])
    return out


def stitch(toy, ball, file, folder, numbers, size, ss=2):
    """Pictures of one stitch (numbers in the whole film)."""
    z, way, light = _open(file), Way(toy, ball), Light()
    for n in numbers:
        save(picture(ball, z, z['pictures'][n - z['number']], way, light, *size, ss), folder / 'main' / f'{n:05d}.jpg')


def still(toy, ball, scenes, n, size, ss=2):
    file, first = next((file, first) for file, first, count, _ in parts(scenes) if first <= n < first + count)
    z = _open(file)
    return picture(ball, z, z['pictures'][n - first], Way(toy, ball), Light(), *size, ss)


@lru_cache(1)
def _ending(toy, ball, closed):
    return Ending(toy, ball, np.load(closed)['x'])


def end(toy, ball, closed, folder, numbers, size, ss=2):
    """closed: the file with the closed piece."""
    ending = _ending(toy, ball, closed)
    for j in numbers:
        save(ending.picture(j / FPS, *size, ss), folder / 'end' / f'{j:04d}.jpg')


# ---------------------------------------------------------------- words, and all of it as one film
def script(toy, ball, scenes, folder):
    """Every picture of the film: (its file, the part that draws it, its number there, title, hint), and where a part ends."""
    n1, n3, last = count(toy, 'opening'), count(toy, 'ending'), int(ball.round.max())
    ring, made = int(toy.data['opening']['ring'] * FPS), np.bincount(ball.round)
    first = {r: int(np.argmax(ball.round == r)) for r in range(1, last + 1)}
    row = []
    for j in range(n1):
        text = ('Magic ring', '') if j < ring else ('Round 1', f'{made[1]} single crochet into the ring')
        row.append((folder / 'begin' / f'{j:04d}.jpg', 'begin', j, *text))
    for file, number, n, s in parts(scenes):
        r = int(ball.round[s])
        hint = f'{KIND[ball.spots[s].kind]} · {s - first[r] + 1} / {made[r]}'
        row += [(folder / 'main' / f'{j:05d}.jpg', file.name, j, f'Round {r}', hint) for j in range(number, number + n)]
    cuts, left = (n1, len(row)), len(ball.spots) - 1 - toy.last
    for j in range(n3):
        text = ('', '')
        if j < 18:
            text = f'Round {last}', f'last {left} stitches, closed'
        elif j > 108:
            text = toy.title, f'{len(ball.spots)} stitches, {last} rounds'
        row.append((folder / 'end' / f'{j:04d}.jpg', 'end', j, *text))
    return row, cuts


def missing(row):
    """What still has to be drawn, in shares: (part, numbers)."""
    out = []
    for part, group in groupby([r for r in row if not r[0].exists()], key=lambda r: r[1]):
        numbers = [r[2] for r in group]
        size = SHARE if part in ('begin', 'end') else len(numbers)
        out += [(part, numbers[k:k + size]) for k in range(0, len(numbers), size)]
    return out


def write(toy, row, cuts, out, brand, sound=None):
    """Puts the words on the pictures and writes the film; sound: a file as long as the film (`sound.make`)."""
    size = Image.open(row[0][0]).size
    k, wool, shown, since = size[0] / 1080, hex_rgb(toy.wool(1)), None, 0
    more = ['-i', str(sound), '-map', '0:v', '-map', '1:a', '-c:a', 'aac', '-b:a', '192k'] if sound else []
    ffmpeg = subprocess.Popen(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', '{}x{}'.format(*size),
                               '-r', str(FPS), '-i', '-', *more, '-c:v', 'libx264', '-crf', '17', '-preset', 'slow', '-pix_fmt', 'yuv420p',
                               '-movflags', '+faststart', str(out)], stdin=subprocess.PIPE)
    for n, (file, _, _, title, hint) in enumerate(row):
        im = Image.open(file).convert('RGB')
        for c in cuts:
            if c - FADE // 2 <= n < c + FADE // 2:
                a, b = Image.open(row[min(n, c - 1)][0]), Image.open(row[max(n, c)][0])
                im = Image.blend(a.convert('RGB'), b.convert('RGB'), (n - (c - FADE // 2) + 0.5) / FADE)
        im = im.convert('RGBA')
        if title != shown:
            shown, since = title, n
        if title:
            words.title(im, title, (n - since + 1) / FPS, wool, INK, brand, k)
        if hint:
            words.hint(im, hint, PAPER, INK, brand, k)
        ffmpeg.stdin.write(im.convert('RGB').tobytes())
    ffmpeg.stdin.close()
    if ffmpeg.wait():
        raise RuntimeError('ffmpeg could not write the film')
