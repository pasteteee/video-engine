"""python -m vengine stitches <command> ...

  solve  RUN.npz                                   the lesson, every small step of the hook (about 4 minutes)
  sheet  RUN.npz OUT.jpg [--channel ID]            the key pictures on one sheet
  still  RUN.npz OUT.jpg --at N [--size WxH]       one picture of the film
  check  RUN.npz [--jobs N]                        geometry of every picture: nothing passes through anything
  film   RUN.npz OUT.mp4 [--size WxH] [--ss N] [--jobs N] [--part i/n]
         pictures in OUT.mp4.frames/ (those already there are kept, so a render can go on), then the film;
         --part renders its share of the pictures only, for several machines
"""
from __future__ import annotations

import argparse
import multiprocessing as mp
import os
import subprocess
import sys
from pathlib import Path


def _film(run, channel):
    os.environ.setdefault('NUMBA_NUM_THREADS', '1')      # one thread per worker process
    from ..episode import load_channel
    from .film import Film, Style
    from .lesson import STEPS
    from .moves import load_run
    records, steps = load_run(run), STEPS
    if records[0].move[0].isdigit():                     # stitches of a toy (`python -m vengine toy lesson`)
        from ..toy.lesson import steps as told
        steps = told(records)
    return Film(records, steps, Style(load_channel(channel) if channel else None))


def _render(args):
    run, channel, folder, size, ss, numbers = args
    _film(run, channel).save(folder, numbers, size, ss)


def _measure(args):
    from .check import measure
    run, channel, numbers = args
    return measure(_film(run, channel), numbers)


def _pool(jobs):
    os.environ['NUMBA_NUM_THREADS'] = os.environ['OPENBLAS_NUM_THREADS'] = '1'
    return mp.get_context('spawn').Pool(jobs)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    if not argv or argv[0] in ('-h', '--help'):
        print(__doc__)
        return 0
    ap = argparse.ArgumentParser(prog='vengine stitches')
    sub = ap.add_subparsers(dest='cmd', required=True)
    for name in ('solve', 'sheet', 'still', 'check', 'film'):
        p = sub.add_parser(name)
        p.add_argument('run')
        if name in ('sheet', 'still', 'film'):
            p.add_argument('out')
        if name != 'solve':
            p.add_argument('--channel', default='amigurumi', help='colours and fonts (channels/<id>/channel.json)')
        if name in ('still', 'film'):
            p.add_argument('--size', default='1080x1920')
            p.add_argument('--ss', type=int, default=2, help='samples per pixel and side')
        if name in ('check', 'film'):
            p.add_argument('--jobs', type=int, default=os.cpu_count() or 1)
        if name == 'still':
            p.add_argument('--at', type=int, required=True)
        if name == 'film':
            p.add_argument('--part', default='0/1')
    a = ap.parse_args(argv)
    os.environ.setdefault('OPENBLAS_NUM_THREADS', '1')   # small systems: more threads only get in each other's way

    if a.cmd == 'solve':
        from .lesson import single_crochet
        from .moves import save_run
        hand = single_crochet(log=print)
        Path(a.run).parent.mkdir(parents=True, exist_ok=True)
        save_run(a.run, hand.records)
        print(f'{len(hand.records)} steps of the hook -> {a.run}')
        return 0

    film = _film(a.run, a.channel)
    if a.cmd == 'still':
        film.picture(a.at, _size(a.size), a.ss).save(a.out, quality=94)
        return 0
    if a.cmd == 'sheet':
        _sheet(film, a.out)
        return 0
    if a.cmd == 'check':
        from .check import merge, problems
        with _pool(a.jobs) as pool:
            worst = merge(pool.map(_measure, [(a.run, a.channel, range(k, len(film), a.jobs)) for k in range(a.jobs)]))
        for key, (value, n) in worst.items():
            print(f'{key:<8} {value:7.3f}   picture {n}')
        bad = problems(worst)
        print('\n'.join('✗ ' + b for b in bad) if bad else f'✓ {len(film)} pictures: nothing passes through anything')
        return 1 if bad else 0
    return _write_film(film, a)


def _size(text):
    w, h = (int(v) for v in text.split('x'))
    return w, h


def _sheet(film, out, width=360, columns=7):
    from PIL import Image
    ks = film.key_pictures()
    h = width * 16 // 9
    sheet = Image.new('RGB', (columns * width, -(-len(ks) // columns) * h))
    for i, n in enumerate(ks):
        sheet.paste(film.picture(n, (width, h), 2), (i % columns * width, i // columns * h))
    sheet.save(out, quality=90)


def _write_film(film, a):
    from .film import FPS
    i, n = (int(v) for v in a.part.split('/'))
    folder, mine = Path(a.out + '.frames'), range(i, len(film), n)
    todo = [k for k in mine if not (folder / f'{k:04d}.jpg').exists()]
    if todo:
        with _pool(a.jobs) as pool:
            pool.map(_render, [(a.run, a.channel, str(folder), _size(a.size), a.ss, todo[k::a.jobs]) for k in range(a.jobs)])
    if n > 1:
        print(f'{len(mine)} of {len(film)} pictures in {folder}; run without --part once all parts are there')
        return 0
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-framerate', str(FPS), '-i', str(folder / '%04d.jpg'),
                    '-c:v', 'libx264', '-preset', 'medium', '-crf', '17', '-pix_fmt', 'yuv420p', '-movflags', '+faststart',
                    a.out], check=True)
    print(f'{len(film)} pictures, {len(film) / FPS:.1f} s -> {a.out}')
    return 0
