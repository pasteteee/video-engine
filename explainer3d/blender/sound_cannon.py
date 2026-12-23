# Realistic sound for the cannonball shot: wind on the headland, surf far below, gulls, the boom,
# the ball's whoosh in bullet-time, and a dead cut when time stops.
#   python3 sound_cannon.py <dur> <tk> <tf> <out.wav>
import sys, wave, numpy as np
SR = 48000; rng = np.random.default_rng(21)
D, TK, TF, outp = float(sys.argv[1]), float(sys.argv[2]), float(sys.argv[3]), sys.argv[4]
n = int(D * SR); t = np.arange(n) / SR
def bp(x, lo, hi):
    X = np.fft.rfft(x); f = np.fft.rfftfreq(len(x), 1 / SR); X[(f < lo) | (f > hi)] = 0; return np.fft.irfft(X, len(x))
def lfo(rate, seed):
    g = np.random.default_rng(seed); k = np.cumsum(g.standard_normal(n)) ; k = bp(k, 0.05, rate); return k / (np.abs(k).max() + 1e-9)
wind = bp(rng.standard_normal(n), 150, 1600) * (0.6 + 0.4 * lfo(0.6, 1)) * 0.05
surf = bp(rng.standard_normal(n), 60, 500) * (0.5 + 0.5 * np.sin(2 * np.pi * t / 5.5) ** 2) * 0.05
amb = wind + surf
for g0 in (0.5, 0.95):                        # two gull calls far away
    m = int(0.45 * SR); u = np.arange(m) / SR; f = 1500 + 500 * np.sin(np.pi * u / 0.45) - 300 * u
    call = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.sin(np.pi * u / 0.45) ** 2 * 0.012
    i = int(g0 * SR); amb[i:i + m] += call[:n - i]
x = amb.copy()
# boom: a low thump, a crack, and a long rolling tail
i0 = int(TK * SR); m = n - i0; u = np.arange(m) / SR
boom = np.sin(2 * np.pi * (48 + 40 * np.exp(-u * 12)) * u) * np.exp(-u * 3.2) * 0.9
boom += bp(rng.standard_normal(m), 80, 900) * np.exp(-u * 2.0) * 0.5
boom += bp(rng.standard_normal(m), 1500, 9000) * np.exp(-u * 40) * 0.6
boom *= np.minimum(1, u / 0.003)
x[i0:] += boom
# the ball in bullet-time: a low tearing whoosh that grows
i1 = int((TK + 0.15) * SR); m = n - i1; u = np.arange(m) / SR
wh = bp(rng.standard_normal(m), 120, 1400) * np.minimum(1, u / 0.6) * 0.25
x[i1:] += wh
# time stops: everything stops dead, a faint high ring and room
i2 = int(TF * SR)
x[i2:] = 0
m = n - i2; u = np.arange(m) / SR
x[i2:] += np.sin(2 * np.pi * 2200 * u) * np.exp(-u * 1.5) * 0.008 + bp(rng.standard_normal(m), 100, 800) * 0.004
x = x / np.abs(x).max() * 0.8
st = (np.stack([x, x], 1) * 32767).astype(np.int16)
with wave.open(outp, 'wb') as w: w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes(st.tobytes())
print('wrote', outp)
