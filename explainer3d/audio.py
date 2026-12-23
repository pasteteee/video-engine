#!/usr/bin/env python3
"""Soundtrack for a rendered scene: narration + synthesized SFX + music bed, ducked under the voice.
  python3 audio.py out/<name>.cues.json [--vo vo/<id>] [--out out/<name>.wav]
Cues come from ctx.cue(t, type, {len, gain}) in the scene. Narration files are vo/<meta.vo>/<beat>.wav,
placed at meta.beats[beat].a. All sounds are generated here (no third-party samples)."""
import json, sys, os, wave
import numpy as np

SR = 44100
R = np.random.default_rng(5)
args = sys.argv[1:]
cues_path = args[0]
opt = lambda k, d=None: args[args.index('--' + k) + 1] if '--' + k in args else d
D = json.load(open(cues_path)); meta = D['meta']; cues = D['cues']
T = float(meta['duration']) + 0.5
N = int(T * SR)
root = os.path.dirname(os.path.abspath(__file__))
vo_dir = opt('vo', os.path.join(root, 'vo', meta.get('vo', '')))
out = opt('out', cues_path.replace('.cues.json', '.wav'))

tt = lambda d: np.arange(int(SR * d)) / SR
noise = lambda d: R.standard_normal(int(SR * d))

def onepole(x, a):
    # vectorised-ish one-pole low-pass via scipy-free IIR in chunks
    y = np.empty_like(x); acc = 0.0
    for i in range(0, len(x), 4096):
        seg = x[i:i + 4096]; o = np.empty_like(seg)
        for j, v in enumerate(seg): acc += a * (v - acc); o[j] = acc
        y[i:i + 4096] = o
    return y

def fft_filter(x, lo=0, hi=SR / 2):
    X = np.fft.rfft(x); f = np.fft.rfftfreq(len(x), 1 / SR)
    m = np.ones_like(f)
    if lo > 0: m *= 1 / (1 + (lo / np.maximum(f, 1)) ** 4)
    if hi < SR / 2: m *= 1 / (1 + (f / hi) ** 4)
    return np.fft.irfft(X * m, len(x))

def env(d, a, r):
    t = tt(d); return np.minimum(1, t / max(a, 1e-4)) * np.exp(-t / r)

def sweep_noise(d, f0, f1, q=0.25):
    x = noise(d); n = len(x); out = np.zeros(n); W = 2048
    for i in range(0, n, W // 2):
        seg = x[i:i + W]
        if len(seg) < 32: break
        fc = f0 + (f1 - f0) * (i / n)
        y = fft_filter(seg * np.hanning(len(seg)), fc * (1 - q), fc * (1 + q))
        out[i:i + len(y)] += y
    return out

def sfx(kind, d=1.0):
    if kind == 'kick':
        t = tt(0.35); body = np.sin(2 * np.pi * (55 + 90 * np.exp(-t / 0.02)) * t) * env(0.35, 0.001, 0.08)
        slap = fft_filter(noise(0.35), 800, 5000) * env(0.35, 0.0005, 0.012)
        return body * 1.0 + slap * 0.8
    if kind == 'whoosh':
        x = sweep_noise(d, 300, 1400, 0.5); s = np.sin(np.pi * tt(d) / d) ** 2
        return x * s * (1 - 0.6 * tt(d) / d) * 1.4
    if kind == 'net':
        x = fft_filter(noise(1.2), 2000, 9000) * env(1.2, 0.01, 0.25)
        rat = sum(np.roll(fft_filter(noise(1.2), 300, 1200) * env(1.2, 0.002, 0.05), int(SR * k * 0.07)) for k in range(5)) * 0.4
        return x + rat
    if kind == 'rewind':
        t = tt(d); ph = 2 * np.pi * np.cumsum(220 * (1 + 2.5 * t / d) * (1 + 0.15 * np.sin(2 * np.pi * 9 * t))) / SR
        tone = np.sin(ph) * 0.25 + np.sin(ph * 2.01) * 0.12
        x = sweep_noise(d, 2000, 400, 0.4) * 0.6
        e = np.minimum(1, t / 0.15) * np.minimum(1, (d - t) / 0.2)
        return (tone + x) * e
    if kind == 'freeze':
        d = 4.0; t = tt(d)
        boom = np.sin(2 * np.pi * (38 + 30 * np.exp(-t / 0.1)) * t) * env(d, 0.003, 0.7) * 1.2
        bell = sum(np.sin(2 * np.pi * f * t + k) * np.exp(-t / (1.8 - k * 0.25)) * a for k, (f, a) in enumerate([(880, 0.3), (1318.5, 0.22), (1975.5, 0.16), (2793, 0.1)]))
        shimmer = fft_filter(noise(d), 5000, 12000) * env(d, 0.002, 0.5) * 0.25
        return boom + bell * 0.6 + shimmer
    if kind == 'paper':
        d = 0.6; x = fft_filter(noise(d), 600, 7000)
        e = np.zeros(int(SR * d))
        for k, a in [(0.0, 1), (0.08, 0.7), (0.17, 0.5)]: i = int(SR * k); q = env(d, 0.01, 0.06)[:len(e) - i]; e[i:i + len(q)] += a * q
        return x * e * 0.9
    if kind in ('pencil', 'chalk'):
        out = np.zeros(int(SR * d)); k = 0.0
        while k < d - 0.1:
            L = 0.06 + R.random() * 0.18; i = int(SR * k)
            g = fft_filter(noise(L), 2500, 7000) * np.sin(np.pi * tt(L) / L) ** 1.5 * (0.5 + R.random() * 0.5)
            out[i:i + len(g)] += g[:len(out) - i]; k += L + R.random() * 0.08
        return out * (0.7 if kind == 'pencil' else 0.9)
    if kind == 'tick':
        return np.sin(2 * np.pi * 2400 * tt(0.04)) * env(0.04, 0.0005, 0.006)
    if kind == 'thud':
        t = tt(0.4); return np.sin(2 * np.pi * (70 + 60 * np.exp(-t / 0.03)) * t) * env(0.4, 0.001, 0.09)
    if kind == 'boom':
        t = tt(3); return np.sin(2 * np.pi * (34 + 40 * np.exp(-t / 0.15)) * t) * env(3, 0.005, 0.9) + fft_filter(noise(3), 40, 400) * env(3, 0.003, 0.5) * 0.6
    if kind == 'spin':
        t = tt(d); return fft_filter(noise(d), 300, 900) * (0.6 + 0.4 * np.sin(2 * np.pi * 14 * t)) * np.minimum(1, t / 0.3) * np.minimum(1, (d - t) / 0.4) * 0.5
    return np.zeros(1)

GAIN = {'kick': 0.55, 'whoosh': 0.35, 'net': 0.35, 'rewind': 0.3, 'freeze': 0.45, 'paper': 0.25, 'pencil': 0.12, 'chalk': 0.12,
        'tick': 0.2, 'thud': 0.5, 'boom': 0.5, 'spin': 0.25}

fx = np.zeros(N); amb = np.zeros(N)
def add(buf, t0, x, g=1.0):
    i = int(t0 * SR)
    if i < 0: x = x[-i:]; i = 0
    n = min(len(x), len(buf) - i)
    if n > 0: buf[i:i + n] += x[:n] * g

freeze_win = []
for c in cues:
    k = c['type']
    if k.startswith('amb_'):
        d = c.get('len', T); base = fft_filter(noise(d), 150, 1800)
        mod = 1 + 0.25 * np.sin(2 * np.pi * 0.13 * tt(d)) + 0.15 * np.sin(2 * np.pi * 0.31 * tt(d) + 1)
        if k == 'amb_wind': base = fft_filter(noise(d), 80, 600); mod = 1 + 0.5 * np.sin(2 * np.pi * 0.07 * tt(d)) ** 2
        if k == 'amb_room': base = fft_filter(noise(d), 60, 400) * 0.6
        add(amb, c['t'], base * mod * 0.05 * c.get('gain', 1)); continue
    s = sfx(k, c.get('len', 1.0))
    s = s / (np.max(np.abs(s)) + 1e-9)
    add(fx, c['t'], s, GAIN.get(k, 0.3) * c.get('gain', 1))
    if k == 'freeze': freeze_win.append(c['t'])

# ambience dips while time is frozen (between a freeze and the next whoosh/resume)
ambg = np.ones(N)
resumes = sorted(c['t'] for c in cues if c['type'] in ('whoosh', 'resume'))
for f in freeze_win:
    r = next((x for x in resumes if x > f + 1), T)
    a, b = int(f * SR), int(r * SR); ramp = int(0.4 * SR)
    ambg[a:b] = 0.15
    ambg[max(0, a - ramp):a] = np.linspace(1, 0.15, len(ambg[max(0, a - ramp):a]))
    ambg[b:b + ramp] = np.linspace(0.15, 1, len(ambg[b:b + ramp]))
amb *= ambg

# narration
vo = np.zeros(N)
def read_wav(p):
    with wave.open(p) as w:
        sr = w.getframerate(); x = np.frombuffer(w.readframes(w.getnframes()), '<i2').astype(np.float64) / 32768
        if w.getnchannels() == 2: x = x.reshape(-1, 2).mean(1)
    if sr != SR:
        x = np.interp(np.arange(int(len(x) * SR / sr)) * sr / SR, np.arange(len(x)), x)
    return x
for k, b in (meta.get('beats') or {}).items():
    p = os.path.join(vo_dir, k + '.wav')
    if os.path.exists(p): add(vo, b['a'], read_wav(p), 1.0)
if np.max(np.abs(vo)) > 0: vo = vo / np.max(np.abs(vo)) * 0.8
# gentle presence EQ + tiny room
vo = vo + 0.12 * fft_filter(vo, 2500, 8000)
rv = np.zeros(N)
for dl, g in [(0.031, 0.10), (0.053, 0.07), (0.089, 0.05), (0.137, 0.03)]: rv[int(dl * SR):] += vo[:N - int(dl * SR)] * g
vo = vo + fft_filter(rv, 200, 5000)

# music bed: soft pad + plucked arpeggio, chord loop, slow tempo
def note(f, d, kind):
    t = tt(d)
    if kind == 'pad':
        x = sum(np.sin(2 * np.pi * f * h * t * (1 + dt)) / h ** 1.4 for h in (1, 2, 3, 4) for dt in (-0.0025, 0.0025))
        return x * np.minimum(1, t / 0.9) * np.minimum(1, (d - t) / 0.9)
    x = sum(np.sin(2 * np.pi * f * h * t) * np.exp(-t * (2.5 + h * 1.8)) / h ** 0.9 for h in (1, 2, 3, 5))
    return x * np.minimum(1, t / 0.003)
mstyle = meta.get('music', 'curious')
bpm = float(meta.get('bpm', 84)); beat = 60 / bpm; bar = beat * 4
prog = {'curious': [(57, [0, 3, 7]), (53, [0, 4, 7]), (48, [0, 4, 7, 11]), (55, [0, 4, 7])],
        'wonder': [(50, [0, 3, 7]), (46, [0, 4, 7]), (53, [0, 4, 7]), (48, [0, 4, 7])],
        'space': [(45, [0, 7, 12]), (41, [0, 7, 12, 16]), (43, [0, 7, 14]), (40, [0, 7, 12, 15])]}[mstyle if mstyle in ('curious', 'wonder', 'space') else 'curious']
mf = lambda m: 440 * 2 ** ((m - 69) / 12)
mus = np.zeros(N)
nb = int(T / bar) + 1
for b in range(nb):
    r0, iv = prog[b % len(prog)]; t0 = b * bar
    for i in iv: add(mus, t0, note(mf(r0 + i), bar + 0.9, 'pad'), 0.05)
    add(mus, t0, note(mf(r0 - 12), bar + 0.5, 'pad'), 0.06)
    if mstyle != 'space' or b % 2 == 0:
        pat = [0, 2, 1, 2, 3 % len(iv), 2, 1, 2]
        for k, idx in enumerate(pat):
            add(mus, t0 + k * beat / 2, note(mf(r0 + 12 + iv[idx % len(iv)]), 1.6, 'pluck'), 0.05 if k % 2 == 0 else 0.035)
mus = fft_filter(mus, 60, 7000)
# fades
fade = np.minimum(1, np.arange(N) / (1.5 * SR)) * np.minimum(1, (N - np.arange(N)) / (2.5 * SR))
mus *= fade
# duck music + fx bed under narration
e = np.abs(vo); k = int(0.25 * SR)
cs = np.concatenate([[0], np.cumsum(e)]); idx = np.arange(N); lo = np.clip(idx - k // 2, 0, N); hi = np.clip(idx + k // 2, 0, N); e = (cs[hi] - cs[lo]) / k; e = np.clip(e / (np.max(e) + 1e-9) * 3, 0, 1)
mus *= 1 - 0.55 * e
mix = vo + mus * float(opt('music', 1.0)) + fx + amb
mix = np.tanh(mix * 1.1) / np.tanh(1.1)
mix = mix / (np.max(np.abs(mix)) + 1e-9) * 0.89
st = np.stack([mix, mix], 1)
with wave.open(out, 'w') as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes((st * 32767).astype('<i2').tobytes())
print('wrote', out, round(T, 1), 's')
