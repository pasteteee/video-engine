"""python -m vengine toy <command> TOY FOLDER ...          TOY: a name in vengine/toy/toys/ (bee) or the path of a .json

  shape    TOY FOLDER                      the yarn of the finished toy (minutes; needs amikit)       shape.npz, closed.npz
  solve    TOY FOLDER [--jobs N]           the ring, and every stitch (one or two minutes each)       ring.npz, stitches/
  scenes   TOY FOLDER                      the stitches in time, joined to one movement               scenes/
  check    TOY FOLDER [--jobs N]           geometry of every picture: nothing passes through anything
  still    TOY FOLDER OUT.jpg --at N       picture N of the stitches, without words
  film     TOY FOLDER OUT.mp4 [--size WxH] [--ss N] [--jobs N] [--part i/n] [--channel ID] [--mute]
           pictures in FOLDER/pictures-WxH/, then the film with words, music and a click for every stitch; --part draws its
           share of the pictures only
  lesson   TOY FOLDER RUN.npz --stitches A-B      some stitches step by step: a run for `python -m vengine stitches film`

What is there already is kept, so every stage can go on where it stopped."""
from __future__ import annotations

import argparse
import multiprocessing as mp
import os
import sys
import time
from functools import lru_cache
from pathlib import Path


def _pool(jobs):
    for v in ('NUMBA_NUM_THREADS', 'OPENBLAS_NUM_THREADS'):              # one thread per process
        os.environ[v] = '1'
    return mp.get_context('spawn').Pool(jobs)


@lru_cache(1)
def _work(name, folder):
    """The toy and its finished yarn."""
    import numpy as np

    from .shape import Ball
    from .spec import Toy
    toy, d = Toy(name), np.load(Path(folder) / 'shape.npz')
    return toy, Ball(toy.rounds, d['x'], d['own'], d['rad'])


def _solve(job):
    from .single import save, solve
    name, folder, s = job
    if s < 0:
        from ..stitches.lesson import single_crochet
        from ..stitches.moves import save_run
        save_run(folder / 'ring.npz', single_crochet().records)
        return 'the ring and the first stitch'
    t, lines = time.time(), []
    got = solve(*_work(name, folder), s, lines.append)
    if got is None:
        (folder / 'stitches' / f'stuck_{s:03d}.txt').write_text('\n'.join(lines))
        return f'✗ stitch {s}: no way found, see stitches/stuck_{s:03d}.txt'
    save(got, folder / 'stitches')
    return '\n'.join(f'stitch {q["stitch"]} ({q["kind"]}): at home up to {q["off"]:.2f}, {time.time() - t:.0f} s' for q in got) or None


def _measure(job):
    from .check import measure
    name, folder, file = job
    return measure(_work(name, folder)[1], file)


def _draw(job):
    from . import film
    name, folder, pictures, part, numbers, size, ss = job
    toy, ball = _work(name, folder)
    if part == 'begin':
        film.begin(toy, folder / 'ring.npz', pictures, numbers, size, ss)
    elif part == 'end':
        film.end(toy, ball, folder / 'closed.npz', pictures, numbers, size, ss)
    else:
        film.stitch(toy, ball, folder / 'scenes' / part, pictures, numbers, size, ss)
    return len(numbers)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    if not argv or argv[0] in ('-h', '--help'):
        print(__doc__)
        return 0
    ap = argparse.ArgumentParser(prog='vengine toy')
    sub = ap.add_subparsers(dest='cmd', required=True)
    for name in ('shape', 'solve', 'scenes', 'check', 'still', 'film', 'lesson'):
        p = sub.add_parser(name)
        p.add_argument('toy')
        p.add_argument('folder', type=Path)
        if name in ('still', 'film', 'lesson'):
            p.add_argument('out')
        if name in ('solve', 'check', 'film'):
            p.add_argument('--jobs', type=int, default=os.cpu_count() or 1)
        if name in ('still', 'film'):
            p.add_argument('--size', default='1080x1920')
            p.add_argument('--ss', type=int, default=2, help='samples per pixel and side')
        if name == 'still':
            p.add_argument('--at', type=int, required=True)
        if name == 'film':
            p.add_argument('--part', default='0/1')
            p.add_argument('--channel', default='amigurumi', help='colours and fonts of the words (channels/<id>/channel.json)')
            p.add_argument('--mute', action='store_true', help='without music and clicks')
        if name == 'lesson':
            p.add_argument('--stitches', required=True, help='first-last, counted from 0')
    a = ap.parse_args(argv)
    os.environ.setdefault('OPENBLAS_NUM_THREADS', '1')                   # small systems: more threads only get in each other's way
    return globals()['_do_' + a.cmd](a) or 0


def _do_shape(a):
    import numpy as np

    from . import shape
    from .spec import Toy
    toy = Toy(a.toy)
    a.folder.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(a.folder / 'shape.npz', **shape.make(toy.rounds, print))
    ball = _work(a.toy, a.folder)[1]
    np.savez_compressed(a.folder / 'closed.npz', x=shape.tighten(ball, shape.close(ball, log=print), log=print))
    print(f'{len(ball.spots)} stitches, {len(ball.x)} nodes -> {a.folder}')


def _do_solve(a):
    from .single import name
    toy, _ = _work(a.toy, a.folder)
    (a.folder / 'stitches').mkdir(exist_ok=True)
    todo = [] if (a.folder / 'ring.npz').exists() else [-1]
    todo += [s for s in range(toy.first, toy.last + 1) if not (a.folder / 'stitches' / name(s)).exists()]
    stuck = 0
    with _pool(a.jobs) as pool:
        for line in pool.imap_unordered(_solve, [(a.toy, a.folder, s) for s in todo]):
            stuck += bool(line) and line.startswith('✗')
            if line:
                print(line, flush=True)
    return 1 if stuck else 0


def _do_scenes(a):
    from .scenes import build
    n = build(*_work(a.toy, a.folder), a.folder / 'stitches', a.folder / 'scenes')
    print(f'{n} pictures -> {a.folder / "scenes"}')


def _do_check(a):
    from .check import problems
    files = sorted((a.folder / 'scenes').glob('s*.pkl'))
    with _pool(a.jobs) as pool:
        rows = [r for part in pool.imap(_measure, [(a.toy, a.folder, f) for f in files]) for r in part]
    for k, what in ((1, 'strands'), (2, 'hook')):
        r = min(rows, key=lambda v: v[k])
        print(f'{what:<8} {r[k]:6.2f}   picture {r[0]}')
    bad = problems(rows)
    print('\n'.join('✗ ' + b for b in bad) if bad else f'✓ {len(rows)} pictures: nothing passes through anything')
    return 1 if bad else 0


def _size(text):
    w, h = (int(v) for v in text.split('x'))
    return w, h


def _do_still(a):
    from . import film
    toy, ball = _work(a.toy, a.folder)
    film.still(toy, ball, a.folder / 'scenes', a.at, _size(a.size), a.ss).save(a.out, quality=94)


def _do_film(a):
    from ..episode import load_channel
    from ..build.comp import Brand
    from . import film, sound
    toy, ball = _work(a.toy, a.folder)
    pictures, size, (i, n) = a.folder / f'pictures-{a.size}', _size(a.size), (int(v) for v in a.part.split('/'))
    row, cuts = film.script(toy, ball, a.folder / 'scenes', pictures)
    jobs = film.missing(row[i::n])
    with _pool(a.jobs) as pool:
        t, done = time.time(), 0
        for k in pool.imap_unordered(_draw, [(a.toy, a.folder, pictures, part, numbers, size, a.ss) for part, numbers in jobs]):
            done += k
            print(f'{done} pictures, {time.time() - t:.0f} s', flush=True)
    if n > 1:
        print(f'part {a.part} is in {pictures}; run without --part once all parts are there')
        return
    music = None if a.mute else sound.make(toy, row, cuts, film.FPS, a.folder / 'sound.wav')
    film.write(toy, row, cuts, a.out, Brand(load_channel(a.channel)), music)
    print(f'{len(row)} pictures, {len(row) / film.FPS:.1f} s -> {a.out}')


def _do_lesson(a):
    from ..stitches.moves import save_run
    from .lesson import records
    from .single import solve
    first, last = (int(v) for v in a.stitches.split('-'))
    toy, ball = _work(a.toy, a.folder)
    got = solve(toy, ball, first, print, last)
    if not got:
        print('✗ no way found')
        return 1
    out = records(ball, got)
    save_run(a.out, out, packed=True)
    print(f'{len(out)} steps of the hook -> {a.out}')
