# Sound design for the free-kick test shot: park ambience, the kick, slow motion, then frozen time.
#   python3 sound_freekick.py out.wav
import sys, numpy as np, wave
import os
SR = 48000
D, TK = float(os.environ.get('D', 8.0)), float(os.environ.get('TK', 1.6))
T1 = float(os.environ.get('T1', TK + 1.0)); T2 = float(os.environ.get('T2', TK + 1.5))   # slow motion ends, freeze complete
HARD = os.environ.get('HARD') == '1'   # dead stop: flight sounds are cut at the freeze
N = int(SR * D); t = np.arange(N) / SR
rng = np.random.default_rng(7)
def lp(x, fc):
    a = np.exp(-2 * np.pi * fc / SR); y = np.empty_like(x); s = 0.0
    # vectorised one-pole via lfilter-like cumulative trick is overkill here; FFT low-pass instead
    X = np.fft.rfft(x); f = np.fft.rfftfreq(len(x), 1 / SR); X *= 1 / np.sqrt(1 + (f / fc) ** 4); return np.fft.irfft(X, len(x))
def bp(x, lo, hi):
    X = np.fft.rfft(x); f = np.fft.rfftfreq(len(x), 1 / SR); X[(f < lo) | (f > hi)] = 0; return np.fft.irfft(X, len(x))
def place(buf, t0, x, g=1.0):
    i = int(t0 * SR); j = min(N, i + len(x)); buf[i:j] += g * x[:j - i]
L = np.zeros(N); Rr = np.zeros(N)
# slow-motion amount 0..1 (1 = frozen): drives the ambience low-pass and level
slow = np.clip((t - TK) / (T2 - TK), 0, 1) ** 0.7
# park ambience: wind + far traffic hum + birds
wind = lp(rng.standard_normal(N), 400) * 0.5 + lp(rng.standard_normal(N), 90) * 1.2
wind *= 0.8 + 0.2 * np.sin(2 * np.pi * 0.13 * t)
birds = np.zeros(N)
for k in range(9):
    t0 = rng.uniform(0.1, 7.5); f0 = rng.uniform(2800, 4600)
    for c in range(rng.integers(2, 5)):
        d = rng.uniform(0.05, 0.11); n = int(d * SR); tt = np.arange(n) / SR
        ph = 2 * np.pi * np.cumsum(f0 * (1 + 0.25 * np.sin(2 * np.pi * tt / d))) / SR
        place(birds, t0 + c * 0.14, np.sin(ph) * np.sin(np.pi * tt / d) ** 2, rng.uniform(0.02, 0.05))
amb = wind * 0.05 + birds
# frozen time: ambience dissolves (low-passed and faded)
amb_slow = lp(amb, 300)
amb = amb * (1 - slow) + amb_slow * (1 - slow) * 0.6 * slow
amb *= 1 - np.clip((t - T1) / 0.4, 0, 1) * 0.85
# tension swell before the kick
sw = np.sin(2 * np.pi * 55 * t) * 0.6 + np.sin(2 * np.pi * 82.5 * t) * 0.4
sw *= np.clip(t / TK, 0, 1) ** 2 * (t < TK + 0.05) * 0.06
# the kick: boot thump + leather slap + torn turf
n = int(0.5 * SR); tt = np.arange(n) / SR
thump = np.sin(2 * np.pi * (45 * tt + 60 * (1 - np.exp(-tt * 30)) / 30)) * np.exp(-tt * 9)
slap = bp(rng.standard_normal(n), 600, 5000) * np.exp(-tt * 70)
rip = bp(rng.standard_normal(n), 1500, 9000) * np.exp(-tt * 12) * 0.35
kick = thump * 0.9 + slap * 0.8 + rip
# slowed-down "whomp": the kick again, pitched down 3x and smeared, as time stretches
n2 = int(1.8 * SR); tt2 = np.arange(n2) / SR
whomp = np.sin(2 * np.pi * (22 * tt2 + 30 * (1 - np.exp(-tt2 * 4)) / 4)) * np.exp(-tt2 * 2.2) * 0.8
whomp += lp(rng.standard_normal(n2), 220) * np.exp(-tt2 * 1.6) * 0.5
# whoosh of the ball, stretched
whoosh = bp(rng.standard_normal(n2), 150, 1200) * np.sin(np.pi * np.clip(tt2 / 1.4, 0, 1)) ** 2 * 0.35
# freeze: reverse swell into a glassy hit, then a quiet shimmering drone
n3 = int(0.6 * SR); tt3 = np.arange(n3) / SR
rev = bp(rng.standard_normal(n3), 2000, 12000) * (tt3 / 0.6) ** 3 * 0.25
n4 = int((D - T2) * SR); tt4 = np.arange(n4) / SR
glass = sum(np.sin(2 * np.pi * f * tt4 + p) * a * np.exp(-tt4 * dcy) for f, a, p, dcy in
            ((1318.5, 0.18, 0, 1.6), (1975.5, 0.11, 1, 2.2), (2637, 0.07, 2, 3.0), (659.3, 0.14, 0.5, 1.0)))
drone = (np.sin(2 * np.pi * 110 * tt4) + 0.5 * np.sin(2 * np.pi * 164.8 * tt4 + 0.3) + 0.3 * np.sin(2 * np.pi * 220.4 * tt4)) \
        * np.clip(tt4 / 1.2, 0, 1) * 0.05 * (1 + 0.25 * np.sin(2 * np.pi * 0.4 * tt4))
shimmer = bp(rng.standard_normal(n4), 5000, 11000) * 0.012 * (0.6 + 0.4 * np.sin(2 * np.pi * 3.1 * tt4))
heart = np.zeros(n4)
for b in np.arange(0.9, D - T2 - 0.4, 1.05):
    for off, g in ((0, 1.0), (0.17, 0.6)):
        i = int((b + off) * SR); m = int(0.18 * SR); u = np.arange(m) / SR
        heart[i:i + m] += np.sin(2 * np.pi * 48 * u) * np.exp(-u * 22) * 0.35 * g
mono = np.zeros(N)
fl = np.zeros(N); place(fl, TK, kick); place(fl, TK + 0.02, whomp); place(fl, TK + 0.05, whoosh)
if HARD: fl *= np.clip((T2 + 0.03 - t) / 0.03, 0, 1)
mono += fl
place(mono, 0, sw)
place(mono, T2 - 0.6, rev * (0.4 if HARD else 1.0)); place(mono, T2, glass + drone + shimmer + heart)
# stereo: ambience decorrelated, the rest centred with a slight whoosh pan
amb2 = np.roll(amb, 1200)
L = mono + amb; Rr = mono + amb2
fade = np.clip((D - t) / 0.6, 0, 1); L *= fade; Rr *= fade
st = np.stack([L, Rr], 1); st /= np.abs(st).max() / 0.7
with wave.open(sys.argv[1], 'wb') as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes((st * 32767).astype(np.int16).tobytes())
print('wrote', sys.argv[1])
